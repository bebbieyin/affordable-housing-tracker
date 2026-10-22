"""Project messages use official facts and ignore cosmetic changes."""

from dataclasses import asdict, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import MagicMock, Mock

import pytest
import requests

import project_notifications
from persistence import ProjectObservation
from project_notifications import project_alert_message
from telegram_alerts import RunReport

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
        "New Project",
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


def test_opening_message_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opening alerts separate the headline, project details and application link."""
    monkeypatch.setenv("FRONTEND_URL", "https://housing.example")
    assert project_alert_message(None, asdict(PROJECT)) == (
        "🏡 New Project\n\n"
        "Official Project\n"
        "🏷️ Scheme: Rumah Selangorku\n"
        "📍 Area: Petaling, Selangor\n\n"
        "🌐 Explore on Rumah Watch:\n"
        "https://housing.example\n\n"
        "👉 View details & apply on the official portal:\n"
        "https://official.example/apply/1"
    )


def test_update_message_layout(monkeypatch: pytest.MonkeyPatch) -> None:
    """Update alerts group changed facts beneath the project details."""
    monkeypatch.setenv("FRONTEND_URL", "https://housing.example")
    current = replace(PROJECT, application_end=date(2026, 12, 1))
    assert project_alert_message(asdict(PROJECT), asdict(current)) == (
        "🔔 Open project updated\n\n"
        "Official Project\n"
        "🏷️ Scheme: Rumah Selangorku\n"
        "📍 Area: Petaling, Selangor\n\n"
        "📝 What changed\n"
        "Application deadline: Unknown → 2026-12-01\n\n"
        "🌐 Explore on Rumah Watch:\n"
        "https://housing.example\n\n"
        "👉 View details & apply on the official portal:\n"
        "https://official.example/apply/1"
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


@pytest.mark.parametrize("outcome", ["success", "rejected", "connection_error"])
def test_delivery_reports_result_after_commit(
    monkeypatch: pytest.MonkeyPatch, outcome: str
) -> None:
    """Record delivery before reporting its result to the logs bot."""
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [None, (9,)]
    cursor.fetchall.return_value = [(7, "Applications open\nProject")]
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "chat")
    sender = Mock(return_value=Mock())
    sender.return_value.json.return_value = {
        "ok": outcome == "success",
        "result": {"message_id": 123},
    }
    if outcome == "connection_error":
        sender.side_effect = requests.ConnectionError("private-token")
    report = Mock()
    calls = Mock()
    calls.attach_mock(connection.commit, "commit")
    calls.attach_mock(report, "report")
    monkeypatch.setattr(project_notifications, "send_message", sender)
    monkeypatch.setattr(project_notifications, "send_subscriber_delivery_alert", report)

    project_notifications.deliver_project_alerts(connection)

    expected_error = {
        "success": None,
        "rejected": "Telegram rejected message",
        "connection_error": "ConnectionError",
    }[outcome]
    report.assert_called_once_with(
        7, "Applications open\nProject", expected_error, report=None
    )
    assert [call[0] for call in calls.mock_calls] == ["commit", "report", "commit"]
    assert cursor.execute.call_args_list[2].args[1][0] == expected_error


def test_already_delivered_event_sends_no_delivery_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Skipped events do not create misleading logs about another delivery."""
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (7,)
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "chat")
    report = Mock()
    sender = Mock()
    monkeypatch.setattr(project_notifications, "send_subscriber_delivery_alert", report)
    monkeypatch.setattr(project_notifications, "send_message", sender)

    project_notifications.deliver_project_alerts(connection)

    report.assert_not_called()
    sender.assert_not_called()
    cursor.fetchall.assert_not_called()


@pytest.mark.parametrize(
    ("checked_at", "expected_time", "expected_day_start"),
    [
        (
            datetime(2026, 10, 17, 15, 59, tzinfo=UTC),
            "2026-10-17 23:59:00",
            datetime(2026, 10, 16, 16),  # noqa: DTZ001 - SQL stores naive UTC
        ),
        (
            datetime(2026, 10, 17, 16, tzinfo=UTC),
            "2026-10-18 00:00:00",
            datetime(2026, 10, 17, 16),  # noqa: DTZ001 - SQL stores naive UTC
        ),
    ],
)
def test_digest_combines_projects_and_uses_malaysia_calendar_day(
    monkeypatch: pytest.MonkeyPatch,
    checked_at: datetime,
    expected_time: str,
    expected_day_start: datetime,
) -> None:
    """One timestamped message includes all pending project details and links."""
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "chat")
    monkeypatch.setattr(
        project_notifications, "datetime", Mock(now=Mock(return_value=checked_at))
    )
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.side_effect = [None, (9,)]
    messages = [
        project_alert_message(None, asdict(PROJECT)),
        project_alert_message(
            None,
            asdict(
                replace(
                    PROJECT,
                    name="Second Project",
                    application_url="https://official.example/apply/2",
                )
            ),
        ),
    ]
    cursor.fetchall.return_value = list(enumerate(messages, start=7))
    sender = Mock()
    sender.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
    monkeypatch.setattr(project_notifications, "send_message", sender)
    delivery_report = Mock()
    monkeypatch.setattr(
        project_notifications, "send_subscriber_delivery_alert", delivery_report
    )

    project_notifications.deliver_project_alerts(connection)

    sender.assert_called_once()
    assert sender.call_args.args == (
        "token",
        "chat",
        f"🕒 Time: {expected_time} MYT (UTC+08:00)\n"
        "🏡 New Projects\n\n" + "\n\n──────────\n\n".join(messages),
    )
    assert cursor.execute.call_args_list[0].args[1] == (expected_day_start, "opening")
    updates = [call.args[1] for call in cursor.execute.call_args_list[2:4]]
    assert updates == [(None, 123, None, 7), (None, 123, None, 8)]
    assert delivery_report.call_count == 2  # noqa: PLR2004
    assert connection.commit.call_count == 2  # noqa: PLR2004


