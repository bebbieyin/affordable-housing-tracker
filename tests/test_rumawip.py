"""Verify Residensi Wilayah parsing and collection using dated public fixtures."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
from bs4 import BeautifulSoup

from collectors import rumawip

FIXTURES = Path(__file__).parent / "fixtures" / "rumawip"
CHECKED_AT = datetime(2026, 10, 13, 1, tzinfo=UTC)
METADATA = json.loads(FIXTURES.joinpath("metadata.json").read_text())
URLS = {
    record["file"].removesuffix(".html"): record["source_url"]
    for record in METADATA["fixtures"]
}


def fixture(name: str) -> str:
    """Read a sanitized public source fixture."""
    return FIXTURES.joinpath(name + ".html").read_text()


def catalogue(*names: str, next_url: str | None = None) -> str:
    """Narrow captured cards to named details for offline transport tests."""
    soup = BeautifulSoup(fixture("list") + fixture("page2"), "html.parser")
    html = "".join(str(soup.select_one(f'a[href="{URLS[name]}"]')) for name in names)
    if next_url:
        html += f'<ul class="pagination"><a rel="next" href="{next_url}">Next</a></ul>'
    return html


def install_transport(monkeypatch: pytest.MonkeyPatch, pages: list[object]) -> Mock:
    """Replace requests while keeping actual parsing and orchestration."""
    session = Mock()
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(rumawip, "create_session", Mock(return_value=session))
    monkeypatch.setattr(rumawip, "load_robots", Mock(return_value=object()))
    fetch = Mock(side_effect=pages)
    monkeypatch.setattr(rumawip, "fetch_page", fetch)
    return fetch


@pytest.mark.parametrize(
    ("name", "status", "price_min", "price_max", "area"),
    [
        ("open", "open", "299990.00", "299990.00", "Kepong"),
        ("closed", "closed", "300000.00", "300000.00", "Wangsa Maju"),
        ("range", "closed", "280000.00", "300000.00", "Titiwangsa"),
        ("upcoming", "unknown", "300000.00", "300000.00", "Putrajaya"),
    ],
)
def test_captured_facts(
    name: str, status: str, price_min: str, price_max: str, area: str
) -> None:
    """Explicit application statuses and prices come from the detail page."""
    project = rumawip.parse_project(fixture(name), URLS[name], CHECKED_AT)
    assert project.scheme == "rumawip"
    assert project.source_project_id == URLS[name].rsplit("/", 1)[1]
    assert project.application_url == project.source_url == URLS[name]
    assert project.observed_at == CHECKED_AT
    assert project.application_status == status
    assert project.price_min == Decimal(price_min)
    assert project.price_max == Decimal(price_max)
    assert project.locality == area
    assert project.state == ("Putrajaya" if name == "upcoming" else "Kuala Lumpur")
    assert project.district is None


def test_application_dates_and_coordinates() -> None:
    """Read application dates instead of expected construction completion."""
    project = rumawip.parse_project(fixture("open"), URLS["open"], CHECKED_AT)
    assert project.application_start == date(2026, 9, 2)
    assert project.application_end == date(2029, 7, 23)
    assert project.latitude == Decimal("3.229237")
    assert project.longitude == Decimal("101.647667")
    project = rumawip.parse_project(fixture("upcoming"), URLS["upcoming"], CHECKED_AT)
    assert project.application_start is None
    assert project.application_end is None
    assert project.application_status == "unknown"


def test_optional_fields_and_ambiguous_status_remain_unknown() -> None:
    """Do not infer facts from stock, construction dates or login availability."""
    soup = BeautifulSoup(fixture("open"), "html.parser")
    for node in soup.select(
        ".project-details-summary, table, iframe, .project-details-bigimg span"
    ):
        node.decompose()
    for section in soup.select(".project-information section"):
        if "Permohonan" in section.get_text():
            section.decompose()
    project = rumawip.parse_project(str(soup), URLS["open"], CHECKED_AT)
    assert project.application_status == "unknown"
    assert project.price_min is project.price_max is None
    assert project.latitude is project.longitude is None
    assert project.state is project.locality is None
    assert project.application_start is project.application_end is None


def test_explicit_closure_overrides_dates() -> None:
    """An explicit official closure wins over an older application date window."""
    html = fixture("open").replace("Permohonan dibuka", "Permohonan ditutup")
    assert (
        rumawip.parse_project(html, URLS["open"], CHECKED_AT).application_status
        == "closed"
    )


def test_naming_variants_preserve_identity() -> None:
    """RUMAWIP and Residensi Wilayah labels share one source and official ID."""
    first = rumawip.parse_project(fixture("open"), URLS["open"], CHECKED_AT)
    renamed = rumawip.parse_project(
        fixture("open").replace("RESIDENSI RADIUM EVARA", "RUMAWIP RADIUM EVARA"),
        URLS["open"] + "?label=RUMAWIP",
        CHECKED_AT,
    )
    assert (first.scheme, first.source_project_id, first.source_url) == (
        renamed.scheme,
        renamed.source_project_id,
        renamed.source_url,
    )


def test_real_pagination_and_last_page() -> None:
    """Only explicit next links advance the catalogue."""
    assert rumawip.parse_next_page(fixture("list"), URLS["list"]) == URLS["page2"]
    assert (
        rumawip.parse_next_page(fixture("page2"), URLS["page2"])
        == rumawip.PORTAL + "/projek?page=3"
    )
    assert rumawip.parse_next_page(fixture("last"), URLS["last"]) is None


@pytest.mark.parametrize(
    "href", ["https://other.example/projek?page=2", "?page=1", "?page=2&status=Dibuka"]
)
def test_invalid_pagination(href: str) -> None:
    """A next link cannot loop, change filters or leave the official catalogue."""
    with pytest.raises(ValueError, match="pagination"):
        rumawip.parse_next_page(catalogue("open", next_url=href), URLS["list"])


@pytest.mark.parametrize(
    "href", ["https://other.example/projek/01", "/login", "/projek/"]
)
def test_invalid_project_link(href: str) -> None:
    """Do not fetch unrelated links using the official robots policy."""
    with pytest.raises(ValueError, match="project link"):
        rumawip.project_url(href, URLS["list"])


def test_changed_markup_is_not_a_successful_observation() -> None:
    """A login or unexpected page must not replace stored data."""
    with pytest.raises(ValueError, match="detail page"):
        rumawip.parse_project("<h1>Login</h1>", URLS["open"], CHECKED_AT)
    with pytest.raises(ValueError, match="project cards"):
        rumawip.parse_project_links("<h1>Login</h1>", URLS["list"])


def test_collection_traverses_pages_and_deduplicates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Duplicate cards across pages are fetched only once."""
    fetch = install_transport(
        monkeypatch,
        [
            Mock(text=catalogue("open", next_url=URLS["page2"])),
            Mock(text=fixture("open")),
            Mock(text=catalogue("open", "closed")),
            Mock(text=fixture("closed")),
        ],
    )
    result = rumawip.collect_projects()
    assert result.errors == ()
    assert [project.application_status for project in result.observations] == [
        "open",
        "closed",
    ]
    assert [call.args[1] for call in fetch.call_args_list] == [
        URLS["list"],
        URLS["open"],
        URLS["page2"],
        URLS["closed"],
    ]


