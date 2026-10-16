"""Verify source-labelled developers without guessing from brands or contacts."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from collectors import pr1ma, residensi_madani, rumah_selangorku, rumawip

FIXTURES = Path(__file__).parent / "fixtures"
CHECKED_AT = datetime(2026, 10, 15, tzinfo=UTC)


@pytest.mark.parametrize(
    ("source", "detail", "url", "expected"),
    [
        (
            "rumah_selangorku",
            "rsk_unknown",
            rumah_selangorku.PORTAL + "/projects/Z9EpAevk",
            "TRANS LOYAL DEVELOPMENT SDN BHD",
        ),
        (
            "rumah_selangorku",
            "kmm_open",
            rumah_selangorku.PORTAL + "/projects/a2nGw1lw",
            "GOLDEN CHAIN DEVELOPMENT SDN BHD",
        ),
        (
            "rumawip",
            "open",
            rumawip.PORTAL + "/projek/SgXzLIpQvWW2ZbkFlMq2bxHuXMMgX1",
            "RASA WANGI DEVELOPMENT SDN BHD",
        ),
        (
            "residensi_madani",
            "open",
            residensi_madani.PORTAL + "/projek/13",
            "KOPERASI SAHABAT AMANAH IKHTIAR MALAYSIA (KOOP SAHABAT) BERHAD",
        ),
    ],
)
@pytest.mark.parametrize("present", [True, False])
def test_developer_comes_only_from_labelled_source_section(
    source: str, detail: str, url: str, expected: str, *, present: bool
) -> None:
    """Captured name sections are optional and normalize layout whitespace."""
    module = {
        "rumah_selangorku": rumah_selangorku,
        "rumawip": rumawip,
        "residensi_madani": residensi_madani,
    }[source]
    soup = BeautifulSoup(
        (FIXTURES / source / f"{detail}.html").read_text(), "html.parser"
    )
    developer_fixture = "developer.html"
    if source == "rumah_selangorku":
        developer_fixture = (
            "kmm_developer.html" if detail == "kmm_open" else "rsk_developer.html"
        )
    snippet = (FIXTURES / source / developer_fixture).read_text()
    if present:
        target = (
            soup.select_one(".project-information")
            if source != "rumah_selangorku"
            else soup
        )
        target.append(BeautifulSoup(snippet, "html.parser"))
    project = module.parse_project(str(soup), url, CHECKED_AT)
    assert project.developer_name == (expected if present else None)


def test_pr1ma_handover_contact_is_not_a_developer() -> None:
    """A contact company is insufficient evidence of the legal developer."""
    html = (FIXTURES / "pr1ma" / "live_closed.html").read_text()
    html += "<p>For key handover enquiries, please contact Gadang Land Sdn Bhd</p>"
    project = pr1ma.parse_project(
        html,
        pr1ma.PORTAL + "/properties/residensi-cyberjaya-2",
        CHECKED_AT,
        "Selangor",
        "Cyberjaya",
    )
    assert project.developer_name is None
