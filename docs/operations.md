# Development and operations guide

Detailed setup, collection, testing and deployment instructions for
[Affordable Housing Tracker](../README.md). Commands run from the repository root.

## Development

Install Python 3.12–3.14, uv, just, Node.js 22.18+, and pnpm 10.33.2.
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

Backend code lives under `src/` and tests under `tests/`. Python dependencies are
in `pyproject.toml` / `uv.lock`; Node tooling in `package.json` / `pnpm-lock.yaml`.
After changing Python runtime dependencies, regenerate the Functions requirements:

```bash
uv export --frozen --no-dev --no-hashes --no-emit-project --output-file src/requirements.txt
```

`just check` runs backend lint, security checks and tests, then frontend type,
build and filter checks. SQL integration tests skip locally unless configured
(see [SQL integration tests](#sql-integration-tests)).

## Local run

Copy the secret-free settings examples once:

```bash
cp src/local.settings.json.example src/local.settings.json
cp frontend/.env.example frontend/.env.local
```

Real listings need a SQL database with migrations applied and at least one
collection. For local SQL Server, start its Docker container and set
`Values.SQL_CONNECTION_STRING` in the ignored `src/local.settings.json`; the
Functions host reads it automatically. Migration and collector commands read the
shell environment instead, so also export `SQL_CONNECTION_STRING` there.

Telegram settings are optional locally; see
[Telegram settings](#telegram-settings). Missing settings disable that destination
without stopping collection.

Start each process in a separate terminal, with SQL and storage running first:

```bash
just dev-storage # Azurite, installed by just setup
just dev-api     # Functions on localhost:7071
just dev ui      # Frontend on 127.0.0.1:5173
```

Or start all three with `just local-run`; Ctrl+C stops them together. Starting
only `just dev ui` shows an unavailable-listings error, because Vite does not start
the API or database.

Check the backend:

```bash
curl --fail http://localhost:7071/api/health
```

It returns `{"status": "ok"}`. Local CORS allows `http://127.0.0.1:5173` and
`http://localhost:5173`. Azurite uses its public development connection setting,
so no Azure account is needed; the Functions host needs it for the timer trigger,
which local settings disable. `src/local.settings.json` and `.azurite/` are
ignored by Git.

`VITE_API_URL` in `frontend/.env.local` defaults to `http://localhost:7071/api`.
For a published build, set it to the Functions HTTPS base URL including `/api`.
This URL is public; never put SQL credentials, Function keys or Telegram tokens in
`VITE_*` variables.

## HTTP API

The API in `src/function_app.py` (Python v2 decorator model) never runs collectors.
The dashboard uses `GET /api/snapshot`, which reads a private Blob Storage file
without connecting to SQL. The other data endpoints still read SQL; a database
outage returns 503, not an empty list.
SQL connection error 40613 (database resuming) is retried up to six times, ten
seconds apart, with a 15-second timeout per attempt. A failed dashboard refresh
keeps previously loaded listings visible.

| Endpoint | Returns |
| --- | --- |
| `GET /api/health` | Liveness; the `X-Commit-SHA` header reports the deployed commit |
| `GET /api/snapshot` | `{generated_at, projects, sources}`; confirmed-open projects with successful retrievals and source outcomes from the last publication; no SQL access |
| `GET /api/projects` | Confirmed-open projects with `retrieval_status = 'success'`. Optional `scheme`, `area` (state, district or locality) and `search` (name or area) combine |
| `GET /api/projects/{project_id}` | One stored project, whatever its status; 404 if unknown |
| `GET /api/projects/{project_id}/history` | Stored changes in observation order; 404 if unknown |
| `GET /api/filters` | Distinct schemes and area values from visible projects |
| `GET /api/sources` | Latest collection run per source |

### Dashboard snapshot

After collection persists its results, it replaces `snapshots/listings.json` in
the existing Functions storage account. The container stays private and uses the
existing Functions managed identity and network rules. No additional storage
account or cache service is provisioned. Blob storage and read/write operations
have usage charges; Functions and transfer charges still apply as applicable.

Each collection records a separate `projects.retrieval_status`. Successful
observations set it to `success`. Unobserved projects are `missing` after a
complete successful source run, or `error` after a partial or failed source run.
Their official application status, facts, history and `last_seen` stay intact.
Only open projects with successful retrievals appear in the list, map and filters;
the next successful observation restores visibility if the project is still open.
Restoring visibility alone does not send another opening alert.

A project that stays `error` for three source runs in a row becomes `deprecated`.
The developer summary names its error once on that run, then leaves it out; the
run row in SQL still keeps the full error text and `partial` status. Deprecated
projects stay hidden. The next successful observation sets them back to `success`
as the same project, and a complete run that no longer lists them sets `missing`.
Links that have never produced a successful observation also stop repeating in
developer alerts after three consecutive source runs with that project error.
Their failure streak comes from saved collection errors; no project facts are
invented. Collection logs continue recording the errors, and collectors keep
retrying the links so they can recover.

Collections publish the filtered listings even when every source fails, so
unverified projects are hidden in the website snapshot too. Failed SQL reads or
uploads do not delete the previous blob. Publication failures are logged and included in the operator's
run report; project alert delivery still proceeds.

`generated_at` is the publication time, not a successful check time for every
listing. Project `last_seen` values remain the source of truth. The dashboard warns
about incomplete source checks and snapshots older than 36 hours. Successful HTTP
responses allow 60 seconds of browser caching, so a new publication may take up
to one extra minute to appear. A missing snapshot or storage failure returns a
noncached 503 without falling back to SQL or showing an empty result.

For local development, start `just dev-storage` before `just collect`. Snapshot
commands use Azurite by default, or the shell's `AzureWebJobsStorage` connection
string when supplied. If SQL already has listings, `just snapshot-publish` seeds
or rebuilds the local snapshot without scraping any portal.

Deploy Terraform before the application so the private container exists. The
first collection after deployment seeds the production snapshot; until then the
snapshot endpoint returns 503. To seed immediately, run the existing
`daily_collection` function once with `just collect-prod`, rather than waiting
for the next scheduled 09:00 MYT collection. Later application deployments
retain the blob. Existing SQL-backed API consumers are unaffected.

The optional storage integration test runs against a dedicated Azurite instance:
set `SNAPSHOT_TEST_CONNECTION_STRING`, then run
`uv run --frozen --group test pytest tests/test_snapshots.py`.

Each project's `last_seen` is its last successful observation. Calculate
observation age from it, not from the source's latest run, which may have failed.

`/api/sources` returns `source`, `run_id`, `started_at`, `finished_at`, `status`
(`success`, `partial` or `failed`), `observed_count` and `commit_sha`, with UTC
ISO 8601 times. Before the first collection it returns `[]`. Raw error details
stay in `dbo.collection_runs` and are not exposed publicly.

## Frontend dashboard

The dashboard uses React, TypeScript and Vite under `frontend/`. Run `just dev ui`
and open the printed URL (normally http://127.0.0.1:5173). Try searching,
combining scheme and state filters, opening details, switching to the map view
and reading the scheme guide. Resize the browser to review the mobile layout.

- Only confirmed-open projects appear. Missing values stay unknown. Check times
  show in Malaysian time.
- Details link to the official application URL when provided, otherwise the
  official project page.
- The map view pins each matching project with official coordinates, using free
  [OpenFreeMap](https://openfreemap.org) tiles through MapLibre GL JS (no API key,
  no uptime guarantee). The list and map share the same filters, so projects
  without coordinates stay listed.
- Details with coordinates embed a keyless Google map and an "Open in Google Maps"
  link (`/maps/search/?api=1&query=lat,lng`); others say the location is
  unavailable. Both maps need an internet connection.
- The scheme guide compares all included schemes from dated official sources; see
  [scheme guide source notes](sources/scheme_guide.md).

`just frontend-check` checks TypeScript, builds into `frontend/dist/` and tests
search/filter behaviour and missing prices. `just check` includes it.

## Collectors

`src/collectors/` keeps fetching, portal-specific parsing, normalization and run
recording separate from HTTP handlers. Requests is the HTTP client; BeautifulSoup
uses Python's built-in HTML parser.

- `http.py`: identifiable session, robots policy loaded once per portal,
  connect/read timeouts and at least one second between pages (longer if robots
  asks). A missing robots file (404) permits public fetching. An inaccessible
  policy, redirect, 401/403 or 429 stops that source. The two JWP sites
  (Residensi Wilayah and Madani) send an incomplete certificate chain, so only
  they also trust the stored DigiCert intermediate
  `digicert_global_g2_tls_rsa_sha256_2020_ca1.pem`; certificates are still fully
  verified. If their certificate is renewed under a different intermediate, add
  that one instead.
- `normalization.py`: builds `ProjectObservation`, cleans whitespace, keeps
  missing values unknown, converts times to UTC and matches SQL precision.
  Explicit official status wins; otherwise a complete application-date window
  decides, using Malaysian calendar days. Being listed never means open.
- `runner.py`: runs each source, records a separate success/partial/failed run
  with the code SHA, and sends the operator a run report. A failed portal does
  not stop the others; database failures propagate instead of being recorded as
  portal failures.
- `__main__.py`: `collect_all` runs all four sources, then delivers pending
  Telegram alerts.
- `jwp.py`: catalogue, detail and collection logic shared by the two JWP portals.

| Scheme | Module | Offline tests | Source notes |
| --- | --- | --- | --- |
| Rumah Selangorku and Komersial Mampu Milik | `rumah_selangorku` | `tests/test_rumah_selangorku.py` | [notes](sources/rumah_selangorku.md) |
| Residensi Wilayah / RUMAWIP | `rumawip` (via `jwp.py`) | `tests/test_rumawip.py` | [notes](sources/rumawip.md) |
| PR1MA Central Region | `pr1ma` | `tests/test_pr1ma.py` | [notes](sources/pr1ma.md) |
| Residensi Madani | `residensi_madani` (via `jwp.py`) | `tests/test_residensi_madani.py` | [notes](sources/residensi_madani.md) |

Each source note records the official URLs, access terms, what each status label
means, and dated evidence. Saved, sanitized portal pages live in
`tests/fixtures/<source>/`, with metadata recording each URL, capture time and
what was removed. Normal tests never use the network.

### Running collection

Run from a clean checkout so the recorded SHA identifies the collector code:

```bash
just collect
```

To trigger the deployed production collector from your terminal:

```bash
just collect-prod
```

Requires authenticated GitHub CLI (`gh auth login`) and Azure CLI. It uses the
same `.azure/cli` login profile as `just deploy`, opening `az login` if necessary.
Your Azure identity needs permission to read the Function App's host keys. The
app name, API URL, and subscription come from the existing GitHub repository
variables. The master key stays in memory and is sent only as an HTTPS header.
The command runs deployed code, not your local checkout, and sends one request
without retries. “Accepted” means the run was submitted; check the operator's
Telegram summary or Azure function logs to confirm completion. It also refreshes
the dashboard snapshot once the snapshot changes are deployed. The normal
09:00 MYT schedule is unchanged.

To test the trigger locally without calling production, start
`postman simulation run postman/simulations/collection.sim.yaml --port 4901`
in another terminal, then run
`COLLECT_PROD_TEST_API_URL=http://127.0.0.1:4901/functions/api uv run --frozen --group test pytest tests/test_collect_prod.py`.
This uses the saved mock of Azure's documented trigger contract and fake CLI
outputs; it does not verify your live Azure permissions.

This runs all four sources in turn, prints a stored run ID per source and then
delivers pending alerts. To run one source:

```bash
PYTHONPATH=src uv run --frozen python -m collectors.<module> "$(git rev-parse HEAD)"
```

Inspect `collection_runs`, or `curl --fail http://localhost:7071/api/sources`,
for each outcome. Repeating a collection is safe: stored identities prevent
duplicates and unchanged observations add no history.

In Azure, `daily_collection` runs at 09:00 MYT (`0 0 1 * * *` UTC) with startup
execution disabled. No `TZ` or `WEBSITE_TIME_ZONE` is needed on Linux Flex
Consumption. Failed timer invocations retry three times, 30 seconds apart, so a
resuming SQL database does not lose the day's collection.

## Project fields

Besides name, scheme, area, status, prices, application dates and coordinates,
collectors store these optional fields. Each is `null` unless the official
project detail states it, and changes are kept in project history.

| Field | Rumah Selangorku / KMM | Residensi Wilayah / Madani | PR1MA Central |
| --- | --- | --- | --- |
| `developer_name` | **MAKLUMAT PEMAJU** heading | **Pemaju** field | Not published |
| `tenure` | **Jenis Pajakan Projek** field | Free text, e.g. `Status Hartanah : Leasehold` | Project description, e.g. "a freehold status" |
| `size_min_sqft` / `size_max_sqft` | Not published | **Luas** column of **Pilihan Kediaman** (`kps`) | Floor plans in Key facts |
| `units_total` | **Jumlah Unit** tile | **Bilangan Unit Dibuka** | Whole project, e.g. "Apartment 650 Units" |
| `units_available` | **Tersedia** tile | Not published | Not published |
| `expected_completion` | Not published | **Tarikh Dijangka Siap** | Not read (free text only) |

Rules:

- Developer names are never taken from brands or handover contacts.
- Tenure is `freehold` or `leasehold`. Only "freehold", "pegangan bebas" and
  "leasehold" count; a page stating neither or both stays `null`. "Pajakan" alone
  is not evidence, because Selangor's label uses it for freehold too. Lease
  periods, temporary titles and loan tenure are ignored. Madani pages currently
  state no tenure.
- A unit total is never shown as availability.
- `expected_completion` is not an application deadline and never sets status.
  It accepts `2032-04-30`, `30-06-2030` or `31/01/2026` (day first);
  `Tiada Maklumat` stays unknown. Any other format fails that project's check,
  so the run is partial and the project keeps its last saved values.
- PR1MA brochure PDFs and page-wide summaries are not read.

A [developer coverage snapshot from 15 October 2026](sources/developer_coverage.md)
lists projects whose developer could not be found.

## Database and observation persistence

`src/migrations/` holds numbered Azure SQL / SQL Server migrations.
`just db-migrate` applies new files in one transaction and records their names,
SHA-256 checksums and UTC times in `schema_migrations`. Applied files are
immutable; add a new migration instead of changing one. Run one migration process
at a time. **After pulling new migrations, run `just db-migrate`, then
`just collect` to fill new fields.**

Main tables:

- `projects`: stable source identity, official links, scheme, area, status,
  optional official facts, and first/last observation.
- `project_history`: previous and current values when a project changes.
- `collection_runs`: source, times, outcome, observation count, error and commit SHA.
- `notification_baselines` and `project_notifications`: alert baselines and
  delivery state.

`src/persistence.py` stores normalized `ProjectObservation` values. Identity is
the source plus official project ID, or a SHA-256 hash of the canonical project
URL when no ID exists. Changing a fallback URL or switching to an official ID
needs an explicit identity migration to avoid duplicates.

Persistence rules:

- Only successfully observed projects are updated. A failed run updates nothing.
- Absence never means closed.
- Unchanged observations only advance `last_seen`.
- Missing values stay unknown. Timestamps must include a time zone and are stored
  in UTC; prices are stored in cents and coordinates to six decimal places.
- Each collection is one transaction. A resumed serverless database can reject
  its first connection, so callers retry before treating it as a failure.

### SQL access

Connections use Microsoft's
[mssql-python driver](https://learn.microsoft.com/en-us/sql/connect/python/mssql-python/python-sql-driver-mssql-python-quickstart).
On Azure, `SQL_SERVER`, `SQL_DATABASE` and `AZURE_CLIENT_ID` select the
user-assigned managed identity, with TLS verification on. Locally, or for an
administrator migration, set `SQL_CONNECTION_STRING`. A signed-in administrator
can use:

```bash
export AZURE_CONFIG_DIR="$PWD/.azure/cli"
export SQL_CONNECTION_STRING="Server=sql-aht-yin001.database.windows.net;Database=housing;Encrypt=yes;TrustServerCertificate=no;Authentication=ActiveDirectoryDefault"
just db-migrate
```

SQL networking allows only the Functions subnet. For an administrator outside it,
run the **Terraform deployment** workflow with `operator_ipv4` set to that exact
public IPv4 address, apply, run migrations, then apply again with an empty
`operator_ipv4` to remove access. Do not deploy another infrastructure revision
meanwhile. Never add an all-Azure or unrestricted IP rule.

As the Entra SQL administrator, create the Functions user with
`CREATE USER [id-aht-yin001-functions] FROM EXTERNAL PROVIDER` (use the deployed
identity name if the suffix changes) and grant only:

- `SELECT, INSERT, UPDATE` on `dbo.projects`, `dbo.project_notifications` and
  `dbo.subscriber_daily_checks` (added by migration 009)
- `SELECT, INSERT` on `dbo.collection_runs`, `dbo.project_history` and
  `dbo.notification_baselines`

The application needs no schema-changing or delete permission.

### SQL integration tests

Use a separate SQL Server Developer container with a database named
`housing_test`, a generated local-only password and a localhost-bound port. Set
`SQL_TEST_CONNECTION_STRING` in the ignored repository-root `.env`, then run:

```bash
just test-sql
```

Tests apply migrations and clear rows between cases. They cover repeat
observations, history, stable identity, failed/partial runs, unknown values,
Unicode, rollback, all four parsers together and alert delivery. CI runs them
against a SQL Server container.

## Telegram alerts

### Telegram settings

| Setting | Purpose |
| --- | --- |
| `TELEGRAM_SUBSCRIBER_BOT_TOKEN`, `TELEGRAM_SUBSCRIBER_CHAT_ID` | Project alerts to one subscriber channel/group |
| `TELEGRAM_QUIET_DAY_ENABLED` | Set `true` to enable quiet-day subscriber confirmations; `false` (default) disables them. For production, set the GitHub repository variable of the same name, then run and apply `just infra-plan`. Terraform maps it through `telegram_quiet_day_enabled`. Locally, set it in `.env` for manual collection or `src/local.settings.json` for Functions. |
| `FRONTEND_URL` | Rumah Watch dashboard link in both opening and update alerts; Terraform sets the deployed website URL. Set this locally to include the link. |
| `TELEGRAM_LOGS_BOT_TOKEN`, `TELEGRAM_LOGS_CHAT_ID` | Operator reports; legacy `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` still work |

Add the project bot to the channel/group and allow it to post. Use the Bot API
chat ID (a channel ID often starts with `-100`), which can differ from the number
in Telegram Web's URL. Subscribers join that channel; individual bot
subscriptions are not implemented.

### Behaviour

- The first complete successful run per source sets a baseline without sending
  existing listings. Partial or failed runs cannot set one.
- After that, alerts are queued for newly confirmed-open projects, changes to
  open, and price or application-date changes to open projects. Names, images,
  developer details and unit counts do not trigger alerts.
- Pending subscriber alerts are split into **New Projects** and **Open Project
  Updates**, with at most one message per category per Malaysia calendar day.
  Both messages include a Malaysia date and time. Opening alerts use the label
  "New Project"; the official status must still be confirmed open. Each project
  keeps its name, scheme, area and official link. Empty categories send nothing.
  Quiet-day confirmations are disabled by default. When enabled with
  `TELEGRAM_QUIET_DAY_ENABLED=true`, subscribers receive a daily confirmation
  if at least one source succeeds or returns partial results and there are no
  pending alerts or alerts delivered that Malaysia day. The message confirms that no
  new openings or project updates were found. Migration 009 records this message
  once per Malaysia day; failed deliveries retry on the next successful refresh.
  Partial or failed sources do not block this message when other retrievals
  succeed. Subscriber wording stays unchanged; collection errors appear only in
  the developer channel. If all sources fail, no quiet-day message is sent.
  The operator summary records quiet-day delivery separately from project alerts.
  After a successful digest, same-day alerts in that category wait until the
  next day. Each category records delivery independently, so a retry of a failed
  category cannot resend the successful one. Included events share their
  category's Telegram message ID.
- Delivery runs after every collection. Failures are retried next run and never
  undo collection. Delivered messages are not resent. A failed digest keeps all
  its events pending for retry.
- The daily collection sends one developer summary after collection and delivery:
  source results and error counts, project-alert delivery totals, and failed
  notification IDs. Source names and notification IDs are bold; the timestamp
  uses Malaysia time. It does not copy individual project messages into the logs.
  When collection errors are recorded, a separate message follows the summary
  with the actual errors grouped by source. Successful runs send no error message.
  Manual full collections use the same summary and error messages; standalone source
  commands still report their individual source result. Logs-bot failures do not
  stop collection or delivery. Telegram summaries are capped at 4,096 characters;
  full errors and delivery results remain in SQL.
- Scheduled and manual full collections also alert the operator when SQL cannot
  connect or close. Scheduled startup failures loading the deployed revision are
  reported too. If collection, SQL persistence, snapshot publication, cleanup, or
  subscriber delivery stops unexpectedly, the summary includes the failed stage
  and any source results already recorded. Cleanup failures are reported without
  blocking subscriber delivery. Failure messages explain the problem and its
  impact in plain language; technical exception types stay in Azure logs and
  credentials are omitted. Fatal errors still fail
  the invocation so the scheduled retry policy applies; retries can produce
  another operator alert. These alerts do not depend on SQL being available.
- In-process alerts cannot report a timer that never runs, a terminated process,
  or an unavailable operator Telegram bot. Telegram delivery failures are logged
  in Azure; an independent monitor is needed to alert on those cases.
- Developer delivery totals count project alerts inside the subscriber digest,
  rather than the number of Telegram messages.
- Known limit: a subscriber digest exceeding Telegram's 4,096-character limit is
  rejected and remains pending; it is not truncated or split into extra messages.
- Known gap: a crash after Telegram accepts a message but before SQL records it
  can cause one duplicate, because `sendMessage` has no idempotency key.

To test real HTTP delivery against the local simulator without sending messages,
start it in one terminal:

```bash
postman simulation run postman/simulations/notifications.sim.yaml --port 4900
```

Then, with `housing_test` configured, run in another:

```bash
TELEGRAM_SIMULATION_URL=http://127.0.0.1:4900/telegram just test-sql
```

The simulator models the official
[`sendMessage` contract](https://core.telegram.org/bots/api#sendmessage),
including HTTP 403 and HTML 500 failures, with fake credentials only.

## CI and releases

GitHub Actions runs `just lint`, `just security`, `just test` and
`just frontend-check` on pushes and pull requests to `main`, plus
`just infra-check` when infrastructure changes. Commitlint checks pull request
commits.

Use conventional commits: `feat`, `fix`, `perf`, `chore`, `ui`, `infra`, `refactor`,
`test` or `revert`, for example `feat: add housing listing import`. Merge pull
requests with **rebase and merge** (`gh pr merge --rebase`).

Semantic Release runs on pushes to `main`. Features create minor releases; fixes
and reverts create patch releases; breaking changes create major releases. Other
types do not release. Releases update `CHANGELOG.md` and the version in
`package.json`, tag the commit and publish a GitHub release. No npm package is
published, and the Python project version is independent.

The release workflow uses the built-in GitHub token. If branch protection blocks
release commits, configure `GH_PAT_TOKEN` with repository write access.

## Deployment

Production infrastructure was provisioned on 12 October 2026 in
`rg-affordable-housing-prod`, with Terraform state in
`rg-affordable-housing-tfstate`. The frontend runs on Azure Static Web Apps Free
and calls a standalone Azure Functions Flex Consumption app directly, with CORS
for the frontend origin. All Azure resources are managed with Terraform through
GitHub Actions; database schema changes stay in the backend migrations.

### Terraform configuration

`infra/` holds the application resources. `infra/bootstrap/` first creates the
resource groups, remote-state storage and GitHub OIDC identity, so the main
workflow needs no subscription-wide credentials. CI uses Terraform 1.15.8; install
it locally with Azure CLI to run:

```bash
just infra-check
```

This checks formatting, both configurations, a mocked architecture plan and
Checkov policies, without contacting Azure. Keep both `.terraform.lock.hcl` files
committed. A fresh deployment can need a second plan once the Static Web App
hostname is known for CORS. `.azure/infrastructure-plan.json` summarizes the
architecture; the Terraform files are authoritative.

The configuration includes:

- Static Web Apps **Free** in East Asia, hosted separately from the API.
- Python 3.14 Functions **Flex Consumption** in Southeast Asia: 512 MB, at most
  one instance, four concurrent HTTP requests, no always-ready instances, HTTPS
  and frontend-origin CORS.
- Azure SQL free-offer serverless database: 32 GB, local backups, and `AutoPause`
  when the monthly free limit runs out (set through AzAPI, as AzureRM lacks it).
- Managed identity for Functions storage, monitoring and SQL (Entra-only
  authentication). No passwords or Function keys in the frontend.
- A delegated Functions subnet with service endpoints. Functions storage and SQL
  accept traffic only from that subnet; SQL has no all-Azure or IP rules.
- Application Insights, SQL auditing, and Log Analytics with 30-day retention and
  a 0.1 GB/day ingestion cap.
- Terraform state storage with Entra authentication, versioning and soft delete;
  anonymous and Shared Key access are disabled. GitHub federation is limited to
  this repository's `main` branch and `production` environment, by immutable
  owner and repository IDs.

Checkov exceptions are documented next to each resource. They are deliberate
cost/compatibility choices: LRS storage, service endpoints instead of billable
private endpoints, Azure-managed encryption, no paid Defender, no minimum
instances, and Application Insights instead of Shared Key queue logging.

### Cost review

Pricing and regional support were checked on **12 October 2026**, and potential
charges and free-limit pauses were approved before provisioning. These are
low-usage estimates, not a spending cap. Free grants can be shared with other
workloads and depend on subscription eligibility.

| Component | Cost consideration |
| --- | --- |
| Static Web Apps | Free tier; stay within its [plan limits](https://learn.microsoft.com/en-us/azure/static-web-apps/plans). |
| Functions | Flex grants cover 250,000 executions and 100,000 GB-seconds/month where eligible; then [Functions pricing](https://azure.microsoft.com/en-us/pricing/details/functions/). No always-ready baseline. |
| SQL | The [free offer](https://learn.microsoft.com/en-us/azure/azure-sql/database/free-offer) gives 100,000 vCore-seconds, 32 GB data and 32 GB backup/month; when used up, the database pauses rather than billing. |
| Storage | Two Standard LRS accounts (Functions and Terraform state); storage, transactions, versions and soft-deleted data are billable (about USD 0.07/month for 1 GB and 10,000 writes). |
| Logging | [Azure Monitor pricing](https://azure.microsoft.com/en-us/pricing/details/monitor/) after the 5 GB/month free tier (USD 2.99/GB). The daily cap limits ingestion but is not a hard financial limit. |
| Networking | [Service endpoints](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-network-service-endpoints-overview) are free. No private endpoints, NAT gateway or public IPs. |

### Bootstrap and remote state

After approving the subscription, region and potential costs:

```bash
az login
cp infra/bootstrap/terraform.tfvars.example infra/bootstrap/terraform.tfvars
cp infra/terraform.tfvars.example infra/terraform.tfvars
cp infra/backend.hcl.example infra/backend.hcl
```

Fill in the approved subscription, one unique 6–10 character suffix shared by both
configurations, the SQL administrator's Entra name/object ID, and
`infra_commit_sha` for the commit being deployed. Use the bootstrap outputs for
the backend account/group names. These local files are ignored.

Bootstrap needs permission to create resource groups, register providers
(including `Microsoft.App` for Flex networking) and assign roles
(`Microsoft.Authorization/roleAssignments/write`; Contributor is not enough). It
adds only the project's own groups. Import already-registered providers first,
using Azure's exact namespace casing (e.g. lowercase `microsoft.insights`);
deployment preflight can record these in the ignored
`infra/bootstrap/imports.local.tf`.

To deploy with a different account without changing your normal Azure CLI
profile, use the project's ignored credential directory for the whole shell
session, then update both `.tfvars` files and regenerate imports and plans:

```bash
export AZURE_CONFIG_DIR="$PWD/.azure/cli"
az login --use-device-code
az account list -o table
az account set --subscription "<approved-subscription-id>"
```

Plan bootstrap, review the plan and costs, then apply:

```bash
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap plan -out=bootstrap.tfplan
terraform -chdir=infra/bootstrap apply bootstrap.tfplan
terraform -chdir=infra/bootstrap output
```

Bootstrap starts with local state. Keep it private and backed up until migrated
to the new account under a separate key:

```bash
cp infra/bootstrap/backend.tf.example infra/bootstrap/backend.tf
terraform -chdir=infra/bootstrap init -migrate-state \
  -backend-config=../backend.hcl -backend-config="key=bootstrap.tfstate"
terraform -chdir=infra init -backend-config=backend.hcl
terraform -chdir=infra plan -out=deployment.tfplan
```

State storage, provider registrations and the SQL database have destruction
protection. Do not remove it during routine rollback.

### GitHub infrastructure deployment

Create the GitHub environment `production`, restricted to `main`. This GitHub plan
does not support required environment reviewers, so approval is: manual dispatch,
confirmation of the full commit SHA, and a separately reviewed saved Terraform
plan. Merging never deploys automatically.

Add these **repository variables** (IDs and names, not passwords):

| Variable | Value |
| --- | --- |
| `AZURE_CLIENT_ID` | Bootstrap `github_client_id` output |
| `AZURE_TENANT_ID` | Bootstrap `tenant_id` output |
| `AZURE_SUBSCRIPTION_ID` | Approved subscription |
| `TF_STATE_RESOURCE_GROUP` | Bootstrap `state_resource_group` output |
| `TF_STATE_STORAGE_ACCOUNT` | Bootstrap `state_storage_account` output |
| `TF_NAME_SUFFIX` | The suffix used during bootstrap |
| `SQL_ADMIN_LOGIN` | SQL administrator's Entra display name |
| `SQL_ADMIN_OBJECT_ID` | SQL administrator's Entra object ID |

Run **Terraform deployment** manually from `main`. By default it makes a live
plan. The saved plan holds secrets, so it is stored in the private `tfstate`
container under `plans/`. A `terraform-plan` artifact holds only the readable
`plan.txt` and `summary.json`, where Terraform hides sensitive values.
Review it, then dispatch again with `apply`, that run's `plan_run_id`, and
`confirm_revision` set to the full commit SHA. Apply checks the plan belongs to
this workflow and commit and applies it without replanning. A new commit, or a
plan run older than one day, needs a new plan. Resource tags and `INFRA_COMMIT_SHA` record
the applied revision.

From the terminal, use these commands with GitHub CLI installed and authenticated:

```bash
just infra-plan
gh run list --workflow terraform-deploy.yml --limit 5
gh run view <plan_run_id> --log
# Review the successful plan before applying it.
just infra-apply <plan_run_id>
```

For migrations, use `just infra-plan <your-public-ipv4>` to include temporary SQL
access in the plan. After applying it and running `just db-migrate`, run
`just infra-plan` and apply that new plan to remove access. Wait for each apply
to succeed before continuing. Both recipes only dispatch workflows; they do not
wait for completion. Keep `main` unchanged between plan and apply; `infra-apply`
uses the plan run's commit SHA, which the workflow checks against `main`.

### Application rollout and rollback

**Application deployment** publishes from `main` after CI checks. It signs in
through the GitHub OIDC identity, builds Python remotely for Flex Consumption,
then deploys the prebuilt frontend. Only tracked files under `src/` enter the
backend package.

Add repository variables `FUNCTION_APP_NAME`, `STATIC_WEB_APP_NAME`, `API_URL`
(including `/api`) and `FRONTEND_URL` from the Terraform outputs, and the four
[Telegram settings](#telegram-settings) as repository secrets. The infrastructure
workflow passes those secrets to app settings, so Terraform state and saved plans
contain secrets and must stay private.

Before the first rollout, apply all migrations from a permitted IP and grant the
[SQL permissions](#sql-access), then remove the temporary IP rule. Application
deployment does not run migrations or grant permissions.

For routine releases, merge changes into `main`, then run:

```bash
just deploy
```

Install and authenticate GitHub CLI first. SQL migrations also need Azure CLI,
curl and an Azure SQL administrator account. The command uses the project's
`.azure/cli` login directory unless `AZURE_CONFIG_DIR` is already set, and opens
`az login` when needed. No production connection string needs to be entered.

The command fetches remote `main` and runs its Terraform plan through GitHub
Actions. It displays the plan and asks for `y` before applying resource changes;
an unchanged plan needs no approval. Revision tags normally change on a new
commit, so even an application-only release can need Terraform approval.

If migration files changed since the last successful application deployment (or
there is no previous deployment), it includes temporary access for your public
IPv4, runs the merged revision's migrations locally, and removes the access
through a second Terraform plan/apply. Removing only that temporary rule needs
no second approval; unexpected changes need review. The SQL connection uses your
Azure login, never the local development database setting. The migration runner
skips previously applied files and checks their checksums. New tables may still
need the Functions identity's [SQL permissions](#sql-access) granted separately.

It then deploys the application and waits for success. A failed step stops the
release; temporary SQL access cleanup is attempted even if migrations or the
initial apply fail. Keep this terminal open, avoid concurrent releases, and keep
`main` unchanged until completion. If cleanup fails or the terminal is killed,
use `just infra-plan` and `just infra-apply <plan_run_id>` to remove temporary
access. Schema changes must work with the old application until rollout finishes.

The **Application deployment** workflow can still be dispatched directly with
`confirm_revision` set to the full approved `main` SHA, but that bypasses Terraform
and migrations. The backend records `deployed_commit.txt`,
`/api/health` reports it in `X-Commit-SHA`, and the frontend exposes
`/deployment.json`. The workflow checks the backend revision before publishing
the frontend and records both endpoints and the SHA in its summary.

To roll back the application, revert the change on `main`, rerun checks and
deploy the resulting commit, so deployed code and the recorded SHA stay aligned.
Migrations stay applied; never delete history or roll back schema automatically.
To roll back infrastructure, revert the Terraform change and review a new plan;
stop if it proposes replacing or deleting the database.

Release verification still needs a live production refresh, a channel delivery
check, a 09:00 timer run, and frontend/API/SQL smoke checks.
