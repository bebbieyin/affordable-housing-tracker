"""Tell the maintainer on Telegram when a portal collection did not fully succeed."""

import logging
import os

import requests

TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096
TIMEOUT = (5, 20)

logger = logging.getLogger(__name__)


def send_message(token: str, chat_id: str, text: str) -> requests.Response:
    """Post one Telegram message; raise on an unsuccessful HTTP status."""
    response = requests.post(
        f"{TELEGRAM_API}/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response


def send_collection_alert(source: str, status: str, errors: list[str]) -> None:
    """Send one failure summary; skip quietly when Telegram is not configured."""
    token = os.environ.get("TELEGRAM_LOGS_BOT_TOKEN") or os.environ.get(
        "TELEGRAM_BOT_TOKEN"
    )
    chat_id = os.environ.get("TELEGRAM_LOGS_CHAT_ID") or os.environ.get(
        "TELEGRAM_CHAT_ID"
    )
    if not token or not chat_id:
        return
    text = f"Collection {status} for {source}\n" + "\n".join(errors)
    try:
        send_message(token, chat_id, text[:MAX_MESSAGE_LENGTH])
    except requests.RequestException as error:
        # The request URL contains the bot token, so log only the error type.
        logger.warning("Telegram alert failed: %s", type(error).__name__)
