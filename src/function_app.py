"""HTTP entry point for the housing tracker API."""

import json
import logging
from pathlib import Path

import azure.functions as func
from mssql_python import Error

from collectors.__main__ import collect_all
from database import connect_database
from listings import get_project, get_project_history, list_filters, search_projects
from source_health import list_source_health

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
    commit_sha = Path(__file__).with_name("deployed_commit.txt").read_text().strip()
    connection = connect_database()
    try:
        run_ids = collect_all(connection, commit_sha)
        logger.info("Daily collection completed: %s", run_ids)
    finally:
        connection.close()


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


@app.route(route="projects", methods=["GET"])
def projects(req: func.HttpRequest) -> func.HttpResponse:
    """Serve confirmed open listings from SQL."""
    try:
        connection = connect_database()
        try:
            result = search_projects(
                connection,
                scheme=req.params.get("scheme"),
                area=req.params.get("area"),
                search=req.params.get("search"),
            )
        finally:
            connection.close()
    except (Error, KeyError):
        logger.error("Project listing database unavailable")  # noqa: TRY400 - omit connection credentials
        return func.HttpResponse(
            '{"error": "Listings are temporarily unavailable"}',
            status_code=503,
            mimetype="application/json",
        )
    return func.HttpResponse(json.dumps(result), mimetype="application/json")


@app.route(route="filters", methods=["GET"])
def filters(req: func.HttpRequest) -> func.HttpResponse:  # noqa: ARG001
    """Serve available scheme and area filter values from SQL."""
    try:
        connection = connect_database()
        try:
            result = list_filters(connection)
        finally:
            connection.close()
    except (Error, KeyError):
        logger.error("Project filters database unavailable")  # noqa: TRY400
        return func.HttpResponse(
            '{"error": "Project filters are temporarily unavailable"}',
            status_code=503,
            mimetype="application/json",
        )
    return func.HttpResponse(json.dumps(result), mimetype="application/json")


@app.route(route="projects/{project_id:long}", methods=["GET"])
def project_detail(req: func.HttpRequest) -> func.HttpResponse:
    """Serve the latest stored facts for an individual project."""
    project_id = int(req.route_params["project_id"])
    try:
        connection = connect_database()
        try:
            result = get_project(connection, project_id)
        finally:
            connection.close()
    except (Error, KeyError):
        logger.error("Project detail database unavailable")  # noqa: TRY400 - omit connection credentials
        return func.HttpResponse(
            '{"error": "Project details are temporarily unavailable"}',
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


@app.route(route="projects/{project_id:long}/history", methods=["GET"])
def project_history(req: func.HttpRequest) -> func.HttpResponse:
    """Serve stored historical changes for a project."""
    project_id = int(req.route_params["project_id"])
    try:
        connection = connect_database()
        try:
            result = get_project_history(connection, project_id)
        finally:
            connection.close()
    except (Error, KeyError):
        logger.error("Project history database unavailable")  # noqa: TRY400
        return func.HttpResponse(
            '{"error": "Project history is temporarily unavailable"}',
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


@app.route(route="sources", methods=["GET"])
def sources(req: func.HttpRequest) -> func.HttpResponse:  # noqa: ARG001
    """Serve the latest stored collection outcome for each source."""
    try:
        connection = connect_database()
        try:
            result = list_source_health(connection)
        finally:
            connection.close()
    except (Error, KeyError):
        logger.error("Source health database unavailable")  # noqa: TRY400 - omit connection credentials
        return func.HttpResponse(
            '{"error": "Source health is temporarily unavailable"}',
            status_code=503,
            mimetype="application/json",
        )
    return func.HttpResponse(json.dumps(result), mimetype="application/json")
