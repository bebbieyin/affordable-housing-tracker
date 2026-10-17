"""Telegram failure alerts, with the Telegram API replaced by a mock."""

from unittest.mock import Mock

import pytest
import requests

import telegram_alerts
from telegram_alerts import send_collection_alert


@pytest.fixture
def post(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Configure a bot and capture the outgoing request."""
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "secret-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "12345")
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
    assert body["text"] == "Collection partial for rumah_selangorku\nProject a: 404\nb"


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


def test_successful_collection_is_reported(post: Mock) -> None:
    """Complete successful checks reach the logs chat without an empty error line."""
    send_collection_alert("pr1ma", "success", [])

    assert post.call_args.kwargs["json"]["text"] == "Collection success for pr1ma"


@pytest.mark.parametrize("error", [None, "ConnectionError"])
def test_subscriber_delivery_result_is_reported(post: Mock, error: str | None) -> None:
    """Delivery reports identify the event and include its project alert."""
    telegram_alerts.send_subscriber_delivery_alert(
        7, "Applications open\nProject", error
    )

    status = "failed" if error else "success"
    expected = f"Subscriber delivery {status} for notification 7"
    if error:
        expected += f"\nError: {error}"
    assert post.call_args.kwargs["json"]["text"] == (
        expected + "\nApplications open\nProject"
    )


def test_delivery_report_failure_does_not_raise(post: Mock) -> None:
    """A logs-bot outage must not disrupt a subscriber delivery."""
    post.side_effect = requests.ConnectionError("private-token")

    telegram_alerts.send_subscriber_delivery_alert(
        7, "Applications open\nProject", None
    )
