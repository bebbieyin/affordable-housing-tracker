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
from telegram_alerts import RunReport, send_run_failure, send_run_report

logger = logging.getLogger(__name__)


def collect_all(connection: Connection, commit_sha: str) -> dict[str, str]:
    """Run each portal independently using the shared run recorder."""
    report = RunReport()
    stage = "Portal collection and SQL persistence"
    try:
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
        stage = "Listings snapshot update"
        try:
            publish_snapshot(connection)
        except (AzureError, Error, KeyError) as error:
            report.snapshot_error = type(error).__name__
            logger.error("Listings snapshot publication failed")  # noqa: TRY400 - omit credentials
        stage = "Collection history cleanup"
        try:
            logger.info(
                "Pruned %s old collection runs",
                prune_collection_runs(connection, datetime.now(UTC)),
            )
        except Error as error:
            report.failures.append(("Collection history cleanup", type(error).__name__))
            logger.error("Old collection run cleanup failed")  # noqa: TRY400 - omit credentials
        stage = "Subscriber alert delivery"
        deliver_project_alerts(connection, report=report)
    except Exception as error:
        report.failures.append((stage, type(error).__name__))
        raise
    else:
        return run_ids
    finally:
        send_run_report(report)


def run_collection(commit_sha: str) -> dict[str, str]:
    """Alert on SQL startup and cleanup failures for scheduled and manual runs."""
    try:
        connection = connect_database()
    except Exception as error:
        send_run_failure("SQL connection", error)
        raise
    try:
        return collect_all(connection, commit_sha)
    finally:
        try:
            connection.close()
        except Exception as error:
            send_run_failure("SQL connection cleanup", error)
            raise


def main() -> None:
    """Persist a manual refresh and print the run ID for each source."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("commit_sha", help="Git commit SHA of the running collectors")
    arguments = parser.parse_args()
    run_ids = run_collection(arguments.commit_sha)
    print(json.dumps(run_ids, indent=2))  # noqa: T201 - CLI output


if __name__ == "__main__":
    main()
