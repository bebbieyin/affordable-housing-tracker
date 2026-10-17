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

## Fixtures

Developer parser fixtures retain only the labelled name sections from official
pages. Their URLs and capture times are in `tests/fixtures/developer_metadata.json`.
