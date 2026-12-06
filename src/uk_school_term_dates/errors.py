"""Errors raised when the data cannot answer a question. The package never guesses.

Every one is a `TermDatesError`, which is a `LookupError`: catch that to handle them all.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum


class TermDatesError(LookupError):
    """Base class: the data cannot answer this question."""


class NoTermDatesReason(StrEnum):
    """Why an authority has no term dates."""

    NO_COMMON_DATES = "no_common_dates"
    """The authority sets no common dates; its schools set their own."""
    NOT_COLLECTED = "not_collected"
    """The authority sets common dates, but they have not been collected."""


class NoTermDates(TermDatesError):
    """We hold no term dates at all for this authority. `reason` says why."""

    def __init__(self, authority: str, reason: NoTermDatesReason | str, message: str):
        super().__init__(message)
        self.authority = authority
        self.reason = NoTermDatesReason(reason)


class DateNotCovered(TermDatesError):
    """The date falls outside the data we hold.

    Councils publish different distances ahead, so one authority may answer for a
    date another cannot. `authority` is the authority asked about (None for a
    bank-holiday lookup); `coverage` lists the (first, last) date ranges the data can
    answer for; `missing_academic_year` names the year whose dates are not published
    yet, when that is the cause. `beyond_last_academic_year` is True when that year
    lies past the release's `last_academic_year`: the data deliberately stops there for
    every authority, whatever a council has published.
    """

    def __init__(
        self,
        authority: str | None,
        day: date,
        coverage: list[tuple[date, date]],
        message: str,
        missing_academic_year: str | None = None,
        beyond_last_academic_year: bool = False,
    ):
        super().__init__(message)
        self.authority = authority
        self.day = day
        self.coverage = coverage
        self.missing_academic_year = missing_academic_year
        self.beyond_last_academic_year = beyond_last_academic_year


class UnsupportedBundle(TermDatesError):
    """The data cannot be read by this version of the library: not a bundle at all,
    or a `schema_version` this version does not understand (upgrade the package)."""
