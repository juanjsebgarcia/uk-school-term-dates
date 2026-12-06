# Maintaining the data

## The pieces

| Script | What it does |
| --- | --- |
| `scripts/build.py` | Validates all data (structure) and generates the enum, the packaged data and `public/uk-school-term-dates.json`. `--check` for CI, `--validate-only` while extractors run. |
| `scripts/sense_check.py` | Checks the dates are *realistic* per country: pupil days, start and end dates, term and holiday lengths, weekend starts, Friday half-term starts, regional outliers. Errors fail CI. |
| `scripts/coverage_report.py` | Writes [Coverage](coverage.md): what is held, missing, provisional, browser-read. |
| `scripts/fetch_sources.py` | Downloads every registered source, fingerprints its text, and marks authorities whose sources changed or that lack next year's dates. |
| `scripts/check_sources.py` | Probes every source; reports dead ones. |
| `scripts/update_bank_holidays.py` | Merges GOV.UK's bank-holiday feed into the bundled snapshot, keeping years GOV.UK has dropped. |
| `agents/refresh-term-dates.md` | Instructions for the extraction agent. |

## Schedules

- **Monthly** (1st): refresh bank holidays (pull request) and probe every source
  (issue if any died).
- **Twice a year** (2 March and 2 September): fetch the sources, run the
  extraction agent on the authorities that changed or lack next year's dates, then
  run the whole of CI inside the workflow (pull requests opened by the workflow do
  not trigger `ci.yml`) and open one pull request with the check results at the top,
  the agent's report, the sense check and the coverage report. If any check fails
  the PR is titled `[CHECKS FAILED]` and must be fixed before merging. Nothing
  reaches `main` without review.

## The publication window, each September

`data/policy.json` sets `last_academic_year`, the last academic year a release
publishes (today the current year and the next two), and `minimum_years_ahead`, the
number of years after the current one every authority should hold (1: current +
next). The build publishes only years up to the window; later years stay in
`data/term_dates/` for when it moves. It is deliberately a file, not "today + 2", so
builds are reproducible.

Each September, once the new year's dates are in: move `last_academic_year` on one
year, run `make data`, and release. The coverage report lists authorities below the
minimum (not a build failure: a council that has not published yet must not block a
release) and the years held beyond the window. The sense check covers the years the
release publishes.

**Scotland, before moving the window:** for each Scottish year about to be
published, check that every bank holiday in term the council closes for is listed
as a closure. Scottish councils differ (many keep St Andrew's Day and the late-May
holiday as school days), so nothing is assumed: a bank holiday not listed is a
school day. Years extracted before December 2026 were extracted under a brief that
said not to list bank holidays; those inside the window were re-checked on
2026-12-06, the later ones (e.g. Orkney 2029-30) have not been.

`policy.json` also says which countries close on every bank holiday in term
(`bank_holiday_closures`: England, Wales, Northern Ireland) and lists any exceptions
(`bank_holidays_open`). The build fails if GOV.UK's bank holidays do not yet reach
the end of a year it must publish for those countries: refresh them
(`scripts/update_bank_holidays.py`) first.

## By hand, each spring

Some councils block automated downloads; their dates were read in a browser and
the twice-yearly run cannot see changes there. [Coverage](coverage.md) lists them
under "Read in a browser". Re-check those pages by hand when next year's dates
are due.

## Fetching

`scripts/fetch_sources.py` and `scripts/check_sources.py` share one download helper
(`scripts/_http.py`). It uses a standard browser User-Agent and waits briefly between
requests to the same site. A source that still refuses is marked blocked for that
run; blocked sources are listed in the coverage report and checked by hand.

## Rules for the data

- Official sources: the council, the Welsh Government, the Department of Education
  NI, the Education Authority, or a company the council wholly owns to run its
  children's services; and, only as the corroboration fallback below, the council's
  own schools. Never aggregators.
- Never guess a date. If a source's day name disagrees with its date and no second
  official source settles it, leave the year out.
