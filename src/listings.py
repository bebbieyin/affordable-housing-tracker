"""Read stored project facts for the public API without fetching portals."""

import json
from datetime import UTC, date, datetime
from decimal import Decimal

from mssql_python import Connection

from persistence import PROJECT_COLUMNS

PUBLIC_COLUMNS = ("project_id", *PROJECT_COLUMNS, "first_seen", "last_seen")
SELECT_PUBLIC_PROJECTS = f"SELECT {', '.join(PUBLIC_COLUMNS)} FROM dbo.projects "  # nosec B608 # noqa: S608


def serialize_project(row: tuple[object, ...]) -> dict[str, object]:
    """Encode SQL decimals and UTC observation timestamps as JSON values."""
    project = dict(zip(PUBLIC_COLUMNS, row, strict=True))
    for name, value in project.items():
        if isinstance(value, datetime):
            project[name] = value.replace(tzinfo=UTC).isoformat()
        elif isinstance(value, date):
            project[name] = value.isoformat()
        elif isinstance(value, Decimal):
            project[name] = float(value)
    return project


def list_projects(connection: Connection) -> list[dict[str, object]]:
    """Return confirmed openings matching the supplied source-data filters."""
    return search_projects(connection)


def search_projects(
    connection: Connection,
    *,
    scheme: str | None = None,
    area: str | None = None,
    search: str | None = None,
) -> list[dict[str, object]]:
    """Apply scheme, area, and text filters to confirmed openings in SQL."""
    clauses = ["application_status = ?"]
    parameters: list[object] = ["open"]
    if scheme:
        clauses.append("scheme = ?")
        parameters.append(scheme)
    if area:
        clauses.append("(state LIKE ? OR district LIKE ? OR locality LIKE ?)")
        parameters.extend((f"%{area}%",) * 3)
    if search:
        clauses.append(
            "(name LIKE ? OR state LIKE ? OR district LIKE ? OR locality LIKE ?)"
        )
        parameters.extend((f"%{search}%",) * 4)
    with connection.cursor() as cursor:
        cursor.execute(
            SELECT_PUBLIC_PROJECTS
            + "WHERE "
            + " AND ".join(clauses)
            + " ORDER BY name, project_id",
            tuple(parameters),
        )
        return [serialize_project(tuple(row)) for row in cursor.fetchall()]


def list_filters(connection: Connection) -> dict[str, list[str]]:
    """Return distinct scheme and area values present in stored projects."""
    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT DISTINCT scheme FROM dbo.projects
            WHERE application_status = 'open' ORDER BY scheme
        """)
        schemes = [row[0] for row in cursor.fetchall()]
        cursor.execute("""
            SELECT DISTINCT state, district, locality FROM dbo.projects
            WHERE application_status = 'open'
            ORDER BY state, district, locality
        """)
        areas = sorted({value for row in cursor.fetchall() for value in row if value})
    return {"schemes": schemes, "areas": areas}


def get_project(connection: Connection, project_id: int) -> dict[str, object] | None:
    """Return a stored project even when its application status has changed."""
    with connection.cursor() as cursor:
        cursor.execute(SELECT_PUBLIC_PROJECTS + "WHERE project_id = ?", (project_id,))
        row = cursor.fetchone()
        return None if row is None else serialize_project(tuple(row))


def get_project_history(
    connection: Connection, project_id: int
) -> list[dict[str, object]] | None:
    """Return persisted changes, or None when the project does not exist."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT project_id FROM dbo.projects WHERE project_id = ?", (project_id,)
        )
        if cursor.fetchone() is None:
            return None
        cursor.execute(
            """
            SELECT history_id, run_id, observed_at, previous_values, current_values
            FROM dbo.project_history WHERE project_id = ?
            ORDER BY observed_at, history_id
        """,
            (project_id,),
        )
        return [
            {
                "history_id": row[0],
                "run_id": str(row[1]),
                "observed_at": row[2].replace(tzinfo=UTC).isoformat(),
                "previous_values": json.loads(row[3]),
                "current_values": json.loads(row[4]),
            }
            for row in cursor.fetchall()
        ]
