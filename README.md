# Affordable Housing Tracker

A React discovery dashboard and a standalone Python Azure Functions app.
The HTTP API serves confirmed-open listings, project details and latest source
collection outcomes from SQL. All four official portal collectors are implemented
and can run together through one manual refresh command. The dashboard reads
stored listings through the API. Daily collection, Telegram channel alerts and
application deployment workflows are implemented; production rollout is pending.
Azure infrastructure is managed with Terraform.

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

Before starting the dashboard, configure a SQL database, apply migrations, and
run a collection. For local SQL Server, start its Docker container and set
`Values.SQL_CONNECTION_STRING` in the ignored `src/local.settings.json`.
The Functions host reads that setting automatically. Migration and collector
CLI commands instead read the shell environment; set `SQL_CONNECTION_STRING`
there when running those commands. Keep the local settings file private.

Collector failure alerts go to the operator bot through `TELEGRAM_LOGS_BOT_TOKEN`
and `TELEGRAM_LOGS_CHAT_ID`. Legacy `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`
settings are still accepted for operator alerts. Project alerts use
`TELEGRAM_SUBSCRIBER_BOT_TOKEN` and a separate `TELEGRAM_SUBSCRIBER_CHAT_ID` channel/group.
A `partial` or `failed` run sends the operator one message naming the source
and its errors. Missing settings disable that destination without stopping collection.
Starting only `just dev` will show an unavailable-listings error because Vite
does not start the API or database.

Start each process in a separate terminal, with SQL and storage running before the API:

```bash
just dev-storage # Azurite, installed by just setup
just dev-api     # Functions on localhost:7071
just dev         # Frontend on 127.0.0.1:5173
```

Or start all three in one terminal with `just local-run`; Ctrl+C stops them together.

Check the backend with:

```bash
curl --fail http://localhost:7071/api/health
```

The response is `{"status": "ok"}`. The Functions app uses the Python v2
decorator model in `src/function_app.py`. Keep future collectors in separate
modules; HTTP handlers will serve stored results rather than scrape portals.
`just dev-api` uses the uv-managed Python environment. Local CORS allows the
frontend at `http://127.0.0.1:5173` and `http://localhost:5173`.
The frontend fetches stored confirmed-open projects from `GET /api/projects`.
`GET /api/projects/{project_id}` returns an individual stored project, including
projects whose status has changed; an unknown ID returns 404. Database outages
return 503 rather than an empty list. Neither endpoint scrapes portals.
The listing endpoint accepts combined `scheme`, `area`, and `search` query
parameters. Area matches state, district, or locality; search matches project
name and those area fields. It also supports `GET /api/filters` for distinct
stored schemes and area values. `GET /api/projects/{project_id}/history` returns
persisted changes in observation order, or 404 for an unknown project. `GET
/api/sources` exposes the latest stored collection outcome per source; use each
project's `last_seen` timestamp to show its successful observation age.

Copy `frontend/.env.example` to `frontend/.env.local` to configure
`VITE_API_URL`. It defaults to `http://localhost:7071/api` for local development.
For a published build, set it to the standalone Functions HTTPS base URL,
including `/api`, before running `pnpm build`. This URL is public; never put
SQL credentials or Function admin keys in frontend variables.
A configured SQL connection and a successful collection are required for real
listings. The dashboard shows loading, empty, and retryable error states.

`src/local.settings.json` and Azurite's `.azurite/` data are ignored by Git.
The example uses Azurite's public development connection setting; no Azure
account or production credentials are needed. The Functions host uses this
local storage even though the scaffold only exposes an HTTP endpoint.

Python dependencies are maintained in `pyproject.toml` and `uv.lock`. After
changing runtime dependencies, regenerate the Functions requirements file:

```bash
uv export --frozen --no-dev --no-hashes --no-emit-project --output-file src/requirements.txt
```

`just check` runs backend lint, security checks, and tests, followed by frontend
type, build, and filter checks. SQL integration tests require a dedicated test
database and otherwise skip locally. CI creates a local SQL Server container
and runs them on pull requests and pushes to `main`.

## Scraped sources

Each collector reads only these official public pages. Add a row when a new
collector is added.

| Scheme | Collector | Pages scraped |
| --- | --- | --- |
| Rumah Selangorku | `rumah_selangorku.py` | Catalogue <https://ehartanah.lphs.gov.my/projects?projek_type=R01>, then each project's detail page `/projects/<id>` |
| Komersial Mampu Milik | `rumah_selangorku.py` | Catalogue <https://ehartanah.lphs.gov.my/projects?projek_type=K01>, then each project's detail page `/projects/<id>` |
| RUMAWIP / Residensi Wilayah | `rumawip.py` | Catalogue <https://residensiwilayah.jwp.gov.my/projek>, following pagination, then each project's detail page `/projek/<id>` |

## Developer names