- Council-level days scheduled in advance only; school-chosen INSET days and
  strikes are out of scope.
- **Corroboration is a fallback only.** When a council's own publication of a year
  cannot be found (its page drops past terms, or prints a date that cannot be
  right), the year may be established from at least three of its schools bound by
  its dates: community or voluntary-controlled schools in England (from Get
  Information About Schools), council schools in Scotland. Never academies, free
  schools, voluntary-aided or foundation schools. Compare the holidays first (term
  edges move with each school's INSET days); every school page must name the year;
  any disagreement is reported, not averaged. Mark the year `corroborated` and list
  the schools in `corroboration`. The refresh replaces it with the council's own
  dates as soon as they can be found again (the checklist lists corroborated years).

## Adding a phase

Phases (primary and secondary schools following different dates) are listed once, in
`data/phases.json`: an UPPER_SNAKE `id`, its lower-case `value`, and a one-line
`description`. Add an entry, run `scripts/build.py`, and the `Phase` enum (with
the description as its docstring), the validator and the JSON Schema's phase
enums are regenerated; `build.py --check` fails in CI if they drift.

## Adding an area

When some of an authority's schools follow different dates *because of where they
are*, add a calendar area rather than a phase:

1. Add a register record (in the parent's country file) with `authority_type`
   `calendar_area`, `parent` set to the authority's id, an id of the form
   `<PARENT_ID>_<PLACE>`, its own `name`, `place_name` and `scope`, and the official
   sources that carry its dates (often the parent's).
2. Add `data/term_dates/<AREA_ID>.json` with only the academic years in which the
   area differs. Every other year is inherited from the parent automatically.
3. Remove those differences from the parent's own file: the parent's calendar
   covers its schools outside its areas.
4. Run `scripts/build.py`; `Authority.<AREA_ID>` appears with `.parent`, and the
   parent lists it in `.calendar_areas`.

Arran (`SCOTLAND_NORTH_AYRSHIRE_ARRAN`, 2026-27) is the first. Candidates noted
during extraction: the Scottish Borders' school clusters (Common Riding days),
West Lothian (Bathgate, Linlithgow Marches), Lanark in South Lanarkshire (Lanimer
days) and Na h-Eileanan Siar's island groups (in-service days). Each differs by
only a day or two a year, so they are worth adding only if users ask.

## When a council is abolished or replaced

`Authority` members are **never removed**, so code that names one keeps importing.

1. When the abolition is confirmed, set `abolished_on` on the old record and list the
   new councils under `planned_successors` (names only). Surrey is the first case:
   abolished 1 April 2027, replaced by East Surrey Council and West Surrey Council.
2. The old authority keeps every year it published. After the abolition date,
   getting its calendar emits a `DeprecationWarning` naming the
   successors, but still answers for those years.
3. When a successor exists and publishes term dates, add it to the register as a
   new authority (a new `Authority` member, e.g. `ENGLAND_EAST_SURREY`), move its
   name from `planned_successors` to `successors` (by id), and extract its dates.
4. Call it out in the release notes of that CalVer release.

## Releases

CalVer `YYYY.M.PATCH`: the version says how fresh the data is. A release normally
follows each merged data refresh (March, September); the refresh checklist issue
lists the steps.

1. Bump `version` in `pyproject.toml` and add a `CHANGELOG.md` entry (what data
   changed; call out new or abolished authorities and areas).
2. `make publish-test`: runs every check, builds the sdist and wheel (refusing any
   runtime dependency), and uploads to TestPyPI after asking for a TestPyPI API
   token at a hidden prompt. Install it from TestPyPI and try it.
3. `make publish`: the same checks and build, then requires a clean `main` in step
   with GitHub and the version typed to confirm, asks for a PyPI API token, uploads,
   and tags `v<version>`.

Tokens are never stored: each is read at a hidden prompt and passed only to
`uv publish` (username `__token__`). Use project-scoped tokens once the project
exists on each index.
