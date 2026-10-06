# Affordable Housing Tracker

Initial repository setup using the development workflow from `expense-claim-agent`.
Application code and deployment infrastructure have not been added yet.

## Development

Install Python 3.12–3.14, uv, just, Node.js 22, and pnpm 10.33.2.

```bash
just setup
just check
```

Add application code under `src/` and tests under `tests/`. The test command
reports an empty suite without failing until application tests are added.
Python dependencies are managed in `pyproject.toml` and locked in `uv.lock`.
Node tooling is managed in `package.json` and locked in `pnpm-lock.yaml`.

## CI and releases

GitHub Actions runs Ruff, Bandit, and Pytest on pushes and pull requests to
`main`. Commitlint checks pull request commits.

Use conventional commits: `feat`, `fix`, `chore`, `refactor`, `test`, or
`revert`. For example, `feat: add housing listing import` or
`fix: correct affordability calculation`.

Semantic Release runs on pushes to `main`. Features create minor releases;
fixes and reverts create patch releases. Breaking changes create major
releases. Chore, refactor, and test commits do not create releases.
Releases update `CHANGELOG.md` and the tooling version in `package.json`,
create a Git tag, and publish a GitHub release. No npm package is published.
The Python project version remains independent, matching the reference repo.

The release workflow uses the built-in GitHub token by default. If branch
protection blocks release commits, configure `GH_PAT_TOKEN` with repository
write access and allow that account to push release commits.

## ClickUp integration

Create task branches using the same format as the reference repo:

```text
CU-<task-id>_<description>
```

Use ClickUp's internal task ID from `https://app.clickup.com/t/<task-id>`.
When a pull request opens, updates, or reopens, the workflow sets the task to
`in review`. When it merges, the workflow sets the task to `complete`.
Closing without merging leaves the status unchanged. The workflow summary
includes a clickable task link. Branches without a task ID are skipped.

Add `CLICKUP_TOKEN` under GitHub **Settings → Secrets and variables → Actions**.
The token must have access to the tasks. Their ClickUp list must have the
`in review` and `complete` statuses, as in the reference repo.
Fork pull requests do not update ClickUp because repository secrets are unavailable.

## Deployment

The reference repo deploys its application manually with Docker and Terraform.
This repo currently has no application entry point or cloud infrastructure.
Add deployment once the application and hosting target are defined.
