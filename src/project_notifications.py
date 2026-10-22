"""Queue meaningful project changes and deliver them to one subscriber channel."""

import os
from collections.abc import Mapping
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import requests
from mssql_python import Connection, Cursor

from telegram_alerts import RunReport, send_message, send_subscriber_delivery_alert

MEANINGFUL_FIELDS = {
    "price_min": "Minimum price (RM)",
    "price_max": "Maximum price (RM)",
    "application_start": "Applications start",
    "application_end": "Application deadline",
}
SCHEME_NAMES = {
    "rumah_selangorku": "Rumah Selangorku",
    "komersial_mampu_milik": "Komersial Mampu Milik",
    "rumawip": "Residensi Wilayah / RUMAWIP",
    "pr1ma": "PR1MA",
    "residensi_madani": "Residensi Madani",
}
DAILY_HEADINGS = {"opening": "🏡 New Projects", "update": "🔔 Open Project Updates"}


def project_alert_message(
    previous: Mapping[str, object] | None, current: Mapping[str, object]
) -> str | None:
    """Only confirmed openings and price/application-date changes merit an alert."""
    if current["application_status"] != "open":
        return None
    opening = previous is None or previous["application_status"] != "open"
    changed = [
        name
        for name in MEANINGFUL_FIELDS
        if previous is not None and previous.get(name) != current.get(name)
    ]
    if not opening and not changed:
        return None
    area = (
        ", ".join(
            dict.fromkeys(
                str(current[name])
                for name in ("locality", "district", "state")
                if current.get(name)
            )
        )
        or "Area not provided"
    )
    scheme = str(current["scheme"])
    lines = [
        "🏡 New Project" if opening else "🔔 Open project updated",
        "",
        str(current["name"]),
        f"🏷️ Scheme: {SCHEME_NAMES.get(scheme, scheme)}",
        f"📍 Area: {area}",
    ]
    if not opening:
        lines.extend(["", "📝 What changed"])
        for name in changed:
            before = previous.get(name)
            after = current.get(name)
            lines.append(
                f"{MEANINGFUL_FIELDS[name]}: "
                f"{before if before is not None else 'Unknown'} → "
                f"{after if after is not None else 'Unknown'}"
            )
    frontend_url = os.environ.get("FRONTEND_URL")
    if frontend_url:
        lines.extend(["", "🌐 Explore on Rumah Watch:", frontend_url])
    lines.extend(
        [
            "",
            "👉 View details & apply on the official portal:",
            str(current.get("application_url") or current["source_url"]),
        ]
    )
    return "\n".join(lines)


def queue_project_alert(
    cursor: Cursor,
    project_id: int,
    run_id: str,
    previous: Mapping[str, object] | None,
    current: Mapping[str, object],
) -> None:
    """Create the event inside the same transaction as its project observation."""
    message = project_alert_message(previous, current)
    if message is not None:
        alert_type = (
            "opening"
            if previous is None or previous["application_status"] != "open"
            else "update"
        )
        cursor.execute(
            "INSERT dbo.project_notifications "
            "(project_id, run_id, message, alert_type) "
            "VALUES (?, ?, ?, ?)",
            (project_id, run_id, message, alert_type),
        )


def deliver_project_alerts(
    connection: Connection, report: RunReport | None = None
) -> None:
    """Send at most one opening digest and one update digest per Malaysia day."""
    token = os.environ.get("TELEGRAM_SUBSCRIBER_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_SUBSCRIBER_CHAT_ID")
    if not token or not chat_id:
        return
    for alert_type in DAILY_HEADINGS:
        deliver_daily_digest(connection, alert_type, token, chat_id, report)
    if (
        os.environ.get("TELEGRAM_QUIET_DAY_ENABLED", "false").lower() == "true"
        and report is not None
        and report.collections
        and any(status != "failed" for _, status, _ in report.collections)
    ):
        deliver_quiet_day_message(connection, token, chat_id, report)


