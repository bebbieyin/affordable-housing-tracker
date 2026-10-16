# Rumah Selangorku source verification — 12 October 2026

The collector reads public, server-rendered HTML from
<https://ehartanah.lphs.gov.my/projects>. It does not sign in, submit an
application, download applicant documents, or use protected endpoints.

## Catalogue and access

- The [public robots policy](https://ehartanah.lphs.gov.my/robots.txt) returned
  HTTP 200 with `User-agent: *` and an empty `Disallow`. Each collection checks
  this policy again and uses the shared identifiable Requests session, bounded
  timeouts and at least one second between requests.
- The homepage, catalogue and FAQ expose no separate scraping terms link.
  Their footer contains a liability disclaimer and copyright notice. Robots
  permission is not a licence to republish the portal wholesale. Store project
  facts and official links; fixtures retain only the markup needed for tests.
- No documented public project API was linked from these pages. The source
  renders cards and pagination directly in HTML, so browser automation is
  unnecessary. The district lookup AJAX endpoint is not needed.
- The catalogue's GET form identifies `projek_type=R01` as **Rumah Selangorku**,
  `K01` as **Komersial Mampu Milik**, and `C01` as **Kedai / Industri Mampu Milik**.
  Traverse only R01 and K01. At capture, these had 11 and 7 numbered pages.
  Follow the explicit `aria-label="Next"` anchor; do not hardcode page counts.
- Current cards link to `/projects/<opaque-id>`. Older `/index.php/projects/`
  URLs also return public details. Canonicalize both to `/projects/<opaque-id>`
  and preserve the exact opaque ID for stable identity.

## Field interpretation

- Use the detail title and housing-category badge, not name-based guesses.
- Catalogue cards supply `locality, district, state`. `TIADA` means missing.
  The address below a detail heading is sometimes the developer's address:
  Citra's card says Klang while its detail address says Bandar Baru Bangi.
  Never use that address to overwrite the card's area.
- `Dari RM ...` supplies a **minimum** price. It does not establish a maximum.
- The Google map iframe supplies a literal latitude/longitude pair when present.
  Preserve that pair; do not geocode names or developer addresses. Some captured
  projects have no map, so their coordinates remain unknown. Some put longitude
  first (`101.52836,2.84859`); a first value above 90 cannot be a latitude, so
  that pair is swapped back. Degrees/minutes/seconds text stays unknown.
- `Tarikh Projek Jangka Mula` and the ambiguous `Tarikh` are not labelled
  application dates. Keep application start/end unknown. Their formatting also
  varies; do not use them to derive application status.

## Application status evidence

- [Armani Putra SOHO](https://ehartanah.lphs.gov.my/projects/a2nGw1lw) and
  [Seri Temenggung B](https://ehartanah.lphs.gov.my/projects/ZJlGaZ97) explicitly
  say **Unit terhad — mohon segera** in `.baki-unit-callout__hint`. This is an
  instruction to apply now, so those observations are `open`.
- [Citra LPHS](https://ehartanah.lphs.gov.my/projects/Z9EpAevk) shows available
  stock without that instruction: `unknown`. Being listed or having stock alone
  does not confirm an application opening.
- [Seri Temenggung C](https://ehartanah.lphs.gov.my/projects/3R90kjvD) shows
  **Penuh / Tiada Baki**, a stock indicator, not an explicit application-closed
  notice: `unknown`. Do not turn exhausted stock into a confirmed closure.
- The [official FAQ](https://ehartanah.lphs.gov.my/faqs), especially questions
  6, 9 and 10 under “Lain-lain Pertanyaan”, distinguishes waiting-list
  registration, available stock and upcoming projects awaiting APDL. It also
  distinguishes LPHS and developer registration. Link to each official detail
  page rather than inventing a universal direct application URL.
- No explicit application-closed notice, upcoming-application notice, or
  complete application-date window was found in the sampled public pages.
  There is therefore no verified LPHS mapping for `closed` or `upcoming` yet.
  Those statuses remain supported by shared normalization/persistence tests;
  the Rumah Selangorku parser conservatively emits `unknown` for unverified evidence.

## Evidence and verification

`tests/fixtures/rumah_selangorku/collector_metadata.json` records individual source URLs,
actual capture timestamps and sanitization. Fixtures cover both categories,
explicit apply-now messages, ambiguous and exhausted stock, real pagination,
missing coordinates, and construction dates. Modified fixture copies in tests
cover absent fields and duplicate cards; they are not represented as real
portal examples.

A failed catalogue/detail/robots request records a failed or partial run.
Redirects, HTTP 401/403, and HTTP 429 stop further requests to the portal;
other page failures retain successful details and allow the other category.
Previously stored projects are retained; `last_seen` advances only for details
successfully fetched and parsed. Collection never infers closures from absence.

A permitted live smoke check at **2026-10-12 13:12 UTC** fetched only each
category's first catalogue page and one detail page. It confirmed:

| Project | Scheme | Area | Minimum price | Application status | Coordinates |
| --- | --- | --- | --- | --- | --- |
| Citra (LPHS), Z9EpAevk | Rumah Selangorku | Klang, Klang, Selangor | RM290,000 | Unknown | 3.016321, 101.497579 |
| Armani Putra SOHO, a2nGw1lw | Komersial Mampu Milik | Dengkil, Sepang, Selangor | RM230,000 | Open (explicit apply-now message) | 2.894276, 101.698523 |

Both first pages supplied category-preserving next-page links. No complete
production scrape was run; source parsing and SQL integration used the saved
fixtures and a dedicated local test database. No production rows were changed.
