"""Verify release ordering and cleanup without deploying Azure resources."""

import io
import json
import tarfile
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts import deploy

REVISION = "a" * 40
RULE = {"address": "azurerm_mssql_firewall_rule.operator[0]", "actions": ["delete"]}


@pytest.mark.parametrize("cleanup", [False, True])
@pytest.mark.parametrize(
    "changes", [[], [RULE], [{"address": "database", "actions": ["update"]}]]
)
def test_plan_review(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    *,
    cleanup: bool,
    changes: list[dict],
) -> None:
    """Only unchanged plans and exact temporary-rule cleanup skip review."""
    (tmp_path / "summary.json").write_text(json.dumps({"changes": changes}))
    (tmp_path / "plan.txt").write_text("Terraform plan")
    directory = Mock()
    directory.__enter__ = Mock(return_value=str(tmp_path))
    directory.__exit__ = Mock(return_value=False)
    monkeypatch.setattr(
        deploy.tempfile, "TemporaryDirectory", Mock(return_value=directory)
    )
    workflow = Mock(return_value="123")
    monkeypatch.setattr(deploy, "workflow", workflow)
    monkeypatch.setattr(deploy, "run", Mock())
    approval = Mock(return_value="y")
    monkeypatch.setattr("builtins.input", approval)
    assert deploy.terraform_plan(REVISION, cleanup=cleanup) == (
        "123" if changes else None
    )
    assert approval.call_count == int(
        bool(changes) and not (cleanup and changes == [RULE])
    )
    workflow.assert_called_once_with(deploy.TERRAFORM, REVISION, operator_ipv4="")


def test_declined_plan_stops_release(monkeypatch: pytest.MonkeyPatch) -> None:
    """Declining the plan cannot apply infrastructure or deploy the app."""
    monkeypatch.setattr(deploy, "output", Mock(return_value=REVISION))
    monkeypatch.setattr(deploy, "run", Mock())
    monkeypatch.setattr(deploy, "migrations_changed", Mock(return_value=False))
    monkeypatch.setattr(
        deploy, "terraform_plan", Mock(side_effect=SystemExit("Declined"))
    )
    workflow = Mock()
    monkeypatch.setattr(deploy, "workflow", workflow)
    with pytest.raises(SystemExit, match="Declined"):
        deploy.main()
    workflow.assert_not_called()


@pytest.mark.parametrize("failure", [None, "apply", "migration", "cleanup"])
def test_migration_release_order_and_cleanup(
    monkeypatch: pytest.MonkeyPatch,
    failure: str | None,
) -> None:
    """Failed migration/apply still removes SQL access and prevents app rollout."""
    outputs = Mock(side_effect=[REVISION, "subscription", "yin001", "203.0.113.10"])
    monkeypatch.setattr(deploy, "output", outputs)
    monkeypatch.setattr(deploy, "run", Mock())
    monkeypatch.setattr(deploy.subprocess, "run", Mock(return_value=Mock(returncode=0)))
    monkeypatch.setattr(deploy, "migrations_changed", Mock(return_value=True))
    plan = Mock(side_effect=["plan", "cleanup"])
    monkeypatch.setattr(deploy, "terraform_plan", plan)
    events = Mock()
    workflow = Mock()
    migration = Mock()
    events.attach_mock(workflow, "workflow")
    events.attach_mock(migration, "migration")
    monkeypatch.setattr(deploy, "workflow", workflow)
    monkeypatch.setattr(deploy, "migrate", migration)
    error = deploy.subprocess.CalledProcessError(1, "test")
    if failure == "apply":
        workflow.side_effect = [error, "cleanup-run"]
    elif failure == "cleanup":
        workflow.side_effect = ["apply-run", error]
    elif failure == "migration":
        migration.side_effect = error
    if failure:
        with pytest.raises(deploy.subprocess.CalledProcessError):
            deploy.main()
    else:
        deploy.main()
    assert plan.call_args_list == [
        ((REVISION, "203.0.113.10"), {}),
        ((REVISION,), {"cleanup": True}),
    ]
    expected = [
        (
            "workflow",
            (deploy.TERRAFORM, REVISION),
            {"apply": "true", "plan_run_id": "plan"},
        ),
    ]
    if failure != "apply":
        expected.append(
            ("migration", (REVISION, "sql-aht-yin001.database.windows.net"), {})
        )
    expected.append(
        (
            "workflow",
            (deploy.TERRAFORM, REVISION),
            {"apply": "true", "plan_run_id": "cleanup"},
        ),
    )
    if not failure:
        expected.append(("workflow", (deploy.APPLICATION, REVISION), {}))
    assert events.mock_calls == expected


