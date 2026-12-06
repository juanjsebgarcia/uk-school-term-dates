"""_dates.as_date: every accepted input, UK-time conversion, and rejection of the rest."""

import zoneinfo
from datetime import UTC, date, datetime, timedelta, timezone  # noqa: F401

import pytest
from hypothesis import given
from hypothesis import strategies as st

from uk_school_term_dates import _dates
from uk_school_term_dates._dates import as_date

LONDON = zoneinfo.ZoneInfo("Europe/London")


def test_date_is_returned_unchanged():
    d = date(2026, 10, 28)
    assert as_date(d) is d


def test_naive_datetime_is_taken_as_uk_local():
    assert as_date(datetime(2026, 7, 1, 23, 59)) == date(2026, 7, 1)
    assert as_date(datetime(2026, 7, 1, 0, 0)) == date(2026, 7, 1)


def test_datetime_subclass_is_treated_as_datetime():
    class Stamp(datetime):
        pass

    assert as_date(Stamp(2026, 7, 1, 23, 30, tzinfo=UTC)) == date(2026, 7, 2)


@pytest.mark.parametrize(
    ("utc", "uk_date"),
    [
        # Summer (BST, UTC+1): late UTC evening is already tomorrow in London.
        (datetime(2026, 7, 1, 22, 59), date(2026, 7, 1)),
        (datetime(2026, 7, 1, 23, 0), date(2026, 7, 2)),
        (datetime(2026, 7, 1, 23, 30), date(2026, 7, 2)),
        # Winter (GMT, UTC+0): no shift.
        (datetime(2026, 12, 1, 23, 30), date(2026, 12, 1)),
        (datetime(2026, 12, 1, 23, 59, 59), date(2026, 12, 1)),
        # BST starts 01:00 UTC on Sun 29 March 2026.
        (datetime(2026, 3, 28, 23, 30), date(2026, 3, 28)),  # still GMT
        (datetime(2026, 3, 29, 0, 59), date(2026, 3, 29)),
        (datetime(2026, 3, 29, 23, 30), date(2026, 3, 30)),  # now BST
        # BST ends 01:00 UTC on Sun 25 October 2026.
        (datetime(2026, 10, 24, 23, 30), date(2026, 10, 25)),  # still BST
        (datetime(2026, 10, 25, 23, 30), date(2026, 10, 25)),  # GMT again
        # The README's example: 23:30 UTC Fri 23 Oct is Sat 24 Oct in London.
        (datetime(2026, 10, 23, 23, 30), date(2026, 10, 24)),
        # New Year in winter: no shift.
        (datetime(2026, 12, 31, 23, 59), date(2026, 12, 31)),
    ],
)
def test_aware_utc_datetimes_convert_to_uk_time(utc, uk_date):
    assert as_date(utc.replace(tzinfo=UTC)) == uk_date


def test_aware_datetimes_in_other_zones_convert_to_uk_time():
    # 08:00 in UTC+10 on 1 July is 23:00 BST on 30 June.
    assert as_date(datetime(2026, 7, 1, 8, 0, tzinfo=timezone(timedelta(hours=10)))) == date(2026, 6, 30)
    # 20:00 in New York on 1 July is 01:00 BST on 2 July.
    ny = zoneinfo.ZoneInfo("America/New_York")
    assert as_date(datetime(2026, 7, 1, 20, 0, tzinfo=ny)) == date(2026, 7, 2)
    # Already London: unchanged.
    assert as_date(datetime(2026, 7, 1, 0, 30, tzinfo=LONDON)) == date(2026, 7, 1)


@given(st.datetimes(min_value=datetime(1990, 1, 1), max_value=datetime(2100, 1, 1), timezones=st.timezones()))
def test_any_aware_datetime_lands_on_its_london_date(dt):
    assert as_date(dt) == dt.astimezone(LONDON).date()


@given(st.dates(min_value=date(1900, 1, 1), max_value=date(2200, 12, 31)))
def test_iso_date_strings_round_trip(d):
    assert as_date(d.isoformat()) == d
    assert as_date(d) == d


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-07-01", date(2026, 7, 1)),
        ("20260701", date(2026, 7, 1)),  # basic ISO format
        ("2026-07-01T10:00:00", date(2026, 7, 1)),  # naive: UK local
        ("2026-07-01T23:59", date(2026, 7, 1)),
        ("2026-07-01 23:30", date(2026, 7, 1)),
        ("2026-07-01T23:30:00+00:00", date(2026, 7, 2)),  # BST conversion
        ("2026-07-01T23:30:00Z", date(2026, 7, 2)),
        ("2026-12-01T23:30:00Z", date(2026, 12, 1)),  # GMT: no shift
        ("2026-07-02T00:30:00+02:00", date(2026, 7, 1)),
        ("2026-10-24T23:30:00+00:00", date(2026, 10, 25)),
        ("2026-10-25T23:30:00+00:00", date(2026, 10, 25)),
    ],
)
def test_iso_strings(text, expected):
    assert as_date(text) == expected


@pytest.mark.parametrize("text", ["", "tomorrow", "2026-02-30", "2026-13-01", "26-07-01", "2026/07/01"])
def test_bad_strings_raise_value_error(text):
    with pytest.raises(ValueError):
        as_date(text)


@pytest.mark.parametrize(
    "value", [20261218, 2026.5, True, b"2026-07-01", [2026, 7, 1], (2026, 7, 1), object()]
)
def test_other_types_raise_type_error(value):
    with pytest.raises(TypeError, match=type(value).__name__):
        as_date(value)


def test_none_is_today_in_uk_time(monkeypatch):
    monkeypatch.setattr(_dates, "_today", lambda: date(2027, 5, 3))
    assert as_date(None) == date(2027, 5, 3)


def test_today_is_the_london_date():
    before = datetime.now(LONDON).date()
    got = _dates._today()
    after = datetime.now(LONDON).date()
    assert got in (before, after)


def _broken_zoneinfo(key):
    raise zoneinfo.ZoneInfoNotFoundError(key)


def test_without_a_tz_database_it_raises_instead_of_using_local_time(monkeypatch):
    """Never silently answer in the machine's own time zone: with no time-zone data
    (e.g. Windows without the optional tzdata package) "today" raises, and explicit
    dates still work."""
    monkeypatch.setattr(_dates, "ZoneInfo", _broken_zoneinfo)
    _dates._uk.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="tzdata"):
            _dates._today()
        with pytest.raises(RuntimeError, match="pass a date explicitly"):
            as_date(datetime(2026, 7, 1, 23, 30, tzinfo=UTC))
        assert as_date("2026-07-01") == date(2026, 7, 1)  # explicit dates need no tz data
    finally:
        _dates._uk.cache_clear()
