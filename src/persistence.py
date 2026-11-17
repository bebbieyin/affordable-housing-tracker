"""Store successful official observations without inferring closure from absence."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from mssql_python import Connection, Cursor

from project_notifications import queue_project_alert

ApplicationStatus = Literal["open", "closed", "upcoming", "unknown"]
Tenure = Literal["freehold", "leasehold"]


@dataclass(frozen=True, kw_only=True)
class ProjectObservation:
    """Normalized source-backed values; missing values remain unknown."""

    source_url: str
    name: str
    scheme: str
    observed_at: datetime
    source_project_id: str | None = None
    application_url: str | None = None
    image_url: str | None = None
    developer_name: str | None = None
    tenure: Tenure | None = None
    state: str | None = None
    district: str | None = None
    locality: str | None = None
    application_status: ApplicationStatus = "unknown"
    price_min: Decimal | None = None
    price_max: Decimal | None = None
    size_min_sqft: int | None = None
    size_max_sqft: int | None = None
    units_total: int | None = None
    units_available: int | None = None
    application_start: date | None = None
    application_end: date | None = None
    expected_completion: date | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None


PROJECT_COLUMNS = tuple(
    name for name in ProjectObservation.__dataclass_fields__ if name != "observed_at"
)
# Column names come only from the fixed dataclass, never from portal/user input.
SELECT_PROJECT = (
    f"SELECT project_id, {', '.join(PROJECT_COLUMNS)} "  # nosec B608 # noqa: S608
    "FROM dbo.projects WITH (UPDLOCK, HOLDLOCK) WHERE source = ? AND identity_key = ?"
)
INSERT_PROJECT = (
    "INSERT dbo.projects (source, identity_key, "  # nosec B608 # noqa: S608
    f"{', '.join(PROJECT_COLUMNS)}, first_seen, last_seen, last_run_id) "
    "OUTPUT INSERTED.project_id "
    f"VALUES (?, ?, {', '.join('?' for _ in PROJECT_COLUMNS)}, ?, ?, ?)"
)
UPDATE_PROJECT = (
    f"UPDATE dbo.projects SET {', '.join(name + ' = ?' for name in PROJECT_COLUMNS)}, "  # nosec B608 # noqa: S608
    "last_seen = ?, last_run_id = ?, retrieval_status = 'success' WHERE project_id = ?"
)


# Consecutive unsuccessful runs before a still-failing project stops alerting.
DEPRECATION_RUNS = 3


def utc_timestamp(value: datetime) -> datetime:
    """Require timezone-aware timestamps and store UTC in SQL datetime2."""
    if value.tzinfo is None:
        message = "Observation and run timestamps must be timezone-aware"
        raise ValueError(message)
    return value.astimezone(UTC).replace(tzinfo=None)


def save_observation(
    cursor: Cursor,
    source: str,
    run_id: str,
    observation: ProjectObservation,
    *,
    notify: bool = False,
) -> None:
    """Update one observed project and retain its previous values on changes."""
    identity = (
        f"id:{observation.source_project_id}"
        if observation.source_project_id is not None
        else f"url:{observation.source_url}"
    )
    identity_key = hashlib.sha256(identity.encode()).hexdigest()
    current = asdict(observation)
    observed_at = utc_timestamp(current.pop("observed_at"))
    values = tuple(current[name] for name in PROJECT_COLUMNS)
    cursor.execute(SELECT_PROJECT, (source, identity_key))
    existing = cursor.fetchone()
    if existing is None:
        cursor.execute(
            INSERT_PROJECT,
            (source, identity_key, *values, observed_at, observed_at, run_id),
        )
        project_id = cursor.fetchone()[0]
        if notify:
            queue_project_alert(cursor, project_id, run_id, None, current)
        return

    project_id = existing[0]
    previous = dict(zip(PROJECT_COLUMNS, existing[1:], strict=True))
    # Some portals issue a fresh image URL on every page load; that is not a change.
    if {**previous, "image_url": None} != {**current, "image_url": None}:
        cursor.execute(
            """
            INSERT dbo.project_history
                (project_id, run_id, observed_at, previous_values, current_values)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                project_id,
                run_id,
                observed_at,
                json.dumps(previous, default=str, ensure_ascii=False),
                json.dumps(current, default=str, ensure_ascii=False),
            ),
        )
    cursor.execute(UPDATE_PROJECT, (*values, observed_at, run_id, project_id))
    if notify:
        queue_project_alert(cursor, project_id, run_id, previous, current)


