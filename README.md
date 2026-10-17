# Affordable Housing Tracker

Rumah Watch helps first-home buyers in Malaysia find affordable housing projects
that are open for application. It covers Rumah Selangorku (including Komersial
Mampu Milik), Residensi Wilayah (formerly RUMAWIP), PR1MA Central Region
(Selangor, Kuala Lumpur and Putrajaya), and Residensi Madani.

The dashboard provides search, housing scheme and area filtering, a map to pinpoint housing projects, and their details. Along with a guide on each of the housing scheme. Data comes from official portals, with links to apply there.
A Telegram channel announces new openings and update changes to the projects.


## Architecture

![Rumah Watch architecture overview: official housing sources, daily collection, Azure storage and APIs, dashboard and Telegram notifications](docs/architecture-overview.png)

| Part | What it does |
| --- | --- |
| Dashboard | Browse, search and filter projects, view maps and compare schemes. |
| HTTP API | Serves a saved Blob Storage snapshot to the dashboard without waking SQL. |
| Daily collectors | Check official portals daily and track project changes. |
| Database | Stores projects, history, collection results and alert records. |
| Telegram | Sends project alerts to one channel and run reports to the operator. |
| Hosting | Static Web Apps hosts the dashboard; one Function App runs the backend. |
| Access and storage | Managed identity and network rules secure access; Storage supports Functions. |
| Monitoring | Records logs, errors and SQL audits. |
| Deployment | GitHub Actions deploys the app; Terraform manages Azure resources. |

Only confirmed-open projects appear. Failed checks keep the last successful data.
Missing details stay unknown; projects without coordinates still appear in the list.

## Getting started

Install Python 3.12–3.14, uv, just, Node.js 22.18+, pnpm 10.33.2, and
[Azure Functions Core Tools v4](https://learn.microsoft.com/en-us/azure/azure-functions/functions-run-local).

```bash
just setup
cp src/local.settings.json.example src/local.settings.json
cp frontend/.env.example frontend/.env.local
```

Start a local SQL Server database. Set its `SQL_CONNECTION_STRING` in the
repository-root `.env` for CLI commands, and in `Values` in
`src/local.settings.json` for the API. Both files are ignored by Git.

Start `just local-run` in another terminal to run storage emulation, the API and
the frontend. Then initialize SQL and publish the first dashboard snapshot:

```bash
just db-migrate
just collect
```

Open http://127.0.0.1:5173; the API runs at http://localhost:7071/api.
Real listings require a database and a successful collection. Telegram settings
are optional locally.

## Basic commands

| Command | Purpose |
| --- | --- |
| `just` | List available commands |
| `just setup` | Install dependencies |
| `just local-run` | Start storage, API and frontend together; Ctrl+C stops all three |
| `just dev ui` | Start only the frontend |
| `just dev-api` | Start only the API |
| `just dev-storage` | Start only local storage emulation |
| `just collect` | Refresh listings from all four official portals |
| `just collect-prod` | Trigger production collection using your Azure login; returns without waiting for completion |
| `just snapshot-publish` | Rebuild the dashboard snapshot from SQL without scraping |
| `just db-migrate` | Apply database migrations using an administrator SQL connection |
| `just check` | Run backend and frontend quality checks |
| `just lint` | Check Python lint and formatting with Ruff |
| `just security` | Run Bandit security checks |
| `just test` | Run backend tests |
| `just frontend-check` | Check frontend types, build and tests |
| `just test-sql` | Run SQL integration tests against `housing_test` |
| `just infra-check` | Validate Terraform and policies without deploying |
| `just infra-plan [operator_ipv4]` | Generate a Terraform plan; optionally allow your IP for migrations |
| `just infra-apply <plan_run_id>` | Apply a reviewed Terraform plan through GitHub Actions |
| `just deploy` | Deploy Terraform, changed SQL migrations and the application from remote `main` |

SQL integration tests require `SQL_TEST_CONNECTION_STRING`. Deployment requires
Azure and GitHub configuration; see the [operations guide](docs/operations.md).

After merging changes into `main`, run `just deploy`. It waits for each workflow,
shows the Terraform plan for approval when resources change, applies changed SQL
migrations and removes temporary database access before deploying the app.
Migrations use your Azure SQL administrator login; the command opens Azure login
if needed. Keep the terminal open until it finishes.

## Repository layout

```text
frontend/           React dashboard and scheme guide
src/
  function_app.py    HTTP API and daily collection timer
  collectors/       Official portal fetching and parsing
  migrations/       Versioned SQL schema changes
  persistence.py    Project storage and change history
tests/              Backend tests and saved portal fixtures
infra/              Terraform infrastructure and bootstrap
.github/workflows/  CI, releases and deployment workflows
postman/            Telegram API simulation for local testing
docs/               Operations guide and official source notes
justfile            Development and deployment commands
```

For detailed setup, API endpoints, Telegram configuration, migrations, releases
and Azure deployment, see the [operations guide](docs/operations.md).
Official portal evidence and parsing rules live in [source notes](docs/sources/).

## Services used

| Service | Purpose |
| --- | --- |
| Azure Static Web Apps Free | Hosts the dashboard. |
| Azure Functions Flex Consumption | Runs the API, daily collectors and Telegram delivery. |
| Azure SQL Database | Stores projects, history and alert records. |
| Azure Storage | Stores the dashboard snapshot, Functions files, runtime state and Terraform state. |
| Application Insights + Log Analytics | Records logs, errors and SQL audits. |
| Azure Virtual Network + Network Security Group | Controls backend network access. |
| Azure managed identities | Authenticates Functions and GitHub Actions. |
| Azure Resource Groups | Organizes Azure resources. |
| Official housing portals | Provides project facts and application links. |
| Telegram Bot API | Sends project alerts and operator reports. |
| GitHub + GitHub Actions | Hosts the code, runs checks and deploys the app. |
| OpenFreeMap | Supplies dashboard map tiles and styles. |
| Google Maps | Shows project maps and location links. |

Azure resources are defined in [application Terraform](infra/main.tf) and
[bootstrap Terraform](infra/bootstrap/main.tf).
