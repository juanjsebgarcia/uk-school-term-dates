"""UK bank holidays, a reference table from GOV.UK's feed (refreshed monthly).

They are not used to decide whether schools are open: every day schools close is an
explicit closure in the term-date data (a bank holiday closure has kind
`ClosureKind.BANK_HOLIDAY`). Scottish councils keep many bank holidays as school days.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from ._dates import DayLike, as_date
from .errors import DateNotCovered


class BankHolidayDivision(StrEnum):
    """The three bank-holiday divisions GOV.UK publishes."""

    ENGLAND_AND_WALES = "england-and-wales"
    SCOTLAND = "scotland"
    NORTHERN_IRELAND = "northern-ireland"


@dataclass(frozen=True, slots=True)
class BankHoliday:
    date: date
    name: str
    division: BankHolidayDivision


class BankHolidays:
    """The bank-holiday table of one data release (`Dataset.bank_holidays`).

    Known for whole calendar years (`coverage`); outside them every lookup raises
    DateNotCovered rather than answering "not a bank holiday"."""

    def __init__(self, raw: dict):
        self._events: dict[BankHolidayDivision, tuple[BankHoliday, ...]] = {
            BankHolidayDivision(k): tuple(
                BankHoliday(date.fromisoformat(e["date"]), e["name"], BankHolidayDivision(k)) for e in events
            )
            for k, events in raw["divisions"].items()
        }
        self._by_day = {(b.division, b.date): b for ev in self._events.values() for b in ev}
        #: First and last day the table answers for (1 January to 31 December).
        self.coverage: tuple[date, date] = (date(raw["first_year"], 1, 1), date(raw["last_year"], 12, 31))

    def _check(self, day: DayLike) -> date:
        d = as_date(day)
        first, last = self.coverage
        if not first <= d <= last:
            raise DateNotCovered(
                None,
                d,
                [self.coverage],
                f"bank holidays are only known from {first} to {last} ({d}); GOV.UK has not "
                "published that far, and we never guess.",
            )
        return d

    def on(self, day: DayLike, division: BankHolidayDivision | str) -> BankHoliday | None:
        """The bank holiday on that day in that division, or None."""
        return self._by_day.get((BankHolidayDivision(division), self._check(day)))

    def is_bank_holiday(self, day: DayLike, division: BankHolidayDivision | str) -> bool:
        return self.on(day, division) is not None

    def list(self, division: BankHolidayDivision | str, year: int | None = None) -> tuple[BankHoliday, ...]:
        """Bank holidays in a division, optionally for one calendar year (which must be
        within `coverage`)."""
        division = BankHolidayDivision(division)
        if year is not None:
            self._check(date(year, 1, 1))
        return tuple(b for b in self._events[division] if year is None or b.date.year == year)
