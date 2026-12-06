"""One authority's school calendar, read from the resolved data.

The data does the work: every term, every break between terms and every day schools
are shut in term (a closure) is written out, so a day is open exactly when it falls in
a term, is a weekday and is not a closure. This module only looks things up.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum

from ._dates import DayLike, as_date
from .authorities import Authority
from .bank_holidays import BankHoliday, BankHolidayDivision, BankHolidays
from .errors import DateNotCovered, TermDatesError
from .phases import Phase

# -- vocabulary ---------------------------------------------------------------


class BreakKind(StrEnum):
    """What kind of break between terms. Scotland's October week and February break,
    and Northern Ireland's Halloween and mid-term breaks, are HALF_TERM; the local
    wording stays in `Break.name`."""

    HALF_TERM = "half_term"
    CHRISTMAS = "christmas"
    EASTER = "easter"
    SUMMER = "summer"
    OTHER = "other"


class ClosureKind(StrEnum):
    """Why schools are shut on a day in term."""

    BANK_HOLIDAY = "bank_holiday"
    """A bank holiday schools close for: every one in term in England, Wales and
    Northern Ireland; in Scotland only those the council lists (many are school days)."""
    IN_SERVICE = "in_service"
    """An INSET / in-service (staff training) day the authority fixes for all its
    schools. Days each school chooses for itself are not in the data."""
    LOCAL_HOLIDAY = "local_holiday"
    """A local holiday the authority sets: Scotland's September weekend, Victoria Day,
    a moved St Andrew's Day."""
    OTHER = "other"
    """Any other authority-wide closure, e.g. Northern Ireland's ministerial days."""


class Reason(StrEnum):
    """Why schools are not open on a day (`Day.reason`; None when they are open)."""

    TERM_BREAK = "term_break"
    """Between terms: half term, Christmas, Easter, summer."""
    CLOSURE = "closure"
    """In term, but a closure (see `Day.closure`)."""
    WEEKEND = "weekend"
    """In term, but a Saturday or Sunday."""


class YearStatus(StrEnum):
    """How firm an academic year's dates are."""

    CONFIRMED = "confirmed"
    PROVISIONAL = "provisional"
    """Published as provisional or draft by the authority; may still change."""


class Evidence(StrEnum):
    """Where an academic year's dates come from."""

    AUTHORITY = "authority"
    """The authority's own publication."""
    SCHOOLS = "schools"
    """At least three schools bound by the authority's dates, agreeing (the authority's
    own publication was missing or inconsistent); see `Year.corroboration`."""
    SOLE_SCHOOL = "sole_school"
    """The area's only state school (see `Authority.sole_school`)."""


# -- records --------------------------------------------------------------------


def _within(day: object, start: date, end: date) -> bool:
    """`day in span` for a date, datetime or ISO string; False for anything else."""
    if not isinstance(day, (date, str)):
        return False
    try:
        return start <= as_date(day) <= end
    except ValueError:
        return False


@dataclass(frozen=True, slots=True)
class Term:
    """A block of teaching days, weekends included."""

    name: str
    start: date
    end: date
    year: str
    """The academic year it belongs to, e.g. "2026-27"."""

    def __contains__(self, day: object) -> bool:
        return _within(day, self.start, self.end)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass(frozen=True, slots=True)
class Break:
    """The days between two terms, weekends included.

    `start` and `end` come from the terms either side. `published_start` and
    `published_end` are the dates the authority printed for the break (often
    Monday to Friday), or None when it named no break here; `inferred` is then True
    and `name` and `kind` were given from the timing alone. The summer after the last
    academic year held runs to 31 July (or the published summer's end, if later)."""

    name: str
    kind: BreakKind
    start: date
    end: date
    year: str
    """The academic year it follows, e.g. "2026-27"."""
    published_start: date | None
    published_end: date | None
    inferred: bool

    def __contains__(self, day: object) -> bool:
        return _within(day, self.start, self.end)

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass(frozen=True, slots=True)
class Closure:
    """A day in term on which the authority's schools are shut."""

    date: date
    kind: ClosureKind
    name: str
    year: str


@dataclass(frozen=True, slots=True)
class Source:
    url: str
    retrieved: date
    sha256: str | None
    checked_by_hand: bool
    """True when the source blocks automated downloads, so the twice-yearly refresh
    cannot see changes to it and it is re-checked by hand in a browser."""


@dataclass(frozen=True, slots=True)
class CorroboratingSchool:
    name: str
    type: str
    url: str
    retrieved: date
    urn: str | None = None
    seed_code: str | None = None


