"""Publish and read a durable dashboard snapshot without visitor SQL queries."""

import json
import os
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, suppress
from datetime import UTC, datetime

from azure.core.exceptions import ResourceExistsError
from azure.identity import ManagedIdentityCredential
from azure.storage.blob import ContainerClient, ContentSettings
from mssql_python import Connection

from database import connect_database
from listings import search_projects
from source_health import list_source_health

CONTAINER = "snapshots"
BLOB = "listings.json"


@contextmanager
def snapshot_container() -> Iterator[ContainerClient]:
    """Reuse Functions storage: managed identity in Azure, Azurite locally."""
    with ExitStack() as resources:
        account = os.environ.get("AzureWebJobsStorage__accountName")  # noqa: SIM112 - Functions setting
        if account:
            credential = resources.enter_context(
                ManagedIdentityCredential(client_id=os.environ["AZURE_CLIENT_ID"])
            )
            client = ContainerClient(
                f"https://{account}.blob.core.windows.net",
                CONTAINER,
                credential=credential,
                connection_timeout=5,
                read_timeout=10,
                retry_total=1,
            )
        else:
            client = ContainerClient.from_connection_string(
                os.environ.get("AzureWebJobsStorage", "UseDevelopmentStorage=true"),  # noqa: SIM112 - Functions setting
                CONTAINER,
                connection_timeout=5,
                read_timeout=10,
                retry_total=1,
            )
        yield resources.enter_context(client)


def publish_snapshot(connection: Connection) -> None:
    """Replace the blob only after all SQL reads and JSON encoding succeed."""
    payload = json.dumps(
        {
            "generated_at": datetime.now(UTC).isoformat(),
            "projects": search_projects(connection),
            "sources": list_source_health(connection),
        }
    )
    with snapshot_container() as container:
        if not os.environ.get("AzureWebJobsStorage__accountName"):  # noqa: SIM112 - Functions setting
            with suppress(ResourceExistsError):
                container.create_container()
        container.upload_blob(
            BLOB,
            payload,
            overwrite=True,
            content_settings=ContentSettings(content_type="application/json"),
        )


def read_snapshot() -> bytes:
    """Read the last published snapshot, including its original check times."""
    with snapshot_container() as container:
        return container.download_blob(BLOB).readall()


def main() -> None:
    """Seed or rebuild a snapshot from stored facts without scraping portals."""
    connection = connect_database()
    try:
        publish_snapshot(connection)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
