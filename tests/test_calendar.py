"""The Calendar API on small, known data."""

import warnings
from datetime import date, datetime, timedelta

import pytest
from _helpers import ENGLISH, YEAR, dataset, shifted
from hypothesis import given
from hypothesis import strategies as st

from uk_school_term_dates import (
    Authority,
    Break,
    Closure,
    DateNotCovered,
    NoTermDates,
    NoTermDatesReason,
    Reason,
    Term,
    TermDatesError,
    _dates,
)

DATA = dataset({ENGLISH.value: [YEAR, shifted(YEAR, 1)]})
CAL = DATA.calendar(ENGLISH)
FIRST, LAST = CAL.coverage[0][0], CAL.coverage[-1][1]


def test_open_on_a_term_weekday():
    d = CAL.day("2026-10-01")
    assert d.open and d.reason is None and d.term.name == "Autumn 1" and d.description == "School day"
    assert CAL.is_open(date(2026, 10, 1)) and CAL.is_open(datetime(2026, 10, 1, 9))


def test_weekend_in_term():
    d = CAL.day("2026-10-03")
    assert not d.open and d.reason is Reason.WEEKEND and d.term is not None and d.description == "Weekend"


def test_closure_in_term():
    d = CAL.day("2027-02-01")
    assert not d.open and d.reason is Reason.CLOSURE and d.closure.name == "Extra day"


def test_break():
    d = CAL.day("2026-10-28")
    assert (
        not d.open
        and d.reason is Reason.TERM_BREAK
        and d.term is None
        and d.school_break.name == "Autumn half term"
    )
    assert d.description == "Autumn half term"


def test_day_knows_its_year():
    assert CAL.day("2027-08-10").year.label == "2026-27"
    assert CAL.day("2027-09-10").year.label == "2027-28"


def test_outside_coverage_raises_and_get_returns_none():
    for bad in ("2026-08-01", "2028-09-01"):
        with pytest.raises(DateNotCovered):
            CAL.day(bad)
        assert CAL.get(bad) is None
        assert not CAL.covers(bad)


def test_errors_are_lookup_errors():
    assert issubclass(DateNotCovered, TermDatesError) and issubclass(TermDatesError, LookupError)
    assert not issubclass(DateNotCovered, ValueError)


def test_not_covered_names_the_missing_year():
    with pytest.raises(DateNotCovered) as e:
        CAL.day("2028-09-01")
    assert e.value.missing_academic_year == "2028-29" and not e.value.beyond_last_academic_year
    assert e.value.authority == ENGLISH.value and e.value.coverage == list(CAL.coverage)


def test_past_the_last_academic_year_says_so():
    c = dataset({ENGLISH.value: [YEAR]}, last_academic_year="2026-27").calendar(ENGLISH)
    with pytest.raises(DateNotCovered) as e:
        c.day("2027-09-10")
    assert e.value.beyond_last_academic_year and "last academic year" in str(e.value)


def test_year_lookup():
    assert CAL.year("2027-28").label == "2027-28"
    assert CAL.year("2027-01-10").label == "2026-27"
    with pytest.raises(DateNotCovered):
        CAL.year("2030-31")


def test_days_iterates_and_raises_at_the_edge():
    got = list(CAL.days("2026-10-01", "2026-10-07"))
    assert [d.date for d in got] == [date(2026, 10, 1) + timedelta(n) for n in range(7)]
    assert sum(d.open for d in got) == 5
    with pytest.raises(DateNotCovered):
        list(CAL.days(LAST - timedelta(1), LAST + timedelta(1)))
    with pytest.raises(ValueError):
        list(CAL.days("2026-10-07", "2026-10-01"))


def test_events_in_order_for_a_month():
    ev = CAL.events("2026-10-01", "2026-11-30")
    assert [type(e) for e in ev] == [Term, Break, Term]
    feb = CAL.events("2027-01-25", "2027-02-05")
    assert any(isinstance(e, Closure) and e.date == date(2027, 2, 1) for e in feb)
    assert CAL.events("2040-01-01", "2040-02-01") == []


def test_next_break_and_days_until_agree():
    assert CAL.next_break("2026-10-20").name == "Autumn half term"
    assert CAL.days_until_next_break("2026-10-20") == 4  # Saturday 24th
    # Inside a break: 0 days, and next_break is the following one.
    assert CAL.days_until_next_break("2026-10-28") == 0
    assert CAL.next_break("2026-10-28").kind.value == "christmas"


@given(st.dates(min_value=FIRST, max_value=LAST))
def test_next_break_is_consistent_everywhere(d):
    n = CAL.days_until_next_break(d)
    if CAL.break_on(d):
        assert n == 0
    else:
        nb = CAL.next_break(d)
        assert n == (nb.start - d).days > 0
        assert all(CAL.break_on(d + timedelta(k)) is None for k in range(n))


@given(st.dates(min_value=FIRST, max_value=LAST))
def test_three_checks_decide_every_day(d):
    """The documented rule, independently: open iff in a term, a weekday, not a closure."""
    in_term = any(t.start <= d <= t.end for t in CAL.terms)
    closed = any(c.date == d for c in CAL.closures)
    assert CAL.is_open(d) == (in_term and d.weekday() < 5 and not closed)


def test_next_open_day():
    assert CAL.next_open_day("2026-10-23") == date(2026, 11, 2)
    assert CAL.next_open_day("2027-01-29") == date(2027, 2, 2)  # skips the closure


def test_unknown_authority_and_today(monkeypatch):
    with pytest.raises(ValueError):
        DATA.calendar("ENGLAND_ATLANTIS")
    monkeypatch.setattr(_dates, "_today", lambda: date(2026, 10, 28))
    assert not CAL.is_open() and CAL.day().date == date(2026, 10, 28)


def test_no_term_dates_says_why():
    with pytest.raises(NoTermDates) as e:
        DATA.calendar(Authority.ENGLAND_KENT)
    assert e.value.reason is NoTermDatesReason.NOT_COLLECTED
    nobody = dataset({}, register={"ENGLAND_SURREY": {"dates_set_by": "nobody"}})
    with pytest.raises(NoTermDates) as e:
        nobody.calendar("ENGLAND_SURREY")
    assert e.value.reason is NoTermDatesReason.NO_COMMON_DATES


def test_abolished_authority_warns_after_the_date(monkeypatch):
    data = dataset(
        {ENGLISH.value: [YEAR]},
        register={ENGLISH.value: {"abolished_on": "2027-04-01", "planned_successors": ["New Council"]}},
    )
    monkeypatch.setattr(_dates, "_today", lambda: date(2027, 3, 31))
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        data.calendar(ENGLISH)
    monkeypatch.setattr(_dates, "_today", lambda: date(2027, 4, 1))
    with pytest.warns(DeprecationWarning, match="New Council") as w:
        data.calendar(ENGLISH)
    assert w[0].filename == __file__  # points at the caller


def test_repr_and_ids():
    assert repr(CAL).startswith(f"Calendar({ENGLISH.value}:")
    assert ENGLISH.value in DATA.ids and DATA.has_term_dates(ENGLISH)
    assert "Dataset(" in repr(DATA)


def test_calendars_are_cached():
    assert DATA.calendar(ENGLISH) is DATA.calendar(ENGLISH.value)
