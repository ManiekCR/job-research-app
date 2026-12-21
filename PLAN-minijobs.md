# Minijob board — plan

A separate board at `/minijobs` for Minijobs near Dahlem / Steglitz or remote, isolated from the current job search.

## Decisions

| Topic | Proposal | Why |
|---|---|---|
| Storage | New tables `minijobs` and `minijob_runs` | No existing query changes. A `kind` column on `jobs` would need a filter in every one of them; a missed one leaks Minijobs into the dashboard, or scores them against the tech CV (`db.get_unscored_jobs`). |
| Collection | New `worker/minijobs_main.py` and `.github/workflows/minijobs.yml` (`workflow_dispatch` only) | `main.py`, `filters.py`, `SOURCE_MODULES` and `scrape.yml` stay as they are. |
| Scoring | No LLM in v1. Show all kinds of work, sort by distance and date | €0, and the score invariant is untouched. |
| Pipeline | A `status` column: `new`, `saved`, `applied`, `dismissed` | A Minijob doesn't need Kanban, CV generation or contacts. |
| Dashboard | Unchanged | Can get one tile later. |

No CV or letter generation: you already have a Minijob CV to send.

## Type of work

Each row shows a category and an occupation, and the board filters on category.

- **Occupation:** `hauptberuf`, present on each result ("Verkäufer/in").
- **Category:** `berufsfeld` ("Verkauf", "Reinigung", "Büro und Sekretariat"). Results don't carry it, so the adapter reads the category list from `facetten.berufsfeld.counts`, then searches once per category and tags what comes back. Tested at 8 km around 12165: 17 categories, all 27 jobs tagged, none twice. It costs one extra request per category.
- A job that no category search returns is kept, with an empty category.

## Sources

All sources of the main search, plus the Bundesagentur für Arbeit. Each gets its own Minijob adapter in `worker/minijob_sources/`, so the existing adapters in `worker/sources/` don't change.

Measured on 2026-12-21 (28 days):

| Source | How to search | Result | Location |
|---|---|---|---|
| Adzuna | `what=minijob`, `where=Dahlem` / `Steglitz`, `distance=8` | API counts 1,295 and 1,572 (overlapping). Of 207 fetched, 200 are within 8 km | Coordinates |
| Arbeitsagentur | see below | 15 (14195) and 27 (12165) | Coordinates |
| Indeed (JobSpy) | `minijob`, Steglitz | 16 of 25 mention Minijob | Mostly just "Berlin" |
| LinkedIn (JobSpy) | `minijob`, Steglitz | 4 of 25 mention Minijob | District at best |
| Xing | `/jobs/minijob-jobs-in-berlin` (and `aushilfe`) | 20 per page, some months old; `aushilfe` is mostly not Minijobs | City |
| Arbeitnow | filter the feed by text | 0 of 1,500 | City |
| Greenhouse, Lever | filter the company boards by text | 0 | City |

Rules that follow:

- **Minijob check:** Arbeitsagentur (`arbeitszeit=mj`) and Adzuna (searched for `minijob`, descriptions cut at 500 characters) are trusted. Other results must say "Minijob" or "geringfügig".
- **Distance:** computed in code from coordinates. Without coordinates, the job is kept if it is in Berlin and shown as "distance unknown".
- **Duplicates:** the same company and title from several sources is one row, with `sources_seen`.
- **Type of work:** Arbeitsagentur gives it. For the other sources, a keyword rule on the title assigns the same category names, else "Other".
- Adzuna needs more than 3 pages to cover everything; set the cap in PR 1.

## Arbeitsagentur details

Checked with live requests on 2026-12-21.