def persist_collection(  # noqa: PLR0913 - explicit collection metadata
    connection: Connection,
    *,
    source: str,
    observations: Sequence[ProjectObservation],
    started_at: datetime,
    finished_at: datetime,
    status: Literal["success", "partial", "failed"],
    commit_sha: str,
    error: str | None = None,
) -> str:
    """Save a run and its successful observations in one database transaction."""
    run_id = str(uuid4())
    successful = () if status == "failed" else observations
    try:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT source FROM dbo.notification_baselines "
                "WITH (UPDLOCK, HOLDLOCK) "
                "WHERE source = ?",
                (source,),
            )
            notify = cursor.fetchone() is not None
            cursor.execute(
                """
                INSERT dbo.collection_runs
                    (run_id, source, started_at, finished_at, status,
                     observed_count, error, commit_sha)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    source,
                    utc_timestamp(started_at),
                    utc_timestamp(finished_at),
                    status,
                    len(successful),
                    error,
                    commit_sha,
                ),
            )
            for observation in successful:
                save_observation(cursor, source, run_id, observation, notify=notify)
            unobserved = "missing" if status == "success" else "error"
            # Deprecated projects stay deprecated until observed or no longer listed.
            cursor.execute(
                "UPDATE dbo.projects SET retrieval_status = ? "
                "WHERE source = ? AND last_run_id <> ? "
                "AND (? = 'missing' OR retrieval_status <> 'deprecated')",
                (unobserved, source, run_id, unobserved),
            )
            cursor.execute(
                "UPDATE project SET retrieval_status = 'deprecated' "
                "FROM dbo.projects AS project "
                "JOIN dbo.collection_runs AS observed "
                "ON observed.run_id = project.last_run_id "
                "WHERE project.source = ? AND project.retrieval_status = 'error' "
                "AND (SELECT COUNT(*) FROM dbo.collection_runs AS later "
                "WHERE later.source = project.source "
                "AND later.started_at > observed.started_at) >= ?",
                (source, DEPRECATION_RUNS),
            )
            if not notify and status == "success":
                cursor.execute(
                    "INSERT dbo.notification_baselines (source) VALUES (?)", (source,)
                )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return run_id


def deprecated_projects(connection: Connection, source: str) -> dict[str, bool]:
    """Map repeatedly failing URLs to whether this is their third failed run."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT project.source_url, COUNT(*) FROM dbo.projects AS project "
            "JOIN dbo.collection_runs AS observed "
            "ON observed.run_id = project.last_run_id "
            "JOIN dbo.collection_runs AS later ON later.source = project.source "
            "AND later.started_at > observed.started_at "
            "WHERE project.source = ? AND project.retrieval_status = 'deprecated' "
            "GROUP BY project.source_url",
            (source,),
        )
        deprecated = {url: runs == DEPRECATION_RUNS for url, runs in cursor.fetchall()}
        # Broken links may never have produced a project row. Track their streaks
        # using saved errors rather than inventing an observation for them.
        cursor.execute(
            "SELECT TOP (?) error FROM dbo.collection_runs "
            "WHERE source = ? ORDER BY started_at DESC",
            (DEPRECATION_RUNS + 1, source),
        )
        failed_urls = [
            {
                line.removeprefix("Project ").split(": ", 1)[0]
                for line in (error or "").splitlines()
                if line.startswith("Project ")
            }
            for (error,) in cursor.fetchall()
        ]
        if len(failed_urls) >= DEPRECATION_RUNS:
            repeated = set.intersection(*failed_urls[:DEPRECATION_RUNS])
            previous = (
                failed_urls[DEPRECATION_RUNS]
                if len(failed_urls) > DEPRECATION_RUNS
                else set()
            )
            for url in repeated:
                deprecated.setdefault(url, url not in previous)
        return deprecated


def prune_collection_runs(connection: Connection, now: datetime) -> int:
    """Delete run logs older than six months that no project record refers to."""
    try:
        with connection.cursor() as cursor:
            # Runs linked to projects, history, or alerts stay for the foreign keys.
            cursor.execute(
                """
                DELETE run FROM dbo.collection_runs AS run
                WHERE run.started_at < DATEADD(month, -6, ?)
                    AND NOT EXISTS (SELECT 1 FROM dbo.projects
                        WHERE last_run_id = run.run_id)
                    AND NOT EXISTS (SELECT 1 FROM dbo.project_history
                        WHERE run_id = run.run_id)
                    AND NOT EXISTS (SELECT 1 FROM dbo.project_notifications
                        WHERE run_id = run.run_id)
                """,
                (utc_timestamp(now),),
            )
            deleted = cursor.rowcount
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    return deleted
