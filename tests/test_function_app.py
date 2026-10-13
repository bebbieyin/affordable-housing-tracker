"""Verify the Functions entry point and HTTP health contract."""

import json
from http import HTTPStatus
from unittest.mock import Mock

import azure.functions as func
import pytest
from mssql_python import OperationalError

import function_app
from collectors import pr1ma, residensi_madani, rumah_selangorku, rumawip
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
        "filters",
        "project_history",
        "sources",
    }
    trigger = json.loads(functions[0].get_function_json())["bindings"][0]
    assert trigger["route"] == "health"
    assert trigger["methods"] == ["GET"]
    assert trigger["authLevel"] == "ANONYMOUS"


@pytest.mark.parametrize(
    "endpoint",
    [
        function_app.projects,
        function_app.project_detail,
        function_app.filters,
        function_app.project_history,
        function_app.sources,
    ],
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
    reader = Mock(return_value=[{"project_id": 1}])
    monkeypatch.setattr(function_app, "search_projects", reader)
    response = function_app.projects(
        func.HttpRequest(method="GET", url="http://localhost/api/projects", body=b"")
    )
    assert json.loads(response.get_body()) == [{"project_id": 1}]
    reader.assert_called_once_with(connection, scheme=None, area=None, search=None)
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


def test_source_health_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """Source outcomes come from SQL without invoking collectors."""
    connection = Mock()
    monkeypatch.setattr(function_app, "connect_database", Mock(return_value=connection))
    result = [{"source": "pr1ma", "status": "partial", "observed_count": 3}]
    reader = Mock(return_value=result)
    monkeypatch.setattr(function_app, "list_source_health", reader)
    response = function_app.sources(
        func.HttpRequest(method="GET", url="http://localhost/api/sources", body=b"")
    )
    assert response.status_code == HTTPStatus.OK
    assert json.loads(response.get_body()) == result
    reader.assert_called_once_with(connection)
    connection.close.assert_called_once()


def test_listing_filters_are_passed_to_sql_reader(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The listing route forwards combined filters without portal access."""
    connection = Mock()
    reader = Mock(return_value=[])
    monkeypatch.setattr(function_app, "connect_database", Mock(return_value=connection))
    monkeypatch.setattr(function_app, "search_projects", reader)
    request = func.HttpRequest(
        method="GET",
        url="http://localhost/api/projects?scheme=pr1ma&area=Petaling&search=Shah",
        body=b"",
        params={"scheme": "pr1ma", "area": "Petaling", "search": "Shah"},
    )

    response = function_app.projects(request)

    assert response.status_code == HTTPStatus.OK
    reader.assert_called_once_with(
        connection, scheme="pr1ma", area="Petaling", search="Shah"
    )
    connection.close.assert_called_once()


def test_filter_values_response(monkeypatch: pytest.MonkeyPatch) -> None:
    """The filters route returns the stored distinct filter values."""
    connection = Mock()
    monkeypatch.setattr(function_app, "connect_database", Mock(return_value=connection))
    reader = Mock(return_value={"schemes": ["pr1ma"], "areas": ["Selangor"]})
    monkeypatch.setattr(function_app, "list_filters", reader)
    response = function_app.filters(
        func.HttpRequest(method="GET", url="http://localhost/api/filters", body=b"")
    )
    assert json.loads(response.get_body()) == {
        "schemes": ["pr1ma"],
        "areas": ["Selangor"],
    }
    reader.assert_called_once_with(connection)
    connection.close.assert_called_once()


@pytest.mark.parametrize(("result", "status"), [(None, 404), ([], 200)])
def test_project_history(
    result: list[dict[str, object]] | None,
    status: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """History distinguishes an unknown project from one with no changes."""
    connection = Mock()
    reader = Mock(return_value=result)
    monkeypatch.setattr(function_app, "connect_database", Mock(return_value=connection))
    monkeypatch.setattr(function_app, "get_project_history", reader)
    request = func.HttpRequest(
        method="GET",
        url="http://localhost/api/projects/1/history",
        body=b"",
        route_params={"project_id": "1"},
    )
    response = function_app.project_history(request)
    assert response.status_code == status
    reader.assert_called_once_with(connection, 1)
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    "endpoint",
    [
        function_app.health,
        function_app.projects,
        function_app.project_detail,
        function_app.filters,
        function_app.project_history,
        function_app.sources,
    ],
)
def test_visitor_requests_never_collect(
    endpoint: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Public GETs stay on stored data even when portal collectors are unavailable."""
    for module in (pr1ma, residensi_madani, rumah_selangorku, rumawip):
        monkeypatch.setattr(
            module,
            "collect_projects",
            Mock(side_effect=AssertionError("Visitor scrape")),
        )
    connection = Mock()
    monkeypatch.setattr(function_app, "connect_database", Mock(return_value=connection))
    monkeypatch.setattr(function_app, "search_projects", Mock(return_value=[]))
    monkeypatch.setattr(
        function_app, "get_project", Mock(return_value={"project_id": 1})
    )
    monkeypatch.setattr(
        function_app, "list_filters", Mock(return_value={"schemes": [], "areas": []})
    )
    monkeypatch.setattr(function_app, "get_project_history", Mock(return_value=[]))
    monkeypatch.setattr(function_app, "list_source_health", Mock(return_value=[]))
    response = endpoint(
        func.HttpRequest(
            method="GET",
            url="http://localhost/api/projects",
            body=b"",
            route_params={"project_id": "1"},
        )
    )
    assert response.status_code == HTTPStatus.OK
    for module in (pr1ma, residensi_madani, rumah_selangorku, rumawip):
        module.collect_projects.assert_not_called()
