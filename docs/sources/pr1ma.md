# PR1MA Central Region source investigation

Investigated **13 October 2026 (Asia/Kuala_Lumpur)** for
[06 — Scrape PR1MA Homes → Central Region only](https://app.clickup.com/t/z8tj1hfjcb).
The user confirmed PR1MA permission on 13 October 2026 in this task.

## Access prerequisite

The official [terms](https://www.pr1ma.my/terms-conditions), sections 3.11–3.12,
require prior written consent for linking and restrict redistribution and storage
in another website or electronic retrieval system. An empty Disallow in
[robots.txt](https://www.pr1ma.my/robots.txt) does not override these terms.
The user confirmed permission for this tracker and authorized live collection.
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
available. At the user's request on 13 October 2026, **Open for Sale** and
**Limited Unit** also map to open for discovery, indicating sales availability.
Generic interest forms remain unknown. Catalogue presence alone
never establishes open status. Registration intent does not establish eligibility
or approval for an applicant.

## Fixtures and verification

`tests/fixtures/pr1ma/metadata.json` records dated official captures and expected
facts, alongside explicitly synthetic edge cases. `live_central.html` preserves
Central panels plus out-of-scope featured cards. It has seven Selangor projects,
five Kuala Lumpur projects and an explicit empty Putrajaya result. The hypothetical
Putrajaya project in `central.html` remains synthetic; it is never imported.
There are no live Putrajaya detail fixtures because no projects are listed there.

A permitted live smoke comparison at **2026-10-12 17:22 UTC** (13 October,
01:22 MYT) fetched the Central catalogue and three details. Full parsed observations
matched their sanitized saved fixtures exactly:

The table and fixture expectations below use the updated discovery interpretation
requested on 13 October: sale and limited-unit badges count as open.

| Project | Area | Application status | Starting price | Coordinates |
| --- | --- | --- | --- | --- |
| Bandar MADANI Bukit Jalil | Bukit Jalil, W.P. Kuala Lumpur | Open | Unknown | Unknown |
| Residensi Bandar Bukit Mahkota | Kajang, Selangor | Open (Open for Sale) | RM250,857 | 2.883847, 101.795520 |
| Residensi Cyberjaya 2 | Cyberjaya, Selangor | Closed (Fully Sold) | RM274,000 | 2.900651, 101.642143 |

Scripts, forms, contacts, navigation, footer and marketing descriptions were
removed. No public JSON feed/API was exposed in the inspected catalogue or
sampled details; server-rendered HTML supplies the required facts. No pagination
control exists in the current catalogue; all Central panels arrive together.
The shared client checks robots policy, uses an identifiable user agent and
paces requests; redirects, access denials and throttling stop collection.

Tests cover captured scope and facts, all three synthetic territory cases,
explicit and ambiguous status, missing fields, duplicate links, partial failures,
access stops, real SQL rechecks/failure preservation, and frontend scheme,
territory and map/list filters. A URL rename will need an identity migration.

No new schema migration is required: existing migrations 001 and 002 accept
source/scheme `pr1ma`, canonical URL identity and all parsed optional fields.
Collection is manual; automated scheduling and subscriber-facing Telegram alerts
remain to be implemented.

## Local collection and website sync

On 13 October 2026, migrations 001 and 002 were confirmed on local `housing`,
then a full permitted Central collection succeeded with 12 observations and no
errors. Run `d7891e53-2284-405b-87d5-80e6655127d1` records collector revision
`9594f8ec18b0f4e44aec87ee6c58b67153490c8a`. At that run, before sale and limited-unit
badges were included, PR1MA counts were one open, five closed and six unknown.
The API then returned 131 confirmed-open projects.

Browser verification confirmed the PR1MA filter shows Bandar MADANI Bukit Jalil,
map view retains the same one result with its location unavailable, and the detail
panel links to its official project page. Price, dates and map location remain
unknown rather than filled from another project. `just check` passed 122 backend
tests (including dedicated real SQL integration tests), frontend build and 10
frontend tests. No Azure deployment or Azure database migration was performed.

After including `Open for Sale` and `Limited Unit` on 13 October 2026, a fresh
local collection succeeded with all 12 observations and no errors. Local PR1MA
totals are now seven open and five closed. This run used the modified working
tree based on commit `c3149ee`; the run's SHA records that base commit.
`just check` passed: 110 backend tests, 10 frontend tests, lint, security and
frontend build; 12 SQL integration tests were skipped in this check.
