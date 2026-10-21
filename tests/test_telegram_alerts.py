"""Telegram failure alerts, with the Telegram API replaced by a mock."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, Mock

import pytest
import requests

import telegram_alerts
from collectors import __main__ as collection
from collectors import runner
from collectors.runner import CollectionResult
from telegram_alerts import send_collection_alert


@pytest.fixture
def post(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Configure a bot and capture the outgoing request."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
    clock = Mock(wraps=datetime)
    clock.now.return_value = datetime(2026, 10, 17, 1, tzinfo=UTC)
    monkeypatch.setattr(telegram_alerts, "datetime", clock)
    mock = Mock()
    monkeypatch.setattr(telegram_alerts.requests, "post", mock)
    return mock


def test_alert_names_source_status_and_errors(post: Mock) -> None:
    """The maintainer sees which portal failed and why."""
    send_collection_alert("rumah_selangorku", "partial", ["Project a: 404", "b"])

    url = post.call_args.args[0]
    body = post.call_args.kwargs["json"]
    assert url == "https://api.telegram.org/botsecret-token/sendMessage"
    assert body["chat_id"] == "12345"
    assert body["text"] == (
        "🕒 Time: 2026-10-17 09:00:00 MYT (UTC+08:00)\n"
        "⚠️ Collection partial for rumah_selangorku\n🔎 Project a: 404\n🔎 b"
    )
    assert body["entities"] == [{"type": "bold", "offset": 71, "length": 16}]


def test_long_error_lists_fit_one_message(post: Mock) -> None:
    """Telegram rejects messages above its length limit."""
    send_collection_alert("pr1ma", "failed", ["x" * 10000])

    assert len(post.call_args.kwargs["json"]["text"]) == 4096  # noqa: PLR2004


def test_nothing_is_sent_without_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local runs without a bot do not fail or contact Telegram."""
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    mock = Mock()
    monkeypatch.setattr(telegram_alerts.requests, "post", mock)

    send_collection_alert("pr1ma", "failed", ["error"])

    mock.assert_not_called()


def test_delivery_failure_is_logged_without_the_token(
    post: Mock, caplog: pytest.LogCaptureFixture
) -> None:
    """A Telegram outage must not stop collection or leak the bot token."""
    post.side_effect = requests.ConnectionError(
        "https://api.telegram.org/botsecret-token/sendMessage"
    )

    send_collection_alert("pr1ma", "failed", ["error"])

    assert "ConnectionError" in caplog.text
    assert "secret-token" not in caplog.text


