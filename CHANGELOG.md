# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are
[CalVer](https://calver.org/) `YYYY.M.PATCH`, so the version says how fresh the data
is. A breaking change to the JSON's shape is also signalled by `schema_version` in
`public/uk-school-term-dates.json`.

## [2026.12.1] - 2026-12-07

### Changed

- `Day.break_` is now `Day.school_break` (`day.school_break.name`, `.kind`). The trailing
  underscore only dodged Python's `break` keyword; the new name reads naturally and
  matches `Break`, `break_on()` and `next_break`. A clean rename with no alias, as the
  first release was only a day old.

## [2026.12.0] - 2026-12-06

First release. Data as of 6 December 2026.

### Data

- Term dates for **all 209 authorities**: every English local authority (153),
  Scottish council (32), Welsh council (22) and Northern Ireland (1), plus one
  calendar area (Arran, in North Ayrshire). Blackpool and South Tyneside set dates
  for their maintained schools without publishing them, so their dates are
  corroborated from those schools. The City of London and the Isles of Scilly each
  have a single state school, whose calendar is the area's (`DatesSetBy.SOLE_SCHOOL`).
- Every authority has **2026-27**; the published window runs to **2028-29**
  (`last_academic_year`, set in `data/policy.json` and moved each September). Not
  every authority has published that far yet (nine still lack 2027-28), and years
  whose source had an unresolved error were left out rather than guessed; see
  `docs/coverage.md`. Years some councils publish beyond the window are held back.
- **Every day schools are shut in term is explicit data** (a closure with a kind:
  `bank_holiday`, `in_service`, `local_holiday`, `other`). Bank holidays are not
  assumed to be days off: in England, Wales and Northern Ireland every bank holiday
  in term is a closure (councils close on them); in Scotland, where each council's
  calendar was checked, only those the council lists, since many are school days
  (St Andrew's Day 2026 in 29 of 33 councils).
- Dates come from official sources (the council, the Welsh Government, the
  Department of Education NI or the Education Authority), recorded per year with
  the URL and the retrieval date, and a fingerprint where the document could be
  fetched automatically. Where an authority's own publication of a year could not
  be found, the dates are corroborated by at least three of its schools
  (`Evidence.SCHOOLS`). Some councils' sites refuse automated requests; their dates
  were read in a browser and are re-checked by hand.
- A guide only: dates change and individual schools may differ. Always confirm with
  the school. Provided without warranty (see LICENSE and LICENSE-DATA).
- Licences: code under Apache-2.0 (with NOTICE); data under CC BY 4.0, which
  requires the attribution in README wherever the data is used.
- UK bank holidays from GOV.UK for 2021 to 2029, as a reference table.
- Primary and secondary calendars where they differ (Stockport, Tameside).
- Known open questions are in `docs/open-data-questions.md`.

### Library

- `load()` (packaged data, or a newer bundle from a path or dict) and
  `calendar(authority, phase=None)`.
- `Calendar`: `is_open()`, `day()` / `get()` (`Day` with `open`, `reason`, `term`,
  `break_`, `closure`, `year`, `phase`), `days()`, `events()`, `term_on()`,
  `break_on()`, `next_break()`, `days_until_next_break()`, `next_open_day()`,
  `years` / `year()` (`Year` with `status`, `evidence`, `source`, `corroboration`),
  `coverage` / `covers()`.
- Vocabulary: `Reason`, `BreakKind`, `ClosureKind`, `YearStatus`, `Evidence`,
  `Phase` (`Phase.ANY` = combined), `DatesSetBy`, `Country`, `Region`.
- Never guesses: `DateNotCovered` (with `beyond_last_academic_year`) and
  `NoTermDates` (all `TermDatesError`, a `LookupError`).
- `Authority` enum (one member per council or calendar area) with the register as
  properties (`display_name`, `place_name`, `country`, `region`, `gss_code`,
  `dates_set_by`, `parent` / `calendar_areas`, `abolished_on` / `successors`, ...),
  `Authority.by_gss()`, and `Authority.search()` for typed input; sets `ENGLAND`,
  `SCOTLAND`, `WALES`, `NORTHERN_IRELAND`, `UK` and `REGIONS`.
- Abolished authorities are never removed: Surrey County Council (abolished 1 April
  2027; East Surrey and West Surrey councils to follow) warns after that date and
  keeps its data.
- No runtime dependencies on any platform; Python 3.11+;
  typed (`py.typed`).

### JSON

- `public/uk-school-term-dates.json` (`schema_version` 1): the resolved calendar of
  every authority, answerable in any language with three checks (in a term, a
  weekday, not a closure); JSON Schema `schema/bundle.schema.json`. Source files:
  `schema/term-dates.schema.json`.

[2026.12.1]: https://github.com/juanjsebgarcia/uk-school-term-dates/releases/tag/v2026.12.1
[2026.12.0]: https://github.com/juanjsebgarcia/uk-school-term-dates/releases/tag/v2026.12.0