def deliver_quiet_day_message(
    connection: Connection, token: str, chat_id: str, report: RunReport
) -> None:
    """Confirm a successful quiet check once per Malaysia day, with durable retries."""
    timestamp = datetime.now(UTC).astimezone(ZoneInfo("Asia/Kuala_Lumpur"))
    day_start = (
        timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(UTC)
        .replace(tzinfo=None)
    )
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT delivered_at FROM dbo.subscriber_daily_checks "
                "WITH (UPDLOCK, HOLDLOCK) WHERE report_date = ?",
                (timestamp.date(),),
            )
            previous = cursor.fetchone()
            if previous is None or previous[0] is None:
                cursor.execute(
                    "SELECT TOP (1) notification_id FROM dbo.project_notifications "
                    "WITH (UPDLOCK, HOLDLOCK) "
                    "WHERE delivered_at IS NULL OR delivered_at >= ?",
                    (day_start,),
                )
                if cursor.fetchone() is None:
                    if previous is None:
                        cursor.execute(
                            "INSERT dbo.subscriber_daily_checks (report_date) "
                            "VALUES (?)",
                            (timestamp.date(),),
                        )
                    message = (
                        f"🕒 Time: {timestamp:%Y-%m-%d %H:%M:%S} MYT (UTC+08:00)\n"
                        "✅ Daily housing check complete\n\n"
                        "No new project openings or project updates found today.\n"
                        "You can still browse existing open projects on Rumah Watch."
                    )
                    if frontend_url := os.environ.get("FRONTEND_URL"):
                        message += f"\n\n🌐 {frontend_url}"
                    error = None
                    message_id = None
                    try:
                        result = send_message(token, chat_id, message).json()
                        if result.get("ok"):
                            message_id = result["result"]["message_id"]
                        else:
                            error = "Telegram rejected message"
                    except requests.RequestException as exception:
                        error = type(exception).__name__
                    cursor.execute(
                        "UPDATE dbo.subscriber_daily_checks "
                        "SET attempts = attempts + 1, "
                        "last_error = COALESCE(?, last_error), "
                        "telegram_message_id = ?, "
                        "delivered_at = CASE WHEN ? IS NULL THEN SYSUTCDATETIME() END "
                        "WHERE report_date = ?",
                        (error, message_id, error, timestamp.date()),
                    )
                    report.quiet_day_delivery = error or "delivered"
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def deliver_daily_digest(
    connection: Connection,
    alert_type: str,
    token: str,
    chat_id: str,
    report: RunReport | None,
) -> None:
    """Record each category independently so a retry cannot resend the other."""
    timestamp = datetime.now(UTC).astimezone(ZoneInfo("Asia/Kuala_Lumpur"))
    day_start = (
        timestamp.replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(UTC)
        .replace(tzinfo=None)
    )
    pending = []
    try:
        with connection.cursor() as cursor:
            # Hold the daily check and pending rows until delivery is recorded.
            cursor.execute(
                "SELECT TOP (1) notification_id FROM dbo.project_notifications "
                "WITH (UPDLOCK, HOLDLOCK) "
                "WHERE delivered_at >= ? AND alert_type = ?",
                (day_start, alert_type),
            )
            if cursor.fetchone() is None:
                cursor.execute(
                    "SELECT notification_id, message FROM dbo.project_notifications "
                    "WITH (UPDLOCK, HOLDLOCK) "
                    "WHERE delivered_at IS NULL AND alert_type = ? "
                    "ORDER BY notification_id",
                    (alert_type,),
                )
                pending = cursor.fetchall()
            if pending:
                message = (
                    f"🕒 Time: {timestamp:%Y-%m-%d %H:%M:%S} MYT (UTC+08:00)\n"
                    f"{DAILY_HEADINGS[alert_type]}\n\n"
                    + "\n\n──────────\n\n".join(row[1] for row in pending)
                )
                error = None
                message_id = None
                try:
                    result = send_message(token, chat_id, message).json()
                    if result.get("ok"):
                        message_id = result["result"]["message_id"]
                    else:
                        error = "Telegram rejected message"
                except requests.RequestException as exception:
                    # Exception URLs contain the bot token; store only the type.
                    error = type(exception).__name__
                for notification_id, _ in pending:
                    cursor.execute(
                        "UPDATE dbo.project_notifications SET attempts = attempts + 1, "
                        "last_error = COALESCE(?, last_error), "
                        "telegram_message_id = ?, "
                        "delivered_at = CASE WHEN ? IS NULL THEN SYSUTCDATETIME() END "
                        "WHERE notification_id = ?",
                        (error, message_id, error, notification_id),
                    )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    for notification_id, project_message in pending:
        send_subscriber_delivery_alert(
            notification_id, project_message, error, report=report
        )
