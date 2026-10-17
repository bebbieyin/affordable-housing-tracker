"""Verify Madani source facts and failures using saved official portal fixtures."""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
from bs4 import BeautifulSoup

from collectors import jwp
from collectors import residensi_madani as madani

FIXTURES = Path(__file__).parent / "fixtures" / "residensi_madani"
CHECKED_AT = datetime(2026, 10, 13, 10, tzinfo=UTC)
OPEN_URL = madani.PORTAL + "/projek/13"


def fixture(name: str) -> str:
    """Read captured source markup without live requests."""
    return FIXTURES.joinpath(name + ".html").read_text()


def install_transport(monkeypatch: pytest.MonkeyPatch, pages: list[object]) -> Mock:
    """Mock only transport while exercising real catalogue and detail parsing."""
    session = Mock()
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(jwp, "create_session", Mock(return_value=session))
    monkeypatch.setattr(jwp, "load_robots", Mock(return_value=object()))
    fetch = Mock(side_effect=pages)
    monkeypatch.setattr(jwp, "fetch_page", fetch)
    return fetch


@pytest.mark.parametrize(
    ("name", "project_id", "status", "maximum", "state"),
    [
        ("open", "13", "open", "200000.00", "W.P. Putrajaya"),
        ("range", "12", "open", "239000.00", "W.P. Putrajaya"),
        ("closed", "11", "closed", "200000.00", "W.P. Kuala Lumpur"),
    ],
)
def test_captured_facts(
    name: str, project_id: str, status: str, maximum: str, state: str
) -> None:
    """Keep explicit status even when an application date suggests otherwise."""
    url = madani.PORTAL + "/projek/" + project_id
    project = madani.parse_project(fixture(name), url, CHECKED_AT)
    assert project.source_project_id == project_id
    assert project.scheme == "residensi_madani"
    assert project.application_status == status
    assert project.price_min == Decimal("200000.00")
    assert project.price_max == Decimal(maximum)
    assert project.state == state
    assert project.locality is None
    assert project.district is None
    assert project.source_url == project.application_url == url
    assert project.observed_at == CHECKED_AT


def test_dates_and_map_are_official_project_values() -> None:
    """Construction completion and developer address are not application facts."""
    project = madani.parse_project(fixture("open"), OPEN_URL, CHECKED_AT)
    assert project.application_start == date(2026, 7, 17)
    assert project.application_end == date(2029, 5, 12)
    assert project.latitude == Decimal("2.892806")
    assert project.longitude == Decimal("101.683194")
    assert project.name == "Residensi MADANI Serunai"


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Permohonan dibuka", "open"),
        ("Permohonan ditutup", "closed"),
        ("Projek akan dibuka", "upcoming"),
        ("Unit tersedia", "unknown"),
    ],
)
def test_status_requires_explicit_application_evidence(
    label: str, expected: str
) -> None:
    """Stock alone cannot establish an opening without an application window."""
    soup = BeautifulSoup(fixture("open"), "html.parser")
    soup.select_one(".project-details-bigimg span").string = label
    soup.select_one(".project-information").clear()
    assert (
        madani.parse_project(str(soup), OPEN_URL, CHECKED_AT).application_status
        == expected
    )


def test_absent_optional_fields_remain_unknown() -> None:
    """Missing prices, dates, areas and coordinates are not fabricated."""
    soup = BeautifulSoup(fixture("open"), "html.parser")
    for node in soup.select("table,iframe,.project-details-summary"):
        node.decompose()
    soup.select_one(".project-information").clear()
    soup.select_one(".project-details-bigimg span").decompose()
    project = madani.parse_project(str(soup), OPEN_URL, CHECKED_AT)
    assert project.application_status == "unknown"
    assert project.state is project.locality is project.district is None
    assert project.price_min is project.price_max is None
    assert project.application_start is project.application_end is None
    assert project.latitude is project.longitude is None


def test_catalogue_and_synthetic_pagination() -> None:
    """The captured catalogue has eight stable IDs and no next page."""
    url = madani.PORTAL + "/projek"
    catalogue = BeautifulSoup(fixture("list"), "html.parser")
    links = jwp.parse_project_links(madani.SITE, catalogue, url)
    assert len(links) == 8  # noqa: PLR2004 - captured catalogue count
    assert OPEN_URL in links
    assert jwp.parse_next_page(madani.SITE, catalogue, url) is None
    html = '<ul class="pagination"><a rel="next" href="?page=2">Next</a></ul>'
    pagination = BeautifulSoup(html, "html.parser")
    assert jwp.parse_next_page(madani.SITE, pagination, url) == url + "?page=2"
    with pytest.raises(ValueError, match="did not advance"):
        jwp.parse_next_page(madani.SITE, pagination, url + "?page=2")
    images = jwp.parse_card_images(madani.SITE, catalogue, url)
    assert images[OPEN_URL].startswith("https://erumawip.jwp.gov.my/")


