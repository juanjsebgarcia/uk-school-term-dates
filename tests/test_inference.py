"""Build time: Easter, naming of unnamed gaps, and academic-year arithmetic."""

from datetime import date, timedelta

import pytest
from _helpers import load_script
from hypothesis import given
from hypothesis import strategies as st

from uk_school_term_dates import BankHolidayDivision, load

_r = load_script("resolve")
_academic_year_of, _easter_sunday, _infer_kind, _next_year = (
    _r.academic_year_of,
    _r.easter_sunday,
    _r.infer_kind,
    _r.next_year,
)

# Western (Gregorian) Easter Sunday, 2000-2040, from published tables.
EASTER = {
    2000: (4, 23), 2001: (4, 15), 2002: (3, 31), 2003: (4, 20), 2004: (4, 11), 2005: (3, 27),
    2006: (4, 16), 2007: (4, 8), 2008: (3, 23), 2009: (4, 12), 2010: (4, 4), 2011: (4, 24),
    2012: (4, 8), 2013: (3, 31), 2014: (4, 20), 2015: (4, 5), 2016: (3, 27), 2017: (4, 16),
    2018: (4, 1), 2019: (4, 21), 2020: (4, 12), 2021: (4, 4), 2022: (4, 17), 2023: (4, 9),
    2024: (3, 31), 2025: (4, 20), 2026: (4, 5), 2027: (3, 28), 2028: (4, 16), 2029: (4, 1),
    2030: (4, 21), 2031: (4, 13), 2032: (3, 28), 2033: (4, 17), 2034: (4, 9), 2035: (3, 25),
    2036: (4, 13), 2037: (4, 5), 2038: (4, 25), 2039: (4, 10), 2040: (4, 1),
}  # fmt: skip


@pytest.mark.parametrize(("year", "month_day"), sorted(EASTER.items()))
def test_easter_matches_published_table(year, month_day):
    assert _easter_sunday(year) == date(year, *month_day)


