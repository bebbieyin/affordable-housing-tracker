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

# Run application tests; allow an empty suite during initial setup.
test:
    #!/usr/bin/env bash
    set -euo pipefail
    uv run --frozen --group test pytest || {
        result=$?
        if [ "$result" -eq 5 ]; then
            echo "No tests yet; add application tests under tests/."
        else
            exit "$result"
        fi
    }
