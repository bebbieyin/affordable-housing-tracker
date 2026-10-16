"""Check SQL connection configuration without contacting a database."""

from unittest.mock import Mock

import pytest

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
