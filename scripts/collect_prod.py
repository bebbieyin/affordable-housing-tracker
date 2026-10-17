"""Trigger the deployed daily collector using the operator's Azure login."""

import os
import subprocess  # nosec B404
from http import HTTPStatus

import requests

from scripts.deploy import ROOT, output, run


def main() -> None:
    """Submit one production run without exposing its master key in CLI arguments."""
    os.environ.setdefault("AZURE_CONFIG_DIR", str(ROOT / ".azure" / "cli"))
    if subprocess.run(  # nosec B603, B607
        ["az", "account", "show"],  # noqa: S607 - installed Azure CLI
        capture_output=True,
        check=False,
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
    app_name = output(
        "gh",
        "variable",
        "get",
        "FUNCTION_APP_NAME",
        "--json",
        "value",
        "--jq",
        ".value",
    )
    api_url = output(
        "gh", "variable", "get", "API_URL", "--json", "value", "--jq", ".value"
    )
    master_key = output(
        "az",
        "functionapp",
        "keys",
        "list",
        "--subscription",
        subscription,
        "--resource-group",
        "rg-affordable-housing-prod",
        "--name",
        app_name,
        "--query",
        "masterKey",
        "--output",
        "tsv",
    )
    response = requests.post(
        api_url.rstrip("/").removesuffix("/api") + "/admin/functions/daily_collection",
        headers={"x-functions-key": master_key},
        json={},
        timeout=(5, 30),
        allow_redirects=False,
    )
    if response.status_code != HTTPStatus.ACCEPTED:
        message = f"Production collection trigger failed (HTTP {response.status_code})."
        raise SystemExit(message)
    print(  # noqa: T201 - CLI output
        "Production collection accepted. Check the operator Telegram report or "
        "Azure function logs for completion."
    )


if __name__ == "__main__":
    main()
