"""Test Rumah Selangorku fields and failures without live requests."""

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
import requests
from bs4 import BeautifulSoup

from collectors import rumah_selangorku
from collectors.rumah_selangorku import (
    parse_areas,
    parse_card_images,
    parse_next_page,
    parse_project,
)

FIXTURES = Path(__file__).parent / "fixtures" / "rumah_selangorku"
CHECKED_AT = datetime(2026, 10, 12, 13, tzinfo=UTC)
RSK_URL = f"{rumah_selangorku.PORTAL}/projects/Z9EpAevk"
KMM_URL = f"{rumah_selangorku.PORTAL}/projects/a2nGw1lw"


def fixture(name: str) -> str:
    """Read a sanitized public-source fixture."""
    return FIXTURES.joinpath(name + ".html").read_text()


def catalogue(name: str, project_id: str) -> str:
    """Narrow a captured catalogue to one card for transport tests."""
    soup = BeautifulSoup(fixture(name), "html.parser")
    return str(soup.select_one(f'a[href$="/{project_id}"]'))


@pytest.mark.parametrize(
    ("name", "project_id", "scheme", "status", "price", "latitude", "longitude"),
    [
        (
            "rsk_unknown",
            "Z9EpAevk",
            "rumah_selangorku",
            "unknown",
            "290000.00",
            "3.016321",
            "101.497579",
        ),
        (
            "kmm_open",
            "a2nGw1lw",
            "komersial_mampu_milik",
            "open",
            "230000.00",
            "2.894276",
            "101.698523",
        ),
        ("rsk_open", "ZJlGaZ97", "rumah_selangorku", "open", "100000.00", None, None),
        (
            "rsk_full",
            "3R90kjvD",
            "rumah_selangorku",
            "unknown",
            "160000.00",
            None,
            None,
        ),
    ],
)
def test_captured_project_facts(  # noqa: PLR0913 - explicit fixture expectations
    name: str,
    project_id: str,
    scheme: str,
    status: str,
    price: str | None,
    latitude: str | None,
    longitude: str | None,
) -> None:
    """Require an explicit apply message; construction dates never become deadlines."""
    project = parse_project(
        fixture(name), f"{rumah_selangorku.PORTAL}/projects/{project_id}", CHECKED_AT
    )
    assert project.source_project_id == project_id
    assert project.scheme == scheme
    assert project.application_status == status
    assert project.observed_at == CHECKED_AT
    assert project.application_url == project.source_url
    assert project.application_start is None
    assert project.application_end is None
    assert project.price_max is None
    if price is not None:
        assert project.price_min == Decimal(price)
    if latitude is not None:
        assert project.latitude == Decimal(latitude)
        assert project.longitude == Decimal(longitude)
    else:
        assert project.latitude is None
        assert project.longitude is None


def test_catalogue_area_is_not_the_developer_address() -> None:
    """Use card areas despite a conflicting address on the detail page."""
    areas = parse_areas(
        BeautifulSoup(fixture("rsk_list"), "html.parser"),
        rumah_selangorku.PORTAL + "/projects?projek_type=R01",
    )
    project = parse_project(fixture("rsk_unknown"), RSK_URL, CHECKED_AT, areas[RSK_URL])
    assert (project.locality, project.district, project.state) == (
        "KLANG",
        "KLANG",
        "SELANGOR",
    )
    assert project.name == "RESIDENSI CITRA (PENDAFTARAN LPHS)"
    assert "BANGI" not in (project.locality, project.district)


def test_catalogue_card_image_is_kept_and_missing_image_stays_unknown() -> None:
    """Take the image from the catalogue card; cards without one have none."""
    html = (
        f'<a href="{RSK_URL}"><div class="hartanah-card">'
        '<div class="hartanah-card-img"><img src="/view-document/abc"></div>'
        "</div></a>"
        '<a href="/projects/other"><div class="hartanah-card">'
        '<div class="hartanah-card-img"></div></div></a>'
    )
    images = parse_card_images(
        BeautifulSoup(html, "html.parser"), rumah_selangorku.PORTAL + "/projects"
    )
    assert images == {RSK_URL: rumah_selangorku.PORTAL + "/view-document/abc"}
    project = parse_project(
        fixture("rsk_unknown"), RSK_URL, CHECKED_AT, image_url=images[RSK_URL]
    )
    assert project.image_url == images[RSK_URL]
    assert parse_project(fixture("rsk_unknown"), RSK_URL, CHECKED_AT).image_url is None


