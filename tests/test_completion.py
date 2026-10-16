"""Verify expected completion comes only from the labelled official field."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from collectors import residensi_madani, rumawip

FIXTURES = Path(__file__).parent / "fixtures"
CHECKED_AT = datetime(2026, 10, 16, tzinfo=UTC)
METADATA = {
    portal: json.loads(FIXTURES.joinpath(f"{portal}/metadata.json").read_text())
    for portal in ("rumawip", "residensi_madani")
}
SOURCE_URLS = {
    f"{portal}/{record['file'].removesuffix('.html')}": record["source_url"]
    for portal, metadata in METADATA.items()
    for record in metadata["fixtures"]
}
PARSERS = {"rumawip": rumawip, "residensi_madani": residensi_madani}
FIELD = "<section><strong>Tarikh Dijangka Siap</strong><p>{}</p></section>"


def fixture(name: str) -> str:
    """Read a saved official page or captured field."""
    return FIXTURES.joinpath(name).read_text()


def parse(detail: str, html: str | None = None) -> date | None:
    """Parse a saved detail page, optionally with modified markup."""
    portal = detail.split("/")[0]
    page = fixture(f"{detail}.html") if html is None else html
    project = PARSERS[portal].parse_project(page, SOURCE_URLS[detail], CHECKED_AT)
    return project.expected_completion


def with_completion_field(detail: str, field_html: str) -> str:
    """Swap a saved page's Tarikh Dijangka Siap section for other markup."""
    soup = BeautifulSoup(fixture(f"{detail}.html"), "html.parser")
    for section in soup.select(".project-information section"):
        if section.get_text(" ", strip=True).startswith("Tarikh Dijangka Siap"):
            section.replace_with(BeautifulSoup(field_html, "html.parser"))
    return str(soup)


@pytest.mark.parametrize(
    ("detail", "expected"),
    [
        ("rumawip/open", date(2032, 4, 30)),  # 2032-04-30
        ("rumawip/range", date(2018, 8, 31)),  # 31-08-2018
        ("residensi_madani/open", date(2030, 9, 30)),  # 2030-09-30
        ("residensi_madani/closed", date(2028, 9, 30)),  # 30-09-2028
    ],
)
def test_saved_pages_supply_expected_completion(detail: str, expected: date) -> None:
    """Both the ISO and day-first dash formats are read from the labelled field."""
    assert parse(detail) == expected


def test_day_first_slash_completion_is_read() -> None:
    """Residensi Alamanda's live field reads 31/01/2026, day first."""
    html = with_completion_field(
        "rumawip/closed", fixture("rumawip/completion_slash.html")
    )
    assert parse("rumawip/closed", html) == date(2026, 1, 31)


@pytest.mark.parametrize("detail", ["rumawip/closed", "residensi_madani/closed"])
@pytest.mark.parametrize("field_html", ["", FIELD.format("Tiada Maklumat")])
def test_missing_completion_stays_unknown(detail: str, field_html: str) -> None:
    """An absent field or the portal's "no information" text is not a date."""
    assert parse(detail, with_completion_field(detail, field_html)) is None


@pytest.mark.parametrize("detail", ["rumawip/closed", "residensi_madani/closed"])
def test_unrecognised_completion_format_is_reported(detail: str) -> None:
    """A new format fails the project's check instead of being guessed."""
    html = with_completion_field(detail, FIELD.format("Q4 2029"))
    with pytest.raises(ValueError, match="Tarikh Dijangka Siap"):
        parse(detail, html)
