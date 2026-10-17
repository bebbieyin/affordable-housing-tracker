"""Backend SQL connections and version-controlled schema migrations."""

import hashlib
import logging
import os
import re
import time
from pathlib import Path

from mssql_python import Connection, Error, connect

MIGRATIONS = Path(__file__).with_name("migrations")
SQL_RESUME_RETRIES = 6
logger = logging.getLogger(__name__)


def connect_database() -> Connection:
    """Use environment configuration locally and managed identity on Azure."""
    connection_string = os.environ.get("SQL_CONNECTION_STRING")
    if connection_string is None:
        connection_string = (
            f"Server={os.environ['SQL_SERVER']};"
            f"Database={os.environ['SQL_DATABASE']};"
            "Encrypt=yes;TrustServerCertificate=no;"
            "Authentication=ActiveDirectoryMSI;"
            f"UID={os.environ['AZURE_CLIENT_ID']};"
        )
    attempt = 0
    while True:
        logger.info("Opening SQL connection")
        try:
            connection = connect(connection_string, timeout=15)
        except Error as error:
            # Azure SQL rejects the first connection while an auto-paused DB resumes.
            if attempt == SQL_RESUME_RETRIES or not re.search(
                r"\b40613\b", error.ddbc_error
            ):
                raise
            attempt += 1
            logger.info("SQL database is resuming; retrying in 10 seconds")
            time.sleep(10)
        else:
            logger.info("SQL connection established")
            return connection


def apply_migrations(connection: Connection) -> None:
    """Apply new SQL files transactionally; reject edits to applied migrations."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("""
                IF OBJECT_ID('dbo.schema_migrations', 'U') IS NULL
                    CREATE TABLE dbo.schema_migrations (
                        name varchar(255) NOT NULL PRIMARY KEY,
                        checksum char(64) NOT NULL,
                        applied_at datetime2(6) NOT NULL DEFAULT SYSUTCDATETIME()
                    )
            """)
            cursor.execute("SELECT name, checksum FROM dbo.schema_migrations")
            applied = dict(cursor.fetchall())
            for path in sorted(MIGRATIONS.glob("*.sql")):
                sql = path.read_text()
                checksum = hashlib.sha256(sql.encode()).hexdigest()
                if path.name in applied:
                    if applied[path.name] != checksum:
                        message = f"Applied migration changed: {path.name}"
                        raise ValueError(message)  # noqa: TRY301 - rollback the transaction
                    continue
                cursor.execute(sql)
                cursor.execute(
                    "INSERT dbo.schema_migrations (name, checksum) VALUES (?, ?)",
                    (path.name, checksum),
                )
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def main() -> None:
    """Run migrations using the configured administrator connection."""
    connection = connect_database()
    try:
        apply_migrations(connection)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