@pytest.mark.parametrize(
    ("pair", "expected"),
    [
        ("101.52836,2.84859", (Decimal("2.84859"), Decimal("101.52836"))),
        ("101.52836,101.52836", (None, None)),
    ],
)
def test_longitude_first_coordinates_are_put_back_in_order(
    pair: str, expected: tuple[Decimal | None, Decimal | None]
) -> None:
    """A first value above 90 cannot be a latitude, so the pair is swapped back."""
    html = fixture("kmm_open").replace(
        "q=2.8942760249777715,101.69852329182763", f"q={pair}"
    )
    project = parse_project(html, KMM_URL, CHECKED_AT)
    assert (project.latitude, project.longitude) == expected


def test_degrees_minutes_seconds_coordinates_remain_unknown() -> None:
    """Coordinates the parser cannot read keep the project, with no map location."""
    html = fixture("kmm_open").replace(
        "q=2.8942760249777715,101.69852329182763",
        "q=3°14&#039;00.6&quot;N,101°43&#039;32.9&quot;E",
    )
    project = parse_project(html, KMM_URL, CHECKED_AT)
    assert project.name
    assert project.latitude is None
    assert project.longitude is None


def test_missing_fields_remain_unknown() -> None:
    """Never fill missing price or map coordinates from another listing."""
    soup = BeautifulSoup(fixture("kmm_open"), "html.parser")
    for node in soup.select(".property-price, #gmap_canvas, .baki-unit-callout__hint"):
        node.decompose()
    project = parse_project(str(soup), KMM_URL, CHECKED_AT)
    assert project.price_min is None
    assert project.latitude is None
    assert project.longitude is None
    assert project.state is None
    assert project.application_status == "unknown"


def test_missing_area_and_tiada_remain_unknown() -> None:
    """The portal's TIADA placeholder is not a place name."""
    html = catalogue("rsk_list", "Z9EpAevk").replace(
        "KLANG, KLANG, SELANGOR", "TIADA, KLANG, SELANGOR"
    )
    assert parse_areas(BeautifulSoup(html, "html.parser"), rumah_selangorku.PORTAL)[
        RSK_URL
    ] == (
        None,
        "KLANG",
        "SELANGOR",
    )
    assert (
        parse_areas(
            BeautifulSoup(
                '<a href="/projects/Z9EpAevk"><div class="hartanah-card"></div></a>',
                "html.parser",
            ),
            rumah_selangorku.PORTAL,
        )
        == {}
    )


def test_pagination_preserves_category_and_has_a_real_last_page() -> None:
    """Follow the actual Next control, rather than all numbered/previous links."""
    url = rumah_selangorku.PORTAL + "/projects?projek_type=R01"
    assert (
        parse_next_page(BeautifulSoup(fixture("rsk_list"), "html.parser"), url)
        == url + "&page=2"
    )
    assert (
        parse_next_page(
            BeautifulSoup(fixture("rsk_page2"), "html.parser"), url + "&page=2"
        )
        == url + "&page=3"
    )
    assert (
        parse_next_page(
            BeautifulSoup(fixture("kmm_last"), "html.parser"),
            rumah_selangorku.PORTAL + "/projects?projek_type=K01&page=7",
        )
        is None
    )


@pytest.mark.parametrize(
    "href",
    [
        "https://other.example/projects?page=2",
        "?projek_type=K01&page=2",
        "?projek_type=R01&page=1",
    ],
)
def test_invalid_next_link_stops_collection(href: str) -> None:
    """Do not leave the verified catalogue or loop backwards."""
    html = f'<ul class="pagination"><a aria-label="Next" href="{href}">Next</a></ul>'
    with pytest.raises(ValueError, match="pagination"):
        parse_next_page(
            BeautifulSoup(html, "html.parser"),
            rumah_selangorku.PORTAL + "/projects?projek_type=R01",
        )


@pytest.mark.parametrize(
    "html",
    [
        "<h1>Login</h1>",
        '<h1 class="h3">Shop</h1><span class="property-type-badge">'
        "Kedai / Industri Mampu Milik</span>",
    ],
)
def test_changed_markup_or_excluded_category_is_not_an_observation(html: str) -> None:
    """An inaccessible page cannot advance successful observation time."""
    with pytest.raises(ValueError, match="Rumah Selangorku detail page"):
        parse_project(html, RSK_URL, CHECKED_AT)