def _oudin(y: int) -> date:
    """Oudin's algorithm (Calendar FAQ), independent of the one under test."""
    c, g = y // 100, y % 19
    k = (c - 17) // 25
    i = (c - c // 4 - (c - k) // 3 + 19 * g + 15) % 30
    i = i - (i // 28) * (1 - (i // 28) * (29 // (i + 1)) * ((21 - g) // 11))
    j = (y + y // 4 + i + 2 - c + c // 4) % 7
    lv = i - j
    month = 3 + (lv + 40) // 44
    return date(y, month, lv + 28 - 31 * (month // 4))


def test_easter_matches_an_independent_algorithm_for_every_gregorian_year():
    for y in range(1583, 4100):
        assert _easter_sunday(y) == _oudin(y), y


@given(st.integers(min_value=1583, max_value=9999))
def test_easter_is_a_sunday_between_22_march_and_25_april(y):
    e = _easter_sunday(y)
    assert e.weekday() == 6
    assert date(y, 3, 22) <= e <= date(y, 4, 25)


def test_easter_matches_the_bank_holiday_data():
    for division in BankHolidayDivision:
        for h in load().bank_holidays.list(division):
            if h.name == "Good Friday":
                assert h.date == _easter_sunday(h.date.year) - timedelta(days=2)
            if h.name == "Easter Monday":
                assert h.date == _easter_sunday(h.date.year) + timedelta(days=1)


E, S, W, N = "england", "scotland", "wales", "northern_ireland"


@pytest.mark.parametrize(
    ("start", "end", "country", "kind", "name"),
    [
        # Christmas wins over everything, in every country.
        ("2026-12-19", "2027-01-03", E, "christmas", "Christmas holiday"),
        ("2026-12-25", "2026-12-25", S, "christmas", "Christmas holiday"),
        ("2026-12-24", "2027-01-05", N, "christmas", "Christmas holiday"),
        ("2026-12-20", "2027-01-04", W, "christmas", "Christmas holiday"),
        # Any August day makes it summer.
        ("2027-07-22", "2027-09-02", E, "summer", "Summer holiday"),
        ("2027-06-26", "2027-08-17", S, "summer", "Summer holiday"),
        ("2027-07-24", "2027-08-01", W, "summer", "Summer holiday"),
        ("2027-08-31", "2027-08-31", N, "summer", "Summer holiday"),
        # Easter Sunday inside the gap, however short.
        ("2027-03-27", "2027-03-29", E, "easter", "Easter holiday"),
        ("2026-04-05", "2026-04-05", S, "easter", "Easter holiday"),
        # A week or more starting in March or April.
        ("2026-04-11", "2026-04-19", E, "easter", "Easter holiday"),
        ("2027-03-01", "2027-03-07", W, "easter", "Easter holiday"),
        ("2027-04-03", "2027-04-18", S, "easter", "Easter holiday"),
        ("2027-04-03", "2027-04-18", N, "easter", "Easter holiday"),
        # Six days in March without Easter Sunday is not Easter.
        ("2027-03-01", "2027-03-06", E, "other", "Break"),
        # Scotland: September/October breaks are the October week, a half term.
        ("2026-10-10", "2026-10-18", S, "half_term", "October holiday"),
        ("2026-09-25", "2026-09-28", S, "half_term", "October holiday"),
        ("2026-10-10", "2026-10-25", S, "half_term", "October holiday"),
        # ...but elsewhere October is a half term.
        ("2026-10-24", "2026-11-01", E, "half_term", "Half term"),
        ("2026-10-24", "2026-11-01", W, "half_term", "Half term"),
        ("2026-10-24", "2026-11-01", N, "half_term", "Half term"),
        # A September break outside Scotland is not a half term.
        ("2026-09-25", "2026-09-28", E, "other", "Break"),
        # February: a half term everywhere ("mid-term break" in Scotland and NI).
        ("2027-02-13", "2027-02-17", S, "half_term", "Mid-term break"),
        ("2027-02-13", "2027-02-21", N, "half_term", "Mid-term break"),
        ("2027-02-13", "2027-02-21", E, "half_term", "Half term"),
        ("2027-02-13", "2027-02-21", W, "half_term", "Half term"),
        # Half-term months: Feb, May, Jun, Oct, Nov; at most 11 days.
        ("2027-05-29", "2027-06-06", E, "half_term", "Half term"),
        ("2027-06-01", "2027-06-04", E, "half_term", "Half term"),
        ("2026-11-01", "2026-11-05", E, "half_term", "Half term"),
        ("2026-10-17", "2026-10-27", E, "half_term", "Half term"),  # 11 days
        ("2026-10-17", "2026-10-28", E, "half_term", "Half term"),  # 12 days
        ("2027-05-29", "2027-06-13", E, "half_term", "Half term"),  # two-week Whit (16)
        ("2026-10-17", "2026-11-01", E, "half_term", "Half term"),  # 16 days: the limit
        ("2026-10-17", "2026-11-02", E, "other", "Break"),  # 17 days
        # Other months are "Break".
        ("2027-01-02", "2027-01-05", E, "other", "Break"),
        ("2027-07-03", "2027-07-04", S, "other", "Break"),
        ("2026-12-01", "2026-12-04", N, "other", "Break"),
        ("2027-05-01", "2027-05-03", S, "half_term", "Half term"),  # Scottish May weekend
    ],
)
def test_infer_kind(start, end, country, kind, name):
    assert _infer_kind(date.fromisoformat(start), date.fromisoformat(end), country) == (kind, name)


def test_infer_kind_two_week_english_october_break_is_half_term():
    got = _infer_kind(date(2026, 10, 24), date(2026, 11, 8), "england")
    assert got[0] == "half_term"


@pytest.mark.parametrize(
    ("ay", "nxt"),
    [("2026-27", "2027-28"), ("1999-00", "2000-01"), ("2098-99", "2099-00"), ("2099-00", "2100-01")],
)
def test_next_year(ay, nxt):
    assert _next_year(ay) == nxt


@pytest.mark.parametrize(
    ("day", "ay"),
    [
        ("2026-07-31", "2025-26"),
        ("2026-08-01", "2026-27"),
        ("2026-12-31", "2026-27"),
        ("2027-01-01", "2026-27"),
        ("1999-09-01", "1999-00"),
        ("2000-03-01", "1999-00"),
    ],
)
def test_academic_year_of(day, ay):
    assert _academic_year_of(date.fromisoformat(day)) == ay


@given(st.dates(min_value=date(1900, 1, 1), max_value=date(2200, 12, 31)))
def test_academic_year_of_is_consistent(d):
    ay = _academic_year_of(d)
    start = int(ay[:4])
    assert date(start, 8, 1) <= d <= date(start + 1, 7, 31)
    assert _next_year(ay) == _academic_year_of(date(start + 1, 8, 1))
