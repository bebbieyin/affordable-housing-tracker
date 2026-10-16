# Developer-name coverage — 15 October 2026

Full live collection of the configured public catalogues and their project
details, including open, closed, upcoming and unknown application statuses.
PR1MA is limited to Central Region (Selangor, Kuala Lumpur and Putrajaya).
Requests used the existing robots checks, identifiable user agent and pacing.

Latest completion: 2026-10-15T14:26:38.846062+00:00 (UTC; Malaysia time is UTC+08:00).

| Scheme | Successfully checked | Developer found | Developer missing |
| --- | ---: | ---: | ---: |
| Rumah Selangorku | 171 | 171 | 0 |
| Komersial Mampu Milik | 114 | 114 | 0 |
| RUMAWIP / Residensi Wilayah | 89 | 89 | 0 |
| PR1MA — Central Region | 12 | 0 | 12 |
| Residensi Madani | 8 | 8 | 0 |

## Projects without an explicit developer name

These pages were successfully fetched. The official detail did not explicitly
identify a developer. Missing names remain `null`; they are not inferred from
project branding, email domains or contact companies.

### PR1MA — Central Region

- [BANDAR MADANI BUKIT JALIL](https://www.pr1ma.my/properties/bandar-madani-bukit-jalil) — open.
- [RESIDENSI ALAM DAMAI](https://www.pr1ma.my/properties/residensi-alam-damai) — open.
- [RESIDENSI ASTRUM AMPANG](https://www.pr1ma.my/properties/residensi-astrum-ampang) — open.
- [RESIDENSI BANDAR BUKIT MAHKOTA](https://www.pr1ma.my/properties/residensi-bandar-bukit-mahkota) — open.
- [RESIDENSI BRICKFIELDS](https://www.pr1ma.my/properties/residensi-brickfields) — closed.
- [RESIDENSI CYBERJAYA](https://www.pr1ma.my/properties/residensi-cyberjaya) — closed.
- [RESIDENSI CYBERJAYA 2](https://www.pr1ma.my/properties/residensi-cyberjaya-2) — closed.
- [RESIDENSI JALAN JUBILEE](https://www.pr1ma.my/properties/residensi-jalan-jubilee) — open.
- [RESIDENSI KAJANG UTAMA](https://www.pr1ma.my/properties/residensi-kajang-utama) — open.
- [RESIDENSI NEXUS KAJANG](https://www.pr1ma.my/properties/residensi-nexus-kajang) — closed.
- [RESIDENSI SELANGORKU LAKEFRONT HOMES](https://www.pr1ma.my/properties/residensi-selangorku-lakefront-homes) — closed.
- [SkyAwani PRIMA Residences](https://www.pr1ma.my/properties/skyawani-prima-residences) — open.

Cyberjaya 2 mentions Gadang Land Sdn Bhd for key-handover enquiries.
That does not explicitly identify it as the developer, so its name remains unknown.

## Collection failures

- Rumah Selangorku: [131231233](https://ehartanah.lphs.gov.my/projects/aelB1E2n),
  Kapar, Klang, Selangor. Its detail returned HTTP 404. The
  [catalogue card](https://ehartanah.lphs.gov.my/projects?projek_type=R01&page=6)
  also displays “TEST FPX” as secondary text. No successful detail observation was
  stored, and no developer name was inferred from that text.
  The Selangor run is recorded as partial; the other three runs succeeded.

## Local storage and verification

Migration `003_project_developer.sql` was applied to the local `housing` database.
Collected observations were persisted through the existing collection recorder:
394 successful project observations, 382 with developer names. Of the 144 open
projects returned by the local listing API data reader, 137 have developer names;
the remaining seven are PR1MA.
No Azure migration or deployment was performed.

The collection used the modified working tree based on `c1d3b53b51dc1db7773411cf4baee12b7a4d1226`;
the run ledger records that base commit because the change is not committed yet.

| Collector | Local run ID |
| --- | --- |
| pr1ma | `373f863c-1543-4687-b2e9-68df71a5ec8e` |
| residensi_madani | `41f88adb-5736-4797-be89-831d0a03f4d9` |
| rumah_selangorku | `1a538067-f606-4437-b672-cdd3436b227c` |
| rumawip | `43a54711-a739-4ad7-9fe1-818a4a73aabb` |

Verification: `just check` passed backend lint/format/security checks, backend
tests, frontend build and frontend tests. `just test-sql` passed the dedicated
`housing_test` integration suite, including developer storage, listing/detail
responses, history and unchanged-observation deduplication.

Developer parser fixtures retain only the labelled name sections from official
pages. Their URLs and capture times are in `tests/fixtures/developer_metadata.json`.
