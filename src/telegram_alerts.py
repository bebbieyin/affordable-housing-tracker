"""Send collection outcomes and subscriber delivery results to the maintainer."""

import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import requests

TELEGRAM_API = "https://api.telegram.org"
MAX_MESSAGE_LENGTH = 4096
TIMEOUT = (5, 20)

logger = logging.getLogger(__name__)


@dataclass
class RunReport:
    """Accumulate developer logs for one complete collection and delivery run."""

    collections: list[tuple[str, str, list[str]]] = field(default_factory=list)
    deliveries: list[tuple[int, str | None]] = field(default_factory=list)
    snapshot_error: str | None = None
    quiet_day_delivery: str | None = None


def send_message(
    token: str,
    chat_id: str,
    text: str,
    entities: list[dict[str, str | int]] | None = None,
) -> requests.Response:
    """Post one Telegram message; raise on an unsuccessful HTTP status."""
    payload: dict[str, object] = {"chat_id": chat_id, "text": text}
    if entities is not None:
        payload["entities"] = entities
    response = requests.post(
        f"{TELEGRAM_API}/bot{token}/sendMessage",
        json=payload,
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return response


def send_collection_alert(
    source: str, status: str, errors: list[str], report: RunReport | None = None
) -> None:
    """Report a source outcome, including complete successful runs."""
    if report is not None:
        report.collections.append((source, status, errors))
        return
    icon = {"success": "✅", "partial": "⚠️", "failed": "❌"}[status]
    prefix = f"{icon} Collection {status} for "
    text = prefix + source
    if errors:
        text += "\n" + "\n".join(
            f"🔎 {line}" for error in errors for line in error.splitlines()
        )
    send_logs_message(text, [(len(prefix), len(source))])


def send_subscriber_delivery_alert(
    notification_id: int,
    message: str,
    error: str | None,
    report: RunReport | None = None,
) -> None:
    """Report an attempted subscriber delivery without credentials or chat IDs."""
    if report is not None:
        report.deliveries.append((notification_id, error))
        return
    status = "failed" if error else "success"
    icon = "❌" if error else "✅"
    prefix = f"{icon} Subscriber delivery {status} for notification "
    text = prefix + str(notification_id)
    if error:
        text += f"\n🔎 Error: {error}"
    send_logs_message(
        f"{text}\n📨 Project alert:\n{message}",
        [(len(prefix), len(str(notification_id)))],
    )


def send_run_report(report: RunReport) -> None:
    """Send a developer summary, followed by collection errors when present."""
    text = "📋 Daily developer summary\n\n"
    bold_spans = []
    for source, status, errors in report.collections:
        icon = {"success": "✅", "partial": "⚠️", "failed": "❌"}[status]
        prefix = f"{icon} Collection {status} for "
        bold_spans.append((len(text) + len(prefix), len(source)))
        text += prefix + source + "\n"
        if errors:
            text += f"🔎 Errors recorded: {len(errors)}\n"
    if report.snapshot_error:
        text += f"\n❌ Listings snapshot update failed: {report.snapshot_error}\n"
    failed = [(identifier, error) for identifier, error in report.deliveries if error]
    delivered = len(report.deliveries) - len(failed)
    text += f"\n📨 Project alerts: {delivered} delivered, {len(failed)} failed"
    if report.quiet_day_delivery is not None:
        text += f"\n📨 Quiet-day subscriber message: {report.quiet_day_delivery}"
    for identifier, error in failed:
        prefix = "\n❌ Failed notification "
        bold_spans.append((len(text) + len(prefix), len(str(identifier))))
        text += f"{prefix}{identifier}: {error}"
    send_logs_message(text, bold_spans)
    error_sections = [
        f"{source}\n" + "\n".join(errors)
        for source, _, errors in report.collections
        if errors
    ]
    if error_sections:
        send_logs_message(
            "🔎 Collection error details\n\n" + "\n\n".join(error_sections), []
        )


def send_logs_message(text: str, bold_spans: list[tuple[int, int]]) -> None:
    """Skip unconfigured logs and keep a logging outage from stopping collection."""
    token = os.environ.get("TELEGRAM_LOGS_BOT_TOKEN") or os.environ.get(
        "TELEGRAM_BOT_TOKEN"
    )
    chat_id = os.environ.get("TELEGRAM_LOGS_CHAT_ID") or os.environ.get(
        "TELEGRAM_CHAT_ID"
    )
    if not token or not chat_id:
        return
    timestamp = datetime.now(UTC).astimezone(ZoneInfo("Asia/Kuala_Lumpur"))
    prefix = f"🕒 Time: {timestamp:%Y-%m-%d %H:%M:%S} MYT (UTC+08:00)\n"
    text = (prefix + text)[:MAX_MESSAGE_LENGTH]
    # Telegram entity offsets and lengths count UTF-16 code units, including emoji.
    entities = []
    for bold_start, length in bold_spans:
        start = bold_start + len(prefix)
        if start < len(text):
            entities.append(
                {
                    "type": "bold",
                    "offset": len(text[:start].encode("utf-16-le")) // 2,
                    "length": len(text[start : start + length].encode("utf-16-le"))
                    // 2,
                }
            )
    try:
        send_message(token, chat_id, text, entities=entities)
    except requests.RequestException as error:
        # The request URL contains the bot token, so log only the error type.
        logger.warning("Telegram alert failed: %s", type(error).__name__)
