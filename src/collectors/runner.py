"""Record independent portal outcomes and persist only successful observations."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import InvalidOperation

from mssql_python import Connection

from collectors.normalization import normalize_observation
from persistence import (
    DEPRECATION_RUNS,
    ProjectObservation,
    deprecated_projects,
    persist_collection,
)
from telegram_alerts import RunReport, send_collection_alert


@dataclass(frozen=True)
class CollectionResult:
    """Successfully parsed projects and safe error summaries for one portal."""

    observations: tuple[ProjectObservation, ...] = ()
    errors: tuple[str, ...] = ()


def run_collections(
    connection: Connection,
    collectors: Sequence[tuple[str, Callable[[], CollectionResult]]],
    commit_sha: str,
    report: RunReport | None = None,
) -> dict[str, str]:
    """Run ordinary source functions independently and return their stored run IDs."""
    run_ids = {}
    for source, collect in collectors:
        started_at = datetime.now(UTC)
        try:
            result = collect()
        except Exception as error:  # noqa: BLE001 - isolate each portal's failure
            result = CollectionResult(errors=(f"{type(error).__name__}: {error}",))
        observations = []
        errors = list(result.errors)
        for observation in result.observations:
            try:
                observations.append(normalize_observation(observation))
            except (ValueError, InvalidOperation) as error:
                errors.append(f"Invalid observation: {error}")
        status = "success"
        if errors:
            status = "partial" if observations else "failed"
        # Persistence errors propagate: a database outage is not a portal failure.
        run_ids[source] = persist_collection(
            connection,
            source=source,
            observations=observations,
            started_at=started_at,
            finished_at=datetime.now(UTC),
            status=status,
            commit_sha=commit_sha,
            error="\n".join(errors) or None,
        )
        errors = alert_errors(errors, deprecated_projects(connection, source))
        if status != "failed":
            status = "partial" if errors else "success"
        send_collection_alert(source, status, errors, report=report)
    return run_ids


def alert_errors(errors: Sequence[str], deprecated: dict[str, bool]) -> list[str]:
    """Report a deprecated project's error once, then keep it out of alerts."""
    alerted = []
    for error in errors:
        url = error.removeprefix("Project ").split(": ", 1)[0]
        if not error.startswith("Project ") or url not in deprecated:
            alerted.append(error)
        elif deprecated[url]:
            alerted.append(
                f"Marked deprecated after {DEPRECATION_RUNS} failed runs — {error}"
            )
    return alerted
