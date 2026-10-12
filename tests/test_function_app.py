"""Verify the Functions entry point and HTTP health contract."""

import json
from http import HTTPStatus

import azure.functions as func

from src.function_app import app, health


def test_health_response() -> None:
    """The health endpoint responds with JSON without external dependencies."""
    request = func.HttpRequest(
        method="GET",
        url="http://localhost:7071/api/health",
        body=b"",
    )

    response = health(request)

    assert response.status_code == HTTPStatus.OK
    assert response.mimetype == "application/json"
    assert json.loads(response.get_body()) == {"status": "ok"}


def test_health_trigger_registration() -> None:
    """The host can discover the public, GET-only health route."""
    functions = app.get_functions()

    assert len(functions) == 1
    trigger = json.loads(functions[0].get_function_json())["bindings"][0]
    assert trigger["route"] == "health"
    assert trigger["methods"] == ["GET"]
    assert trigger["authLevel"] == "ANONYMOUS"
