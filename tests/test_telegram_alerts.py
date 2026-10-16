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
