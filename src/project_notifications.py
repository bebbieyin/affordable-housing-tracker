"""Queue meaningful project changes and deliver them to one subscriber channel."""

import os
from collections.abc import Mapping

import requests
from mssql_python import Connection, Cursor

from telegram_alerts import send_message, send_subscriber_delivery_alert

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
        "🏡 Applications open" if opening else "🔔 Open project updated",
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
        cursor.execute(
            "INSERT dbo.project_notifications (project_id, run_id, message) "
            "VALUES (?, ?, ?)",
            (project_id, run_id, message),
        )


def deliver_project_alerts(connection: Connection) -> None:
    """Retry pending events, recording safe failures without stopping collection."""
    token = os.environ.get("TELEGRAM_SUBSCRIBER_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_SUBSCRIBER_CHAT_ID")
    if not token or not chat_id:
        return
    # Take a snapshot: each pending event is attempted at most once per refresh.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT notification_id FROM dbo.project_notifications "
            "WHERE delivered_at IS NULL ORDER BY notification_id"
        )
        pending = [row[0] for row in cursor.fetchall()]
    connection.commit()
    for notification_id in pending:
        deliver_project_alert(connection, notification_id, token, chat_id)


def deliver_project_alert(
    connection: Connection, notification_id: int, token: str, chat_id: str
) -> None:
    """Lock one delivery so concurrent collectors cannot send the same pending row."""
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT message FROM dbo.project_notifications "
                "WITH (UPDLOCK, HOLDLOCK) "
                "WHERE notification_id = ? AND delivered_at IS NULL",
                (notification_id,),
            )
            row = cursor.fetchone()
            if row is not None:
                error = None
                message_id = None
                try:
                    result = send_message(token, chat_id, row[0]).json()
                    if result.get("ok"):
                        message_id = result["result"]["message_id"]
                    else:
                        error = "Telegram rejected message"
                except requests.RequestException as exception:
                    # Exception URLs contain the bot token; store only the type.
                    error = type(exception).__name__
                cursor.execute(
                    "UPDATE dbo.project_notifications SET attempts = attempts + 1, "
                    "last_error = COALESCE(?, last_error), telegram_message_id = ?, "
                    "delivered_at = CASE WHEN ? IS NULL THEN SYSUTCDATETIME() END "
                    "WHERE notification_id = ?",
                    (error, message_id, error, notification_id),
                )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    if row is not None:
        send_subscriber_delivery_alert(notification_id, row[0], error)
