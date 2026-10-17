"""Coordinate a production release through the existing GitHub workflows."""

# This interactive CLI intentionally prints progress and invokes installed tools.
# ruff: noqa: T201, S603, S607

import io
import ipaddress
import json
import os
import subprocess  # nosec B404
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TERRAFORM = "terraform-deploy.yml"
APPLICATION = "application-deploy.yml"


def output(*args: str) -> str:
    """Read a command result without invoking a shell."""
    return subprocess.check_output(args, cwd=ROOT, text=True).strip()  # nosec B603


def run(*args: str) -> None:
    """Run a command with visible progress and stop on failure."""
    subprocess.run(args, cwd=ROOT, check=True)  # nosec B603


def workflow(workflow_file: str, revision: str, **inputs: str) -> str:
    """Dispatch and wait for this exact run, never another user's release."""
    payload = json.dumps(
        {
            "ref": "main",
            "return_run_details": True,
            "inputs": {"confirm_revision": revision, **inputs},
        },
    )
    result = subprocess.check_output(  # nosec B603, B607
        [
            "gh",
            "api",
            "--method",
            "POST",
            f"repos/{{owner}}/{{repo}}/actions/workflows/{workflow_file}/dispatches",
            "--input",
            "-",
        ],
        input=payload,
        text=True,
        cwd=ROOT,
    )
    dispatched = json.loads(result)
    run_id = str(dispatched["workflow_run_id"])
    print(dispatched["html_url"], flush=True)
    run("gh", "run", "watch", run_id, "--exit-status")
    return run_id


def terraform_plan(
    revision: str, operator_ipv4: str = "", *, cleanup: bool = False
) -> str | None:
    """Review a saved plan, including temporary migration access."""
    plan_id = workflow(TERRAFORM, revision, operator_ipv4=operator_ipv4)
    with tempfile.TemporaryDirectory() as directory:
        run(
            "gh",
            "run",
            "download",
            plan_id,
            "--name",
            "terraform-plan",
            "--dir",
            directory,
        )
        plan = Path(directory)
        summary = json.loads((plan / "summary.json").read_text())
        if not summary["changes"]:
            print("Infrastructure is up to date.", flush=True)
            return None
        print((plan / "plan.txt").read_text(), flush=True)
        removal_only = summary["changes"] == [
            {
                "address": "azurerm_mssql_firewall_rule.operator[0]",
                "actions": ["delete"],
            },
        ]
        if (
            not (cleanup and removal_only)
            and input("Apply this Terraform plan? [y/N] ").strip().lower() != "y"
        ):
            message = "Deployment stopped; Terraform plan was not approved."
            raise SystemExit(message)
        return plan_id


def migrations_changed(revision: str) -> bool:
    """Compare migrations with the last successful application deployment."""
    previous = output(
        "gh",
        "run",
        "list",
        "--workflow",
        APPLICATION,
        "--branch",
        "main",
        "--status",
        "success",
        "--limit",
        "1",
        "--json",
        "headSha",
    )
    deployments = json.loads(previous)
    return not deployments or bool(
        output(
            "git",
            "diff",
            "--name-only",
            deployments[0]["headSha"],
            revision,
            "--",
            "src/migrations",
        ),
    )


def migrate(revision: str, sql_server: str) -> None:
    """Run migrations from the merged revision using the operator's Azure login."""
    archive = subprocess.check_output(  # nosec B603, B607
        ["git", "archive", revision, "src", "pyproject.toml", "uv.lock"],
        cwd=ROOT,
    )
    with tempfile.TemporaryDirectory() as directory:
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            source.extractall(directory, filter="data")
        environment = {
            **os.environ,
            "SQL_CONNECTION_STRING": (
                f"Server={sql_server};Database=housing;Encrypt=yes;"
                "TrustServerCertificate=no;Authentication=ActiveDirectoryDefault"
            ),
        }
        subprocess.run(  # nosec B603, B607
            ["uv", "run", "--frozen", "python", "-m", "src.database"],
            cwd=directory,
            env=environment,
            check=True,
        )


def main() -> None:
    """Release merged infrastructure, schema and application in order."""
    revision = output("gh", "api", "repos/{owner}/{repo}/commits/main", "--jq", ".sha")
    run("git", "fetch", "origin", "main")
    needs_migrations = migrations_changed(revision)
    operator_ipv4 = ""
    sql_server = ""
    if needs_migrations:
        os.environ.setdefault("AZURE_CONFIG_DIR", str(ROOT / ".azure" / "cli"))
        if subprocess.run(  # nosec B603, B607
            ["az", "account", "show"], capture_output=True, check=False
        ).returncode:
            run("az", "login")
        subscription = output(
            "gh",
            "variable",
            "get",
            "AZURE_SUBSCRIPTION_ID",
            "--json",
            "value",
            "--jq",
            ".value",
        )
        run("az", "account", "set", "--subscription", subscription)
        suffix = output(
            "gh",
            "variable",
            "get",
            "TF_NAME_SUFFIX",
            "--json",
            "value",
            "--jq",
            ".value",
        )
        sql_server = f"sql-aht-{suffix}.database.windows.net"
        operator_ipv4 = str(
            ipaddress.IPv4Address(
                output(
                    "curl",
                    "--fail",
                    "--silent",
                    "--show-error",
                    "--max-time",
                    "15",
                    "--ipv4",
                    "https://api.ipify.org",
                )
            )
        )
    print(f"Deploying main at {revision}", flush=True)
    plan_id = terraform_plan(revision, operator_ipv4)
    try:
        if plan_id:
            workflow(TERRAFORM, revision, apply="true", plan_run_id=plan_id)
        if needs_migrations:
            print(
                "Applying SQL migrations with your Azure administrator login.",
                flush=True,
            )
            migrate(revision, sql_server)
    finally:
        if operator_ipv4:
            print("Removing temporary SQL access.", flush=True)
            try:
                cleanup_id = terraform_plan(revision, cleanup=True)
                if cleanup_id:
                    workflow(TERRAFORM, revision, apply="true", plan_run_id=cleanup_id)
            except (Exception, SystemExit, KeyboardInterrupt):
                print(
                    "SQL access cleanup did not finish. Run just infra-plan and "
                    "apply its plan to remove temporary access before continuing.",
                    flush=True,
                )
                raise
    workflow(APPLICATION, revision)
    print("Deployment completed successfully.", flush=True)


if __name__ == "__main__":
    main()
