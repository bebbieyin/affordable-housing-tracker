"""Keep tests isolated from real Telegram credentials in local settings."""

import pytest


@pytest.fixture(autouse=True)
def no_live_telegram(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests must opt in with fake settings rather than using private local values."""
    for name in (
        "TELEGRAM_QUIET_DAY_ENABLED",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_SUBSCRIBER_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "TELEGRAM_SUBSCRIBER_CHAT_ID",
        "TELEGRAM_LOGS_BOT_TOKEN",
        "TELEGRAM_LOGS_CHAT_ID",
    ):
        monkeypatch.delenv(name, raising=False)
