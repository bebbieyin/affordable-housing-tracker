# Affordable Housing Tracker — Agent Instructions

## Purpose and scope

Build a simple system for first-home buyers in Malaysia to discover affordable
housing projects that are currently open for application. Use official
government housing portals as the source of truth.

Included schemes:
- Rumah Selangorku, including Komersial Mampu Milik.
- RUMAWIP / Residensi Wilayah
- PR1MA, limited to the official portal's Homes → Central Region section:
  Selangor, W.P. Kuala Lumpur, and W.P. Putrajaya. Do not expand to nationwide.
- Residensi Madani.

Keep the experience easy to understand for people unfamiliar with the schemes.
Link users to the official application pages; this system does not submit
housing applications or determine official eligibility.

## Tech stack and architecture

- **Frontend:** React + TypeScript + Vite, hosted on Azure Static Web Apps Free.
  Build the public dashboard for browsing, searching, filtering, and mapping
  housing projects, plus the scheme guide.
- **Backend:** Python on Azure Functions **Flex Consumption** for new deployments.
  Use HTTP triggers for listing, detail, filter, and history REST APIs, and timer
  triggers for collection and monitoring. Deploy the Function App as a standalone
  resource, separate from Static Web Apps.
- **API boundary:** The frontend calls the standalone Functions HTTPS endpoint
  directly; configure CORS for the frontend origins. Static Web Apps Free does
  not support linked standalone backend integration. The backend owns database
  access and business logic; never expose database credentials or Function admin
  keys in frontend code.
- **Database:** Azure SQL Database, using the free offer where eligible. Store
  listings, application status, prices, locations, historical changes, monitoring
  runs, and notification history. Use version-controlled schema migrations.
- **Scraping:** Python with HTTPX or Requests and BeautifulSoup. Choose one HTTP
  client rather than adding both without a need. Prefer official APIs, feeds,
  and permitted HTML extraction; use browser automation only when necessary and
  permitted. Keep source-specific scrapers modular and independent of HTTP API
  handlers, sharing normalized data and persistence.
- **Notifications:** Telegram Bot API. Alert on confirmed openings and
  meaningful changes to open listings, such as price or application deadlines;
  do not alert on cosmetic page changes.
- **Repository and deployment:** Git + GitHub monorepo with GitHub Actions CI/CD.
  Docker Compose is optional for local development; production uses Azure-managed
  services and does not require Docker. Record the deployed Git commit SHA.
- **Infrastructure as code:** Use Terraform for all Azure infrastructure and
  resource configuration, including hosting, Azure SQL, storage, identity,
  networking, and observability. Keep Terraform code version-controlled and run
  infrastructure deployments through GitHub Actions.
- **Costs and configuration:** Prioritize Azure free allowances and scale-to-zero
  services; leave Functions always-ready instances disabled unless approved.
  Check eligibility and limits before deployment, including required Functions
  storage and logging costs; free allowances do not guarantee zero total cost.
  Keep credentials in environment variables or Azure-managed secrets.
- **History and observability:** Preserve historical property information. Track
  `first_seen`, `last_seen`, and source URLs; advance `last_seen` only when a
  project is successfully observed. Log scraper runs, failures, and code versions.

## Delivery scope

### Discovery web app

- Scrape the included official portals and show projects confirmed as open for
  application, grouped or filterable by housing scheme.
- Allow filtering by area using the available state, district, or locality data.
- Show project locations on a map. Keep map results consistent with list filters.
  Never invent coordinates; keep projects with unknown locations in the list
  and clearly indicate that their map location is unavailable.
- Show the project name, scheme, area, application status, official source link,
  and last successful check time. Include price and application dates when the
  official portal provides them.
- Provide a simple guide page comparing the schemes and explaining their
  eligibility requirements and application process. Cite official sources and
  show when the guidance was last verified; do not hardcode unverified rules.
- Make the app usable on mobile, with clear loading, empty, and error states.

### Monitoring and Telegram alerts

- Keep subscriber-facing project alerts separate from operator alerts about
  partial or failed collector runs. A delivery failure must not stop collection.
