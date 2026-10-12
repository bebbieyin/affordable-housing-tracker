"""Verify the Functions entry point and HTTP health contract."""

import json
from http import HTTPStatus
from unittest.mock import Mock

import azure.functions as func
import pytest
from mssql_python import OperationalError

import function_app
from function_app import app, health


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

    assert {function.get_function_name() for function in functions} == {
        "health",
        "projects",
        "project_detail",
    }
    trigger = json.loads(functions[0].get_function_json())["bindings"][0]
    assert trigger["route"] == "health"
    assert trigger["methods"] == ["GET"]
    assert trigger["authLevel"] == "ANONYMOUS"


@pytest.mark.parametrize(
    "endpoint", [function_app.projects, function_app.project_detail]
)
def test_database_unavailable(
    endpoint: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unavailable SQL returns a safe error instead of pretending there are no homes."""
    monkeypatch.setattr(
        function_app,
        "connect_database",
        Mock(
            side_effect=OperationalError(
                "private connection details", "private driver details"
            )
        ),
    )
    request = func.HttpRequest(
        method="GET",
        url="http://localhost/api/projects/1",
        body=b"",
        route_params={"project_id": "1"},
    )
    response = endpoint(request)
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert b"private" not in response.get_body()


def test_listing_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """List responses contain stored projects and close their database connection."""
    connection = Mock()
    monkeypatch.setattr(function_app, "connect_database", Mock(return_value=connection))
    monkeypatch.setattr(
        function_app, "list_projects", Mock(return_value=[{"project_id": 1}])
    )
    response = function_app.projects(
        func.HttpRequest(method="GET", url="http://localhost/api/projects", body=b"")
    )
    assert json.loads(response.get_body()) == [{"project_id": 1}]
    connection.close.assert_called_once()


@pytest.mark.parametrize(("result", "status"), [(None, 404), ({"project_id": 1}, 200)])
def test_project_detail(
    result: dict[str, object] | None, status: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The detail route distinguishes a stored project from a missing ID."""
    connection = Mock()
    lookup = Mock(return_value=result)
    monkeypatch.setattr(function_app, "connect_database", Mock(return_value=connection))
    monkeypatch.setattr(function_app, "get_project", lookup)
    request = func.HttpRequest(
        method="GET",
        url="http://localhost/api/projects/1",
        body=b"",
        route_params={"project_id": "1"},
    )
    response = function_app.project_detail(request)
    assert response.status_code == status
    lookup.assert_called_once_with(connection, 1)
    connection.close.assert_called_once()