Collectors store optional `developer_name` from the official project detail:
Rumah Selangorku/KMM's **MAKLUMAT PEMAJU** company heading, and Residensi
Wilayah/Madani's **Pemaju** field. Layout whitespace is normalized. Missing
names remain `null`; project brands and handover contacts are not substitutes.
PR1MA Central detail pages currently provide no explicit developer field, so
its developer names remain unknown.

Apply migration `003_project_developer.sql` with `just db-migrate` before running
updated collectors or the API, then use `just collect` to refresh existing projects.
Listing and detail JSON responses include `developer_name` as a string or `null`.
Developer changes are retained in project history; old history snapshots created
before this field was introduced do not contain it.

The [live developer coverage report](docs/sources/developer_coverage.md) lists
projects whose developer information could not be found and any collection failures.

## Tenure

Collectors store optional `tenure` as `freehold`, `leasehold` or `null`, only
when the official project detail states it:

| Scheme | Tenure evidence |
| --- | --- |
| Rumah Selangorku / KMM | The labelled **Jenis Pajakan Projek** field |
| Residensi Wilayah / Madani | Free text in the project details, such as `Status Hartanah : Leasehold` or `Status Tanah : Pegangan Bebas` |
| PR1MA Central | The project description, such as "a freehold status" |

Only "freehold", "pegangan bebas" (freehold) and "leasehold" count. A page that
states neither, or both, stays `null`. "Pajakan" alone is not evidence, because
Selangor's field label uses it for freehold projects too. Lease periods are not
stored. Temporary titles (`Hak Milik Sementara`), land-title numbers and loan
tenure are ignored. PR1MA brochure PDFs are not read, and Residensi Madani pages
currently state no tenure.

Apply migration `004_project_tenure.sql` with `just db-migrate`, then refresh with
`just collect`. Listing and detail JSON responses include `tenure`, and the
project detail view shows it. Tenure changes are retained in project history.

## Size and units

Collectors store optional whole numbers, `null` when the official detail does not
state them:

- `size_min_sqft` / `size_max_sqft`: the smallest and largest offered unit size in
  square feet, like the price range.
- `units_total`: the number of units the listing offers.
- `units_available`: units still available, only where the portal states it.

| Scheme | Size | `units_total` | `units_available` |
| --- | --- | --- | --- |
| Rumah Selangorku / KMM | Not published | **Jumlah Unit** tile | **Tersedia** tile |
| Residensi Wilayah / Madani | **Luas** column of **Pilihan Kediaman** (`kps` is square feet) | **Bilangan Unit Dibuka** (units opened for application) | Not published |
| PR1MA Central | Floor plans in the project's Key facts | The whole project's units, e.g. "Apartment 650 Units" | Not published |

A total is never shown as availability. Available units change as applications
are processed, so each change is kept in project history. The page-wide summary
sizes and Residensi Madani's scheme-rules pop-up are not read.

Apply migration `005_project_size_units.sql` with `just db-migrate`, then refresh
with `just collect`. The project detail view shows size and units.

## Expected completion

`expected_completion` is the official expected completion date, `null` when not
stated. Only Residensi Wilayah and Residensi Madani publish it, in the labelled
**Tarikh Dijangka Siap** field. It is not an application deadline and never sets
application status.

The field is written as `2032-04-30`, `30-06-2030` or `31/01/2026` (day first);
`Tiada Maklumat` stays unknown. Any other format fails that project's check: the
run is recorded as partial and the project keeps its last saved values.
Rumah Selangorku / KMM publish no completion date, and PR1MA mentions one only
in free-text project notes, which are not read.

Apply migration `006_project_expected_completion.sql` with `just db-migrate`, then
refresh with `just collect`. The project detail view shows the date.

## Collector foundation

`src/collectors/` keeps public fetching, source-specific parsing, normalization,
and run recording separate from HTTP handlers. Requests is the shared HTTP
client; BeautifulSoup uses Python's built-in HTML parser. Tests import modules
from the same `src/` script root used by the Functions host.

- `http.py`: create an identifiable session, load the portal's robots policy
  once, and fetch permitted pages. Requests have connect/read timeouts, wait
  at least one second per page, and honor longer crawl delays or request-rate
  limits. A missing robots file (404) permits public fetching; an inaccessible
  policy, forbidden page, or rate-limit response stops that source. Redirects
  stop collection until the canonical URL and policy are verified.
  Since 2026-10-16 the Residensi Wilayah and Residensi Madani servers send their
  certificate without DigiCert's intermediate, so only those two sites also trust
  the stored public copy in `digicert_global_g2_tls_rsa_sha256_2020_ca1.pem`
  (valid until 2031-03-29). Certificates are still fully verified. If the sites'
  `*.jwp.gov.my` certificate is renewed (it expires 2027-03-03) under a different
  intermediate and still sent incomplete, add that intermediate instead.
