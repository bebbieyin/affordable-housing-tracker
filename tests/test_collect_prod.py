"""Check manual production triggers without invoking the real collector."""

import os
from http import HTTPStatus
from unittest.mock import Mock

import pytest

from scripts import collect_prod


@pytest.fixture
def cli(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Supply nonproduction CLI outputs while keeping the HTTP call testable."""
    commands = Mock(
        side_effect=[
            "test-subscription",
            "test-app",
            "https://test-app.azurewebsites.net/api/",
            "test-master-key",
        ]
    )
    monkeypatch.setattr(collect_prod, "output", commands)
    monkeypatch.setattr(collect_prod, "run", Mock())
    monkeypatch.setattr(
        collect_prod.subprocess, "run", Mock(return_value=Mock(returncode=0))
    )
    return commands


@pytest.mark.parametrize("status", [HTTPStatus.ACCEPTED, HTTPStatus.FORBIDDEN])
def test_trigger_reports_acceptance_without_exposing_key(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cli: Mock,
    status: HTTPStatus,
) -> None:
    """Only 202 is accepted; the key is neither printed nor passed as a CLI arg."""
    post = Mock(return_value=Mock(status_code=status))
    monkeypatch.setattr(collect_prod.requests, "post", post)

    if status == HTTPStatus.ACCEPTED:
        collect_prod.main()
    else:
        with pytest.raises(SystemExit, match="HTTP 403"):
            collect_prod.main()
    printed = capsys.readouterr().out
    assert ("accepted" in printed) == (status == HTTPStatus.ACCEPTED)

    post.assert_called_once_with(
        "https://test-app.azurewebsites.net/admin/functions/daily_collection",
        headers={"x-functions-key": "test-master-key"},
        json={},
        timeout=(5, 30),
        allow_redirects=False,
    )
    key_command = cli.call_args.args
    assert "test-subscription" in key_command
    assert "test-app" in key_command
    assert "test-master-key" not in str(cli.call_args_list)
    assert "test-master-key" not in printed


def test_missing_azure_session_opens_login(
    monkeypatch: pytest.MonkeyPatch, cli: Mock
) -> None:
    """The command reuses deployment's interactive Azure login behavior."""
    monkeypatch.setattr(
        collect_prod.subprocess, "run", Mock(return_value=Mock(returncode=1))
    )
    monkeypatch.setattr(
        collect_prod.requests,
        "post",
        Mock(return_value=Mock(status_code=HTTPStatus.ACCEPTED)),
    )
    collect_prod.main()
    collect_prod.run.assert_called_once_with("az", "login")
    assert cli.called


@pytest.mark.skipif(
    not os.environ.get("COLLECT_PROD_TEST_API_URL"),
    reason="Requires the local Postman collection simulation",
)
def test_trigger_over_http(cli: Mock) -> None:
    """Exercise the real Requests client against the documented Azure contract."""
    cli.side_effect = [
        "test-subscription",
        "test-app",
        os.environ["COLLECT_PROD_TEST_API_URL"],
        "test-master-key",
    ]
    collect_prod.main()