def test_no_pending_projects_sends_no_subscriber_message(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A quiet day sends no empty housing digest."""
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "chat")
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = None
    cursor.fetchall.return_value = []
    sender = Mock()
    monkeypatch.setattr(project_notifications, "send_message", sender)

    project_notifications.deliver_project_alerts(connection)

    sender.assert_not_called()
    assert connection.commit.call_count == 2  # noqa: PLR2004


@pytest.mark.parametrize(
    "statuses", [("success", "partial"), ("success", "failed"), ("partial",)]
)
def test_successful_retrievals_send_quiet_day_despite_collection_errors(
    monkeypatch: pytest.MonkeyPatch, statuses: tuple[str, ...]
) -> None:
    """Incomplete sources do not block messages based on successful retrievals."""
    monkeypatch.setenv("TELEGRAM_QUIET_DAY_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "chat")
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = None
    cursor.fetchall.return_value = []
    sender = Mock()
    sender.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
    monkeypatch.setattr(project_notifications, "send_message", sender)
    report = RunReport(
        collections=[(str(index), status, []) for index, status in enumerate(statuses)]
    )

    project_notifications.deliver_project_alerts(connection, report)

    sender.assert_called_once()
    message = sender.call_args.args[2]
    assert "No new project openings or project updates found today." in message
    assert "partial" not in message
    assert "failed" not in message
    assert report.quiet_day_delivery == "delivered"


@pytest.mark.parametrize("statuses", [("failed", "failed"), ()])
def test_no_successful_retrievals_cannot_send_quiet_day_message(
    monkeypatch: pytest.MonkeyPatch, statuses: tuple[str, ...]
) -> None:
    """Do not claim a daily check when nothing could be retrieved."""
    monkeypatch.setenv("TELEGRAM_QUIET_DAY_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "chat")
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = None
    cursor.fetchall.return_value = []
    sender = Mock()
    monkeypatch.setattr(project_notifications, "send_message", sender)
    report = RunReport(
        collections=[(str(index), status, []) for index, status in enumerate(statuses)]
    )

    project_notifications.deliver_project_alerts(connection, report)

    sender.assert_not_called()
    assert report.quiet_day_delivery is None


def test_quiet_day_uses_malaysia_date_and_records_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The daily confirmation has a local timestamp and its own delivery record."""
    checked_at = datetime(2026, 10, 17, 16, tzinfo=UTC)
    monkeypatch.setattr(
        project_notifications, "datetime", Mock(now=Mock(return_value=checked_at))
    )
    monkeypatch.setenv("TELEGRAM_QUIET_DAY_ENABLED", "true")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "chat")
    monkeypatch.setenv("FRONTEND_URL", "https://housing.example")
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = None
    cursor.fetchall.return_value = []
    sender = Mock()
    sender.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
    monkeypatch.setattr(project_notifications, "send_message", sender)
    report = RunReport(collections=[("pr1ma", "success", [])])

    project_notifications.deliver_project_alerts(connection, report)

    sender.assert_called_once()
    message = sender.call_args.args[2]
    assert "2026-10-18 00:00:00 MYT" in message
    assert "No new project openings or project updates found today." in message
    assert "https://housing.example" in message
    assert cursor.execute.call_args.args[1] == (None, 123, None, date(2026, 10, 18))
    assert report.quiet_day_delivery == "delivered"


@pytest.mark.parametrize("enabled", [None, "false", "true"])
def test_quiet_day_delivery_setting(
    monkeypatch: pytest.MonkeyPatch, enabled: str | None
) -> None:
    """Quiet-day confirmations are optional and disabled by default."""
    if enabled is not None:
        monkeypatch.setenv("TELEGRAM_QUIET_DAY_ENABLED", enabled)
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "chat")
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = None
    cursor.fetchall.return_value = []
    sender = Mock()
    sender.return_value.json.return_value = {"ok": True, "result": {"message_id": 123}}
    monkeypatch.setattr(project_notifications, "send_message", sender)
    report = RunReport(collections=[("pr1ma", "success", [])])

    project_notifications.deliver_project_alerts(connection, report)

    if enabled == "true":
        sender.assert_called_once()
        assert report.quiet_day_delivery == "delivered"
    else:
        sender.assert_not_called()
        assert report.quiet_day_delivery is None
