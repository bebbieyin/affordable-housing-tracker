# RUMAWIP / Residensi Wilayah source notes

Verified **13 October 2026 (Asia/Kuala_Lumpur)**. This implements ClickUp
[05 — Scrape RUMAWIP / Residensi Wilayah](https://app.clickup.com/t/z8tj1hfjc2),
after task 04's acceptance tests and documented live smoke check passed.

## Source and access

- The current official public [catalogue](https://residensiwilayah.jwp.gov.my/projek)
  and `/projek/<opaque-id>` detail pages are server-rendered HTML. Requests and
  BeautifulSoup suffice; no public JSON feed/API was exposed in the sampled pages.
- The [official notice](https://residensiwilayah.jwp.gov.my/notis) identifies
  Residensi Wilayah as formerly RUMAWIP. Use source and scheme `rumawip` for both
  names, with the exact opaque project ID. Name changes do not create a new project.
  Older manuals reference the former `residensiwilayah.kwp.gov.my` host; do not
  crawl legacy hosts or image hosts, or assume their IDs match current projects.
- [robots.txt](https://residensiwilayah.jwp.gov.my/robots.txt) returned HTTP 200
  with `User-agent: *` and an empty `Disallow`. The shared HTTP client checks this
  policy each run, identifies itself, spaces page requests by at least one second,
  and respects longer delays. It stops on robots denial, redirects, 401/403 or 429.
- The official copyright notice restricts commercial reuse without written
  permission. This collector extracts factual public listing fields for this
  discovery project; commercial reuse requires the portal owner's permission.
  It does not authenticate, submit applications or retrieve applicant information.
- Pagination uses `.pagination a[rel="next"]`. Captured pages 1, 2 and 10 verify
  forward traversal and a disabled last-page next control. Do not hardcode the
  page count. An inaccessible or unrecognized catalogue is a failure, not proof
  that projects have closed.

## Field interpretation

- The detail heading supplies the project name. The `.project-details-summary`
  map-marker field supplies locality and territory (`Kuala Lumpur`, `Putrajaya`,
  or `Labuan` where supplied). Preserve official area text; do not substitute the
  developer address or infer a district.
- `Pilihan Kediaman` table rows supply the offered prices. Store the minimum and
  maximum of those official unit prices; for a single offered price both are equal.
  Pandanmas supplies RM280,000 and RM300,000 as separate types.
- `Tarikh Buka Permohonan` and `Tarikh Tutup Permohonan` supply application dates
  in English abbreviated-month format. `Tiada Maklumat` stays unknown.
  `Tarikh Dijangka Siap` is construction completion, never an application deadline.
  It is stored as `expected_completion` from `2032-04-30`, `30-06-2030` or
  `31/01/2026` (day first); any other format fails the project's check.
- The official Google map iframe supplies a literal latitude/longitude pair.
  Preserve it at SQL precision. No geocoding or invented coordinates.
- J Satin (Fasa 1) supplies garbled degrees/minutes/seconds text in its map URL.
  Keep its coordinates unknown while retaining the valid open listing.
- Link to the official project detail as the application starting point so users
  retain project context. Its apply link leads to login; collecting never follows it.

## Status evidence

- **Permohonan dibuka** on the detail-page badge means `open`.
  [Radium Evara](https://residensiwilayah.jwp.gov.my/projek/SgXzLIpQvWW2ZbkFlMq2bxHuXMMgX1)
  has this badge and an application window from 2 September 2026 to 23 July 2029.
- **Permohonan ditutup** means `closed`.
  [Vista Melati](https://residensiwilayah.jwp.gov.my/projek/OexOepsxVC2tQfK3Esy6u6TX0aDwkM)
  has this badge, with applications ending 15 August 2026.
- The official catalogue's `status=Draf` option is labelled **Permohonan akan
  dibuka**. [Cengkih](https://residensiwilayah.jwp.gov.my/projek/bgcyLMwMXdjfi5e4hZDS7f6ZTH0K5M)
  is the sole current result and says **Projek akan dibuka** on its card. Map these
  labels, including the untranslated `project.draf` label, to `upcoming`.
  Its detail has no application dates: they remain unknown. Catalogue evidence
  supplies upcoming status when a detail badge is absent; an explicit detail
  opening or closure takes precedence. This does not claim applications are open.
- Stock, catalogue presence and login-link availability alone never mean `open`.
  Unrecognized/absent badge text stays unknown unless a complete valid application
  window establishes status through shared Malaysian-calendar normalization.
  Verified explicit status takes precedence over dates.

## Fixtures and verification

`tests/fixtures/rumawip/metadata.json` records exact URLs, UTC capture times and
sanitization. Fixtures contain factual project fields, listing cards and pagination;
forms, scripts, images, developer contacts and marketing descriptions were removed.
Modified copies in tests are synthetic cases, not additional live evidence.

A small permitted live smoke check at **2026-10-12 16:07 UTC** (13 October,
00:07 MYT) fetched the first catalogue and two details. The catalogue contained
nine cards and a next-page link. Both details matched parsed fixtures exactly:

| Project | Area | Status | Price | Coordinates |
| --- | --- | --- | --- | --- |
| Radium Evara | Kepong, Kuala Lumpur | Open | RM299,990 | 3.229237, 101.647667 |
| Vista Melati | Wangsa Maju, Kuala Lumpur | Closed | RM300,000 | 3.221599, 101.726651 |

Offline tests cover open/closed/unknown status, missing optional fields, real
pagination, duplicate cards, naming variants, partial failures and access stops.
The SQL integration test covers renaming and repeated observations without
project duplication, history preservation, and failure leaving `last_seen` and
application status unchanged. Existing shared persistence also covers partial
runs retaining unobserved projects. Frontend tests cover the scheme label,
area filter and map links for these collector results.

No full production collection, deployment, timer or Telegram delivery is included.

A full local collection on 13 October 2026 saved 88 projects, then a targeted
live recheck recovered J Satin (Fasa 1) after the unsupported-coordinate fix.
The local database now has 89 Residensi Wilayah projects: 11 open, 77 closed and
one unknown. The combined listing API returns 130 open homes. The original
partial run and its error remain recorded alongside the successful recovery.

Public discovery shows only confirmed-open projects. Draft/upcoming, closed
and unknown projects remain stored for history but are excluded from listings.
The local listing API returns 130 open projects. A live draft-only catalogue
and Cengkih detail recheck confirmed upcoming status without application dates.
