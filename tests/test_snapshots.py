"""Check durable snapshots, publication failures, and collection integration."""

import json
import os
from http import HTTPStatus
from unittest.mock import MagicMock, Mock

import azure.functions as func
import pytest
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from mssql_python import OperationalError

import function_app
import snapshots
from collectors import __main__ as collection
from collectors import runner
from collectors.runner import CollectionResult

PROJECT = {"project_id": 1, "name": "Stored home", "last_seen": "2026-10-16T01:00:00Z"}


@pytest.fixture(autouse=True)
def no_run_cleanup(monkeypatch: pytest.MonkeyPatch) -> None:
    """Collection tests here use a mock connection, so skip SQL run cleanup."""
    monkeypatch.setattr(collection, "prune_collection_runs", Mock(return_value=0))
    monkeypatch.setattr(runner, "deprecated_projects", Mock(return_value={}))


def test_azure_storage_uses_managed_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    """Production must use its existing identity and close both SDK clients."""
    monkeypatch.setenv("AzureWebJobsStorage__accountName", "teststorage")
    monkeypatch.setenv("AZURE_CLIENT_ID", "test-identity")
    identity = MagicMock()
    container = MagicMock()
    monkeypatch.setattr(snapshots, "ManagedIdentityCredential", identity)
    monkeypatch.setattr(snapshots, "ContainerClient", container)

    with snapshots.snapshot_container() as client:
        assert client is container.return_value.__enter__.return_value

    identity.assert_called_once_with(client_id="test-identity")
    container.assert_called_once_with(
        "https://teststorage.blob.core.windows.net",
        "snapshots",
        credential=identity.return_value.__enter__.return_value,
        connection_timeout=5,
        read_timeout=10,
        retry_total=1,
    )
    identity.return_value.__exit__.assert_called_once()
    container.return_value.__exit__.assert_called_once()


def test_publication_keeps_observation_times(monkeypatch: pytest.MonkeyPatch) -> None:
    """Publishing does not make older source observations look newly checked."""
    container = MagicMock()
    container.create_container.side_effect = ResourceExistsError()
    context = MagicMock()
    context.__enter__.return_value = container
    monkeypatch.delenv("AzureWebJobsStorage__accountName", raising=False)
    monkeypatch.setattr(snapshots, "snapshot_container", Mock(return_value=context))
    monkeypatch.setattr(snapshots, "search_projects", Mock(return_value=[PROJECT]))
    sources = [{"source": "pr1ma", "status": "failed"}]
    monkeypatch.setattr(snapshots, "list_source_health", Mock(return_value=sources))

    snapshots.publish_snapshot(Mock())

    args, kwargs = container.upload_blob.call_args
    payload = json.loads(args[1])
    assert args[0] == "listings.json"
    assert payload["projects"] == [PROJECT]
    assert payload["sources"] == sources
    assert payload["generated_at"] != PROJECT["last_seen"]
    assert kwargs["overwrite"] is True
    assert kwargs["content_settings"].content_type == "application/json"


def test_sql_read_failure_never_replaces_snapshot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The full JSON payload must be ready before any storage write starts."""
    storage = Mock()
    monkeypatch.setattr(snapshots, "snapshot_container", storage)
    monkeypatch.setattr(snapshots, "search_projects", Mock(return_value=[PROJECT]))
    monkeypatch.setattr(
        snapshots,
        "list_source_health",
        Mock(side_effect=OperationalError("SQL unavailable", "")),
    )
    with pytest.raises(OperationalError):
        snapshots.publish_snapshot(Mock())
    storage.assert_not_called()


@pytest.mark.parametrize("all_failed", [True, False])
def test_collection_publishes_even_when_all_sources_fail(
    monkeypatch: pytest.MonkeyPatch, *, all_failed: bool
) -> None:
    """Publish retrieval failures so unverified projects leave the dashboard."""
    for module in (
        collection.rumah_selangorku,
        collection.rumawip,
        collection.pr1ma,
        collection.residensi_madani,
    ):
        result = CollectionResult(errors=("Portal unavailable",))
        if not all_failed and module is collection.pr1ma:
            result = CollectionResult()
        monkeypatch.setattr(module, "collect_projects", Mock(return_value=result))
    monkeypatch.setattr(runner, "persist_collection", Mock(return_value="run-id"))
    publisher = Mock()
    monkeypatch.setattr(collection, "publish_snapshot", publisher)
    monkeypatch.setattr(collection, "deliver_project_alerts", Mock())
    monkeypatch.setattr(collection, "send_run_report", Mock())
    connection = Mock()

    collection.collect_all(connection, "test-commit")

    publisher.assert_called_once_with(connection)


def test_storage_failure_does_not_stop_project_delivery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed publication is reported safely while alerts still run."""
    for module in (
        collection.rumah_selangorku,
        collection.rumawip,
        collection.pr1ma,
        collection.residensi_madani,
    ):
        monkeypatch.setattr(
            module, "collect_projects", Mock(return_value=CollectionResult())
        )
    monkeypatch.setattr(runner, "persist_collection", Mock(return_value="run-id"))
    monkeypatch.setattr(
        collection,
        "publish_snapshot",
        Mock(side_effect=ResourceNotFoundError("private connection details")),
    )
    delivery = Mock()
    report = Mock()
    monkeypatch.setattr(collection, "deliver_project_alerts", delivery)
    monkeypatch.setattr(collection, "send_run_report", report)
    connection = Mock()

    collection.collect_all(connection, "test-commit")

    delivery.assert_called_once()
    summary = report.call_args.args[0]
    assert summary.snapshot_error == "ResourceNotFoundError"
    assert "private" not in summary.snapshot_error


@pytest.mark.skipif(
    not os.environ.get("SNAPSHOT_TEST_CONNECTION_STRING"),
    reason="Requires a dedicated Azurite instance",
)
def test_azurite_snapshot_survives_sql_outage(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use real Blob HTTP calls to publish, replace, and read without SQL."""
    monkeypatch.delenv("AzureWebJobsStorage__accountName", raising=False)
    monkeypatch.setenv(
        "AzureWebJobsStorage", os.environ["SNAPSHOT_TEST_CONNECTION_STRING"]
    )
    monkeypatch.setattr(snapshots, "CONTAINER", "snapshot-test")
    monkeypatch.setattr(snapshots, "search_projects", Mock(return_value=[PROJECT]))
    monkeypatch.setattr(snapshots, "list_source_health", Mock(return_value=[]))
    monkeypatch.setattr(
        function_app,
        "connect_database",
        Mock(side_effect=AssertionError("SQL must stay asleep")),
    )
    snapshots.publish_snapshot(Mock())
    request = func.HttpRequest(
        method="GET", url="http://localhost/api/snapshot", body=b""
    )
    response = function_app.snapshot(request)
    assert response.status_code == HTTPStatus.OK
    assert json.loads(response.get_body())["projects"] == [PROJECT]

    # A new publication removes a now-closed project, rather than appending data.
    monkeypatch.setattr(snapshots, "search_projects", Mock(return_value=[]))
    snapshots.publish_snapshot(Mock())
    previous = snapshots.read_snapshot()
    assert json.loads(previous)["projects"] == []
    monkeypatch.setattr(
        snapshots,
        "search_projects",
        Mock(side_effect=OperationalError("SQL unavailable", "")),
    )
    with pytest.raises(OperationalError):
        snapshots.publish_snapshot(Mock())
    assert snapshots.read_snapshot() == previous
