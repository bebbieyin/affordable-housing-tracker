"""HTTP entry point for the housing tracker API."""

import json
import logging
from collections.abc import Callable
from functools import partial
from pathlib import Path

import azure.functions as func
from azure.core.exceptions import AzureError
from mssql_python import Connection, Error

from collectors.__main__ import run_collection
from database import connect_database
from listings import get_project, get_project_history, list_filters, search_projects
from snapshots import read_snapshot
from source_health import list_source_health
from telegram_alerts import send_run_failure

logger = logging.getLogger(__name__)

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)


@app.timer_trigger(
    schedule="0 0 1 * * *", arg_name="timer", run_on_startup=False, use_monitor=True
)
@app.retry(strategy="fixed_delay", max_retry_count="3", delay_interval="00:00:30")
def daily_collection(timer: func.TimerRequest) -> None:
    """Refresh stored projects every day at 09:00 Malaysian time."""
    if timer.past_due:
        logger.warning("Daily collection timer is past due")
    try:
        commit_sha = Path(__file__).with_name("deployed_commit.txt").read_text().strip()
    except Exception as error:
        send_run_failure("Loading deployed revision", error)
        raise
    run_ids = run_collection(commit_sha)
    logger.info("Daily collection completed: %s", run_ids)


@app.route(route="health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:  # noqa: ARG001
    """Confirm that the API is running without accessing external services."""
    revision_file = Path(__file__).with_name("deployed_commit.txt")
    headers = (
        {"X-Commit-SHA": revision_file.read_text().strip()}
        if revision_file.exists()
        else None
    )
    return func.HttpResponse(
        '{"status": "ok"}', mimetype="application/json", headers=headers
    )


@app.route(route="snapshot", methods=["GET"])
def snapshot(req: func.HttpRequest) -> func.HttpResponse:  # noqa: ARG001
    """Serve the dashboard from Blob Storage without connecting to SQL."""
    try:
        body = read_snapshot()
    except (AzureError, KeyError):
        logger.error("Listings snapshot unavailable")  # noqa: TRY400 - omit credentials
        return func.HttpResponse(
            '{"error": "Listings are temporarily unavailable"}',
            status_code=503,
            mimetype="application/json",
            headers={"Cache-Control": "no-store"},
        )
    return func.HttpResponse(
        body,
        mimetype="application/json",
        headers={"Cache-Control": "public, max-age=60"},
    )


def stored_response(
    read: Callable[[Connection], object], unavailable: str
) -> func.HttpResponse:
    """Serve one stored-data read: 503 if SQL fails, 404 if nothing is stored."""
    try:
        connection = connect_database()
        try:
            result = read(connection)
        finally:
            connection.close()
    except (Error, KeyError):
        logger.error("Database unavailable: %s", unavailable)  # noqa: TRY400 - omit connection credentials
        return func.HttpResponse(
            json.dumps({"error": unavailable}),
            status_code=503,
            mimetype="application/json",
        )
    if result is None:
        return func.HttpResponse(
            '{"error": "Project not found"}',
            status_code=404,
            mimetype="application/json",
        )
    return func.HttpResponse(json.dumps(result), mimetype="application/json")


@app.route(route="projects", methods=["GET"])
def projects(req: func.HttpRequest) -> func.HttpResponse:
    """Serve confirmed open listings from SQL."""
    return stored_response(
        partial(
            search_projects,
            scheme=req.params.get("scheme"),
            area=req.params.get("area"),
            search=req.params.get("search"),
        ),
        "Listings are temporarily unavailable",
    )


@app.route(route="filters", methods=["GET"])
def filters(req: func.HttpRequest) -> func.HttpResponse:  # noqa: ARG001
    """Serve available scheme and area filter values from SQL."""
    return stored_response(list_filters, "Project filters are temporarily unavailable")


@app.route(route="projects/{project_id:long}", methods=["GET"])
def project_detail(req: func.HttpRequest) -> func.HttpResponse:
    """Serve the latest stored facts for an individual project."""
    project_id = int(req.route_params["project_id"])
    return stored_response(
        partial(get_project, project_id=project_id),
        "Project details are temporarily unavailable",
    )


@app.route(route="projects/{project_id:long}/history", methods=["GET"])
def project_history(req: func.HttpRequest) -> func.HttpResponse:
    """Serve stored historical changes for a project."""
    project_id = int(req.route_params["project_id"])
    return stored_response(
        partial(get_project_history, project_id=project_id),
        "Project history is temporarily unavailable",
    )


@app.route(route="sources", methods=["GET"])
def sources(req: func.HttpRequest) -> func.HttpResponse:  # noqa: ARG001
    """Serve the latest stored collection outcome for each source."""
    return stored_response(
        list_source_health, "Source health is temporarily unavailable"
    )