def test_detail_failure_preserves_successes(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed detail emits no observation and allows another detail to succeed."""
    install_transport(
        monkeypatch,
        [
            Mock(text=catalogue("closed", "open")),
            requests.HTTPError("503"),
            Mock(text=fixture("open")),
        ],
    )
    result = rumawip.collect_projects()
    assert len(result.errors) == 1
    assert URLS["closed"] in result.errors[0]
    assert [project.source_url for project in result.observations] == [URLS["open"]]


def test_later_catalogue_failure_preserves_successes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed next page never implies missing projects have closed."""
    install_transport(
        monkeypatch,
        [
            Mock(text=catalogue("open", next_url=URLS["page2"])),
            Mock(text=fixture("open")),
            requests.HTTPError("503"),
        ],
    )
    result = rumawip.collect_projects()
    assert len(result.errors) == 1
    assert len(result.observations) == 1


@pytest.mark.parametrize("status", [302, 401, 403, 429])
@pytest.mark.parametrize("during_detail", [False, True])
def test_access_failure_stops_requests(
    monkeypatch: pytest.MonkeyPatch, status: int, *, during_detail: bool
) -> None:
    """Stop after a redirect, access denial or throttling response."""
    response = requests.Response()
    response.status_code = status
    response.headers["Location"] = "/login"
    pages = [requests.HTTPError("Access stopped", response=response)]
    if during_detail:
        pages.insert(0, Mock(text=catalogue("open", "closed")))
    fetch = install_transport(monkeypatch, pages)
    result = rumawip.collect_projects()
    assert result.observations == ()
    assert len(result.errors) == 1
    assert fetch.call_count == len(pages)


def test_fixture_provenance() -> None:
    """Retain dated evidence with forms, scripts and developer contacts removed."""
    for record in METADATA["fixtures"]:
        assert record["source_url"].startswith(rumawip.PORTAL)
        assert datetime.fromisoformat(record["captured_at"]).tzinfo is not None
        if record["file"].endswith(".html"):
            html = FIXTURES.joinpath(record["file"]).read_text()
            assert (
                BeautifulSoup(html, "html.parser").select("form, input, script, img")
                == []
            )
            assert "Email Pemaju" not in html


def test_unsupported_official_coordinates_keep_open_listing() -> None:
    """J Satin's garbled DMS map cannot discard its valid application facts."""
    project = rumawip.parse_project(
        fixture("map_unavailable"), URLS["map_unavailable"], CHECKED_AT
    )
    assert project.name == "Residensi J Satin (Fasa 1)"
    assert project.application_status == "open"
    assert project.price_min == Decimal("300000.00")
    assert project.latitude is project.longitude is None


@pytest.mark.parametrize(
    "label", ["Projek akan dibuka", "Permohonan akan dibuka", "project.draf"]
)
def test_draft_and_upcoming_catalogue_labels(label: str) -> None:
    """Draft/upcoming projects are browseable without an invented opening date."""
    html = fixture("last").replace("Projek akan dibuka", label)
    links = rumawip.parse_upcoming_links(html, URLS["last"])
    assert links == {URLS["upcoming"]}
    project = rumawip.parse_project(
        fixture("upcoming"),
        URLS["upcoming"],
        CHECKED_AT,
        upcoming=URLS["upcoming"] in links,
    )
    assert project.application_status == "upcoming"
    assert project.application_start is project.application_end is None


def test_detail_closure_overrides_upcoming_catalogue_label() -> None:
    """A stale catalogue must not override an explicit detail-page closure."""
    project = rumawip.parse_project(
        fixture("closed"), URLS["closed"], CHECKED_AT, upcoming=True
    )
    assert project.application_status == "closed"


def test_collection_retains_catalogue_upcoming_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The collector carries draft status into a detail without an application badge."""
    soup = BeautifulSoup(fixture("last"), "html.parser")
    card = str(soup.select_one(f'a[href="{URLS["upcoming"]}"]'))
    install_transport(monkeypatch, [Mock(text=card), Mock(text=fixture("upcoming"))])
    result = rumawip.collect_projects()
    assert result.errors == ()
    assert len(result.observations) == 1
    assert result.observations[0].application_status == "upcoming"