def test_operator_settings_override_legacy_settings(
    post: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Collector failures go to the operator bot/chat, separate from project alerts."""
    monkeypatch.setenv("TELEGRAM_LOGS_BOT_TOKEN", "operator-token")
    monkeypatch.setenv("TELEGRAM_LOGS_CHAT_ID", "operator-chat")
    send_collection_alert("pr1ma", "failed", ["error"])
    assert (
        post.call_args.args[0]
        == "https://api.telegram.org/botoperator-token/sendMessage"
    )
    assert post.call_args.kwargs["json"]["chat_id"] == "operator-chat"


@pytest.mark.parametrize(
    ("status", "icon"), [("success", "✅"), ("partial", "⚠️"), ("failed", "❌")]
)
def test_collection_status_is_reported(post: Mock, status: str, icon: str) -> None:
    """Collection results show the matching icon without an empty error line."""
    send_collection_alert("pr1ma", status, [])

    assert post.call_args.kwargs["json"]["text"] == (
        "🕒 Time: 2026-10-17 09:00:00 MYT (UTC+08:00)\n"
        f"{icon} Collection {status} for pr1ma"
    )


@pytest.mark.parametrize("error", [None, "ConnectionError"])
def test_subscriber_delivery_result_is_reported(post: Mock, error: str | None) -> None:
    """Delivery reports identify the event and include its project alert."""
    telegram_alerts.send_subscriber_delivery_alert(
        7, "Applications open\nProject", error
    )

    status = "failed" if error else "success"
    icon = "❌" if error else "✅"
    expected = f"{icon} Subscriber delivery {status} for notification 7"
    if error:
        expected += f"\n🔎 Error: {error}"
    assert post.call_args.kwargs["json"]["text"] == (
        "🕒 Time: 2026-10-17 09:00:00 MYT (UTC+08:00)\n"
        + expected
        + "\n📨 Project alert:\nApplications open\nProject"
    )
    body = post.call_args.kwargs["json"]
    entity = body["entities"][0]
    encoded = body["text"].encode("utf-16-le")
    start = entity["offset"] * 2
    end = start + entity["length"] * 2
    assert encoded[start:end].decode("utf-16-le") == "7"
    assert entity["type"] == "bold"
    assert len(body["entities"]) == 1


def test_delivery_report_failure_does_not_raise(post: Mock) -> None:
    """A logs-bot outage must not disrupt a subscriber delivery."""
    post.side_effect = requests.ConnectionError("private-token")

    telegram_alerts.send_subscriber_delivery_alert(
        7, "Applications open\nProject", None
    )


def test_run_report_combines_source_results_and_delivery_counts(post: Mock) -> None:
    """Collection errors follow the summary, grouped by source."""
    report = telegram_alerts.RunReport()
    send_collection_alert("pr1ma", "success", [], report=report)
    send_collection_alert("rumawip", "partial", ["Detail missing"], report=report)
    send_collection_alert("residensi_madani", "failed", ["Timeout"], report=report)
    telegram_alerts.send_subscriber_delivery_alert(7, "Project A", None, report=report)
    telegram_alerts.send_subscriber_delivery_alert(
        8, "Project B", "ConnectionError", report=report
    )
    post.assert_not_called()

    telegram_alerts.send_run_report(report)

    assert post.call_count == 2  # noqa: PLR2004 - summary followed by error details
    body = post.call_args_list[0].kwargs["json"]
    assert body["text"] == (
        "🕒 Time: 2026-10-17 09:00:00 MYT (UTC+08:00)\n"
        "📋 Daily developer summary\n\n──────────\n\n"
        "✅ Collection success for pr1ma\n"
        "⚠️ Collection partial for rumawip\n🔎 Errors recorded: 1\n"
        "❌ Collection failed for residensi_madani\n🔎 Errors recorded: 1\n"
        "\n──────────\n\n📨 Project alerts: 1 delivered, 1 failed\n"
        "❌ Failed notification 8: ConnectionError"
    )
    encoded = body["text"].encode("utf-16-le")
    bold_values = [
        encoded[
            entity["offset"] * 2 : (entity["offset"] + entity["length"]) * 2
        ].decode("utf-16-le")
        for entity in body["entities"]
    ]
    assert bold_values == ["pr1ma", "rumawip", "residensi_madani", "8"]
    assert all(entity["type"] == "bold" for entity in body["entities"])
    details = post.call_args_list[1].kwargs["json"]
    assert details["chat_id"] == body["chat_id"]
    assert details["text"] == (
        "🕒 Time: 2026-10-17 09:00:00 MYT (UTC+08:00)\n"
        "🔎 Collection error details\n\n"
        "rumawip\nDetail missing\n\nresidensi_madani\nTimeout"
    )


def test_run_report_includes_all_errors_and_multiline_details(post: Mock) -> None:
    """Multiple errors from one source keep their details in the follow-up."""
    report = telegram_alerts.RunReport(
        collections=[("pr1ma", "partial", ["Project A: 404\nURL: /a", "Timeout"])]
    )

    telegram_alerts.send_run_report(report)

    assert post.call_count == 2  # noqa: PLR2004
    assert post.call_args.kwargs["json"]["text"].endswith(
        "pr1ma\nProject A: 404\nURL: /a\nTimeout"
    )


def test_run_report_without_deliveries(post: Mock) -> None:
    """A quiet daily run still reports source results and zero deliveries."""
    report = telegram_alerts.RunReport()
    send_collection_alert("pr1ma", "success", [], report=report)

    telegram_alerts.send_run_report(report)

    post.assert_called_once()
    assert post.call_args.kwargs["json"]["text"].endswith(
        "📨 Project alerts: 0 delivered, 0 failed"
    )


def test_large_run_report_keeps_bold_entities_inside_truncated_message(
    post: Mock,
) -> None:
    """Many failures still produce one valid message with the full failure count."""
    report = telegram_alerts.RunReport(
        deliveries=[(identifier, "ConnectionError") for identifier in range(500)]
    )

    telegram_alerts.send_run_report(report)

    post.assert_called_once()
    body = post.call_args.kwargs["json"]
    assert len(body["text"]) == 4096  # noqa: PLR2004
    assert "0 delivered, 500 failed" in body["text"]
    length = len(body["text"].encode("utf-16-le")) // 2
    assert all(
        entity["offset"] + entity["length"] <= length for entity in body["entities"]
    )


def test_full_collection_sends_only_one_developer_message(
    post: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Daily orchestration combines all four sources and actual delivery outcomes."""
    monkeypatch.setattr(collection, "publish_snapshot", Mock())
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_BOT_TOKEN", "subscriber-token")
    monkeypatch.setenv("TELEGRAM_SUBSCRIBER_CHAT_ID", "subscriber-channel")
    for module in (
        collection.rumah_selangorku,
        collection.rumawip,
        collection.pr1ma,
        collection.residensi_madani,
    ):
        monkeypatch.setattr(
            module, "collect_projects", Mock(return_value=CollectionResult())
        )
    monkeypatch.setattr(runner, "persist_collection", Mock(return_value="run-id"))
    monkeypatch.setattr(runner, "deprecated_projects", Mock(return_value={}))
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = [
        (7, "Applications open\nProject A"),
        (8, "Applications open\nProject B"),
    ]
    cursor.fetchone.side_effect = [None, (9,), None, (7,)]
    successful = Mock()
    successful.json.return_value = {"ok": True, "result": {"message_id": 123}}
    post.side_effect = [successful, Mock()]

    run_ids = collection.collect_all(connection, "a" * 40)

    assert len(run_ids) == 4  # noqa: PLR2004
    assert post.call_count == 2  # noqa: PLR2004 - one public digest and one developer summary
    developer_calls = [
        call
        for call in post.call_args_list
        if call.kwargs["json"]["chat_id"] == "12345"
    ]
    assert len(developer_calls) == 1
    summary = developer_calls[0].kwargs["json"]["text"]
    assert summary.count("Collection success for") == 4  # noqa: PLR2004
    assert "2 delivered, 0 failed" in summary
    assert "private-token" not in summary
    assert "Applications open" not in summary


def test_run_failure_omits_sensitive_exception_details(post: Mock) -> None:
    """Startup alerts need no SQL and cannot expose exception credentials."""
    telegram_alerts.send_run_failure("SQL connection", RuntimeError("private-token"))
    text = post.call_args.kwargs["json"]["text"]
    assert "Could not connect to the database." in text
    assert "The website still shows its saved listings." in text
    assert "RuntimeError" not in text
    assert "private-token" not in text


def test_run_report_includes_failed_pipeline_stage(post: Mock) -> None:
    """An aborted stage cannot be mistaken for a complete successful run."""
    telegram_alerts.send_run_report(
        telegram_alerts.RunReport(
            collections=[("pr1ma", "success", [])],
            failures=[("Subscriber alert delivery", "OperationalError")],
        )
    )
    text = post.call_args.kwargs["json"]["text"]
    assert "Collection success for pr1ma" in text
    assert "Could not finish sending project alerts." in text
    assert "Some alerts may not have been sent." in text
    assert "OperationalError" not in text
