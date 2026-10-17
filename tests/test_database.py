"""Check SQL connection configuration without contacting a database."""

from unittest.mock import Mock, call

import pytest
from mssql_python import OperationalError

import database


def test_local_connection_has_bounded_login(monkeypatch: pytest.MonkeyPatch) -> None:
    """A stalled database login must return control to API error handling."""
    configuration = "Server=local-test;Database=housing_test;"
    monkeypatch.setenv("SQL_CONNECTION_STRING", configuration)
    connector = Mock()
    monkeypatch.setattr(database, "connect", connector)
    assert database.connect_database() is connector.return_value
    connector.assert_called_once_with(configuration, timeout=15)


def test_azure_connection_uses_configured_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Azure uses the configured identity and verified TLS with a bounded login."""
    monkeypatch.delenv("SQL_CONNECTION_STRING", raising=False)
    monkeypatch.setenv("SQL_SERVER", "test.database.windows.net")
    monkeypatch.setenv("SQL_DATABASE", "housing")
    monkeypatch.setenv("AZURE_CLIENT_ID", "test-client-id")
    connector = Mock()
    monkeypatch.setattr(database, "connect", connector)
    database.connect_database()
    connector.assert_called_once_with(
        "Server=test.database.windows.net;Database=housing;"
        "Encrypt=yes;TrustServerCertificate=no;"
        "Authentication=ActiveDirectoryMSI;UID=test-client-id;",
        timeout=15,
    )


def test_connection_retries_while_database_resumes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The connection that wakes SQL can fail before the next attempt succeeds."""
    monkeypatch.setenv("SQL_CONNECTION_STRING", "Server=local-test;")
    connection = Mock()
    connector = Mock(
        side_effect=[
            OperationalError("unavailable", "Database unavailable (40613)"),
            connection,
        ],
    )
    sleep = Mock()
    monkeypatch.setattr(database, "connect", connector)
    monkeypatch.setattr(database.time, "sleep", sleep)

    assert database.connect_database() is connection
    assert connector.call_args_list == [
        call("Server=local-test;", timeout=15),
        call("Server=local-test;", timeout=15),
    ]
    sleep.assert_called_once_with(10)


@pytest.mark.parametrize(
    ("details", "attempts"),
    [("Database unavailable (40613)", 7), ("Login failed (18456)", 1)],
)
def test_connection_failures_are_bounded(
    monkeypatch: pytest.MonkeyPatch, details: str, attempts: int
) -> None:
    """Exhausted resumes and non-resume errors reach the existing 503 handler."""
    monkeypatch.setenv("SQL_CONNECTION_STRING", "Server=local-test;")
    failure = OperationalError("unavailable", details)
    connector = Mock(side_effect=failure)
    sleep = Mock()
    monkeypatch.setattr(database, "connect", connector)
    monkeypatch.setattr(database.time, "sleep", sleep)

    with pytest.raises(OperationalError) as caught:
        database.connect_database()
    assert caught.value is failure
    assert connector.call_count == attempts
    assert sleep.call_count == attempts - 1
