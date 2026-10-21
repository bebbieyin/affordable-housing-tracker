"""Verify public HTTP boundaries, normalization, and independent collection runs."""

import hashlib
import json
import ssl
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from http import HTTPStatus
from pathlib import Path
from unittest.mock import Mock
from urllib.robotparser import RobotFileParser

import pytest
import requests
from bs4 import BeautifulSoup

from collectors import http, runner
from collectors.normalization import normalize_observation
from collectors.rumah_selangorku import parse_project_links
from collectors.runner import CollectionResult, run_collections
from persistence import ProjectObservation

FIXTURES = Path(__file__).parent / "fixtures" / "rumah_selangorku"
SOURCE_URL = "https://ehartanah.lphs.gov.my/index.php?opt=project_list"
PROJECT_URL = "https://ehartanah.lphs.gov.my/index.php/projects/Z9EpAevk"
CHECKED_AT = datetime(2026, 10, 12, 1, tzinfo=UTC)
COMMIT_SHA = "a" * 40


@pytest.fixture(autouse=True)
def no_telegram(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Never send real Telegram alerts from collector tests."""
    alert = Mock()
    monkeypatch.setattr(runner, "send_collection_alert", alert)
    return alert


@pytest.fixture(autouse=True)
def no_deprecations(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Collector tests use a mock connection, so report no deprecated projects."""
    deprecated = Mock(return_value={})
    monkeypatch.setattr(runner, "deprecated_projects", deprecated)
    return deprecated


def response(body: str, status: int = HTTPStatus.OK) -> requests.Response:
    """Build an offline HTTP response without contacting any source."""
    result = requests.Response()
    result.status_code = status
    result._content = body.encode()  # noqa: SLF001 - offline Requests response fixture
    result.encoding = "utf-8"
    result.url = SOURCE_URL
    return result


def policy(text: str = "User-agent: *\nDisallow:\n") -> RobotFileParser:
    """Create an already-fetched policy for the official portal origin."""
    result = RobotFileParser("https://ehartanah.lphs.gov.my/robots.txt")
    result.parse(text.splitlines())
    return result


def observation(**changes: object) -> ProjectObservation:
    """Build synthetic project values for shared normalization tests."""
    return replace(
        ProjectObservation(
            source_url=PROJECT_URL,
            name="Example project",
            scheme="rumah_selangorku",
            observed_at=CHECKED_AT,
        ),
        **changes,
    )


def test_http_session_is_identifiable_and_requests_are_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Use the selected HTTP client with a user agent, timeouts, and pacing."""
    with http.create_session() as session:
        request = Mock(
            return_value=response(FIXTURES.joinpath("project_card.html").read_text())
        )
        sleep = Mock()
        monkeypatch.setattr(session, "get", request)
        monkeypatch.setattr(http.time, "sleep", sleep)

        page = http.fetch_page(session, SOURCE_URL, policy())

        assert session.headers["User-Agent"] == http.USER_AGENT
        assert "RESIDENSI CITRA" in page.text
        request.assert_called_once_with(
            SOURCE_URL, timeout=http.TIMEOUT, allow_redirects=False
        )
        sleep.assert_called_once_with(1)


def test_only_jwp_portals_trust_the_stored_intermediate() -> None:
    """JWP servers omit DigiCert's intermediate; verification itself is unchanged."""
    with http.create_session() as session:
        for portal in http.JWP_PORTALS:
            adapter = session.get_adapter(portal + "projek")
            assert isinstance(adapter, http.IntermediateAdapter)
            context = adapter.ssl_context
            assert context.verify_mode == ssl.CERT_REQUIRED
            assert context.check_hostname
            names = {
                dict(field[0] for field in certificate["subject"]).get("commonName")
                for certificate in context.get_ca_certs()
            }
            assert "DigiCert Global G2 TLS RSA SHA256 2020 CA1" in names
            assert "DigiCert Global Root G2" in names
        assert not isinstance(session.get_adapter(SOURCE_URL), http.IntermediateAdapter)


def test_stored_intermediate_is_the_verified_digicert_certificate() -> None:
    """The trusted file must stay exactly the certificate verified on 2026-10-16."""
    pem = http.JWP_INTERMEDIATE.read_text()
    der = ssl.PEM_cert_to_DER_cert(pem[pem.index("-----BEGIN CERTIFICATE-----") :])
    assert hashlib.sha256(der).hexdigest().upper() == (
        "C8025F9FC65FDFC95B3CA8CC7867B9A587B5277973957917463FC813D0B625A9"
    )


def test_robots_denial_never_fetches_the_project(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Do not bypass a portal's published restrictions."""
    with http.create_session() as session:
        request = Mock()
        monkeypatch.setattr(session, "get", request)
        with pytest.raises(PermissionError, match="disallows"):
            http.fetch_page(
                session,
                PROJECT_URL,
                policy("User-agent: *\nDisallow: /index.php/projects/"),
            )
        request.assert_not_called()


def test_robots_policy_is_scoped_to_its_portal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A permitted path on one portal does not authorize another origin."""
    with http.create_session() as session:
        request = Mock()
        monkeypatch.setattr(session, "get", request)
        with pytest.raises(ValueError, match="different portal"):
            http.fetch_page(
                session, "https://other.example/index.php/projects/1", policy()
            )
        request.assert_not_called()


def test_pacing_respects_the_stricter_robots_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Honor the supplied crawl delay and request rate instead of adding retries."""
    with http.create_session() as session:
        sleep = Mock()
        monkeypatch.setattr(http.time, "sleep", sleep)
        monkeypatch.setattr(session, "get", Mock(return_value=response("page")))
        rules = policy("User-agent: *\nDisallow:\nCrawl-delay: 2\nRequest-rate: 1/5")

        http.fetch_page(session, PROJECT_URL, rules)

        sleep.assert_called_once_with(5)


def test_captured_robots_and_missing_policy_are_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A public allow policy and a missing robots file allow public-page requests."""
    with http.create_session() as session:
        request = Mock(
            side_effect=[
                response(FIXTURES.joinpath("robots.txt").read_text()),
                response("Not found", HTTPStatus.NOT_FOUND),
            ]
        )
        monkeypatch.setattr(session, "get", request)
        assert http.load_robots(session, SOURCE_URL).can_fetch(
            http.USER_AGENT, PROJECT_URL
        )
        assert http.load_robots(session, SOURCE_URL).can_fetch(
            http.USER_AGENT, PROJECT_URL
        )


@pytest.mark.parametrize(
    "status", [HTTPStatus.FORBIDDEN, HTTPStatus.SERVICE_UNAVAILABLE]
)
def test_unavailable_robots_policy_stops_collection(
    monkeypatch: pytest.MonkeyPatch, status: HTTPStatus
) -> None:
    """An inaccessible policy never silently authorizes target-page fetching."""
    with http.create_session() as session:
        monkeypatch.setattr(
            session, "get", Mock(return_value=response("error", status))
        )
        with pytest.raises(requests.HTTPError):
            http.load_robots(session, SOURCE_URL)


def test_http_errors_and_redirects_are_not_parsed_as_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stop on rate limits and unverified redirects without following them."""
    redirect = response("redirect", HTTPStatus.FOUND)
    redirect.headers["Location"] = "https://other.example/login"
    with http.create_session() as session:
        request = Mock(
            side_effect=[response("slow down", HTTPStatus.TOO_MANY_REQUESTS), redirect]
        )
        monkeypatch.setattr(session, "get", request)
        monkeypatch.setattr(http.time, "sleep", Mock())
        with pytest.raises(requests.HTTPError):
            http.fetch_page(session, SOURCE_URL, policy())
        with pytest.raises(requests.HTTPError, match="redirected"):
            http.fetch_page(session, SOURCE_URL, policy())


def test_rumah_selangorku_project_links_match_the_captured_fixture() -> None:
    """Parse the source module offline using provenance and expected official links."""
    metadata = json.loads(FIXTURES.joinpath("metadata.json").read_text())
    html = FIXTURES.joinpath("project_card.html").read_text()
    assert parse_project_links(
        BeautifulSoup(html, "html.parser"), metadata["source_url"]
    ) == tuple(metadata["expected"]["project_urls"])
    # These are public project fields, not applicant details or image tokens.
    soup = BeautifulSoup(html, "html.parser")
    assert soup.select_one("h5").get_text(strip=True) == metadata["expected"]["name"]
    assert (
        soup.select_one("p").get_text(strip=True) == metadata["expected"]["area_text"]
    )
    assert soup.find_all(["script", "form", "input", "img"]) == []


def test_rumah_selangorku_relative_links_are_resolved_and_duplicates_are_removed() -> (
    None
):
    """Preserve the official stable URL without relying on the project name."""
    html = FIXTURES.joinpath("project_card.html").read_text()
    relative = html.replace(PROJECT_URL, "/index.php/projects/Z9EpAevk")
    assert parse_project_links(
        BeautifulSoup(relative + relative, "html.parser"), SOURCE_URL
    ) == ("https://ehartanah.lphs.gov.my/projects/Z9EpAevk",)


@pytest.mark.parametrize(
    "html",
    [
        "<html>Source layout changed</html>",
        '<div class="hartanah-card">Missing official link</div>',
        '<a href="https://other.example/project"><div class="hartanah-card"></div></a>',
    ],
)
def test_rumah_selangorku_changed_markup_does_not_become_a_successful_empty_collection(
    html: str,
) -> None:
    """Reject an unreadable or unrelated source page instead of inferring closures."""
    with pytest.raises(ValueError, match="Rumah Selangorku"):
        parse_project_links(BeautifulSoup(html, "html.parser"), SOURCE_URL)


def test_listing_presence_does_not_imply_open_application() -> None:
    """The captured card contains no official price, dates, status, or coordinates."""
    metadata = json.loads(FIXTURES.joinpath("metadata.json").read_text())
    expected = metadata["expected"]
    project = normalize_observation(
        observation(name=expected["name"], scheme="unknown")
    )
    for field in (
        "application_status",
        "source_project_id",
        "price_min",
        "price_max",
        "application_start",
        "application_end",
        "latitude",
        "longitude",
    ):
        assert getattr(project, field) == expected[field]


def test_normalization_preserves_identity_and_unknown_values() -> None:
    """Clean formatting while retaining source identity and missing optional values."""
    project = normalize_observation(
        observation(
            name="  Residensi  示例\n ",
            source_project_id=" official-01 ",
            state=" Selangor ",
            district=" ",
            locality=None,
            application_url=" ",
            price_min=Decimal("123456.234"),
            latitude=Decimal("3.123456789"),
        )
    )
    assert project.name == "Residensi 示例"
    assert project.source_project_id == "official-01"
    assert project.source_url == PROJECT_URL
    assert project.state == "Selangor"
    assert project.district is None
    assert project.locality is None
    assert project.application_url is None
    assert project.price_min == Decimal("123456.23")
    assert project.price_max is None
    assert project.latitude == Decimal("3.123457")
    assert project.longitude is None


@pytest.mark.parametrize(
    ("checked_at", "expected_status"),
    [
        (datetime(2026, 10, 10, 15, tzinfo=UTC), "upcoming"),
        (datetime(2026, 10, 10, 16, tzinfo=UTC), "open"),
        (datetime(2026, 10, 12, 15, 59, tzinfo=UTC), "open"),
        (datetime(2026, 10, 12, 16, tzinfo=UTC), "closed"),
    ],
)
def test_complete_application_dates_use_malaysia_time(
    checked_at: datetime, expected_status: str
) -> None:
    """A verified date-only window uses inclusive Malaysian calendar days."""
    project = normalize_observation(
        observation(
            observed_at=checked_at,
            application_start=date(2026, 10, 11),
            application_end=date(2026, 10, 12),
        )
    )
    assert project.application_status == expected_status
    assert project.application_start == date(2026, 10, 11)
    assert project.application_end == date(2026, 10, 12)


def test_incomplete_or_inconsistent_dates_remain_unknown() -> None:
    """Do not manufacture an opening from a missing or contradictory date boundary."""
    assert (
        normalize_observation(
            observation(application_start=date(2026, 10, 11))
        ).application_status
        == "unknown"
    )
    assert (
        normalize_observation(
            observation(
                application_start=date(2026, 10, 13), application_end=date(2026, 10, 11)
            )
        ).application_status
        == "unknown"
    )


def test_verified_explicit_status_is_preserved() -> None:
    """Source modules can provide verified official status without guessing dates."""
    assert (
        normalize_observation(
            observation(application_status="closed")
        ).application_status
        == "closed"
    )
    assert (
        normalize_observation(observation(application_status="open")).application_status
        == "open"
    )


def test_invalid_observation_is_not_successfully_persisted() -> None:
    """Require source identity, a project name, and a timezone-aware check time."""
    with pytest.raises(ValueError, match="project name"):
        normalize_observation(observation(name=" "))
    with pytest.raises(ValueError, match="timezone-aware"):
        normalize_observation(observation(observed_at=datetime(2026, 10, 12)))  # noqa: DTZ001


def test_one_failed_portal_does_not_stop_the_next_portal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Store separate failed/successful runs with timestamps and the code version."""
    writer = Mock(side_effect=["failed-run", "successful-run"])
    monkeypatch.setattr(runner, "persist_collection", writer)
    clock = Mock(now=Mock(return_value=CHECKED_AT))
    monkeypatch.setattr(runner, "datetime", clock)
    broken = Mock(side_effect=requests.Timeout("Public source timed out"))
    healthy = Mock(return_value=CollectionResult(observations=(observation(),)))
    connection = Mock()

    run_ids = run_collections(
        connection,
        [("unavailable_portal", broken), ("rumah_selangorku", healthy)],
        COMMIT_SHA,
    )

    assert run_ids == {
        "unavailable_portal": "failed-run",
        "rumah_selangorku": "successful-run",
    }
    failed = writer.call_args_list[0].kwargs
    assert failed["status"] == "failed"
    assert failed["observations"] == []
    assert failed["error"] == "Timeout: Public source timed out"
    successful = writer.call_args_list[1].kwargs
    assert successful["status"] == "success"
    assert successful["observations"] == [observation()]
    assert successful["error"] is None
    assert successful["started_at"] == CHECKED_AT
    assert successful["finished_at"] == CHECKED_AT
    assert successful["commit_sha"] == COMMIT_SHA


def test_partial_collection_keeps_successful_observations(
    monkeypatch: pytest.MonkeyPatch, no_telegram: Mock
) -> None:
    """Keep good observations and record page/normalization failures independently."""
    writer = Mock(return_value="partial-run")
    monkeypatch.setattr(runner, "persist_collection", writer)
    collect = Mock(
        return_value=CollectionResult(
            observations=(observation(), observation(name="")),
            errors=("Another official detail page was unavailable",),
        )
    )

    run_collections(Mock(), [("rumah_selangorku", collect)], COMMIT_SHA)

    saved = writer.call_args.kwargs
    assert saved["status"] == "partial"
    assert saved["observations"] == [observation()]
    assert "official detail page was unavailable" in saved["error"]
    assert "Invalid observation" in saved["error"]
    no_telegram.assert_called_once()
    assert no_telegram.call_args.args[:2] == ("rumah_selangorku", "partial")


def test_successful_collection_sends_success_alert(
    monkeypatch: pytest.MonkeyPatch, no_telegram: Mock
) -> None:
    """Successful source checks also reach the logs bot."""
    monkeypatch.setattr(runner, "persist_collection", Mock())
    collect = Mock(return_value=CollectionResult(observations=(observation(),)))

    run_collections(Mock(), [("rumah_selangorku", collect)], COMMIT_SHA)

    no_telegram.assert_called_once_with("rumah_selangorku", "success", [], report=None)


def test_verified_empty_result_is_successful_and_has_no_observations(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A verified empty source is a run outcome, never an inferred closure event."""
    writer = Mock()
    monkeypatch.setattr(runner, "persist_collection", writer)

    run_collections(
        Mock(),
        [("rumah_selangorku", Mock(return_value=CollectionResult()))],
        COMMIT_SHA,
    )

    assert writer.call_args.kwargs["status"] == "success"
    assert writer.call_args.kwargs["observations"] == []


def test_database_failure_is_not_misreported_as_a_portal_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Let the caller handle a common database outage rather than storing false runs."""
    writer = Mock(side_effect=RuntimeError("Database unavailable"))
    monkeypatch.setattr(runner, "persist_collection", writer)

    with pytest.raises(RuntimeError, match="Database unavailable"):
        run_collections(
            Mock(),
            [("rumah_selangorku", Mock(return_value=CollectionResult()))],
            COMMIT_SHA,
        )


def test_deprecated_project_errors_are_reported_once(
    monkeypatch: pytest.MonkeyPatch, no_telegram: Mock, no_deprecations: Mock
) -> None:
    """A newly deprecated error is named once; older ones no longer alert."""
    writer = Mock(return_value="partial-run")
    monkeypatch.setattr(runner, "persist_collection", writer)
    newly = "Project https://official.example/projects/02: HTTPError: 503"
    older = "Project https://official.example/projects/03: HTTPError: 503"
    other = "Catalogue https://official.example/projects: HTTPError: 503"
    no_deprecations.return_value = {
        "https://official.example/projects/02": True,
        "https://official.example/projects/03": False,
    }
    collect = Mock(
        return_value=CollectionResult(
            observations=(observation(),), errors=(newly, older, other)
        )
    )

    run_collections(Mock(), [("rumah_selangorku", collect)], COMMIT_SHA)

    assert writer.call_args.kwargs["status"] == "partial"
    assert writer.call_args.kwargs["error"] == f"{newly}\n{older}\n{other}"
    no_telegram.assert_called_once_with(
        "rumah_selangorku",
        "partial",
        [f"Marked deprecated after 3 failed runs — {newly}", other],
        report=None,
    )


def test_only_deprecated_errors_report_success(
    monkeypatch: pytest.MonkeyPatch, no_telegram: Mock, no_deprecations: Mock
) -> None:
    """A run whose only errors are known deprecated projects stops alerting."""
    writer = Mock(return_value="partial-run")
    monkeypatch.setattr(runner, "persist_collection", writer)
    error = "Project https://official.example/projects/03: HTTPError: 503"
    no_deprecations.return_value = {"https://official.example/projects/03": False}
    collect = Mock(
        return_value=CollectionResult(observations=(observation(),), errors=(error,))
    )

    run_collections(Mock(), [("rumah_selangorku", collect)], COMMIT_SHA)

    assert writer.call_args.kwargs["status"] == "partial"
    no_telegram.assert_called_once_with("rumah_selangorku", "success", [], report=None)
