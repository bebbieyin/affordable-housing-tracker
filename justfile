# Load local-only shell settings from the ignored repository-root .env file.
set dotenv-load := true

# Show available commands.
default:
    @just --list

# Install development dependencies.
setup:
    uv sync --frozen --all-groups
    pnpm install --frozen-lockfile

# Deploy infrastructure, pending SQL migrations, and the latest main application.
deploy:
    uv run --frozen python scripts/deploy.py

# Generate a Terraform plan on main; optionally allow one administrator IPv4.
infra-plan operator_ipv4="":
    gh workflow run terraform-deploy.yml --ref main -f operator_ipv4={{quote(operator_ipv4)}}

# Apply a reviewed Terraform plan using its GitHub Actions run ID.
infra-apply plan_run_id:
    #!/usr/bin/env bash
    set -euo pipefail
    plan_run_id={{quote(plan_run_id)}}
    revision=$(gh run view "$plan_run_id" --json headSha --jq .headSha)
    gh workflow run terraform-deploy.yml --ref main -f apply=true -f plan_run_id="$plan_run_id" -f confirm_revision="$revision"

# Run all quality checks.
check: lint security test frontend-check

# Open the frontend dashboard locally.
dev target:
    #!/usr/bin/env bash
    case {{quote(target)}} in
        ui) pnpm dev ;;
        *) echo "Unknown dev target: use 'just dev ui'." >&2; exit 1 ;;
    esac

# Run the standalone Functions API with the project's Python environment.
dev-api:
    uv run --frozen func start --script-root src

# Run local Azure Storage emulation without an Azure account.
dev-storage:
    pnpm exec azurite --location .azurite --silent

# Run storage emulation, the API, and the frontend together. Ctrl+C stops all three.
local-run:
    #!/usr/bin/env bash
    set -euo pipefail
    trap 'kill 0' EXIT
    just dev-storage &
    sleep 3
    just dev-api &
    just dev ui

# Check frontend types, production build, and filtering behavior.
frontend-check:
    pnpm build
    pnpm test:frontend

# Run Ruff lint and format checks.
lint:
    uv run --frozen --group lint ruff check .
    uv run --frozen --group lint ruff format --check .

# Run Bandit security checks.
security:
    uv run --frozen --group lint bandit -r src scripts tests -s B101

# Run application tests.
test:
    uv run --frozen --group test pytest

# Refresh stored listings from all four official portals with the current Git SHA.
collect:
    PYTHONPATH=src uv run --frozen python -m collectors "$(git rev-parse HEAD)"

# Trigger the deployed collector using your Azure login (does not wait for completion).
collect-prod:
    uv run --frozen python -m scripts.collect_prod

# Seed or rebuild the dashboard snapshot without collecting from portals.
snapshot-publish:
    PYTHONPATH=src uv run --frozen python -m snapshots

# Run integration tests against a dedicated local housing_test SQL database.
test-sql:
    test -n "$SQL_TEST_CONNECTION_STRING"
    uv run --frozen --group test pytest tests/test_persistence.py

# Apply version-controlled migrations with an administrator SQL connection.
db-migrate:
    uv run --frozen python -m src.database

# Check Terraform without accessing Azure or initializing remote state.
infra-check:
    terraform fmt -check -recursive infra
    terraform -chdir=infra init -backend=false -input=false -lockfile=readonly
    terraform -chdir=infra validate
    terraform -chdir=infra/bootstrap init -backend=false -input=false -lockfile=readonly
    terraform -chdir=infra/bootstrap validate
    terraform -chdir=infra test
    uvx --from checkov==3.3.27 checkov -d infra --framework terraform --compact