@pytest.mark.parametrize(
    "url", ["https://example.com/projek/13", madani.PORTAL + "/login"]
)
def test_links_stay_on_official_public_project_path(url: str) -> None:
    """Never fetch authentication or third-party pages as project details."""
    with pytest.raises(ValueError, match="official project path"):
        jwp.project_url(madani.SITE, url, madani.PORTAL)


def test_partial_collection_retains_only_successful_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed detail does not create a status or advance its observation time."""
    soup = BeautifulSoup(fixture("list"), "html.parser")
    cards = str(soup.select_one('a[href$="/13"]'))
    cards += str(soup.select_one('a[href$="/11"]')) + cards
    fetch = install_transport(
        monkeypatch,
        [Mock(text=cards), Mock(text=fixture("open")), requests.Timeout("timed out")],
    )
    result = madani.collect_projects()
    assert [p.source_project_id for p in result.observations] == ["13"]
    assert result.observations[0].image_url is not None
    assert len(result.errors) == 1
    assert fetch.call_count == 3  # noqa: PLR2004 - catalogue plus two details


@pytest.mark.parametrize("status", [401, 403, 429])
def test_access_denial_stops_remaining_requests(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    """Do not continue collection when the portal denies or throttles access."""
    response = requests.Response()
    response.status_code = status
    fetch = install_transport(
        monkeypatch,
        [Mock(text=fixture("list")), requests.HTTPError(response=response)],
    )
    result = madani.collect_projects()
    assert result.observations == ()
    assert len(result.errors) == 1
    assert fetch.call_count == 2  # noqa: PLR2004 - catalogue and denied detail


def test_unrecognized_catalogue_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Markup loss is a failed collection rather than proof all projects closed."""
    install_transport(monkeypatch, [Mock(text="<html>Unavailable</html>")])
    result = madani.collect_projects()
    assert result.observations == ()
    assert len(result.errors) == 1


def test_forward_pages_deduplicate_projects(monkeypatch: pytest.MonkeyPatch) -> None:
    """Follow explicit pagination without requesting repeated project details."""
    soup = BeautifulSoup(fixture("list"), "html.parser")
    card = str(soup.select_one('a[href$="/13"]'))
    first = card + '<ul class="pagination"><a rel="next" href="?page=2">Next</a></ul>'
    fetch = install_transport(
        monkeypatch,
        [Mock(text=first), Mock(text=fixture("open")), Mock(text=card)],
    )
    result = madani.collect_projects()
    assert len(result.observations) == 1
    assert result.errors == ()
    assert fetch.call_args_list[-1].args[1] == madani.PORTAL + "/projek?page=2"


def test_missing_detail_structure_cannot_create_observation() -> None:
    """A successful HTTP response without project fields is still a failure."""
    with pytest.raises(ValueError, match="missing its title or information"):
        madani.parse_project("<html>Unavailable</html>", OPEN_URL, CHECKED_AT)


@pytest.mark.parametrize(
    ("area", "locality", "state"),
    [
        ("Presint 19, Putrajaya", "Presint 19", "W.P. Putrajaya"),
        ("Putrajaya", None, "W.P. Putrajaya"),
        ("Kuala Lumpur", None, "W.P. Kuala Lumpur"),
        ("Labuan", None, "W.P. Labuan"),
        ("", None, None),
    ],
)
def test_area_preserves_official_locality(
    area: str, locality: str | None, state: str | None
) -> None:
    """Both observed area formats work with the dashboard territory filters."""
    assert madani.parse_area(area) == (locality, state)


def test_captured_locality_matches_territory_filter() -> None:
    """Melur's combined location retains locality and a filterable territory."""
    project = madani.parse_project(
        fixture("locality"), madani.PORTAL + "/projek/1", CHECKED_AT
    )
    assert project.name == "RESIDENSI MADANI MELUR"
    assert project.locality == "Presint 19"
    assert project.state == "W.P. Putrajaya"
    assert project.application_status == "open"
