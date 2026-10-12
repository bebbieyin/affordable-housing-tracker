"""Exercise scoped PR1MA parsing offline using captured and synthetic fixtures."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from collectors import pr1ma

# Counts below describe the deliberately small synthetic transport scenarios.
# ruff: noqa: PLR2004

FIXTURES = Path(__file__).parent / "fixtures" / "pr1ma"
CHECKED_AT = datetime(2026, 10, 13, 1, tzinfo=UTC)
URL = pr1ma.PORTAL + "/properties/example-selangor"


def fixture(name: str) -> str:
    """Read captured or explicitly synthetic markup without network access."""
    return FIXTURES.joinpath(name + ".html").read_text()


def install_transport(monkeypatch: pytest.MonkeyPatch, pages: list[object]) -> Mock:
    """Mock transport while exercising the real collector and parser."""
    session = Mock()
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(pr1ma, "create_session", Mock(return_value=session))
    monkeypatch.setattr(pr1ma, "load_robots", Mock(return_value=object()))
    fetch = Mock(side_effect=pages)
    monkeypatch.setattr(pr1ma, "fetch_page", fetch)
    return fetch


def test_central_territories_and_featured_exclusion() -> None:
    """Keep all three permitted territories, never nationwide featured links."""
    projects = pr1ma.parse_catalogue(fixture("central"))
    assert list(projects.values()) == [
        ("Selangor", "Example Town"),
        ("W.P. Kuala Lumpur", "Example City"),
        ("W.P. Putrajaya", "Example Precinct"),
    ]
    assert all("perak" not in url for url in projects)
    html = fixture("central").replace("Example Town, Selangor", "Example Town, Johor")
    assert URL not in pr1ma.parse_catalogue(html)


def test_explicit_empty_state_and_missing_markup() -> None:
    """An empty state is valid only with the official empty-result text."""
    html = "".join(
        f'<div id="state-{code}"><div class="mainpropertywrapper">'
        "No property available</div></div>"
        for code in pr1ma.STATES
    )
    assert pr1ma.parse_catalogue(html) == {}
    with pytest.raises(ValueError, match="panel missing"):
        pr1ma.parse_catalogue("")
    with pytest.raises(ValueError, match="neither cards"):
        pr1ma.parse_catalogue(html.replace("No property available", ""))


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Open For Registration", "open"),
        ("Fully Sold", "closed"),
        ("Open for Sale", "unknown"),
        ("Limited Unit", "unknown"),
        ("I'm interested!", "unknown"),
    ],
)
def test_application_status(label: str, expected: str) -> None:
    """Marketing availability cannot establish an application opening."""
    html = fixture("detail").replace("Open For Registration", label)
    project = pr1ma.parse_project(html, URL, CHECKED_AT, "Selangor", "Example Town")
    assert project.application_status == expected
    assert project.application_start is project.application_end is None


def test_fields_and_identity() -> None:
    """Keep a starting price, canonical URL identity and the project map only."""
    project = pr1ma.parse_project(
        fixture("detail"), URL + "?tracking=1", CHECKED_AT, "Selangor", "Example Town"
    )
    assert project.name == "EXAMPLE RESIDENCE"
    assert project.scheme == "pr1ma"
    assert project.source_project_id is None
    assert project.source_url == project.application_url == URL
    assert project.price_min == Decimal("250000.00")
    assert project.price_max is None
    assert project.latitude == Decimal("3.100000")
    assert project.longitude == Decimal("101.700000")
    assert project.observed_at == CHECKED_AT
    assert project.district is None


def test_unknown_fields_remain_unknown() -> None:
    """Missing prices, project coordinates and images are never invented."""
    html = '<title>EXAMPLE - Properties | PR1MA</title><div class="homesdetail"></div>'
    project = pr1ma.parse_project(html, URL, CHECKED_AT, "Selangor", None)
    assert project.application_status == "unknown"
    assert project.price_min is project.price_max is None
    assert project.latitude is project.longitude is project.image_url is None


@pytest.mark.parametrize(
    "url",
    [
        "https://other.example/properties/x",
        "/region/northern",
        "/properties/x/image-gallery",
    ],
)
def test_reject_non_project_links(url: str) -> None:
    """Only canonical detail paths may become project identity."""
    with pytest.raises(ValueError, match="official property path"):
        pr1ma.project_url(url)


def test_collection_scope_and_partial_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fetch only Central details; retain successful checks after a failed detail."""
    fetch = install_transport(
        monkeypatch,
        [
            Mock(text=fixture("central")),
            Mock(text=fixture("detail")),
            requests.HTTPError("503"),
            Mock(text=fixture("detail")),
        ],
    )
    result = pr1ma.collect_projects()
    assert len(result.observations) == 2
    assert len(result.errors) == 1
    assert len(fetch.call_args_list) == 4
    assert fetch.call_args_list[0].args[1] == pr1ma.CATALOGUE
    assert all("perak" not in call.args[1] for call in fetch.call_args_list)


def test_duplicate_cards(monkeypatch: pytest.MonkeyPatch) -> None:
    """Duplicate canonical links are checked once."""
    html = fixture("central").replace(
        "/properties/example-kl", "/properties/example-selangor"
    )
    fetch = install_transport(
        monkeypatch,
        [Mock(text=html), Mock(text=fixture("detail")), Mock(text=fixture("detail"))],
    )
    assert len(pr1ma.collect_projects().observations) == 2
    assert fetch.call_count == 3


@pytest.mark.parametrize("status", [401, 403, 429])
def test_access_failure_stops_requests(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    """Stop after access denial or throttling instead of visiting further projects."""
    response = requests.Response()
    response.status_code = status
    fetch = install_transport(
        monkeypatch,
        [Mock(text=fixture("central")), requests.HTTPError("stop", response=response)],
    )
    result = pr1ma.collect_projects()
    assert not result.observations
    assert result.errors
    assert fetch.call_count == 2


def test_live_catalogue_scope_and_empty_putrajaya() -> None:
    """Captured panels retain Central projects and exclude northern featured cards."""
    projects = pr1ma.parse_catalogue(fixture("live_central"))
    assert len(projects) == 12
    assert sum(state == "Selangor" for state, _ in projects.values()) == 7
    assert sum(state == "W.P. Kuala Lumpur" for state, _ in projects.values()) == 5
    assert all(state != "W.P. Putrajaya" for state, _ in projects.values())
    assert all(
        "meru" not in url and "kepayang" not in url and "teluk-intan" not in url
        for url in projects
    )


@pytest.mark.parametrize("name", ["live_open", "live_unknown", "live_closed"])
def test_captured_detail_matches_live_smoke(name: str) -> None:
    """Saved public facts match the live comparison recorded at capture time."""
    metadata = json.loads(FIXTURES.joinpath("metadata.json").read_text())
    record = next(row for row in metadata["fixtures"] if row["file"] == name + ".html")
    expected = record["expected"]
    project = pr1ma.parse_project(
        fixture(name),
        record["source_url"],
        datetime.fromisoformat(record["captured_at"]),
        expected["state"],
        expected["locality"],
    )
    assert project.name == expected["name"]
    assert project.application_status == expected["application_status"]
    assert project.price_min == (
        Decimal(expected["price_min"]) if expected["price_min"] else None
    )
    assert project.price_max is None
    assert project.latitude == (
        Decimal(expected["latitude"]) if expected["latitude"] else None
    )
    assert project.longitude == (
        Decimal(expected["longitude"]) if expected["longitude"] else None
    )
    assert project.image_url == expected["image_url"]
    assert project.application_start is project.application_end is None
    assert project.application_url == record["source_url"]