@dataclass(frozen=True, slots=True)
class Corroboration:
    """The schools whose agreeing calendars establish a year (`Evidence.SCHOOLS`)."""

    basis: str
    """Why schools were used, e.g. the council page was missing."""
    agreed: str
    """What the schools were compared on, e.g. "all holidays and term dates"."""
    schools: tuple[CorroboratingSchool, ...]


@dataclass(frozen=True, slots=True)
class Year:
    """One academic year of one calendar, and where it came from."""

    label: str
    """The academic year, e.g. "2026-27"."""
    status: YearStatus
    evidence: Evidence
    source: Source
    corroboration: Corroboration | None
    inherited_from: Authority | str | None
    """For a calendar area, the parent authority whose dates this year are (the area
    publishes nothing different that year); otherwise None."""
    notes: str
    terms: tuple[Term, ...]
    breaks: tuple[Break, ...]
    closures: tuple[Closure, ...]

    @property
    def provisional(self) -> bool:
        return self.status is YearStatus.PROVISIONAL


@dataclass(frozen=True, slots=True)
class Day:
    """Whether schools are open on a day, and why not.

    `open` is True on a weekday in term that is not a closure; otherwise `reason`
    says why (a break wins over a closure, which wins over the weekend). `term`,
    `break_` and `closure` are what the day falls in. `phase` is set only on a
    combined calendar whose phases differ that day: the phase that is shut."""

    date: date
    open: bool
    reason: Reason | None
    term: Term | None
    break_: Break | None
    closure: Closure | None
    year: Year = field(repr=False)
    phase: Phase | None = None

    @property
    def description(self) -> str:
        if self.open:
            return "School day"
        if self.reason is Reason.TERM_BREAK:
            return self.break_.name
        if self.reason is Reason.CLOSURE:
            return self.closure.name or self.closure.kind.value.replace("_", " ").capitalize()
        return "Weekend"


def _d(s: str | None) -> date | None:
    return date.fromisoformat(s) if s else None


def _year(raw: dict) -> Year:
    label = raw["label"]
    corr = raw.get("corroboration")
    parent = raw.get("inherited_from")
    if parent is not None and parent in Authority._value2member_map_:
        parent = Authority(parent)
    src = raw["source"]
    return Year(
        label,
        YearStatus(raw["status"]),
        Evidence(raw["evidence"]),
        Source(src["url"], date.fromisoformat(src["retrieved"]), src.get("sha256"), src["checked_by_hand"]),
        None
        if not corr
        else Corroboration(
            corr["basis"],
            corr["agreed"],
            tuple(
                CorroboratingSchool(
                    s["name"],
                    s["type"],
                    s["url"],
                    date.fromisoformat(s["retrieved"]),
                    s.get("urn"),
                    s.get("seed_code"),
                )
                for s in corr["schools"]
            ),
        ),
        parent,
        raw.get("notes", ""),
        tuple(Term(t["name"], _d(t["start"]), _d(t["end"]), label) for t in raw["terms"]),
        tuple(
            Break(
                b["name"],
                BreakKind(b["kind"]),
                _d(b["start"]),
                _d(b["end"]),
                label,
                _d(b["published_start"]),
                _d(b["published_end"]),
                b["inferred"],
            )
            for b in raw["breaks"]
        ),
        tuple(Closure(_d(c["date"]), ClosureKind(c["kind"]), c["name"], label) for c in raw["closures"]),
    )


def _academic_year_of(day: date) -> str:
    start = day.year if day.month >= 8 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def _shift(label: str, by: int) -> str:
    start = int(label[:4]) + by
    return f"{start}-{(start + 1) % 100:02d}"


