"""Send collection outcomes and subscriber delivery results to the maintainer."""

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
    """Report a source outcome, including complete successful runs."""
    text = f"Collection {status} for {source}"
    if errors:
        text += "\n" + "\n".join(errors)
    send_logs_message(text)


def send_subscriber_delivery_alert(
    notification_id: int, message: str, error: str | None
) -> None:
    """Report an attempted subscriber delivery without credentials or chat IDs."""
    status = "failed" if error else "success"
    text = f"Subscriber delivery {status} for notification {notification_id}"
    if error:
        text += f"\nError: {error}"
    send_logs_message(f"{text}\n{message}")


def send_logs_message(text: str) -> None:
    """Skip unconfigured logs and keep a logging outage from stopping collection."""
    token = os.environ.get("TELEGRAM_LOGS_BOT_TOKEN") or os.environ.get(
        "TELEGRAM_BOT_TOKEN"
    )
    chat_id = os.environ.get("TELEGRAM_LOGS_CHAT_ID") or os.environ.get(
        "TELEGRAM_CHAT_ID"
    )
    if not token or not chat_id:
        return
    try:
        send_message(token, chat_id, text[:MAX_MESSAGE_LENGTH])
    except requests.RequestException as error:
        # The request URL contains the bot token, so log only the error type.
        logger.warning("Telegram alert failed: %s", type(error).__name__)
