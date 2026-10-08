# Affordable Housing Tracker

Initial repository setup using the development workflow from `expense-claim-agent`.
A React frontend design prototype is available. Backend application code and
deployment infrastructure have not been added yet.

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

## Frontend design preview

The prototype uses React, TypeScript, and Vite under `frontend/`. After
`just setup`, run `just dev` and open the local URL printed by Vite
(normally http://127.0.0.1:5173). Use Node.js 22.18+ for the frontend test runner.

Try searching by project name or locality, combining scheme and state filters,
clearing filters, opening project details, switching to the map view, and reading
the scheme guide. Resize the browser to review the mobile layout.

All projects, prices, and application statuses are fictional design fixtures.
No government portals are fetched and no applications can be submitted. The
guide intentionally contains no unverified eligibility rules or application
links. Sample projects have no coordinates; the map view shows no markers and
keeps matching projects in the list. The interactive OpenStreetMap area map
follows the state filter; it does not place markers for unknown project locations.
Official guide sources will be added during Phase 1 implementation.

`just frontend-check` checks TypeScript, builds into `frontend/dist/`, and tests
search/filter behavior and missing prices. `just check` also includes these checks.
Rumah Watch uses one system font and CSS illustrations. The map loads from
OpenStreetMap and requires an internet connection.

## CI and releases

GitHub Actions runs Ruff, Bandit, and Pytest on pushes and pull requests to
`main`. Commitlint checks pull request commits.

Use conventional commits: `feat`, `fix`, `chore`, `ui`, `infra`, `refactor`, `test`, or
`revert`. For example, `feat: add housing listing import` or
`fix: correct affordability calculation`.

Semantic Release runs on pushes to `main`. Features create minor releases;
fixes and reverts create patch releases. Breaking changes create major
releases. Chore, ui, infra, refactor, and test commits do not create releases.
Releases update `CHANGELOG.md` and the tooling version in `package.json`,
create a Git tag, and publish a GitHub release. No npm package is published.
The Python project version remains independent, matching the reference repo.

The release workflow uses the built-in GitHub token by default. If branch
protection blocks release commits, configure `GH_PAT_TOKEN` with repository
write access and allow that account to push release commits.

## ClickUp integration

Commit linking requires ClickUp's native GitHub integration. In ClickUp's
**App Center → GitHub → Workspace**, connect GitHub, then open the integration's
**Settings**, add `bebbieyin/affordable-housing-tracker`, and link the repository
to the Space containing your tasks. A personal connection alone does not enable
task activity syncing. See the [official setup instructions](https://help.clickup.com/hc/en-us/articles/6305771568791-GitHub-integration).

Include `CU-<task-id>` in commit messages, for example
`feat: CU-<task-id> add housing listings`, and push the commits to GitHub.
The `CLICKUP_TOKEN` secret and workflow below only update task statuses;
they do not enable commit linking.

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
