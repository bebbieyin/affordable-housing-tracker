"""Verify unit sizes and unit counts come only from labelled official values."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from collectors import pr1ma, residensi_madani, rumah_selangorku, rumawip

# Expected numbers are the official values in the saved fixtures.
# ruff: noqa: PLR2004

FIXTURES = Path(__file__).parent / "fixtures"
CHECKED_AT = datetime(2026, 10, 16, tzinfo=UTC)
RUMAWIP_METADATA = json.loads(FIXTURES.joinpath("rumawip/metadata.json").read_text())
RUMAWIP_URLS = {
    record["file"].removesuffix(".html"): record["source_url"]
    for record in RUMAWIP_METADATA["fixtures"]
}
PR1MA_URL = pr1ma.PORTAL + "/properties/residensi-bandar-bukit-mahkota"


def fixture(name: str) -> str:
    """Read a saved official page or captured section."""
    return FIXTURES.joinpath(name).read_text()


@pytest.mark.parametrize(
    ("detail", "project_id", "total", "available"),
    [
        ("rsk_unknown", "Z9EpAevk", 408, 408),
        ("rsk_open", "ZJlGaZ97", 90, 1),
        ("rsk_full", "3R90kjvD", 120, 0),
        ("kmm_open", "a2nGw1lw", 50, 49),
    ],
)
def test_rumah_selangorku_reads_the_labelled_unit_tiles(
    detail: str, project_id: str, total: int, available: int
) -> None:
    """Total and available units come from the tiles; sizes are not published."""
    url = f"{rumah_selangorku.PORTAL}/projects/{project_id}"
    html = fixture(f"rumah_selangorku/{detail}.html")
    project = rumah_selangorku.parse_project(html, url, CHECKED_AT)
    assert (project.units_total, project.units_available) == (total, available)
    assert project.size_min_sqft is project.size_max_sqft is None
    soup = BeautifulSoup(html, "html.parser")
    for tile in soup.select(".baki-unit-tile"):
        tile.decompose()
    project = rumah_selangorku.parse_project(str(soup), url, CHECKED_AT)
    assert project.units_total is project.units_available is None


@pytest.mark.parametrize(
    ("detail", "size_min", "size_max", "units"),
    [
        ("open", 800, 800, 239),
        ("range", 850, 900, 700),
        ("map_unavailable", 800, 800, 2068),
    ],
)
def test_rumawip_reads_offered_sizes_and_units_opened(
    detail: str, size_min: int, size_max: int, units: int
) -> None:
    """Sizes span the offered unit types; no remaining-unit count is published."""
    html = fixture(f"rumawip/{detail}.html")
    project = rumawip.parse_project(html, RUMAWIP_URLS[detail], CHECKED_AT)
    assert (project.size_min_sqft, project.size_max_sqft) == (size_min, size_max)
    assert project.units_total == units
    assert project.units_available is None


def test_rumawip_unreadable_sizes_and_units_stay_unknown() -> None:
    """Text such as "Tiada Maklumat" is not converted into a number."""
    html = (
        fixture("rumawip/closed.html")
        .replace("800 kps", "Tiada Maklumat")
        .replace("<p>238</p>", "<p>Tiada Maklumat</p>")
    )
    project = rumawip.parse_project(html, RUMAWIP_URLS["closed"], CHECKED_AT)
    assert project.size_min_sqft is project.size_max_sqft is None
    assert project.units_total is None


def test_residensi_madani_reads_sizes_and_units_opened() -> None:
    """The saved page lacks the unit field; the captured live field supplies it."""
    url = residensi_madani.PORTAL + "/projek/13"
    soup = BeautifulSoup(fixture("residensi_madani/open.html"), "html.parser")
    project = residensi_madani.parse_project(str(soup), url, CHECKED_AT)
    assert (project.size_min_sqft, project.size_max_sqft) == (800, 800)
    assert project.units_total is None
    soup.select_one(".project-information").append(
        BeautifulSoup(fixture("residensi_madani/units.html"), "html.parser")
    )
    project = residensi_madani.parse_project(str(soup), url, CHECKED_AT)
    assert project.units_total == 587
    assert project.units_available is None


def test_pr1ma_units_are_the_whole_project_not_availability() -> None:
    """The first key fact reads "Apartment 650 Units"; availability is unknown."""
    html = fixture("pr1ma/live_unknown.html")
    project = pr1ma.parse_project(html, PR1MA_URL, CHECKED_AT, "Selangor", "Kajang")
    assert project.units_total == 650
    assert project.units_available is None
    assert project.size_min_sqft is project.size_max_sqft is None


@pytest.mark.parametrize(
    ("block_id", "expected"),
    [("Keyfact", (859, 1107)), ("other-project", (None, None))],
)
def test_pr1ma_sizes_come_only_from_its_key_fact_floor_plans(
    block_id: str, expected: tuple[int | None, int | None]
) -> None:
    """Floor plans outside the project's Key facts are not this project's sizes."""
    soup = BeautifulSoup(fixture("pr1ma/live_unknown.html"), "html.parser")
    floor_plans = fixture("pr1ma/floor_plans.html").replace(
        'id="Keyfact"', f'id="{block_id}"'
    )
    soup.append(BeautifulSoup(floor_plans, "html.parser"))
    project = pr1ma.parse_project(
        str(soup), PR1MA_URL, CHECKED_AT, "Selangor", "Kajang"
    )
    assert (project.size_min_sqft, project.size_max_sqft) == expected


def test_pr1ma_unit_fact_without_a_number_stays_unknown() -> None:
    """Bandar MADANI Bukit Jalil lists "Apartment Units" without a count."""
    url = pr1ma.PORTAL + "/properties/bandar-madani-bukit-jalil"
    html = fixture("pr1ma/live_open.html")
    project = pr1ma.parse_project(html, url, CHECKED_AT, "W.P. Kuala Lumpur", None)
    assert project.units_total is None
