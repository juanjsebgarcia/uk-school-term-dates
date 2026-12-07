# uk-school-term-dates

State-school term dates for every education authority in the UK, plus UK bank
holidays, from official sources: each authority's own publications and government
publications. Where an authority's own publication of a year could not be found, the
dates are corroborated by at least three of its schools, and marked as such.

> **A guide only:** dates change and individual schools may differ. Always confirm
> with the school. Provided without warranty (see LICENSE and LICENSE-DATA). Not affiliated with or endorsed
> by any council, school or government body; see [Sources and licences](#sources-and-licences).

An **authority** here is a council, Northern Ireland's Education Authority, or a
calendar area within a council, such as the Isle of Arran.

- **All 209 authorities** have term dates: every English local authority,
  Scottish council, Welsh council and Northern Ireland, plus one area within a
  council (Arran). Where a council does not publish its dates, they are corroborated
  from its own schools; where an area has a single state school (the City of London,
  the Isles of Scilly), that school's calendar is the area's. See [coverage](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/coverage.md).
- **One JSON file** holds everything, for any language:
  [`public/uk-school-term-dates.json`](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/public/uk-school-term-dates.json)
  ([format](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/term-dates-format.md), JSON Schema:
  [`schema/bundle.schema.json`](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/schema/bundle.schema.json)).
- **A small Python library** reads it: one `Calendar` per authority, with no runtime
  dependencies on any platform.
- **It never guesses.** Every day schools are shut in term is in the data; ask about
  a date a council has not published and you get `DateNotCovered`, which says how far
  its dates go.

```sh
pip install uk-school-term-dates
```

```python
import uk_school_term_dates as utd

surrey = utd.calendar("ENGLAND_SURREY")   # or utd.Authority.ENGLAND_SURREY
surrey.is_open()                        # are schools open today (UK time)?
surrey.days_until_next_break()          # 0 during a break
surrey.day("2027-05-03").closure.kind   # ClosureKind.BANK_HOLIDAY
```

### What it covers, and what it does not

**Covered:** the term dates, breaks and closures each council (in Northern Ireland,
the Education Authority) sets for its maintained schools: in-service days and local
holidays the council fixes for every school, and every bank holiday its schools
close for. UK bank holidays from [GOV.UK](https://www.gov.uk/bank-holidays.json)
are included as a reference table.

**Not covered:** independent schools; academies, free schools and voluntary-aided
schools that set their own dates; INSET days, occasional days or strikes an
individual school decides. "Open" means "the council expects its schools to be
open", not "this particular school is open".

**Bank holidays are not assumed to be days off.** In England, Wales and Northern
Ireland schools close on every bank holiday in term, and the data says so. Scottish
councils keep many bank holidays as school days (St Andrew's Day 2026 is a school
day in 29 of 33 councils), so in Scotland a bank holiday is a closure only where the
council lists it.

## Usage

Every example was run against the bundled data on 6 December 2026; the outputs are
real.

### Finding an authority

An **authority** has one `Authority` member, named `<COUNTRY>_<COUNCIL>`; its value
is the same string. In code, use exact keys:

```python
from uk_school_term_dates import Authority, Region

Authority.ENGLAND_SURREY                 # the member
Authority("ENGLAND_SURREY")              # from an id string (stored, or from the JSON)
Authority.by_gss("E10000030")            # from an ONS GSS code, joining with ONS or DfE data

london = [a for a in Authority if a.region is Region.LONDON]        # 33 authorities
wales = [a for a in Authority if a.country is utd.Country.WALES]    # 22
```

Each member carries the register: `display_name` ('Surrey County Council'),
`place_name` ('Surrey'), `country`, `region` (England only), `gss_code`,
`authority_type`, `dates_set_by`, `parent` and `calendar_areas`, `abolished_on`,
`school_discretion_days`. (`name` is the enum name, `'ENGLAND_SURREY'`.)

#### From typed input

`Authority.search()` is for text a person typed (a CLI prompt, a form, a notebook),
where that person picks from the matches. It returns every match and never chooses:

```python
Authority.search("kingston")
# (Authority.ENGLAND_KINGSTON_UPON_HULL, Authority.ENGLAND_KINGSTON_UPON_THAMES)
```

### Is it a school day?

```python
surrey = utd.calendar(Authority.ENGLAND_SURREY)
surrey
# Calendar(ENGLAND_SURREY: 2026-09-01 to 2028-07-31)

surrey.is_open("2026-10-28")   # False: half term
surrey.is_open("2026-11-02")   # True
surrey.is_open("2027-05-03")   # False: Early May bank holiday
```

Schools are **open** on a weekday inside a **term** that is not a **closure**. Every
method that takes a day accepts a `date`, a `datetime` (timezone-aware ones are
converted to UK time first), an ISO string, or nothing for **today in UK time**. On a
system with no time-zone data (some Windows installs), "today" and timezone-aware
datetimes raise `RuntimeError` instead of silently using local time: pass a date, or
`pip install tzdata`.

### Why: `day()`

```python
d = surrey.day("2027-05-03")
d.open, d.reason                  # (False, Reason.CLOSURE)
d.closure.kind, d.closure.name    # (ClosureKind.BANK_HOLIDAY, 'Early May bank holiday')

d = surrey.day("2026-12-25")
d.reason, d.school_break.kind     # (Reason.TERM_BREAK, BreakKind.CHRISTMAS)

d = utd.calendar("SCOTLAND_GLASGOW").day("2026-09-28")
d.reason, d.closure.kind, d.description
# (Reason.CLOSURE, ClosureKind.LOCAL_HOLIDAY, 'September weekend holiday')
```

| `reason` (`Reason`) | When | Details |
| --- | --- | --- |
| `None` | open | `d.term` |
| `TERM_BREAK` | between terms | `d.school_break`: `kind` is a `BreakKind`: `HALF_TERM`, `CHRISTMAS`, `EASTER`, `SUMMER`, `OTHER` |
| `CLOSURE` | a day the council shuts all its schools in term | `d.closure`: `kind` is a `ClosureKind`: `BANK_HOLIDAY`, `IN_SERVICE`, `LOCAL_HOLIDAY`, `OTHER` |
| `WEEKEND` | Saturday or Sunday in term | `d.term` |

Scotland's October week and February break, and Northern Ireland's Halloween and
mid-term breaks, are `HALF_TERM`; the local wording is in `school_break.name`. Compare
enums, never `description`. `cal.get(d)` is `day(d)`, but returns None instead of
raising where the data does not reach (handy in bulk).

### Terms, breaks and closures

```python
surrey.term_on("2026-11-10")
# Term(name='Autumn 2', start=date(2026, 11, 2), end=date(2026, 12, 18), year='2026-27')

b = surrey.break_on("2026-10-28")
b.name, b.kind, b.start, b.end, b.days
# ('Autumn half term', BreakKind.HALF_TERM, date(2026, 10, 17), date(2026, 11, 1), 16)
b.published_start   # date(2026, 10, 19): as the council wrote it (Surrey's is two weeks)
b.inferred          # False; True when the council published only term dates and
                    # the break was named from when it falls

surrey.terms, surrey.breaks, surrey.closures   # everything held, in order
surrey.events("2026-10-01", "2026-11-30")      # [Term, Break, Term]: for calendar feeds
```

A break runs from the day after one term to the day before the next, weekends
included, so half term starts on the Saturday.

### Counting down

```python
surrey.days_until_next_break("2026-12-01")   # 18
surrey.next_break("2026-12-01").name         # 'Christmas holiday'
surrey.next_open_day("2026-12-18")           # date(2027, 1, 4)
sum(d.open for d in surrey.days("2027-01-01", "2027-03-31"))   # 54
```

Inside a break, `days_until_next_break()` is 0 and `next_break()` is the one after.

### When the data cannot answer

The library never guesses.

```python
from uk_school_term_dates import DateNotCovered

try:
    surrey.is_open("2028-09-11")
except DateNotCovered as e:
    print(e)
    # Surrey County Council has published term dates only up to 2028-07-31;
    # dates for 2028-29 are not available yet (2028-09-11).
    e.missing_academic_year         # '2028-29'
    e.beyond_last_academic_year     # False: just not published yet
    e.coverage                      # [(date(2026, 9, 1), date(2028, 7, 31))]
```

`covers(d)` is True exactly when `day(d)` can answer. After the last year a council
has published, its summer break answers up to 31 July. `NoTermDates` is raised for
an authority with no dates at all (`reason`: `NO_COMMON_DATES` or `NOT_COLLECTED`;
none is in either state in this release). All are `TermDatesError`, a `LookupError`.

### How far ahead

Each release publishes the same span for everyone: the current school year and the
next two, up to `last_academic_year`. Later years a council has published wait in
the raw data until it moves on each September.

```python
data = utd.load()
data.last_academic_year                       # '2028-29'
leics = utd.calendar("ENGLAND_LEICESTERSHIRE")
[y.label for y in leics.years]                # ['2026-27', '2027-28', '2028-29']; the council
                                              # has published to 2031-32
leics.day("2029-10-01")
# DateNotCovered: 2029-10-01 is past the last academic year this data publishes (2028-29), ...
# (e.beyond_last_academic_year is True)
```

### Primary and secondary dates (phases)

Two councils give primary and secondary schools different dates (Stockport and
Tameside):

```python
from uk_school_term_dates import Phase

stockport = utd.calendar(Authority.ENGLAND_STOCKPORT)
stockport.phases                       # (Phase.SECONDARY, Phase.PRIMARY)

d = stockport.day("2027-06-09")
d.open, d.reason, d.phase              # (False, Reason.TERM_BREAK, Phase.PRIMARY)
utd.calendar(Authority.ENGLAND_STOCKPORT, Phase.SECONDARY).is_open("2027-06-09")   # True
```

The default (`phase=None`, or explicitly `Phase.ANY`) combines the phases and
answers "could a child here be off?": a break if any phase is on one, open only if
every phase is. `d.phase` names the phase that is off when they differ. Terms,
breaks and every method agree, because the combined calendar is built from the
phases' merged spans (`stockport.terms[5]` is Summer 2 from 14 June to 21 July 2027,
when every phase is in). For a council with one calendar, asking for a phase gives
that calendar: its dates apply to every phase.

### Areas within a council

Differences by *place* are calendar **areas**, each an `Authority` with a `parent`.
Arran's schools had their own calendar in 2026-27:

```python
arran = Authority.SCOTLAND_NORTH_AYRSHIRE_ARRAN
arran.is_calendar_area, arran.parent            # (True, Authority.SCOTLAND_NORTH_AYRSHIRE)

utd.calendar(arran).is_open("2026-10-07")                       # False: two-week October break
utd.calendar(Authority.SCOTLAND_NORTH_AYRSHIRE).is_open("2026-10-07")   # True
utd.calendar(arran).is_open("2027-05-03")                       # True: open on May Day

[(y.label, y.inherited_from) for y in utd.calendar(arran).years]
# [('2026-27', None), ('2027-28', Authority.SCOTLAND_NORTH_AYRSHIRE)]
```

An area uses its own dates where it has them and **inherits its parent's** for every
other academic year. The parent's calendar covers its schools outside its areas.

### Groups of councils

```python
from uk_school_term_dates import ENGLAND, SCOTLAND, WALES, NORTHERN_IRELAND, UK, REGIONS

len(SCOTLAND), len(REGIONS[Region.LONDON]), len(UK)   # (33, 33, 209): Arran is an area

off = [a for a in Authority if a.region is Region.LONDON and not utd.calendar(a).is_open("2026-10-28")]
len(off)   # 33: every London authority is on half term that day

Authority.ENGLAND_SURREY.dates_set_by            # DatesSetBy.AUTHORITY
Authority.ENGLAND_CITY_OF_LONDON.dates_set_by    # DatesSetBy.SOLE_SCHOOL
Authority.ENGLAND_CITY_OF_LONDON.sole_school.name   # 'The Aldgate School'
```

### Days left to schools

Some councils publish a framework and let each school choose a few extra closure
days (occasional days, festival days). Those are each school's decision, so they are
not in the data; `school_discretion_days` says how many, so you know an "open"
answer is less certain there:

```python
Authority.ENGLAND_PLYMOUTH.school_discretion_days   # 3
Authority.ENGLAND_SURREY.school_discretion_days     # None: none published
```

### When a council is abolished

Councils are sometimes reorganised (Surrey is abolished on 1 April 2027 and replaced
by East Surrey and West Surrey). `Authority` members are never removed: the old
council keeps the term dates it published, and after its abolition date getting its
calendar emits a `DeprecationWarning` naming the successors.

```python
Authority.ENGLAND_SURREY.abolished_on         # date(2027, 4, 1)
Authority.ENGLAND_SURREY.planned_successors   # ('East Surrey Council', 'West Surrey Council')
```

### How firm are the dates?

Each academic year (`Year`) says how firm it is and where it came from:

```python
derby = utd.calendar(Authority.ENGLAND_DERBY)
y = derby.year("2027-28")           # or derby.year(a_date); derby.years lists them all
y.status, y.provisional             # (YearStatus.PROVISIONAL, True): a draft
y.evidence                          # Evidence.AUTHORITY: the council's own publication
y.source.url, y.source.retrieved    # the council page, date(2026, 12, 5)
derby.day("2027-10-27").year.provisional   # True
```

`evidence` is `SCHOOLS` for a **corroborated** year: the council's own page no longer
shows it, so the dates come from at least three schools that must follow the
council's dates, all agreeing (`y.corroboration.schools` lists them). It is
`SOLE_SCHOOL` where an area has one state school. `y.source.checked_by_hand` is True
for sources that block automated downloads (re-checked by hand each spring).

### Bank holidays

A calendar answers the bank-holiday question on its own, separately from whether
schools are open:

```python
edinburgh = utd.calendar(Authority.SCOTLAND_EDINBURGH)
edinburgh.is_bank_holiday("2026-11-30")         # True: St Andrew's Day
edinburgh.is_open("2026-11-30")                 # True: Edinburgh keeps it as a school day
edinburgh.bank_holiday_on("2026-11-30").name    # 'St Andrew’s Day'
```

These work for any date in the release's bank-holiday table, even past the term
dates, and raise `DateNotCovered` outside it. The table itself, by division (it does
not decide whether schools are open; that is in the closures):

```python
from uk_school_term_dates import BankHolidayDivision

bh = utd.load().bank_holidays
bh.on("2027-11-30", BankHolidayDivision.SCOTLAND).name   # 'St Andrew’s Day'
bh.list(BankHolidayDivision.ENGLAND_AND_WALES, 2027)       # every one that year
bh.coverage   # (date(2021, 1, 1), date(2029, 12, 31)); outside it: DateNotCovered
Authority.ENGLAND_SURREY.bank_holiday_division             # BankHolidayDivision.ENGLAND_AND_WALES
```

### Newer data without upgrading

The package ships a snapshot. The same data is published as one JSON file; fetch the
latest yourself (any HTTP client; the package has no network code) and load it:

```python
data = utd.load("uk-school-term-dates.json")   # a path, or the parsed dict
data   # Dataset(version='2026.12.0', 209 authorities, 209 with term dates, last academic year 2028-29)
data.calendar("ENGLAND_SURREY")
```

It accepts authority ids the installed `Authority` enum does not know yet (pass the
id string). A file with a `schema_version` this version cannot read raises
`UnsupportedBundle`.

### Not using Python?

Read [`public/uk-school-term-dates.json`](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/public/uk-school-term-dates.json)
directly. It holds the **resolved** calendar, so no rules need re-implementing: a
day is a school day when it falls inside one of a calendar's `terms`, is Monday to
Friday, and is not one of its `closures`; inside a `break` it is not; anywhere else
the data does not say. See [the JSON format](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/term-dates-format.md)
and the JSON Schema [`schema/bundle.schema.json`](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/schema/bundle.schema.json).

## The data

| Document | What |
| --- | --- |
| [docs/term-dates-format.md](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/term-dates-format.md) | The JSON format, for any language. |
| [docs/authority-schema.md](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/authority-schema.md) | The register of authorities and their official sources. |
| [docs/coverage.md](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/coverage.md) | What is held, missing, provisional or read in a browser. |
| [docs/sense-check.md](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/sense-check.md) | Realism checks on the dates (0 errors; warnings explained). |
| [docs/open-data-questions.md](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/open-data-questions.md) | Doubts the sources could not settle, to confirm locally. |
| [docs/enum-edge-cases.md](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/enum-edge-cases.md) | The edge cases the data raised and what was decided. |

Every year of data records the URL it came from and when; where the document could
be fetched automatically, also a fingerprint of it.

## Maintaining the data

The scripts, schedules and rules are in [docs/maintaining.md](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/docs/maintaining.md).
In short:

The agent runs twice a year on GitHub (needs the `ANTHROPIC_API_KEY` secret), or
locally with Claude Code:

```sh
uv run python scripts/fetch_sources.py --group wales   # or --only ENGLAND_SURREY, --force
claude "Follow agents/refresh-term-dates.md"
```

It only works on authorities whose sources changed or that lack next year's dates,
and never commits: you review the pull request, including its list of discrepancies.

## Versioning

[CalVer](https://calver.org/), `YYYY.M.PATCH`: `2027.3.0` is the first release of
March 2027, `2027.3.1` a fix to it. The version tells you how fresh the data is.
Releases follow data refreshes, so expect a few a year.

Breaking changes to the JSON's *shape* are signalled separately by
`schema_version` in `public/uk-school-term-dates.json`, which also carries
`version`. In Python: `uk_school_term_dates.__version__`.

What changed in each release: [CHANGELOG.md](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/CHANGELOG.md).

## Development

```sh
uv run python scripts/build.py   # after editing anything under data/
uv run pytest                    # about 900 tests, under 10 s
uv run python scripts/sense_check.py
uv run ruff check && uv run ruff format --check
```

## Sources and licences

**Code:** [Apache License 2.0](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/LICENSE),
with a [NOTICE](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/NOTICE) file
that must travel with any redistribution. The JSON Schemas are code.

**Data:** [Creative Commons Attribution 4.0 (CC BY 4.0)](https://github.com/juanjsebgarcia/uk-school-term-dates/blob/main/LICENSE-DATA):
the term dates, the authority register and the bank holidays (`data/`, the
published JSON and the data inside the package). Use it for anything, commercial use
included, as long as you credit it wherever you use or publish it, including in apps
and websites that show it:

> Data: uk-school-term-dates by Juan Garcia Alvite, CC BY 4.0,
> https://github.com/juanjsebgarcia/uk-school-term-dates. Contains public sector
> information licensed under the Open Government Licence v3.0.

The same text is in the bundle (`attribution`) and in Python:
`uk_school_term_dates.DATA_ATTRIBUTION` (licence: `DATA_LICENCE`).

**Term dates** are facts published by each authority (and, for corroborated years,
by its schools), reproduced with a link to the source and the date it was read on
every year of data. This project is independent and is not affiliated with or
endorsed by any council, school or government body.

**Government data**, each containing public sector information licensed under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/):

- Bank holidays: [GOV.UK](https://www.gov.uk/bank-holidays.json).
- School names, types and URNs (in corroboration records) and local authority
  codes: Department for Education,
  [Get Information about Schools](https://get-information-schools.service.gov.uk/).
- School names and SEED codes (Scottish corroboration records): Scottish Government,
  school contact details.
- Approved school term dates for Welsh local authorities:
  [Welsh Government](https://www.gov.wales/school-term-and-holiday-dates).
- Northern Ireland school holidays: Department of Education
  ([education-ni.gov.uk](https://www.education-ni.gov.uk/)) and
  [nidirect](https://www.nidirect.gov.uk/).
- Area codes (GSS) and region names: Office for National Statistics.

"Contains public sector information licensed under the Open Government Licence
v3.0."


