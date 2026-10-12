# Show available commands.
default:
    @just --list

# Install development dependencies.
setup:
    uv sync --frozen --all-groups
    pnpm install --frozen-lockfile

# Run all quality checks.
check: lint security test frontend-check

# Open the frontend design preview locally.
dev:
    pnpm dev

# Run the standalone Functions API with the project's Python environment.
dev-api:
    uv run --frozen func start --script-root src

# Run local Azure Storage emulation without an Azure account.
dev-storage:
    pnpm exec azurite --location .azurite --silent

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
    uv run --frozen --group lint bandit -r src tests -s B101

# Run application tests.
test:
    uv run --frozen --group test pytest
