"""Read stored project facts for the public API without fetching portals."""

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
    """Return only confirmed openings, ordered consistently for browsing."""
    with connection.cursor() as cursor:
        cursor.execute(
            SELECT_PUBLIC_PROJECTS
            + "WHERE application_status = ? ORDER BY name, project_id",
            ("open",),
        )
        return [serialize_project(tuple(row)) for row in cursor.fetchall()]


def get_project(connection: Connection, project_id: int) -> dict[str, object] | None:
    """Return a stored project even when its application status has changed."""
    with connection.cursor() as cursor:
        cursor.execute(SELECT_PUBLIC_PROJECTS + "WHERE project_id = ?", (project_id,))
        row = cursor.fetchone()
        return None if row is None else serialize_project(tuple(row))