- `GET https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs`, header `X-API-Key: jobboerse-jobsuche`. The `v4` search returns 403.
- `arbeitszeit=mj` filters to Minijobs. Also used: `wo`, `umkreis` (km), `veroeffentlichtseit` (days), `size`.
- Use a postcode for `wo`. "Berlin Dahlem" is resolved to plain "Berlin" (city centre).
- Volume around 12165 (Steglitz):

  | Radius | Last 7 days | Last 28 days |
  |---|---|---|
  | 4 km | 2 | 5 |
  | 6 km | 3 | 11 |
  | 8 km | 8 | 27 |

  Start with 8 km and 28 days.
- Remote: `arbeitszeit=ho` returns nothing, and `mj;ho` returns far too much (6,257). `was=homeoffice` and `was=remote` work (65 and 41 results in 28 days). Keep a remote result only if `homeofficemoeglich` is true. Quality is mixed (freelance, telesales), but all kinds of work are shown.
- Useful fields: `referenznummer` (unique id), `stellenangebotsTitel`, `firma`, `stellenlokationen` (address and coordinates), `datumErsteVeroeffentlichung`, `externeURL` (not always present), `festgehalt` with `verguetungsangabe` (pay, when stated).
- Description: `/v4/jobdetails/<base64 referenznummer>` works; `v6` failed. Not needed for v1.

Risks: this is the API behind the public website, not a documented developer product, and its terms have not been reviewed. Versions change, so the adapter must fail soft.

## Data model

`minijobs`: `id`, `user_id`, `source`, `sources_seen`, `external_id`, `title`, `company_name`, `category`, `occupation`, `location`, `postcode`, `lat`, `lon`, `distance_km`, `is_remote`, `url`, `hourly_pay_min` and `hourly_pay_max` (nullable), `posted_at`, `status`, `first_seen_at`, `last_seen_at`. Unique on `(user_id, source, external_id)`.

`minijob_runs`: same shape as `scrape_runs`.

The migration enables RLS on both (owner policy) and adds `minijob_runs` to the `supabase_realtime` publication so the button can follow progress.

A rescan updates `last_seen_at` and never overwrites `status`.

## Steps (one branch and PR each)

### PR 1 — Collection
1. Migration (Claude writes it).
2. `worker/minijob_sources/`: `base.py` (the `Minijob` type), then one file per source, starting with `arbeitsagentur.py`, `adzuna.py` and `jobspy_source.py`, then Xing, Arbeitnow, Greenhouse and Lever.
3. `worker/minijobs.py` (pure): haversine distance to the nearer of Dahlem and Steglitz, remote rule, Minijob check, category rule, de-duplication.
4. `worker/minijobs_main.py` and the workflow. The workflow needs the Supabase secrets, `APP_USER_ID` and the Adzuna keys.
5. pytest with saved JSON fixtures, no network.

The button can only dispatch the workflow once `minijobs.yml` is on `main`.

### PR 2 — Board
1. `web/src/app/minijobs/`: `page.tsx`, `actions.ts` (trigger, set status), run button.
2. Filters: type of work, near me / remote, maximum distance, status (dismissed hidden by default).
3. Each row: title, type of work, company, district, distance, date, pay if stated, link to the posting.
4. Nav entry in `app-shell.tsx`. The phone tab bar goes from four to five entries; check it on a narrow screen.

The run button is a small copy of `ScrapeButton`, so the existing one is not touched.

### PR 3 — Only if wanted
A dashboard tile.

## Existing files that change

`web/src/components/app-shell.tsx` (nav), possibly `icons.tsx`, and `README.md` / `CLAUDE.md` docs. Everything else is new.

## Good to know

The Minijob limit is €603 per month in 2026 and €633 from 1 January 2027 ([Deutsche Rentenversicherung](https://www.deutsche-rentenversicherung.de/DRV/DE/Ueber-uns-und-Presse/Presse/Meldungen/2026/261209_minijob_grenze_erhoeht.html), checked via search results). If the board shows the limit, keep it as a dated constant.

## Answered (2026-12-21)

- 8 km around Dahlem and Steglitz.
- All kinds of work, with the type visible.
- An existing CV is used, so nothing is generated.
- German-language postings are fine.
