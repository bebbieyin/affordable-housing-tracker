# PR1MA Central Region source investigation

Investigated **13 October 2026 (Asia/Kuala_Lumpur)** for
[06 — Scrape PR1MA Homes → Central Region only](https://app.clickup.com/t/z8tj1hfjcb).
**Task acceptance and live data syncing are pending written reuse permission.**

## Access prerequisite

The official [terms](https://www.pr1ma.my/terms-conditions), sections 3.11–3.12,
require prior written consent for linking and restrict redistribution and storage
in another website or electronic retrieval system. An empty Disallow in
[robots.txt](https://www.pr1ma.my/robots.txt) does not override these terms.
Obtain and verify permission covering this tracker before running the collector,
committing captured source fixtures or publishing PR1MA data/images/links.
No PR1MA content has been imported into the application database by this change.
The collector is manual, with no HTTP handler, timer or scheduled activation.

## Inspected source structure

The official Homes navigation points to `/region/central`, with state panels
`state-B` (Selangor), `state-W` (W.P. Kuala Lumpur), and `state-F` (W.P. Putrajaya).
The inspected HTML contains all three panels in one response, without pagination.
Putrajaya currently has an explicit empty result; no project was invented for it.
Featured properties outside these panels include other regions and are excluded.
Card territory text must also match its panel. No nationwide catalogue or featured
project is fetched by the prepared collector.

Details use `/properties/<slug>`. No verified immutable project ID was exposed;
the canonical detail URL supplies shared persistence's fallback identity.
A later URL rename will need an explicit identity migration to prevent duplication.
Only successful detail observations advance `last_seen`. Errors preserve previous
records and cannot infer closure from absence.

The detail title supplies the name. The catalogue supplies territory and locality;
developer and sales-gallery addresses must not replace project areas.
The starting price is a minimum, not a maximum. The project map iframe under
`.access-section .map` supplies decimal coordinates where present; sales-office
and footer maps are ignored. Missing dates, prices and coordinates remain unknown.
Construction completion and key handover are not application dates.
The application starting point is the official detail page; interest forms and
login pages are not fetched or submitted.

## Status interpretation

The inspected detail badge for Bandar MADANI Bukit Jalil says
**Open For Registration**. This explicit project registration label maps to open.
**Fully Sold**, seen on Cyberjaya 2, maps to closed because no homes remain
available. **Open for Sale**, **Limited Unit**, and generic interest forms do not
establish an application opening and remain unknown. Catalogue presence alone
never establishes open status. Registration intent does not establish eligibility
or approval for an applicant.

## Verification and remaining acceptance work

`tests/fixtures/pr1ma/` contains invented examples matching the inspected markup,
clearly identified as synthetic in metadata. They cover all three territories and
out-of-scope cards, including a hypothetical Putrajaya project. They are not dated
captures or production seed data. Tests cover scope, explicit and ambiguous
status, missing fields, duplicate links, partial failures, access stops, stored
rechecks, and frontend scheme/territory/map filters.

After reuse permission is verified:

1. Capture dated, sanitized catalogue/detail fixtures and metadata.
2. Compare parser output with a small permitted live smoke check.
3. Apply existing database migrations, run the manual Central collector and inspect
   recorded outcomes and the API. Do not substitute fixture data for live records.
4. Record evidence here before accepting task 06 or proceeding to task 07.

No new schema migration is required: the existing projects schema accepts source
and scheme `pr1ma`, canonical URL identity, and all parsed optional fields.

Local verification on 13 October 2026: `just check` passed 118 backend tests,
including the dedicated `housing_test` SQL integration cases, and 10 frontend
tests plus the production build. The migration runner confirmed
`001_observations.sql` and `002_project_image.sql` on the local `housing` database.
The local Functions API returned 130 confirmed-open existing listings and Vite
served the dashboard. This confirms existing database/website connectivity;
it is not evidence of a PR1MA live import. No Azure migration or deployment ran.
