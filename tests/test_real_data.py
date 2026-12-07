"""The shipped data, end to end: the Scotland verification, bank holidays in England,
Wales and Northern Ireland, phases, and agreement with a reader that knows only the JSON."""

import json
import random
from datetime import date, timedelta
from pathlib import Path

import pytest
from _helpers import ROOT

import uk_school_term_dates as utd
from uk_school_term_dates import Authority, ClosureKind, Country, Phase, Reason

DATA = utd.load()
RAW = json.loads((ROOT / "public/uk-school-term-dates.json").read_text(encoding="utf-8"))
HELD = [a for a in DATA.ids if DATA.has_term_dates(a)]


def test_every_authority_has_term_dates_for_the_current_year():
    assert len(HELD) == len(Authority) == len(DATA.ids)
    for a in HELD:
        assert DATA.calendar(a).covers("2026-11-10"), a


# Verified 2026-12-06 against every Scottish council's own calendar: (authority, day, open?).
# St Andrew's Day 2026 is a school day almost everywhere; late May splits; Angus moves
# St Andrew's Day to the Friday; Orkney is open on Good Friday 2027; Arran on May Day 2027.
SCOTLAND = [
    ("SCOTLAND_EDINBURGH", "2026-11-30", True),
    ("SCOTLAND_EDINBURGH", "2027-05-03", False),
    ("SCOTLAND_GLASGOW", "2026-11-30", True),
    ("SCOTLAND_GLASGOW", "2027-05-03", False),
    ("SCOTLAND_RENFREWSHIRE", "2026-11-30", False),
    ("SCOTLAND_RENFREWSHIRE", "2027-11-30", False),
    ("SCOTLAND_FALKIRK", "2026-11-30", False),
    ("SCOTLAND_SCOTTISH_BORDERS", "2026-11-30", False),
    ("SCOTLAND_SCOTTISH_BORDERS", "2027-11-29", False),
    ("SCOTLAND_NA_H_EILEANAN_SIAR", "2026-11-30", False),
    ("SCOTLAND_ANGUS", "2026-11-30", True),
    ("SCOTLAND_ANGUS", "2026-12-04", False),
    ("SCOTLAND_ANGUS", "2027-03-26", True),
    ("SCOTLAND_ORKNEY_ISLANDS", "2027-03-26", True),
    ("SCOTLAND_NORTH_AYRSHIRE_ARRAN", "2027-05-03", True),
    ("SCOTLAND_NORTH_AYRSHIRE", "2027-05-03", False),
    ("SCOTLAND_SHETLAND_ISLANDS", "2027-05-03", True),
    ("SCOTLAND_ABERDEEN", "2027-05-31", True),
    ("SCOTLAND_DUNDEE", "2027-05-31", False),
    ("SCOTLAND_ARGYLL_AND_BUTE", "2027-03-26", False),
    ("SCOTLAND_ARGYLL_AND_BUTE", "2027-05-31", False),
    ("SCOTLAND_ARGYLL_AND_BUTE", "2028-05-01", True),
    ("SCOTLAND_ARGYLL_AND_BUTE", "2028-05-29", False),
    ("SCOTLAND_DUMFRIES_AND_GALLOWAY", "2028-05-01", False),
    ("SCOTLAND_DUMFRIES_AND_GALLOWAY", "2027-11-30", True),
    ("SCOTLAND_PERTH_AND_KINROSS", "2028-05-01", True),
    ("SCOTLAND_PERTH_AND_KINROSS", "2029-05-07", True),
    ("SCOTLAND_ABERDEEN", "2029-05-07", False),
    ("SCOTLAND_ORKNEY_ISLANDS", "2029-05-07", False),
]


@pytest.mark.parametrize("authority, day, is_open", SCOTLAND)
def test_scottish_bank_holidays_answer_as_the_council_says(authority, day, is_open):
    assert DATA.calendar(authority).is_open(day) is is_open


def test_scotland_is_open_on_most_bank_holidays_in_term():
    """The verified pattern: St Andrew's Day 2026 is a school day in most councils."""
    in_term = [
        DATA.calendar(a).day("2026-11-30") for a in (a for a in Authority if a.country is Country.SCOTLAND)
    ]
    in_term = [d for d in in_term if d.term]
    assert sum(d.open for d in in_term) >= 25