- Reuse the discovery collectors and normalized project data for monitoring.
- Run the scraper daily at **09:00 Asia/Kuala_Lumpur (UTC+08:00)**. Configure the
  Azure Functions timer in UTC with NCRONTAB `0 0 1 * * *` (01:00 UTC).
  Do not set `TZ` or `WEBSITE_TIME_ZONE` on Linux Flex Consumption.
- Notify subscribed users through Telegram when a newly discovered project is
  confirmed open for application, or a known project changes to open. Also notify
  users of meaningful changes to open listings, such as price or deadline changes.
- Establish an initial baseline without sending a backlog of existing listings.
- Persist project identity, application status, and notification history so
  repeated runs and restarts do not resend the same opening or change event.
- Include the project name, scheme, area, and official application link in alerts.
- Record collection and delivery failures. A failed scrape must not create a
  false opening alert or mark existing projects as closed.

## Data and scraping boundaries

- Keep portal-specific collection and parsing separate from shared project
  normalization, web presentation, and Telegram delivery. Use ordinary modules;
  do not introduce a plugin framework or separate services without a concrete need.
- Fetch centrally and serve stored results. Do not scrape government portals
  on every visitor request.
- Preserve source URLs, source project identifiers when available, and successful
  observation timestamps. Use stable identity rather than project names alone.
- A listed project is not necessarily open for application. Require explicit
  official status or application dates; treat ambiguous status as unknown.
- Keep missing values unknown. Do not infer prices, eligibility, deadlines, or
  precise locations from unrelated projects.
- Preserve the last successful results when collection fails and show their age.
- Respect portal terms, robots.txt, and rate limits. Prefer official public APIs
  when available. Do not bypass authentication, CAPTCHAs, or anti-bot protections.
- Verify current portal URLs, status meanings, and eligibility rules against
  official sources when implementing or updating them.

## Working principles

- Inspect relevant code before editing. Make the smallest change that solves the
  request; do not refactor or clean up unrelated code.
- Match existing conventions and tooling. Prefer existing dependencies and
  straightforward solutions; avoid speculative features and one-use abstractions.
- Never define a function inside another function. Keep Python imports at the
  top of the file.
- Flag plausible out-of-scope edge cases or obvious maintenance traps briefly
  instead of silently adding handling or redesigning the system.
- Do not introduce paid services without approval. Keep secrets in environment
  configuration; never commit or log credentials, Telegram tokens, or private
  subscriber information.
- When a branch or request includes a ClickUp task ID, read that task's
  description, acceptance criteria, and dependencies before changing code. Use
  it to clarify scope, but verify implementation details against the repository.
- Keep detailed setup and usage in `README.md`. Keep this file focused on durable
  instructions, rather than task plans or full architecture documentation.

## Development and verification

The repository contains the React discovery dashboard and scheme guide, stored-
data listing/detail/filter/history APIs, Azure SQL migrations, all four portal
collectors, the combined collector runner and source-health API, and Terraform
infrastructure. The map view pins matching projects with official coordinates
on free OpenFreeMap tiles (MapLibre GL JS). Application publishing workflows, the
daily collection timer and one-channel
Telegram project alerts are implemented. Production rollout and live release
verification remain pending. Individual bot subscriptions are outside the current
scope. Keep setup commands in `README.md` and
`justfile` current.

- Setup: `just setup`.
- Quality checks: `just check` (Ruff lint/format checks, Bandit, Pytest, frontend
  type checking/build, and frontend tests).
- SQL integration tests: `just test-sql` with `SQL_TEST_CONNECTION_STRING`
  pointing to the dedicated `housing_test` database.
- Manual collection: `just collect`; schema migrations: `just db-migrate`.
- Infrastructure checks: `just infra-check` (Terraform format/validation, mocked
  architecture plan, and Checkov; no Azure deployment).
- Targeted tests: `uv run --frozen --group test pytest <test-path>`.
- Add meaningful tests for changed behavior. Use saved portal fixtures for parser
  tests rather than depending on live websites in the normal test suite.
- For relevant changes, verify status interpretation, area filters, map/list
  consistency, change detection, and duplicate-alert prevention.
- Follow the conventional commit and branch guidance in `README.md` when creating
  commits or branches. Do not invent a ClickUp task ID.
- Merge pull requests using rebase and merge (`gh pr merge --rebase`).
- Report what changed, why, what was actually verified, and any remaining
  limitations. Keep explanations short and in plain language.
