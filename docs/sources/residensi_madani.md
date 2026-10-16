# Residensi Madani source notes

Verified **13 October 2026 (Asia/Kuala_Lumpur)** for ClickUp
[07 — Scrape Residensi Madani](https://app.clickup.com/t/z8tj1hfjc8).
PR1MA task 06 and its required checks passed; PR #7 is merged.

## Source and access

The official [public catalogue](https://residensimadani.jwp.gov.my/projek)
and `/projek/<id>` details are server-rendered HTML. The homepage identifies
this host as the official application portal. Requests and BeautifulSoup suffice;
no public API/feed was exposed in the sampled markup.

[robots.txt](https://residensimadani.jwp.gov.my/robots.txt) returned HTTP 200,
`User-agent: *` and an empty `Disallow`. Each collection loads this policy and
uses the existing identifiable, paced HTTP client (at least one second between
page requests). Robots denial, redirects, 401/403 and 429 stop collection.
Login, registration and applicant pages are never requested.

The [official copyright notice](https://residensimadani.jwp.gov.my/notis)
restricts commercial reuse without written permission. This collector extracts
public project facts for discovery, not applicant information or marketing copy.
Commercial reuse requires the portal owner's permission.

The captured catalogue has eight cards and no pagination. The collector follows
an explicit `.pagination a[rel="next"]` if supplied; forward traversal, duplicate
cards and invalid pagination are tested using synthetic markup. Those tests do
not claim the current catalogue has multiple pages. Missing catalogue markup is
an error, never evidence that existing projects have closed.

## Field interpretation

- Source/scheme is `residensi_madani`. Identity is the official project URL ID,
  independent of naming; no conflation with PR1MA or Residensi Wilayah projects.
- The detail heading supplies the name. Its map-marker summary supplies territory
  alone or locality plus territory (Melur: `Presint 19, Putrajaya`). Preserve
  locality where provided and normalize territory to the dashboard's `W.P.` names.
  District and unspecified locality remain unknown; do not use developer addresses.
- Offered unit-price rows supply minimum and maximum. Mawar offers RM200,000 and
  RM239,000; keep both rather than replacing them with a general scheme cap.
- `Tarikh Buka Permohonan` and `Tarikh Tutup Permohonan` are application dates.
  English abbreviated months are parsed; `Tiada Maklumat` remains unknown.
  `Tarikh Dijangka Siap` is construction completion, not an application deadline.
  It is stored as `expected_completion`, read like Residensi Wilayah's field
  (`2029-12-31` or `30-09-2028` so far).
- The official Google map iframe supplies coordinates, rounded to SQL precision.
  Absent or nondecimal coordinates remain unknown. Images are retained as official
  catalogue URLs; the collector does not crawl their separate image host.
- Application links start at the project detail to preserve context. Visitors may
  follow its login/apply control themselves; the collector does not authenticate.

## Status evidence

**Permohonan dibuka** means open; **Permohonan ditutup** means closed. The
catalogue's **Permohonan akan dibuka** option and **Projek akan dibuka** labels
mean upcoming. Catalogue presence, available units and login links do not mean
open. Unknown labels remain unknown unless a complete official application-date
window resolves status through shared Malaysian-calendar normalization.

Explicit status takes precedence over dates. For example,
[Metropolitan Kepong](https://residensimadani.jwp.gov.my/projek/11) has a closed
badge even though its listed end date is 31 December 2026; it stays closed.

## Fixtures and verification

`tests/fixtures/residensi_madani/metadata.json` records URLs, UTC capture times
and sanitization. Saved markup retains only catalogue cards and relevant detail
facts; forms, scripts, developer contacts and marketing descriptions are removed.
Synthetic modifications in tests are not additional official evidence.

A permitted full collection on 13 October 2026 fetched eight details with no
errors: three open and five closed. Saved sanitized fixtures and the captured
original HTML produce identical full observations for these sampled details:

| Project | Status | Area | Minimum / maximum | Coordinates |
| --- | --- | --- | --- | --- |
| Serunai (`13`) | Open | Putrajaya | RM200,000 / RM200,000 | 2.892806, 101.683194 |
| Mawar (`12`) | Open | Putrajaya | RM200,000 / RM239,000 | 2.911095, 101.699112 |
| Metropolitan Kepong (`11`) | Closed | Kuala Lumpur | RM200,000 / RM200,000 | 3.218666, 101.646945 |
| Melur (`1`) | Open | Presint 19, Putrajaya | RM200,000 / RM200,000 | 2.895517, 101.691383 |

Tests cover status interpretation, optional missing fields, area formats, dates,
price ranges, map coordinates, identity, pagination, duplicate cards, partial
failures and access stops. A dedicated real `housing_test` SQL test verifies
repeated observations retain identity without extra history, and failed collection
preserves first/last successful times and project facts. Frontend tests verify
scheme/territory filtering and consistent list/map exclusion of closed projects.

Collection is manual. Source orchestration belongs to task 08; daily scheduling
and subscriber-facing Telegram alerts remain to be implemented. No Azure
deployment is included.

## Local database and dashboard verification

A fresh manual collection persisted all eight projects to local `housing`, with
three open and five closed. Run `02267d59-ce0b-4852-805a-c88d9448ece1` records
`success`, eight observations, no errors and exact collector revision
`320018f69da921f9a9c03b33c616d2d96b5aecad`.

The local discovery API now returns 140 open projects. Browser verification
confirmed the Madani scheme and `W.P. Putrajaya` filters show Mawar, Melur and
Serunai; map view retains those same three results. Mawar's detail displays
RM200,000–RM239,000, the 17 July 2026–7 July 2029 application window, supplied
coordinates and its official project link. The existing map remains an area map
with per-project coordinate links; marker-provider selection is still pending.

`just check` passed lint, format, security, 135 backend tests, production build and
11 frontend tests. Its 13 SQL tests were skipped without environment configuration;
all 13 passed separately against the explicitly configured local `housing_test`.
No Azure database migration, Azure deployment, timer or Telegram work was performed.
