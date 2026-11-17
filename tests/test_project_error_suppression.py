"""Check repeat-error suppression for links without a saved project."""

from unittest.mock import MagicMock

import pytest

from collectors.runner import alert_errors
from persistence import deprecated_projects

PROJECT_URL = "https://official.example/projects/broken"
PROJECT_ERROR = f"Project {PROJECT_URL}: HTTPError: 404"
OTHER_ERROR = "Catalogue https://official.example/projects: HTTPError: 503"


@pytest.mark.parametrize(
    ("errors", "expected"),
    [
        ([PROJECT_ERROR], {}),
        ([PROJECT_ERROR] * 2, {}),
        ([PROJECT_ERROR] * 3, {PROJECT_URL: True}),
        ([PROJECT_ERROR] * 4, {PROJECT_URL: False}),
        ([PROJECT_ERROR] * 3 + [None], {PROJECT_URL: True}),
        ([PROJECT_ERROR, None, PROJECT_ERROR, PROJECT_ERROR], {}),
        ([PROJECT_ERROR, OTHER_ERROR, PROJECT_ERROR, PROJECT_ERROR], {}),
        ([None, PROJECT_ERROR, PROJECT_ERROR, PROJECT_ERROR], {}),
        (
            [f"{OTHER_ERROR}\n{PROJECT_ERROR}"] * 4,
            {PROJECT_URL: False},
        ),
    ],
)
def test_never_observed_project_error_streak(
    errors: list[str | None], expected: dict[str, bool]
) -> None:
    """Count consecutive source runs by project URL, including a recovery reset."""
    connection = MagicMock()
    cursor = connection.cursor.return_value.__enter__.return_value
    cursor.fetchall.side_effect = [[], [(error,) for error in errors]]

    deprecated = deprecated_projects(connection, "rumah_selangorku")

    assert deprecated == expected
    assert cursor.execute.call_args.args[1] == (4, "rumah_selangorku")
    if expected == {PROJECT_URL: False}:
        assert alert_errors([PROJECT_ERROR, OTHER_ERROR], deprecated) == [OTHER_ERROR]
    elif expected == {PROJECT_URL: True}:
        assert alert_errors([PROJECT_ERROR], deprecated) == [
            f"Marked deprecated after 3 failed runs — {PROJECT_ERROR}"
        ]
    else:
        assert alert_errors([PROJECT_ERROR], deprecated) == [PROJECT_ERROR]
