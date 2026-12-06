"""Day arguments: date, datetime, ISO string, or None for today in UK time."""

from __future__ import annotations

from datetime import date, datetime
from functools import cache
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DayLike = date | datetime | str | None


@cache
def _uk() -> ZoneInfo:
    """UK time. Raises RuntimeError (an environment problem, not a data question, so
    not a TermDatesError) when the system has no time-zone data, rather than silently
    using the machine's local time. Only "today" and aware datetimes need it."""
    try:
        return ZoneInfo("Europe/London")
    except ZoneInfoNotFoundError as e:  # pragma: no cover - needs a system without tz data
        raise RuntimeError("no time-zone data: pass a date explicitly, or install the tzdata package") from e


def _today() -> date:
    return datetime.now(_uk()).date()


def as_date(day: DayLike) -> date:
    """None means today in UK time; aware datetimes are converted to UK time first."""
    if day is None:
        return _today()
    if isinstance(day, datetime):
        if day.tzinfo is not None:
            day = day.astimezone(_uk())
        return day.date()
    if isinstance(day, date):
        return day
    if isinstance(day, str):
        try:
            return date.fromisoformat(day)
        except ValueError:
            return as_date(datetime.fromisoformat(day))
    raise TypeError(f"expected date, datetime, ISO string or None, not {type(day).__name__}")
