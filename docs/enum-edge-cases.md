# Enum and data-model edge cases

Found during the first extraction (2026-12-05). Each section says what the data
showed and what was decided. The sections keep the names used at the time
(`ClosedReason`, `SchoolCalendar`, holidays); the v1 vocabulary (`Reason`,
`Calendar`, breaks, closures) is in the README.

| # | Topic | Decision (2026-12-05) |
| --- | --- | --- |
| 1 | Authority-fixed INSET days | Done: closure `kind: in_service` (`ClosureKind.IN_SERVICE`), allowed outside terms in the source |
| 2 | Scottish local holidays | Done: closure `kind: local_holiday` (`ClosureKind.LOCAL_HOLIDAY`) |
| 3 | Different dates within an authority | Done, split by kind (2026-12-06): by school phase, `Phase` (combined by default: off if any phase is off; Stockport, Tameside); by place, calendar areas in `Authority` with a `parent` that inherit the parent's other years (Arran) |
| 4 | Labels that do not match the kind | Done (2026-12-06): kind set by timing; the sense check warns when a published kind disagrees with its timing |
| 5 | Bank holidays past GOV.UK's horizon | The build fails for a year (in a country whose schools close on bank holidays) that GOV.UK's table does not reach; lookups past it raise `DateNotCovered` |
| 6 | School-chosen days | Done: `school_discretion_days` on the authority |
| 8 | Schools open on a bank holiday | Replaced (2026-12-06, v1): closures are data. Every bank holiday schools close for is a `bank_holiday` closure (added by the build in England, Wales and NI; listed per council in Scotland); an open bank holiday is simply a day with no closure |

## 1. In-service / INSET days fixed by the authority: needs `IN_SERVICE_DAY`

**Seen in:** 25 Scottish councils; Gwynedd, Pembrokeshire, RCT, Vale of Glamorgan,
Ceredigion, Powys; Warwickshire, Nottinghamshire, Shropshire, Slough, Windsor and
Maidenhead, East Sussex, Buckinghamshire, North Yorkshire, Wigan, Cheshire West.

Most English councils leave INSET days to schools (out of scope), but these fix some
or all of them for every school. Three shapes:

- **Inside a term** (often the first or last day: "term starts 1 Sep for staff, 2 Sep
  for pupils"). Stored today as a closure, so `ClosedReason.OTHER_CLOSURE`.
- **The day before term or next to a holiday** (Staffordshire, Nottingham, Leicester,
  Bracknell, Oxfordshire, Reading, Warrington, most Scottish August days). The
  validator only allows closures inside terms, so these are in notes only. Answers
  are unaffected: pupils are on holiday anyway.
- **Inside a holiday** (Central Bedfordshire 12 Apr and 7 Jun 2027). Same as above.

**Recommendation:** give closures a `kind` (`in_service`, `local_holiday`, `other`)
and add `ClosedReason.IN_SERVICE_DAY`. Allow `in_service` days outside terms in the
data (for completeness and so the next refresh can diff them) while `day()` keeps
reporting `SCHOOL_HOLIDAY` for them, because that is what they are for pupils.

## 2. Scottish local holidays: needs `LOCAL_HOLIDAY`

**Seen in:** most of Scotland. The September weekend (under a dozen names: "Ayr Gold Cup
weekend", "Autumn holiday", "Local holiday"...), Easter Monday (not a Scottish bank
holiday; 12 councils close for it), the May-weekend Friday, Victoria Day (Edinburgh,
Midlothian), November long weekends (Na h-Eileanan Siar, North Ayrshire), Shetland's
Up Helly Aa day, the Borders' St Andrew's Day holiday on Mon 29 Nov 2027.

Stored today as closures (`OTHER_CLOSURE`).

**Recommendation:** `ClosedReason.LOCAL_HOLIDAY` via the closure `kind` from §1. It is
the second most common reason schools shut in Scotland after the main breaks, and
callers will want to tell it apart from staff training.

## 3. Different dates within one authority: phases

**Seen in:**
- by phase: Stockport and Tameside (primary: two-week Whit half term, term ends 28 July;
  secondary: one week, ends 21 July);
- by area or island: North Ayrshire (Arran vs mainland, 2026-27), Na h-Eileanan Siar
  (in-service days by island group), West Lothian (Bathgate, Linlithgow Marches local
  holidays), South Lanarkshire (Lanimer days for Lanark schools);
- by school cluster: Scottish Borders (casual days, Hawick and Selkirk Common Ridings),
  Moray (one occasional day per Associated School Group), Shetland (floating days);
- by named school: Bexley (six primaries take a two-week October break).

Today the calendar holds only what applies to every school; the rest is in notes.
Stockport and Tameside hold the secondary pattern.

**Recommendation:** optional named phases per year that override the base calendar
(`SchoolCalendar(Authority.ENGLAND_STOCKPORT, phase="primary")`). Worth it for
phase (two councils, large effect) and Arran; probably not for one-day cluster
holidays. Decision needed.

**Decided (2026-12-06):** phase and place are different kinds of difference and are
modelled separately. School phase (who the child is) is `Phase`
(`ANY`/`PRIMARY`/`SECONDARY`), chosen per calendar. Place (where the school is)
is a calendar *area*: an `Authority` member of its own with a `parent`
(`SCOTLAND_NORTH_AYRSHIRE_ARRAN`), holding only the years it differs and
inheriting the parent's for the rest; the parent covers its schools outside its
areas. Place-specific names such as `NORTH_AYRSHIRE_MAINLAND` no longer appear in
any enum. Further areas (Borders clusters, West Lothian, Lanark, Na h-Eileanan
Siar) can be added the same way if wanted.

## 4. Holiday names do not tell you the kind

Thurrock calls every break, Christmas included, "half-term holiday"; Central
Bedfordshire calls Easter "half-term"; Worcestershire calls half terms "mid-term";
Scottish February breaks appear as "Local holidays", "Occasional holidays", "Schools
closed" and "Holiday"; Bromley calls a two-week October break "Half-term".

**Handled:** agents set `kind` by timing. Unnamed gaps (terms-only sources, 581 of
2,167 holidays) are named by timing too (`Holiday.inferred`). Two-week October breaks
in England are `HALF_TERM` (Bromley, Surrey); `OCTOBER_WEEK` is for Scotland's October
week; NI's Halloween break is `HALF_TERM`, its February break `FEBRUARY_BREAK`.

**Done (2026-12-06):** `scripts/sense_check.py` warns ("holiday kind") when a
*published* holiday's `kind` disagrees with the kind its timing implies, naming both.
It stays quiet when the library named the holiday itself, when either side is
`other`, and for two-week October half terms, Scottish October weeks and February
mid-terms. The current data produces no such warning.

## 5. Bank holidays end before term dates do

GOV.UK's feed runs to 26 Dec 2029; several councils publish to 2030-31. After the
feed ends, `day()` and `is_school_day()` raise `DateNotCovered` even where term
dates exist (Telford 2030-31, the 2029-30 spring and summer terms of eight councils).

**Options:** keep raising (current; never guesses), or compute the regular bank
holidays by rule beyond the feed and mark them `estimated` (one-off holidays such as
coronations would be missed). Decision needed.

## 6. Days schools choose within a council framework (out of scope, but worth flagging)

Plymouth's February half term is 2 holidays plus 3 occasional days; Devon publishes
197 days from which each school drops 2; Hertfordshire, Ealing, Harrow, Newham and
Barking and Dagenham leave 1–3 occasional days to schools; Tower Hamlets' Eid days
move. By the project's rule these are out, but in those areas a `SCHOOL_DAY` is less
certain.

**Recommendation:** an authority-level field such as `school_discretion_days` (with
a note), so consumers can tell "the council expects schools open" from "and schools
have N extra days of their own".

## 7. Smaller cases, handled without a model change

- Holidays published without adjoining bank holidays, from the Tuesday, or weekend
  to weekend: harmless, since every day between terms is holiday.
- Open-ended summer holidays ("onwards", "tbc"): the summer is known once next year's
  first term is; until then coverage ends at the last term.
- A term that ends on a closure day (Powys 2027-28): valid as is.
- Easter fixed to early April (Leeds, Salford): Good Friday and Easter Monday fall in
  term; the bank-holiday data makes them `BANK_HOLIDAY`.
- Partial-pupil days (transition weeks in East Sussex and Buckinghamshire; polling-
  station closures in Wakefield and Aberdeen; Mossley's Whit Friday): out of scope.
- "Draft" or "proposed" labels on calendars already agreed (Stockton, Halton, Wigan):
  recorded as published with a note; Newham's in-force calendar still says
  "proposed" and is `provisional`.

## 8. Schools open on a bank holiday

**Seen in:** Arran (North Ayrshire) is open on the May Day bank holiday, 3 May 2027;
Orkney is open on Good Friday 2027.

`day()` always treats a bank holiday in term as `BANK_HOLIDAY`, so these two days are
reported as days off when the schools are open. Recorded in the years' notes.

**Options:** an `bank_holidays_open` list in the data that overrides a bank holiday for that
authority (or phase), or leave it as a note. **Decided:** `bank_holidays_open`, because the API answers "are the schools open?".

**Superseded (2026-12-06):** checking every Scottish council showed these were not
exceptions: in 99 of 210 cases a Scottish bank holiday in term is a school day
(St Andrew's Day almost everywhere; the late-May holiday in about half the
councils). The library no longer infers "bank holiday = closed" anywhere. Every
day schools close in term is an explicit closure: the build adds every bank holiday
in term as a `bank_holiday` closure in England, Wales and Northern Ireland (where
councils do close; exceptions go in `data/policy.json`), and in Scotland only what
each council lists. `bank_holidays_open` is gone.

## Open (deferred)

- **D. Refresh pull requests do not trigger CI.** Done (2026-12-06): pull requests
  opened with the built-in token still do not start `ci.yml`, so the refresh
  workflow runs the whole of CI itself before opening the pull request (build and
  `build.py --check`, ruff check and format, sense check, coverage report, pytest,
  and the wheel's no-runtime-dependencies check). Each outcome is listed at the top
  of the PR; if any fails the PR is still opened, titled `[CHECKS FAILED]`, with the
  failing output, so it cannot be merged by accident unnoticed.
- **G. JSON Schema for the bundle.** Done (2026-12-06): `schema/bundle.schema.json`
  describes the whole file and refers to `schema/term-dates.schema.json` for each
  year; the published bundle is validated against it in CI
  (`tests/test_bundle_schema.py`).
