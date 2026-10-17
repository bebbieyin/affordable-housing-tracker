"""Refresh stored listings from all four verified official portals."""

import argparse
import json
import logging
from datetime import UTC, datetime

from azure.core.exceptions import AzureError
from mssql_python import Connection, Error

from collectors import pr1ma, residensi_madani, rumah_selangorku, rumawip
from collectors.runner import run_collections
from database import connect_database
from persistence import prune_collection_runs
from project_notifications import deliver_project_alerts
from snapshots import publish_snapshot
from telegram_alerts import RunReport, send_run_report

logger = logging.getLogger(__name__)


def collect_all(connection: Connection, commit_sha: str) -> dict[str, str]:
    """Run each portal independently using the shared run recorder."""
    report = RunReport()
    run_ids = run_collections(
        connection,
        [
            ("rumah_selangorku", rumah_selangorku.collect_projects),
            ("rumawip", rumawip.collect_projects),
            ("pr1ma", pr1ma.collect_projects),
            ("residensi_madani", residensi_madani.collect_projects),
        ],
        commit_sha,
        report=report,
    )
    if any(status != "failed" for _, status, _ in report.collections):
        try:
            publish_snapshot(connection)
        except (AzureError, Error, KeyError) as error:
            report.snapshot_error = type(error).__name__
            logger.error("Listings snapshot publication failed")  # noqa: TRY400 - omit credentials
    try:
        logger.info(
            "Pruned %s old collection runs",
            prune_collection_runs(connection, datetime.now(UTC)),
        )
    except Error:
        logger.error("Old collection run cleanup failed")  # noqa: TRY400 - omit credentials
    deliver_project_alerts(connection, report=report)
    send_run_report(report)
    return run_ids


def main() -> None:
    """Persist a manual refresh and print the run ID for each source."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit_sha", help="Git commit SHA of the running collectors")
    arguments = parser.parse_args()
    connection = connect_database()
    try:
        run_ids = collect_all(connection, arguments.commit_sha)
        print(json.dumps(run_ids, indent=2))  # noqa: T201 - CLI output
    finally:
        connection.close()


if __name__ == "__main__":
    main()
