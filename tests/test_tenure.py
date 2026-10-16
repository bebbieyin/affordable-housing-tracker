"""Verify tenure comes only from explicit official statements, never guesses."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from collectors import pr1ma, residensi_madani, rumah_selangorku, rumawip
from collectors.normalization import explicit_tenure

FIXTURES = Path(__file__).parent / "fixtures"
CHECKED_AT = datetime(2026, 10, 15, tzinfo=UTC)


def fixture(name: str) -> str:
    """Read a saved official page or captured tenure section."""
    return FIXTURES.joinpath(name).read_text()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Freehold", "freehold"),
        ("Status Tanah : Pegangan  Bebas", "freehold"),
        ("Status Hartanah : Leasehold 99 tahun", "leasehold"),
        ("- 10 Blok 98 Unit - Leaseholdƒâ€š Landmark", "leasehold"),
        ("Status Hartanah: Hak Milik Sementara", None),
        ("Jenis Pajakan Projek:", None),
        ("Loan Tenure", None),
        ("Blok A Freehold, Blok B Leasehold", None),
        ("", None),
        (None, None),
    ],
)
def test_only_one_explicit_tenure_is_accepted(
    text: str | None, expected: str | None
) -> None:
    """Missing, unrelated or conflicting wording keeps tenure unknown."""
    assert explicit_tenure(text) == expected


@pytest.mark.parametrize(
    ("detail", "project_id", "expected"),
    [
        ("rsk_unknown", "Z9EpAevk", "freehold"),
        ("rsk_open", "ZJlGaZ97", "leasehold"),
        ("kmm_open", "a2nGw1lw", "leasehold"),
    ],
)
def test_rumah_selangorku_reads_only_the_labelled_tenure_field(
    detail: str, project_id: str, expected: str
) -> None:
    """Selangor states tenure in a field; descriptions are not evidence."""
    url = f"{rumah_selangorku.PORTAL}/projects/{project_id}"
    html = fixture(f"rumah_selangorku/{detail}.html")
    assert rumah_selangorku.parse_project(html, url, CHECKED_AT).tenure == expected
    soup = BeautifulSoup(html, "html.parser")
    soup.find("strong", string="Jenis Pajakan Projek:").find_parent("li").decompose()
    soup.select_one(".mt-4").append("Projek di atas tanah freehold")
    assert rumah_selangorku.parse_project(str(soup), url, CHECKED_AT).tenure is None


@pytest.mark.parametrize(
    ("module", "detail", "url"),
    [
        (
            rumawip,
            "rumawip/closed.html",
            rumawip.PORTAL + "/projek/OexOepsxVC2tQfK3Esy6u6TX0aDwkM",
        ),
        # Madani currently states no tenure; it shares Residensi Wilayah's markup.
        (
            residensi_madani,
            "residensi_madani/open.html",
            residensi_madani.PORTAL + "/projek/13",
        ),
    ],
)
@pytest.mark.parametrize(
    ("specification", "expected"),
    [
        ("tenure_leasehold.html", "leasehold"),
        ("tenure_freehold.html", "freehold"),
        ("tenure_temporary_title.html", None),
        (None, None),
    ],
)
def test_jwp_tenure_comes_from_the_project_specification(
    module: object,
    detail: str,
    url: str,
    specification: str | None,
    expected: str | None,
) -> None:
    """A temporary title or a missing statement is not a tenure."""
    soup = BeautifulSoup(fixture(detail), "html.parser")
    if specification is not None:
        captured = fixture(f"rumawip/{specification}")
        soup.select_one(".project-details-text").append(
            BeautifulSoup(captured, "html.parser")
        )
    assert module.parse_project(str(soup), url, CHECKED_AT).tenure == expected


def test_pr1ma_reads_tenure_from_the_project_description() -> None:
    """The captured description states freehold; without it tenure is unknown."""
    url = pr1ma.PORTAL + "/properties/residensi-bandar-bukit-mahkota"
    html = fixture("pr1ma/live_unknown.html")
    project = pr1ma.parse_project(html, url, CHECKED_AT, "Selangor", "Kajang")
    assert project.tenure is None
    soup = BeautifulSoup(html, "html.parser")
    soup.select_one(".homesdetail").append(
        BeautifulSoup(fixture("pr1ma/tenure_description.html"), "html.parser")
    )
    project = pr1ma.parse_project(str(soup), url, CHECKED_AT, "Selangor", "Kajang")
    assert project.tenure == "freehold"
