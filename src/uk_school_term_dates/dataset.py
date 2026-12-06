"""A data release: every authority's resolved calendars and the bank-holiday table.

The package ships one (`load()` with no argument). To use newer data without
upgrading, fetch the published JSON yourself (any HTTP client; this package has no
network code) and pass it, as a path or an already-parsed dict, to `load()`.
"""

from __future__ import annotations

import json
import os
import warnings
from collections.abc import Mapping
from datetime import date
from functools import cache
from importlib.resources import files
from pathlib import Path

from . import _dates
from .authorities import Authority
from .bank_holidays import BankHolidayDivision, BankHolidays
from .calendar import Calendar
from .errors import NoTermDates, NoTermDatesReason, UnsupportedBundle
from .phases import Phase

#: The bundle `schema_version` this version of the library reads.
SUPPORTED_SCHEMA_VERSION = 1


class Dataset:
    """One data release. `version` is its CalVer; `last_academic_year` the last
    academic year it publishes for any authority; `licence` and `attribution` the
    data licence (CC BY 4.0) and the credit it requires wherever the data is shown."""

    def __init__(self, raw: Mapping, where: str = "the data"):
        if not isinstance(raw, Mapping) or "schema_version" not in raw:
            raise UnsupportedBundle(f"{where} is not a uk-school-term-dates bundle (no schema_version)")
        if raw["schema_version"] != SUPPORTED_SCHEMA_VERSION:
            raise UnsupportedBundle(
                f"{where} has schema_version {raw['schema_version']!r}; this version of the library "
                f"reads {SUPPORTED_SCHEMA_VERSION}. Upgrade uk-school-term-dates."
            )
        try:
            self.version: str = raw["version"]
            self.schema_version: int = raw["schema_version"]
            self.last_academic_year: str = raw["last_academic_year"]
            self.licence: str = raw["licence"]
            self.attribution: str = raw["attribution"]
            self._records: dict[str, dict] = {a["id"]: a for a in raw["authorities"]}
            #: The bank-holiday reference table (not used to decide whether schools are open).
            self.bank_holidays: BankHolidays = BankHolidays(raw["bank_holidays"])
        except (KeyError, TypeError) as e:
            raise UnsupportedBundle(f"{where} is missing {e}") from None
        self._cache: dict[tuple[str, Phase | None], Calendar] = {}

    def __repr__(self) -> str:
        held = sum(1 for r in self._records.values() if r["calendars"])
        return (
            f"Dataset(version={self.version!r}, {len(self._records)} authorities, {held} with term dates, "
            f"last academic year {self.last_academic_year})"
        )

    @property
    def ids(self) -> tuple[str, ...]:
        """Every authority id in this data (a newer release may know ids the installed
        `Authority` enum does not)."""
        return tuple(self._records)

    def has_term_dates(self, authority: Authority | str) -> bool:
        return bool(self._record(authority)["calendars"])

    def _record(self, authority: Authority | str) -> dict:
        key = authority.value if isinstance(authority, Authority) else str(authority)
        try:
            return self._records[key]
        except KeyError:
            raise ValueError(f"{key!r} is not an authority in this data") from None

    def calendar(
        self, authority: Authority | str, phase: Phase | str | None = None, *, _stack: int = 0
    ) -> Calendar:
        """The calendar of an authority (a member, or an id string).

        `phase=None` (or Phase.ANY) gives the authority's calendar; where primary and
        secondary schools differ (Stockport, Tameside) it is their combination: a break
        if any phase is on one, open only if every phase is. Pass Phase.PRIMARY or
        Phase.SECONDARY for one phase; for an authority with one calendar that is the
        same calendar, since its dates apply to every phase.

        Raises NoTermDates when none are held (`reason` says why), and warns
        (DeprecationWarning) for an abolished authority."""
        rec = self._record(authority)
        key = rec["id"]
        p = None if phase is None or Phase(phase) is Phase.ANY else Phase(phase)
        _warn_if_abolished(rec, 3 + _stack)
        if (key, p) in self._cache:
            return self._cache[(key, p)]
        cals = rec["calendars"]
        if not cals:
            if rec["dates_set_by"] == "nobody":
                raise NoTermDates(
                    key,
                    NoTermDatesReason.NO_COMMON_DATES,
                    f"{rec['name']} does not publish common term dates; its schools set their own.",
                )
            raise NoTermDates(
                key,
                NoTermDatesReason.NOT_COLLECTED,
                f"No term dates have been collected for {rec['name']} yet.",
            )
        phases = tuple(Phase(c["phase"]) for c in cals if c["phase"])
        ident: Authority | str = Authority(key) if key in Authority._value2member_map_ else key
        if p is not None and phases:
            raw = next((c for c in cals if c["phase"] == p.value), None)
            if raw is None:
                offered = ", ".join(x.name for x in phases)
                raise ValueError(f"{rec['name']} publishes no {p.name} calendar; phases: {offered}")
            cal = Calendar(
                ident,
                rec["name"],
                p,
                phases,
                raw["years"],
                self.last_academic_year,
                bank_holidays=self.bank_holidays,
                bank_holiday_division=_division(rec),
            )
        else:
            parts = tuple(self.calendar(key, x, _stack=_stack + 1) for x in phases)
            base = next(c for c in cals if c["phase"] is None)
            cal = Calendar(
                ident,
                rec["name"],
                None,
                phases,
                base["years"],
                self.last_academic_year,
                bank_holidays=self.bank_holidays,
                bank_holiday_division=_division(rec),
                _phase_calendars=parts,
            )
        self._cache[(key, p)] = cal
        return cal


