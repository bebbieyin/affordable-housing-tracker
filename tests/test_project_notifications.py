"""Project messages use official facts and ignore cosmetic changes."""

from dataclasses import asdict, replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from persistence import ProjectObservation
from project_notifications import project_alert_message

PROJECT = ProjectObservation(
    source_url="https://official.example/project/1",
    application_url="https://official.example/apply/1",
    name="Official Project",
    scheme="rumah_selangorku",
    state="Selangor",
    district="Petaling",
    application_status="open",
    observed_at=datetime(2026, 10, 17, tzinfo=UTC),
    price_min=Decimal("150000.00"),
)


@pytest.mark.parametrize("previous_status", [None, "unknown", "closed", "upcoming"])
def test_confirmed_opening_has_official_details(previous_status: str | None) -> None:
    """Openings include the name, scheme, area and official link."""
    previous = (
        None if previous_status is None else {"application_status": previous_status}
    )
    message = project_alert_message(previous, asdict(PROJECT))
    assert message is not None
    for expected in (
        "Applications open",
        "Official Project",
        "Rumah Selangorku",
        "Petaling",
        "Selangor",
        "https://official.example/apply/1",
    ):
        assert expected in message


@pytest.mark.parametrize("status", ["closed", "unknown", "upcoming"])
def test_unconfirmed_projects_do_not_alert(status: str) -> None:
    """A listing must be explicitly open before it can generate a subscriber alert."""
    assert (
        project_alert_message(None, asdict(replace(PROJECT, application_status=status)))
        is None
    )


@pytest.mark.parametrize(
    "changes",
    [
        {},
        {"image_url": "https://example.test/new"},
        {"name": "New layout name"},
        {"developer_name": "Developer"},
        {"units_available": 49},
    ],
)
def test_unchanged_and_cosmetic_facts_do_not_alert(changes: dict[str, object]) -> None:
    """Routine page changes and stock fluctuations do not send project alerts."""
    assert (
        project_alert_message(asdict(PROJECT), asdict(replace(PROJECT, **changes)))
        is None
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"price_min": Decimal(160000)},
        {"price_max": Decimal(200000)},
        {"application_start": date(2026, 11, 1)},
        {"application_end": date(2026, 12, 1)},
    ],
)
def test_meaningful_changes_explain_what_changed(changes: dict[str, object]) -> None:
    """Price and application-date changes to an open listing produce an update."""
    message = project_alert_message(
        asdict(PROJECT), asdict(replace(PROJECT, **changes))
    )
    assert "Open project updated" in message
    assert "→" in message


def test_missing_application_link_uses_official_source() -> None:
    """Keep an official route to apply when the source gives no separate URL."""
    message = project_alert_message(
        None, asdict(replace(PROJECT, application_url=None))
    )
    assert message.endswith(PROJECT.source_url)
