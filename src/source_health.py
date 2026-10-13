"""Read the latest stored collection outcome for each source."""

from datetime import UTC

from mssql_python import Connection

RUN_COLUMNS = (
    "source",
    "run_id",
    "started_at",
    "finished_at",
    "status",
    "observed_count",
    "commit_sha",
)


def list_source_health(connection: Connection) -> list[dict[str, object]]:
    """Return source outcomes without fetching portals or exposing raw errors."""
    with connection.cursor() as cursor:
        cursor.execute("""
            WITH ranked_runs AS (
                SELECT source, run_id, started_at, finished_at, status,
                    observed_count, commit_sha,
                    ROW_NUMBER() OVER (
                        PARTITION BY source
                        ORDER BY started_at DESC, finished_at DESC, run_id DESC
                    ) AS position
                FROM dbo.collection_runs
            )
            SELECT source, run_id, started_at, finished_at, status,
                observed_count, commit_sha
            FROM ranked_runs WHERE position = 1 ORDER BY source
        """)
        runs = []
        for row in cursor.fetchall():
            run = dict(zip(RUN_COLUMNS, row, strict=True))
            run["run_id"] = str(run["run_id"])
            for name in ("started_at", "finished_at"):
                run[name] = run[name].replace(tzinfo=UTC).isoformat()
            runs.append(run)
        return runs