- `normalization.py`: reuse `ProjectObservation`, clean layout whitespace, keep
  missing values unknown, convert check times to UTC, and match SQL precision
  for prices and coordinates. Verified explicit status is preserved; otherwise
  a complete, valid application-date window uses inclusive Malaysian calendar
  days. Listing presence alone never means applications are open.
- `runner.py`: run ordinary source functions, each returning `CollectionResult`
  with successful observations and safe error summaries. Store a separate
  success/partial/failure run with its timestamps and code SHA for each portal.
  A failed portal does not stop another portal. Invalid observations are recorded
  as failures without discarding the other successfully parsed observations.
  Database failures propagate instead of being mislabeled as portal failures.
- `jwp.py`: the catalogue, detail and collection logic shared by the two JWP
  portals. `rumawip.py` and `residensi_madani.py` supply only their portal URL,
  scheme and area naming, so a JWP markup fix is made once.
- `rumah_selangorku.py`: collects public Rumah Selangorku and Komersial Mampu Milik
  catalogues and detail pages, follows category pagination, and deduplicates
  stable official project IDs. Failed pages retain successful observations and
  record errors. It reuses the shared runner and SQL persistence.

Each source module must verify its public URLs, terms, robots policy, status
meanings, and application-date semantics against official sources. Construction
or sales dates must not be passed as application dates. Source modules own the
interpretation of conflicting status/date evidence and precise deadline times.
Use official IDs only when verified; otherwise preserve the stable official
project URL. Keep source errors free of credentials and applicant information.

`tests/fixtures/rumah_selangorku/` includes sanitized public LPHS catalogues, details and a
robots snapshot. `collector_metadata.json` records the newer collection fixtures.
The original `project_card.html` demonstrates conservative link discovery.
Its metadata records the source URL, capture timestamp, excluded content, and
expected values. That card has no application status, price, dates, or coordinates;
these stay unknown. It is a parsing fixture, not a complete project catalog or
production seed data. Other edge cases use explicitly synthetic test inputs.

```bash
uv run --frozen --group test pytest tests/test_collectors.py
```

Normal fixture tests perform no network requests. `just test-sql` also checks
that the collector runner preserves unobserved projects during partial runs and
continues after a failed source against a dedicated local SQL database.
Collection runs manually; the public API serves its stored results.

## Database and observation persistence

`src/migrations/` contains numbered Azure SQL / SQL Server migrations.
`just db-migrate` applies new files in one transaction and records their names,
SHA-256 checksums, and UTC application times in `schema_migrations`. Applied
files are immutable; add a new migration rather than changing an old one.
Run one administrator migration process at a time.

The schema stores:

- `projects`: stable source identity, official links, scheme, area, application
  status, optional official prices/dates/coordinates, and first/last observation.
- `project_history`: previous and current values when an observed project changes.
- `collection_runs`: source, start/end times, success/partial/failure, successful
  observation count, collection error, and the deployed application commit SHA.

`src/persistence.py` accepts normalized `ProjectObservation` values. Identity
uses the source plus official project ID, or a SHA-256 hash of the exact stable
source URL when no ID exists. Collectors must supply the canonical project URL,
not a search URL or tracking link. Changing a fallback URL or later switching to
an official ID requires an explicit identity migration to avoid a duplicate.

Only successfully observed projects are updated. A partial run stores its
successful observations and leaves other projects alone; a failed run records
its error without updating projects. Absence never implies closure. Repeated
unchanged observations update `last_seen` without adding history. Missing source
values stay unknown. All input timestamps must include their time zone and are
stored in UTC. Collectors should send observations in chronological order, use
cents for prices, and normalize coordinates to six decimal places.
Each collection is transactional; a write failure rolls back the whole run.
A resumed serverless SQL database can reject its first connection temporarily;
callers must retry before treating that as a collection failure.

