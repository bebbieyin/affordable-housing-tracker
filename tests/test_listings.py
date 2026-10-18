"""Verify database-side discovery filtering."""

from unittest.mock import MagicMock

from listings import search_projects


def test_search_projects_applies_combined_filters_to_open_records() -> None:
    """All filters combine in SQL while ambiguous and closed records stay out."""
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.return_value = []

    assert (
        search_projects(connection, scheme="pr1ma", area="Petaling", search="Shah Alam")
        == []
    )

    sql, parameters = cursor.execute.call_args.args
    assert "application_status = ?" in sql
    assert "retrieval_status = 'success'" in sql
    assert "scheme = ?" in sql
    assert "state LIKE ? OR district LIKE ? OR locality LIKE ?" in sql
    assert "name LIKE ? OR state LIKE ? OR district LIKE ? OR locality LIKE ?" in sql
    assert parameters == (
        "open",
        "pr1ma",
        "%Petaling%",
        "%Petaling%",
        "%Petaling%",
        "%Shah Alam%",
        "%Shah Alam%",
        "%Shah Alam%",
        "%Shah Alam%",
    )