_COUNTRY_DIVISION = {
    "england": BankHolidayDivision.ENGLAND_AND_WALES,
    "wales": BankHolidayDivision.ENGLAND_AND_WALES,
    "scotland": BankHolidayDivision.SCOTLAND,
    "northern_ireland": BankHolidayDivision.NORTHERN_IRELAND,
}


def _division(rec: dict) -> BankHolidayDivision:
    """The bank-holiday division of an authority record (works for ids this package's
    enum does not know yet, from a newer bundle)."""
    return _COUNTRY_DIVISION[rec["country"]]


def _warn_if_abolished(rec: dict, stacklevel: int) -> None:
    gone = rec.get("abolished_on")
    if not gone or _dates._today() < date.fromisoformat(gone):
        return
    after = list(rec.get("successors") or ()) or list(rec.get("planned_successors") or ())
    where = f"; see {', '.join(after)}" if after else ""
    warnings.warn(
        f"{rec['id']} was abolished on {gone}{where}. Its term dates up to then remain available.",
        DeprecationWarning,
        stacklevel=stacklevel,
    )


@cache
def _packaged() -> Dataset:
    text = (
        files("uk_school_term_dates").joinpath("data/uk-school-term-dates.json").read_text(encoding="utf-8")
    )
    return Dataset(json.loads(text), "the packaged data")


def load(source: str | os.PathLike[str] | Mapping | None = None) -> Dataset:
    """The data shipped with the package, or a bundle from a file path or an
    already-parsed dict (e.g. a newer `uk-school-term-dates.json`). Raises
    UnsupportedBundle if it is not one this version can read."""
    if source is None:
        return _packaged()
    if isinstance(source, (str, os.PathLike)):
        try:
            raw = json.loads(Path(source).read_text(encoding="utf-8"))
        except ValueError as e:
            raise UnsupportedBundle(f"{source} is not JSON ({e})") from None
        return Dataset(raw, str(source))
    return Dataset(source)


def calendar(authority: Authority | str, phase: Phase | str | None = None) -> Calendar:
    """`load().calendar(...)`: an authority's calendar from the packaged data."""
    return _packaged().calendar(authority, phase, _stack=1)