Connections use Microsoft's
[mssql-python driver](https://learn.microsoft.com/en-us/sql/connect/python/mssql-python/python-sql-driver-mssql-python-quickstart).
On Azure, `SQL_SERVER`, `SQL_DATABASE`, and `AZURE_CLIENT_ID` select the configured
user-assigned managed identity, with TLS certificate verification enabled.
For local development or an administrator migration, set `SQL_CONNECTION_STRING`
in your shell or ignored local settings. Never put it in frontend configuration.
A signed-in administrator can use:

```bash
export AZURE_CONFIG_DIR="$PWD/.azure/cli"
export SQL_CONNECTION_STRING="Server=sql-aht-yin001.database.windows.net;Database=housing;Encrypt=yes;TrustServerCertificate=no;Authentication=ActiveDirectoryDefault"
just db-migrate
```

SQL networking allows the Functions subnet. For an administrator outside that
subnet, run the **Terraform deployment** workflow with `operator_ipv4` set to that
administrator's exact public IPv4 address. Review the plan and apply it, run
migrations, then apply again with an empty `operator_ipv4` to remove temporary
access. Do not deploy another infrastructure revision while that access is in use.
Never add an all-Azure or unrestricted IP rule.

As the Entra SQL administrator, create the Functions database user with
`CREATE USER [id-aht-yin001-functions] FROM EXTERNAL PROVIDER`. Grant only
`SELECT, INSERT, UPDATE` on `dbo.projects` and `SELECT, INSERT` on
`dbo.collection_runs` and `dbo.project_history`. The application identity needs
no schema-changing or deletion permission. After migration 007, also grant
`SELECT, INSERT` on `dbo.notification_baselines` and `SELECT, INSERT, UPDATE`
on `dbo.project_notifications`. Use the deployed identity name if the suffix changes.

For integration tests, use a separate SQL Server Developer container/database
named `housing_test`. Generate a local-only password; bind its port to localhost.
Set `SQL_TEST_CONNECTION_STRING` in the ignored repository-root `.env` file,
then run:

```bash
just test-sql
```

Tests apply migrations to the test database and clear its project/run/history
rows between cases. They verify repeat observations, historical changes,
stable identity, failed/partial collections, unknown values, Unicode, and
transaction rollback. Production test records are never inserted.

## Frontend dashboard

The dashboard uses React, TypeScript, and Vite under `frontend/`. After
`just setup`, run `just dev` and open the local URL printed by Vite
(normally http://127.0.0.1:5173). Use Node.js 22.18+ for the frontend test runner.

Try searching by project name or locality, combining scheme and state filters,
clearing filters, opening project details, switching to the map view, and reading
the scheme guide. Resize the browser to review the mobile layout.

Projects, status, prices, application dates, and check times come from stored
official observations. Only confirmed-open projects appear in discovery;
missing values remain unknown. Project details link to the official application
URL when provided, otherwise to the official project page. Check times display
in Malaysian time so users can assess the age of the observation.

The housing guide compares all included schemes using dated official eligibility
and application sources, with direct links to each official registration portal.
It identifies rules that vary by project instead of guessing one universal limit.
See [scheme guide source notes](docs/sources/scheme_guide.md). The map view
plots one pin per matching project with official coordinates and fits the map
to those pins; selecting a pin opens the project details. It uses free
[OpenFreeMap](https://openfreemap.org) tiles (no API key or view limit, no
uptime guarantee) through MapLibre GL JS, which loads only when the map view
opens. Matching projects remain in the same filtered list in either view, so
projects without coordinates stay listed.
Project details with official coordinates embed a Google map of that location
(the keyless embed the official portals use; no API key), and others indicate
that their map location is unavailable. The embedded map is a non-clickable
preview: its own "Open in Maps" button opens a blank, unnamed place for bare
coordinates. An "Open in Google Maps" link uses Google's documented Maps URL
(`/maps/search/?api=1&query=lat,lng`) instead.

`just frontend-check` checks TypeScript, builds into `frontend/dist/`, and tests
search/filter behavior and missing prices. `just check` also includes these checks.
Rumah Watch uses one system font and CSS illustrations. The map view loads
OpenFreeMap tiles and project details embed Google Maps; both need an internet
connection.

## CI and releases

GitHub Actions runs Ruff, Bandit, and Pytest on pushes and pull requests to
`main`. Commitlint checks pull request commits.

Use conventional commits: `feat`, `fix`, `chore`, `ui`, `infra`, `refactor`, `test`, or
`revert`. For example, `feat: add housing listing import` or
`fix: correct affordability calculation`.

Merge pull requests with **rebase and merge** (`gh pr merge --rebase`).

Semantic Release runs on pushes to `main`. Features create minor releases;
fixes and reverts create patch releases. Breaking changes create major
releases. Chore, ui, infra, refactor, and test commits do not create releases.
Releases update `CHANGELOG.md` and the tooling version in `package.json`,
create a Git tag, and publish a GitHub release. No npm package is published.
The Python project version remains independent, matching the reference repo.

The release workflow uses the built-in GitHub token by default. If branch
protection blocks release commits, configure `GH_PAT_TOKEN` with repository
write access and allow that account to push release commits.

## Rumah Selangorku collection

The source rules, verified application-status meanings, and dated evidence are
in [Rumah Selangorku source notes](docs/sources/rumah_selangorku.md). Available stock and construction
dates do not establish an application opening. Only the verified apply-now
message currently maps to `open`; other sampled stock indicators remain
`unknown`. Missing values remain unknown, and map coordinates come only from
the official page.

Run a manual collection from the repository root after applying the database
migrations. Configure `SQL_CONNECTION_STRING` for your target database, or the
managed-identity variables described below, then run:

```sh
PYTHONPATH=src uv run --frozen python -m collectors.rumah_selangorku "$(git rev-parse HEAD)"
```

This fetches Rumah Selangorku and Komersial Mampu Milik and writes projects, historical
changes, and collection-run outcomes through the existing SQL persistence.
It prints the stored run ID; inspect `collection_runs` for `success`, `partial`
or `failed` and any source errors. Existing rows are preserved on failure.
The command does not apply migrations or schedule future collection.

Offline tests: `uv run --frozen --group test pytest tests/test_rumah_selangorku.py`.
SQL integration tests use the separate `housing_test` database through
`SQL_TEST_CONNECTION_STRING`. Production collection has not been deployed yet. The daily timer and subscriber
channel notifications are implemented as described below.

## RUMAWIP / Residensi Wilayah collection

The [Residensi Wilayah source notes](docs/sources/rumawip.md) record verified
status meanings, dated fixtures and the live smoke check. The collector uses
one `rumawip` source/scheme and stable official project IDs for both names.
Official draft/upcoming labels are stored as `upcoming` for history. The public
dashboard shows only confirmed-open projects; upcoming, closed and unverified
projects are excluded.
It follows catalogue pagination and stores successful detail checks, official
areas, price ranges, application dates and supplied coordinates. Failed checks
preserve existing rows and their last successful check times.

After applying migrations and configuring SQL access as above, run:

```sh
PYTHONPATH=src uv run --frozen python -m collectors.rumawip "$(git rev-parse HEAD)"
```

The command prints the collection run ID. Inspect `collection_runs` for its
success/partial/failed outcome and source errors. It does not apply migrations
or schedule collection. Offline tests:

```sh
uv run --frozen --group test pytest tests/test_rumawip.py
```

SQL persistence tests require the dedicated `housing_test` database through
`SQL_TEST_CONNECTION_STRING`. No production refresh or deployment is included.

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

Production infrastructure was provisioned on 12 October 2026 in
`rg-affordable-housing-prod`, with Terraform state in
`rg-affordable-housing-tfstate`. Hosting uses Azure Static Web Apps Free and a
standalone Azure Functions Flex Consumption app, with Azure SQL for stored listings.
The backend health endpoint is deployed. Frontend publishing remains pending.
The frontend will call the Functions HTTPS endpoint directly, with CORS for the
frontend origin.

All Azure infrastructure and resource configuration will be managed with
version-controlled Terraform, deployed through GitHub Actions. This includes
hosting, Azure SQL, storage, identity, networking, and observability. Database
schema changes remain version-controlled migrations in the backend.

### Terraform configuration

`infra/` contains the application resources. `infra/bootstrap/` creates the
resource groups, remote-state storage, and GitHub OIDC identity first. This
separation lets the main workflow use existing state storage and a scoped
identity, rather than subscription-wide credentials. Terraform 1.15.8 is used
in CI; install it locally alongside Azure CLI to run:

```bash
just infra-check
```

This checks formatting, both configurations, a mocked architecture plan, and
Checkov security policies. It does not contact Azure or create resources. Keep
both `.terraform.lock.hcl` files committed. AzureRM can need a second plan on a
fresh deployment once the Static Web App hostname is known for CORS. `just check` remains the application
check; Terraform checks run separately in CI.

`.azure/infrastructure-plan.json` records the architecture and deployment status.
The Terraform files are authoritative; this design summary
is not a live Terraform plan or deployment approval.

The configuration includes:

- `rg-affordable-housing-prod` for application resources and
  `rg-affordable-housing-tfstate` for Terraform state and the deployment identity.
- Static Web Apps **Free** in East Asia, independently hosted from the API.
- Python 3.14 Functions **Flex Consumption** in Southeast Asia, 512 MB, maximum
  one instance, four concurrent HTTP requests, no always-ready instances, HTTPS,
  and frontend-origin CORS.
- Azure SQL free-offer serverless database: 32 GB, local backup storage, and
  `AutoPause` when its monthly free limit is exhausted. Terraform's AzAPI
  provider sets these controls because AzureRM does not expose them.
- Managed identity for Functions storage and monitoring; SQL accepts Entra
  authentication only. No database passwords or Function admin keys are needed
  in the frontend.
- A delegated Functions subnet, security group, and service endpoints.
  Functions storage denies traffic outside that subnet; SQL only allows the
  subnet and has no all-Azure or IP firewall rules.
- Application Insights, SQL auditing, and a Log Analytics workspace with
  30-day retention and a 0.1 GB/day ingestion cap.
- Azure Storage state with Entra authentication, versioning, soft deletion,
  and GitHub federation limited to this repository's main branch and
  `production` environment. Trust subjects include GitHub's immutable owner and
  repository IDs. Public state access requires authenticated RBAC;
  anonymous and Shared Key access are disabled.

Intentional Checkov exceptions are documented next to the affected resources:
LRS rather than cross-region storage, service endpoints rather than billable
private endpoints, Azure-managed encryption, no paid Defender service, and no
minimum dedicated instances. Legacy Queue logging relies on disabled Shared
Key authentication; host monitoring uses Application Insights instead. These
are explicit cost/compatibility choices, not a blanket disabling of the scan.

### Cost review before provisioning

Pricing and regional support were checked on **12 October 2026**. This is an
illustrative low-usage estimate, not a spending cap. Free grants can be shared
with other workloads and depend on the subscription's eligibility.

| Component | Configuration and cost consideration |
| --- | --- |
| Static Web Apps | Free tier; keep within its [plan limits](https://learn.microsoft.com/en-us/azure/static-web-apps/plans). |
| Functions | Flex on-demand grants cover 250,000 executions and 100,000 GB-seconds/month where eligible. No always-ready baseline is configured. Beyond the grant, [Functions pricing](https://azure.microsoft.com/en-us/pricing/details/functions/) applies. |
| SQL | The [free offer](https://learn.microsoft.com/en-us/azure/azure-sql/database/free-offer) provides 100,000 vCore-seconds, 32 GB data, and 32 GB backup/month. Exhausting it pauses this database rather than enabling compute overage billing. Confirm a free-offer slot is available. |
| Storage | Two Standard LRS accounts: Functions host/deployment storage and Terraform state. Storage, transactions, retained versions, and soft-deleted data are billable. |
| Logging | [Azure Monitor pricing](https://azure.microsoft.com/en-us/pricing/details/monitor/) applies after applicable free ingestion. The daily cap reduces ingestion but is not a hard financial limit. |
| Networking | [Service endpoints](https://learn.microsoft.com/en-us/azure/virtual-network/virtual-network-service-endpoints-overview) have no added charge. No private endpoints, NAT gateway, or public IP resources are configured. |

The [Azure Retail Prices API](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices)
reported Southeast Asia Hot LRS Blob storage at USD 0.020/GB-month and write
operations at USD 0.050/10,000. For example, 1 GB aggregate retained storage and
10,000 writes cost about USD 0.07/month before reads, Queue operations, transfer,
taxes, and any logging/compute beyond remaining free grants. Actual cost grows
with usage. Regional Functions memory quota, SQL eligibility, and subscription
pricing must be confirmed before applying the live plan.

The same API lists Log Analytics ingestion at USD 2.99/GB after the applicable
5 GB monthly free tier. The 0.1 GB/day configured cap is approximately 3.1 GB
over a 31-day month, but ingestion overshoot and shared grants can still produce
charges. The deployed database confirms `useFreeLimit=true` and
`freeLimitExhaustionBehavior=AutoPause`. The user approved potential charges and
free-limit pauses before provisioning; the Flex app was accepted in Southeast Asia.

### Bootstrap and remote state

After approving the subscription, region, and potential storage/logging costs:

```bash
az login
cp infra/bootstrap/terraform.tfvars.example infra/bootstrap/terraform.tfvars
cp infra/terraform.tfvars.example infra/terraform.tfvars
cp infra/backend.hcl.example infra/backend.hcl
```

Fill in the approved subscription, one unique 6–10 character suffix shared by
both configurations, and the SQL administrator's Entra name/object ID. Set
`infra_commit_sha` to the commit being deployed. Use the bootstrap outputs for
the backend account/group names. These local configuration files are ignored.
Bootstrap needs permission to create resource groups, register the required
providers (including `Microsoft.App` for Flex networking), and assign roles.
It adds the project's own groups; it does not import or modify other apps.

Already-registered subscription providers must be imported before bootstrap.
Use their exact Azure namespace casing (Azure reports `microsoft.insights` in
lowercase). Deployment preflight can record these imports in the ignored
`infra/bootstrap/imports.local.tf`; Terraform then shows imports rather than
attempting to recreate existing registrations. Bootstrap also requires
`Microsoft.Authorization/roleAssignments/write`; Contributor alone does not
grant this permission. Have an Azure administrator arrange appropriately scoped
RBAC access before applying.

To deploy with a different account without changing your normal Azure CLI
profile, use the project's ignored credential directory for the whole shell
session, including Terraform commands:

```bash
export AZURE_CONFIG_DIR="$PWD/.azure/cli"
az login --use-device-code
az account list -o table
az account set --subscription "<approved-subscription-id>"
```

Update both local `.tfvars` files for the selected subscription and SQL
administrator, and regenerate provider imports and saved plans for that account.
The credential directory must stay ignored by Git. GitHub deployment continues
to use OIDC and its own identity rather than this interactive sign-in.

```bash
terraform -chdir=infra/bootstrap init
terraform -chdir=infra/bootstrap plan -out=bootstrap.tfplan
# Review the actual plan and costs before running this command:
terraform -chdir=infra/bootstrap apply bootstrap.tfplan
terraform -chdir=infra/bootstrap output
```

The bootstrap starts with local state. Keep it private and backed up until
migrated to the newly created account, then use a separate state key:

```bash
cp infra/bootstrap/backend.tf.example infra/bootstrap/backend.tf
terraform -chdir=infra/bootstrap init -migrate-state \
  -backend-config=../backend.hcl -backend-config="key=bootstrap.tfstate"
terraform -chdir=infra init -backend-config=backend.hcl
terraform -chdir=infra plan -out=deployment.tfplan
```

State storage, provider registrations, and the SQL database have Terraform
destruction protection. Do not remove it as part of routine rollback.

### GitHub infrastructure deployment

Create the GitHub environment `production`, restrict it to `main`, and configure
required reviewers before enabling deployment. This repository's GitHub plan does not support required environment reviewers.
Production uses manual dispatch, confirmation of the full commit SHA, and a
separately reviewed saved Terraform plan as the approval mechanism. Add these **repository variables**
(IDs and names, not passwords):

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

Run **Terraform deployment** manually from `main`. Applying also requires
`confirm_revision` to equal the full workflow commit SHA. The default produces a live
plan only and saves it as a private workflow artifact. Review that run's plan,
then dispatch again with `apply`, its `plan_run_id`, and the same full
`confirm_revision`. Apply verifies the plan run belongs to this workflow and
commit, and applies the downloaded binary plan without replanning. A new commit
or expired artifact requires a new plan and review. Plan artifacts can contain sensitive state;
access is limited to the repository and retention is one day. No client secret
or automatic apply-on-push is configured. Resource tags and `INFRA_COMMIT_SHA`
record the applied infrastructure revision.

### Application rollout and rollback

The **Application deployment** workflow publishes from `main` only, after local
quality checks in CI. It authenticates through the existing GitHub OIDC identity,
remotely builds Python for Flex Consumption, then deploys the prebuilt frontend.
There is no linked SWA API. Only tracked files under `src/` enter the backend
package; ignored local settings and credentials are excluded.

Configure these additional repository variables using the Terraform outputs:
`FUNCTION_APP_NAME`, `STATIC_WEB_APP_NAME`, `API_URL` (including `/api`), and
`FRONTEND_URL`. Configure repository secrets `TELEGRAM_SUBSCRIBER_BOT_TOKEN`,
`TELEGRAM_SUBSCRIBER_CHAT_ID`, `TELEGRAM_LOGS_BOT_TOKEN` and `TELEGRAM_LOGS_CHAT_ID`.
The infrastructure workflow passes these secrets to Terraform app settings;
Terraform state and saved plans therefore contain secrets and must stay private.
Never put them in `VITE_*` variables. Backend CORS already allows the SWA origin.

Before the first application rollout, apply all migrations through 007 from the
administrator's permitted IP and grant the new table permissions described above.
Remove the temporary IP rule after maintenance. Application deployment does not
run administrator migrations or grant itself schema permissions.

Dispatch **Application deployment** with `confirm_revision` set to the full
approved `main` commit SHA. The backend package records `deployed_commit.txt`,
`GET /api/health` reports it in the `X-Commit-SHA` header, and the frontend exposes
`/deployment.json`. The workflow checks the backend revision before publishing
the frontend and records both endpoints and the SHA in its summary.

This repository's current GitHub plan rejects required environment reviewers.
The approved rollout uses manual workflow dispatch with explicit full-SHA
confirmation instead. Infrastructure apply downloads a separately reviewed
saved plan; merging code never triggers production deployment automatically.

For application rollback, revert the application change on `main`, rerun checks,
and dispatch the deployment for the resulting commit. This keeps deployed code
and recorded SHA aligned. Database migrations remain applied; do not delete
history or roll back schema automatically. For infrastructure rollback, revert
the Terraform change and review a new plan. Stop if it proposes database
replacement or deletion.

## PR1MA Central Region collection

The manual collector in `src/collectors/pr1ma.py` is limited to the
three official Central Region territory panels. The frontend recognizes its
`pr1ma` scheme code as PR1MA. It reuses existing SQL migrations and persistence.
See [PR1MA source investigation](docs/sources/pr1ma.md) for dated source evidence,
permission confirmation and conservative status meanings.

The user confirmed PR1MA permission for this tracker on 13 October 2026. Dated
captured fixtures and synthetic edge cases verify parsing without network access
in normal tests. Configure SQL access as described above:

```sh
just db-migrate
PYTHONPATH=src uv run --frozen python -m collectors.pr1ma "$(git rev-parse HEAD)"
```

Inspect `collection_runs` for the stored outcome. PR1MA projects marked
`Open For Registration`, `Open for Sale`, or `Limited Unit` appear in discovery.
Generic interest forms remain unverified; missing map coordinates remain unavailable.

## Residensi Madani collection

The [Residensi Madani source notes](docs/sources/residensi_madani.md) record
verified public URLs, status meanings and fixture/smoke evidence. The independent
collector stores source/scheme `residensi_madani`, official project IDs, application
status/dates, unit price ranges, territory, images and supplied map coordinates.
Only confirmed-open projects appear on the dashboard. Missing locality and
coordinates remain unknown; failed checks preserve previous successful facts.

After applying migrations and configuring SQL access as above, run:

```bash
PYTHONPATH=src uv run --frozen python -m collectors.residensi_madani "$(git rev-parse HEAD)"
```

Offline parser/transport tests:

```bash
uv run --frozen --group test pytest tests/test_residensi_madani.py
```

SQL tests require the separate `housing_test` database. Collection can run manually or through the daily timer after application deployment.

## Combined collection and source health

After configuring SQL access and applying migrations, run an initial collection:

```bash
just collect
```

This is equivalent to:

```bash
PYTHONPATH=src uv run --frozen python -m collectors "$(git rev-parse HEAD)"
```

Run from a clean checkout so the recorded SHA identifies the collector code.
The ordinary entry point runs Rumah Selangorku/KMM, Residensi Wilayah, PR1MA
Central Region and Residensi Madani sequentially. It prints a stored run ID per
source. Each source retains its existing access boundaries and request pacing.
A portal failure does not stop other portals; a common SQL failure stops the
command and propagates rather than being recorded as a portal failure.

Until scheduled collection is deployed, refresh manually before publishing listing
updates. Repeat the same command; stored identities prevent duplicate projects
and unchanged observations do not add history. After deployment, `daily_collection`
runs at 09:00 MYT (`0 0 1 * * *` UTC), with startup execution disabled. Local
settings disable the timer; manual `just collect` remains available. No `TZ` or
`WEBSITE_TIME_ZONE` is needed on Linux Flex Consumption.
Failed timer invocations retry three times, 30 seconds apart, so an initial SQL
resume delay does not immediately lose the day's collection.

Inspect the latest stored outcomes through the standalone API:

```bash
curl --fail http://localhost:7071/api/sources
```

`GET /api/sources` returns one latest run per collected source, ordered by source:
`source`, `run_id`, `started_at`, `finished_at`, `status` (`success`, `partial`,
`failed`), `observed_count` and `commit_sha`. Times are UTC ISO 8601. Before the
first collection it returns `[]`; it does not claim uncollected sources succeeded.
Raw error details remain in `dbo.collection_runs` for operator investigation and
are not exposed by this public endpoint. `/api/health` remains a liveness check.

Listing/detail responses already include each project's `last_seen`: its last
successful observation timestamp. Calculate observation age from that timestamp,
not from the source's most recent run, which may have failed or been partial.
Failed or unobserved projects retain their previous facts and `last_seen`; absence
from a collection never creates a closure. All visitor APIs read stored SQL data
and never invoke collectors.

Verification uses saved portal fixtures and a dedicated `housing_test` SQL
database to exercise all four real parsers together, repeat refreshes, partial
results, isolated failures and latest-source reporting. See ClickUp
[08 — Orchestrate collection and record source health](https://app.clickup.com/t/z8tj1hfjez).

## Scheduled collection and subscriber channel alerts

Apply migration `007_project_notifications.sql` before using updated collectors.
The first **complete successful** run for each source establishes its notification
baseline without sending existing listings as new alerts. Partial or failed runs
cannot establish a baseline. Afterward, newly confirmed open projects,
unknown/closed/upcoming-to-open transitions, and price/application-date changes
to open projects queue messages in the same SQL transaction as the observation.
Names, images, developer details, and fluctuating unit counts do not trigger alerts.

Add the project bot to one Telegram channel/group and allow it to post. Use the
Bot API chat ID (a channel ID often starts with `-100`), which can differ from
the number in Telegram Web's URL. Set `TELEGRAM_SUBSCRIBER_CHAT_ID` privately.
Each alert includes the project name, scheme, available area and official link.
Subscribers join that channel/group; individual bot subscriptions are not implemented.

Both manual combined collection and the daily timer attempt pending deliveries
after collecting all sources. Delivery failures are stored as safe error types
and retried on the next refresh, without undoing collection. Successful messages
record their Telegram message ID and delivery time and are not sent again.
The last delivery error remains recorded even after a successful retry.
The logs bot reports every source collection outcome, including success. It also
reports each attempted subscriber delivery as success or failure, with the
notification ID, project alert text, and safe error description when applicable.
Retries produce a new delivery report; already delivered events do not. Logs-bot
failures do not stop collection or subscriber delivery.
Concurrent workers lock each delivery row. A process failure after Telegram
accepts a message but before SQL records success can still cause a duplicate;
Telegram's `sendMessage` has no idempotency key.

Normal tests use fake Telegram settings and saved portal fixtures. To verify real
HTTP delivery against the local simulator without sending messages:

```bash
postman simulation run postman/simulations/notifications.sim.yaml --port 4900
# In another terminal, with the dedicated housing_test database configured:
TELEGRAM_SIMULATION_URL=http://127.0.0.1:4900/telegram just test-sql
```

The simulator models the official Bot API `sendMessage` contract from
<https://core.telegram.org/bots/api#sendmessage>, including HTTP 403 and HTML 500
failures. It uses fake credentials only and is never deployed publicly.

Release verification still requires a live production refresh, a channel delivery
check, observation of the 09:00 timer, and frontend/API/SQL smoke checks. Passing
fixture and simulator tests does not establish those live results.