def install_transport(monkeypatch: pytest.MonkeyPatch, pages: list[object]) -> Mock:
    """Replace all network operations while retaining real source parsing."""
    session = Mock()
    session.__enter__ = Mock(return_value=session)
    session.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(rumah_selangorku, "create_session", Mock(return_value=session))
    monkeypatch.setattr(rumah_selangorku, "load_robots", Mock(return_value=object()))
    fetch = Mock(side_effect=pages)
    monkeypatch.setattr(rumah_selangorku, "fetch_page", fetch)
    return fetch


def test_collection_traverses_pages_deduplicates_and_includes_both_schemes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Repeated cards are fetched once, while the next page and category still run."""
    first = catalogue("rsk_list", "Z9EpAevk")
    second_url = rumah_selangorku.PORTAL + "/projects?projek_type=R01&page=2"
    first += (
        f'<ul class="pagination"><a aria-label="Next" href="{second_url}">Next</a></ul>'
    )
    fetch = install_transport(
        monkeypatch,
        [
            Mock(text=first),
            Mock(text=fixture("rsk_unknown")),
            Mock(text=catalogue("rsk_list", "Z9EpAevk")),
            Mock(text=catalogue("kmm_list", "a2nGw1lw")),
            Mock(text=fixture("kmm_open")),
        ],
    )
    result = rumah_selangorku.collect_projects()
    assert result.errors == ()
    assert [project.scheme for project in result.observations] == [
        "rumah_selangorku",
        "komersial_mampu_milik",
    ]
    assert [call.args[1] for call in fetch.call_args_list] == [
        rumah_selangorku.PORTAL + "/projects?projek_type=R01",
        RSK_URL,
        second_url,
        rumah_selangorku.PORTAL + "/projects?projek_type=K01",
        KMM_URL,
    ]


@pytest.mark.parametrize(
    "failure", [requests.HTTPError("503"), ValueError("changed markup")]
)
def test_failed_catalogue_does_not_stop_other_category(
    monkeypatch: pytest.MonkeyPatch, failure: Exception
) -> None:
    """Preserve source failure evidence and still collect a healthy category."""
    install_transport(
        monkeypatch,
        [
            failure,
            Mock(text=catalogue("kmm_list", "a2nGw1lw")),
            Mock(text=fixture("kmm_open")),
        ],
    )
    result = rumah_selangorku.collect_projects()
    assert len(result.errors) == 1
    assert len(result.observations) == 1
    assert result.observations[0].source_project_id == "a2nGw1lw"


def test_failed_detail_keeps_successes(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed detail page produces no replacement for its stored observation."""
    install_transport(
        monkeypatch,
        [
            Mock(text=catalogue("rsk_list", "Z9EpAevk")),
            requests.HTTPError("503"),
            Mock(text=catalogue("kmm_list", "a2nGw1lw")),
            Mock(text=fixture("kmm_open")),
        ],
    )
    result = rumah_selangorku.collect_projects()
    assert len(result.errors) == 1
    assert RSK_URL in result.errors[0]
    assert [project.source_project_id for project in result.observations] == [
        "a2nGw1lw"
    ]


def test_fixture_provenance_and_sanitization() -> None:
    """Keep dated official-source evidence without developer contacts or forms."""
    metadata = json.loads(FIXTURES.joinpath("collector_metadata.json").read_text())
    for record in metadata["fixtures"]:
        assert record["source_url"].startswith(rumah_selangorku.PORTAL)
        assert datetime.fromisoformat(record["captured_at"]).tzinfo is not None
        html = FIXTURES.joinpath(record["file"]).read_text()
        assert "MAKLUMAT PEMAJU" not in html
        assert (
            BeautifulSoup(html, "html.parser").select("form, input, script, img") == []
        )


@pytest.mark.parametrize("status", [302, 401, 403, 429])
@pytest.mark.parametrize("during_detail", [False, True])
def test_access_failure_stops_further_portal_requests(
    monkeypatch: pytest.MonkeyPatch, status: int, *, during_detail: bool
) -> None:
    """Do not continue scraping after redirects, access denials or rate limits."""
    response = requests.Response()
    response.status_code = status
    response.headers["Location"] = "/public/login"
    error = requests.HTTPError("Portal access stopped", response=response)
    pages = [error]
    if during_detail:
        pages.insert(0, Mock(text=catalogue("rsk_list", "Z9EpAevk")))
    fetch = install_transport(monkeypatch, pages)
    result = rumah_selangorku.collect_projects()
    assert len(result.errors) == 1
    assert result.observations == ()
    assert fetch.call_count == len(pages)
