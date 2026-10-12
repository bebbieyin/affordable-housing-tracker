# Affordable Housing Tracker

A React frontend design prototype and a standalone Python Azure Functions app.
The backend currently exposes a health endpoint only. Collectors, database
integration, and deployment infrastructure have not been added yet.

## Development

Install Python 3.12–3.14, uv, just, Node.js 22, and pnpm 10.33.2.
For the backend, also install
[Azure Functions Core Tools v4](https://learn.microsoft.com/en-us/azure/azure-functions/functions-run-local).
On macOS:

```bash
brew tap azure/functions
brew install azure-functions-core-tools@4
```

```bash
just setup
just check
```

Add backend application code under `src/` and tests under `tests/`.
Python dependencies are managed in `pyproject.toml` and locked in `uv.lock`.
Node tooling is managed in `package.json` and locked in `pnpm-lock.yaml`.

## Backend local development

Copy the secret-free settings example once:

```bash
cp src/local.settings.json.example src/local.settings.json
```

Start each process in a separate terminal, with storage running before the API:

```bash
just dev-storage # Azurite, installed by just setup
just dev-api     # Functions on localhost:7071
just dev         # Frontend on 127.0.0.1:5173
```

Check the backend with:

```bash
curl --fail http://localhost:7071/api/health
```

The response is `{"status": "ok"}`. The Functions app uses the Python v2
decorator model in `src/function_app.py`. Keep future collectors in separate
modules; HTTP handlers will serve stored results rather than scrape portals.
`just dev-api` uses the uv-managed Python environment. Local CORS allows the
frontend at `http://127.0.0.1:5173` and `http://localhost:5173`.
The frontend still uses fictional fixtures; it does not fetch backend listings.

`src/local.settings.json` and Azurite's `.azurite/` data are ignored by Git.
The example uses Azurite's public development connection setting; no Azure
account or production credentials are needed. The Functions host uses this
local storage even though the scaffold only exposes an HTTP endpoint.

Python dependencies are maintained in `pyproject.toml` and `uv.lock`. After
changing runtime dependencies, regenerate the Functions requirements file:

```bash
uv export --frozen --no-dev --no-hashes --no-emit-project --output-file src/requirements.txt
```

`just check` runs backend lint, security checks, and health endpoint/trigger
tests, followed by frontend type, build, and filter checks. CI runs the same
checks on pull requests and pushes to `main`.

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

No production resources are provisioned by this scaffold. The intended targets
are Azure Static Web Apps Free for the frontend and a standalone Azure Functions
Flex Consumption app for the backend, with Azure SQL for stored listings.
The frontend will call the Functions HTTPS endpoint directly, with CORS for the
frontend origin. Infrastructure and deployment are separate follow-up work.