def _merge(spans) -> tuple[tuple[date, date], ...]:
    merged: list[list[date]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return tuple((a, b) for a, b in merged)


# -- the calendar ---------------------------------------------------------------


class Calendar:
    """The school calendar of one authority (and one phase, where it publishes
    several). Get one with `uk_school_term_dates.calendar(...)` or
    `Dataset.calendar(...)`.

    >>> import uk_school_term_dates as utd
    >>> utd.calendar("ENGLAND_SURREY").is_open("2026-10-28")
    False

    Every method taking a day accepts a date, datetime, ISO string, or nothing for
    today (UK time). Days outside `coverage` raise DateNotCovered (`get()` returns
    None instead): the data never guesses.
    """

    def __init__(
        self,
        authority: Authority | str,
        name: str,
        phase: Phase | None,
        phases: tuple[Phase, ...],
        years: list[dict],
        last_academic_year: str,
        *,
        bank_holidays: BankHolidays | None = None,
        bank_holiday_division: BankHolidayDivision | None = None,
        _phase_calendars: tuple[Calendar, ...] = (),
    ):
        #: The authority: an Authority member, or its id for one only newer data knows.
        self.authority: Authority | str = authority
        #: The authority's own name, e.g. "Surrey County Council".
        self.name: str = name
        #: The phase this calendar is for; None for an authority's only calendar, or
        #: for the combined calendar of an authority with several (`phases`).
        self.phase: Phase | None = phase
        #: The phases the authority publishes separately; () when one calendar serves all.
        self.phases: tuple[Phase, ...] = phases
        #: The last academic year this data release publishes for any authority.
        self.last_academic_year: str = last_academic_year
        self.years: tuple[Year, ...] = tuple(_year(y) for y in years)
        self.terms: tuple[Term, ...] = tuple(t for y in self.years for t in y.terms)
        self.breaks: tuple[Break, ...] = tuple(b for y in self.years for b in y.breaks)
        self.closures: tuple[Closure, ...] = tuple(c for y in self.years for c in y.closures)
        #: The date ranges this calendar can answer for: its terms and breaks.
        self.coverage: tuple[tuple[date, date], ...] = _merge(
            [(t.start, t.end) for t in self.terms] + [(b.start, b.end) for b in self.breaks]
        )
        self._spans = sorted(
            [(t.start, t.end, t) for t in self.terms] + [(b.start, b.end, b) for b in self.breaks]
        )
        self._starts = [s[0] for s in self._spans]
        self._closure_on = {c.date: c for c in self.closures}
        self._year_of = {y.label: y for y in self.years}
        self._phase_calendars = _phase_calendars
        #: The bank-holiday division the authority falls in (for is_bank_holiday).
        self.bank_holiday_division: BankHolidayDivision | None = bank_holiday_division
        self._bank_holidays = bank_holidays

    def __repr__(self) -> str:
        key = self.authority.value if isinstance(self.authority, Authority) else self.authority
        which = f" [{self.phase.value}]" if self.phase else (" [combined]" if self.phases else "")
        spans = ", ".join(f"{a} to {b}" for a, b in self.coverage)
        return f"Calendar({key}{which}: {spans})"

    @property
    def _key(self) -> str:
        return self.authority.value if isinstance(self.authority, Authority) else self.authority

    # -- coverage -------------------------------------------------------------

    def covers(self, day: DayLike = None) -> bool:
        """Whether the calendar can answer for this day."""
        d = as_date(day)
        return any(a <= d <= b for a, b in self.coverage)

    def _not_covered(self, d: date, what: str = "") -> DateNotCovered:
        """Explain why `d` cannot be answered, naming the academic year whose dates
        are missing when one is."""
        labels = set(self._year_of)
        ay = _academic_year_of(d)
        first, last = self.coverage[0][0], self.coverage[-1][1]
        missing = None
        if ay not in labels:
            missing = ay
        else:
            own = [t for t in self.terms if t.year == ay]
            if own and d > own[-1].end and _shift(ay, 1) not in labels:
                missing = _shift(ay, 1)
            elif own and d < own[0].start and _shift(ay, -1) not in labels:
                missing = _shift(ay, -1)
        beyond = bool(missing and missing > self.last_academic_year)
        if beyond:
            msg = (
                f"{d} is past the last academic year this data publishes ({self.last_academic_year}), "
                "for every authority, whatever councils have published"
            )
        elif d > last:
            msg = f"{self.name} has published term dates only up to {last}"
            if missing:
                msg += f"; dates for {missing} are not available yet"
        elif d < first:
            msg = f"term dates for {self.name} are only held from {first}"
        else:
            msg = f"term dates for {self.name} are not held for {missing or 'this period'}"
        msg += f" ({what or d})."
        return DateNotCovered(self._key, d, list(self.coverage), msg, missing, beyond)

    def _span_at(self, d: date):
        # Terms and breaks never overlap, so the span starting last on or before d decides.
        i = bisect_right(self._starts, d) - 1
        if i >= 0 and d <= self._spans[i][1]:
            return self._spans[i][2]
        return None

    def _check(self, day: DayLike) -> tuple[date, Term | Break]:
        d = as_date(day)
        x = self._span_at(d)
        if x is None:
            raise self._not_covered(d)
        return d, x

    # -- years ----------------------------------------------------------------

    def year(self, day_or_label: DayLike = None) -> Year:
        """The Year for an academic year ("2027-28") or for the academic year (August
        to July) a day falls in. Raises DateNotCovered if it is not held."""
        x = day_or_label
        if isinstance(x, str) and len(x) == 7 and x[4] == "-":
            label, d = x, date(int(x[:4]), 9, 1)
        else:
            d = as_date(x)
            label = _academic_year_of(d)
        if label in self._year_of:
            return self._year_of[label]
        held = ", ".join(self._year_of) or "none"
        raise DateNotCovered(
            self._key,
            d,
            list(self.coverage),
            f"no term dates held for {self.name} in {label} (held: {held}).",
            label,
            label > self.last_academic_year,
        )

    # -- days -------------------------------------------------------------------

    def day(self, day: DayLike = None) -> Day:
        """Whether schools are open on the day, and if not, why. Raises DateNotCovered
        outside `coverage`."""
        d, x = self._check(day)
        if isinstance(x, Break):
            out = Day(d, False, Reason.TERM_BREAK, None, x, None, self._year_of[x.year])
        else:
            closure = self._closure_on.get(d)
            if closure is not None:
                reason = Reason.CLOSURE
            elif d.weekday() >= 5:
                reason = Reason.WEEKEND
            else:
                reason = None
            out = Day(d, reason is None, reason, x, None, closure, self._year_of[x.year])
        if self._phase_calendars:
            per = [(c.phase, c.day(d)) for c in self._phase_calendars]
            if len({(p.open, p.reason) for _, p in per}) > 1:
                shut = next((ph for ph, p in per if not p.open), None)
                out = Day(out.date, out.open, out.reason, out.term, out.break_, out.closure, out.year, shut)
        return out

    def get(self, day: DayLike = None) -> Day | None:
        """Like `day()`, but None outside `coverage` instead of raising."""
        try:
            return self.day(day)
        except DateNotCovered:
            return None

    def is_open(self, day: DayLike = None) -> bool:
        """Whether the authority's schools are open to pupils: a weekday in term that
        is not a closure. Days each school chooses (most INSET days) are not known.
        Raises DateNotCovered outside `coverage`."""
        return self.day(day).open

    def bank_holiday_on(self, day: DayLike = None) -> BankHoliday | None:
        """The bank holiday on that day in this authority's division, or None.

        This answers the bank-holiday question only; whether schools are open is
        `is_open()` (a Scottish council may keep a bank holiday as a school day). Works
        for any date in the data release's bank-holiday table, whether or not term
        dates reach it; raises DateNotCovered outside the table."""
        if self._bank_holidays is None or self.bank_holiday_division is None:
            raise TermDatesError("this calendar has no bank-holiday table")
        return self._bank_holidays.on(day, self.bank_holiday_division)

    def is_bank_holiday(self, day: DayLike = None) -> bool:
        """Whether the day is a bank holiday in this authority's division (independent
        of whether schools are open; see `is_open()`)."""
        return self.bank_holiday_on(day) is not None

    def days(self, start: DayLike, end: DayLike) -> Iterator[Day]:
        """Every day from start to end inclusive, as `Day`s. Raises DateNotCovered on
        reaching a day outside `coverage`."""
        d, stop = as_date(start), as_date(end)
        if d > stop:
            raise ValueError(f"days: start {d} is after end {stop}")
        while d <= stop:
            yield self.day(d)
            d += timedelta(days=1)

    def term_on(self, day: DayLike = None) -> Term | None:
        """The term the day falls in, or None during a break."""
        _, x = self._check(day)
        return x if isinstance(x, Term) else None

    def break_on(self, day: DayLike = None) -> Break | None:
        """The break the day falls in, or None in term."""
        _, x = self._check(day)
        return x if isinstance(x, Break) else None

    def events(self, start: DayLike, end: DayLike) -> list[Term | Break | Closure]:
        """The terms, breaks and closures overlapping start..end, in date order (for
        calendar feeds). Only what is held: no error for days outside `coverage`."""
        a, b = as_date(start), as_date(end)
        spans = [x for _, _, x in self._spans if x.start <= b and a <= x.end]
        days = [c for c in self.closures if a <= c.date <= b]
        return sorted(
            spans + days,
            key=lambda x: (x.start if not isinstance(x, Closure) else x.date, isinstance(x, Closure)),
        )

    def next_break(self, day: DayLike = None) -> Break:
        """The first break starting after the day (from inside a break, the following
        one). Raises DateNotCovered if the data does not reach it."""
        d, _ = self._check(day)
        span_end = next(b for a, b in self.coverage if a <= d <= b)
        for br in self.breaks:
            if d < br.start <= span_end:
                return br
        raise self._not_covered(span_end + timedelta(days=1), f"no break is known after {d}")

    def days_until_next_break(self, day: DayLike = None) -> int:
        """0 inside a break; otherwise the days from the day to `next_break(day)`."""
        d, x = self._check(day)
        if isinstance(x, Break):
            return 0
        return (self.next_break(d).start - d).days

    def next_open_day(self, day: DayLike = None) -> date:
        """The first day after the day on which schools are open."""
        d, _ = self._check(day)
        start = d
        while True:
            d += timedelta(days=1)
            got = self.get(d)
            if got is None:
                raise self._not_covered(d, f"no open day is known after {start}")
            if got.open:
                return d