def test_application_only_release(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unchanged migrations need no Azure administrator login or SQL access."""
    monkeypatch.setattr(deploy, "output", Mock(return_value=REVISION))
    monkeypatch.setattr(deploy, "run", Mock())
    monkeypatch.setattr(deploy, "migrations_changed", Mock(return_value=False))
    plan = Mock(return_value=None)
    monkeypatch.setattr(deploy, "terraform_plan", plan)
    migration = Mock()
    monkeypatch.setattr(deploy, "migrate", migration)
    workflow = Mock()
    monkeypatch.setattr(deploy, "workflow", workflow)
    deploy.main()
    plan.assert_called_once_with(REVISION, "")
    migration.assert_not_called()
    workflow.assert_called_once_with(deploy.APPLICATION, REVISION)


@pytest.mark.parametrize(
    ("previous", "changed"),
    [
        ("[]", ""),
        ('[{"headSha":"old"}]', ""),
        ('[{"headSha":"old"}]', "src/migrations/008.sql"),
    ],
)
def test_migration_detection(
    monkeypatch: pytest.MonkeyPatch,
    previous: str,
    changed: str,
) -> None:
    """First releases and changed migration files run the idempotent migrator."""
    monkeypatch.setattr(deploy, "output", Mock(side_effect=[previous, changed]))
    assert deploy.migrations_changed(REVISION) is (previous == "[]" or bool(changed))


def test_dispatch_tracks_exact_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the dispatch response, with revision approval, rather than latest run."""
    command = Mock(
        return_value=json.dumps({"workflow_run_id": 123, "html_url": "test"})
    )
    monkeypatch.setattr(deploy.subprocess, "check_output", command)
    run = Mock()
    monkeypatch.setattr(deploy, "run", run)
    assert deploy.workflow(deploy.TERRAFORM, REVISION, apply="true") == "123"
    payload = json.loads(command.call_args.kwargs["input"])
    assert payload == {
        "ref": "main",
        "return_run_details": True,
        "inputs": {"confirm_revision": REVISION, "apply": "true"},
    }
    run.assert_called_once_with("gh", "run", "watch", "123", "--exit-status")


def test_migrations_use_merged_code_and_production_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local edits and development SQL settings cannot reach production migration."""
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as source:
        entry = tarfile.TarInfo("pyproject.toml")
        source.addfile(entry)
    checkout = Mock(return_value=archive.getvalue())
    monkeypatch.setattr(deploy.subprocess, "check_output", checkout)
    execution = Mock()
    monkeypatch.setattr(deploy.subprocess, "run", execution)
    monkeypatch.setenv("SQL_CONNECTION_STRING", "local-development")
    deploy.migrate(REVISION, "production.database.windows.net")
    checkout.assert_called_once_with(
        ["git", "archive", REVISION, "src", "pyproject.toml", "uv.lock"],
        cwd=deploy.ROOT,
    )
    assert execution.call_args.kwargs["env"]["SQL_CONNECTION_STRING"] == (
        "Server=production.database.windows.net;Database=housing;Encrypt=yes;"
        "TrustServerCertificate=no;Authentication=ActiveDirectoryDefault"
    )