@pytest.mark.parametrize("country", [Country.ENGLAND, Country.WALES, Country.NORTHERN_IRELAND])
def test_outside_scotland_every_bank_holiday_in_term_is_a_closure(country):
    for a in (a for a in Authority if a.country is country):
        cal = DATA.calendar(a)
        for b in DATA.bank_holidays.list(a.bank_holiday_division):
            d = cal.get(b.date)
            if d and d.term and b.date.weekday() < 5:
                assert not d.open and d.reason is Reason.CLOSURE, (a, b)
                assert d.closure.kind is ClosureKind.BANK_HOLIDAY or d.closure.name, (a, b)


def test_stockport_phases_and_combined_agree():
    combined = DATA.calendar(Authority.ENGLAND_STOCKPORT)
    primary = DATA.calendar(Authority.ENGLAND_STOCKPORT, Phase.PRIMARY)
    secondary = DATA.calendar(Authority.ENGLAND_STOCKPORT, Phase.SECONDARY)
    assert set(combined.phases) == {Phase.PRIMARY, Phase.SECONDARY}
    first, last = combined.coverage[0][0], combined.coverage[-1][1]
    for d in combined.days(first, last):
        p, s = primary.get(d.date), secondary.get(d.date)
        assert d.open == (p.open and s.open), d.date
        assert (d.term is None) == (combined.break_on(d.date) is not None), d.date
        if p.open != s.open:
            assert d.phase is (Phase.PRIMARY if not p.open else Phase.SECONDARY), d.date


def test_summer_after_the_last_held_year_answers_to_31_july():
    for a in HELD:
        cal = DATA.calendar(a)
        last = cal.years[-1]
        if last.label == DATA.last_academic_year:
            continue
        july = date(int(last.label[:4]) + 1, 7, 31)
        if max(t.end for t in last.terms).month in (6, 7):
            d = cal.day(july)
            assert d.reason is Reason.TERM_BREAK and d.school_break.kind.value == "summer", a


@pytest.mark.parametrize("authority", HELD[::7])
def test_next_break_consistent(authority):
    cal = DATA.calendar(authority)
    for a, b in cal.coverage:
        d = a
        while d <= b:
            if cal.break_on(d):
                assert cal.days_until_next_break(d) == 0
            else:
                try:
                    nb = cal.next_break(d)
                except utd.DateNotCovered:
                    d += timedelta(days=5)
                    continue
                assert cal.days_until_next_break(d) == (nb.start - d).days > 0
            d += timedelta(days=5)


# -- a reader that knows only the JSON -------------------------------------------------


def reference_is_open(raw_authority: dict, day: str, phase: str | None = None) -> bool | None:
    """What any language can do with the published JSON: three checks, no rules."""
    cal = next(c for c in raw_authority["calendars"] if c["phase"] == phase)
    for y in cal["years"]:
        if any(b["start"] <= day <= b["end"] for b in y["breaks"]):
            return False
        if any(t["start"] <= day <= t["end"] for t in y["terms"]):
            weekday = date.fromisoformat(day).weekday() < 5
            return weekday and not any(c["date"] == day for c in y["closures"])
    return None


def test_the_library_agrees_with_a_json_only_reader():
    rng = random.Random(20261206)
    first, last = date(2026, 8, 1), date(2029, 8, 31)
    for raw in RAW["authorities"]:
        for c in raw["calendars"]:
            cal = DATA.calendar(raw["id"], c["phase"])
            for _ in range(150):
                d = first + timedelta(days=rng.randrange((last - first).days))
                got = cal.get(d)
                assert reference_is_open(raw, d.isoformat(), c["phase"]) == (got.open if got else None), (
                    raw["id"],
                    c["phase"],
                    d,
                )


def test_published_spans_never_overlap_and_closures_sit_in_terms():
    for raw in RAW["authorities"]:
        for c in raw["calendars"]:
            spans = sorted((x["start"], x["end"]) for y in c["years"] for x in (*y["terms"], *y["breaks"]))
            for (s1, e1), (s2, _) in zip(spans, spans[1:], strict=False):
                assert e1 < s2, (raw["id"], s1, s2)
            for y in c["years"]:
                for cl in y["closures"]:
                    assert any(t["start"] <= cl["date"] <= t["end"] for t in y["terms"]), (raw["id"], cl)


def test_evidence_files_are_not_needed_at_runtime():
    assert not any("learnings" in str(p) for p in Path(utd.__file__).parent.rglob("*"))
