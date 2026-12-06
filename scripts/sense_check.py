"""Sense-check the term dates: are they *realistic*, not just well-formed?

scripts/build.py checks structure (dates parse, terms do not overlap...). This checks
plausibility against how UK school years actually work, per country:

  - pupil days per year (England/Wales 195, Scotland 190, NI ~190-200);
  - when the year starts and ends;
  - lengths of terms, half terms, Christmas, Easter and summer;
  - terms that start or end at a weekend; breaks published as starting on a
    Friday (often an inconsistency in the source); closures on weekends;
  - outliers: an authority whose first or last day is far from its region's norm.

ERROR means "almost certainly wrong" and fails the run; WARNING means "unusual,
look at it". Thresholds live in RULES below so they are easy to tune.

Usage: python scripts/sense_check.py [--report FILE] [--only ID ...] [--strict]
--strict  treat warnings as errors.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

sys.path.insert(0, str(ROOT / "scripts"))

from resolve import infer_kind, resolve  # noqa: E402

from uk_school_term_dates import (  # noqa: E402
    Authority,
    BreakKind,
    Calendar,
    Country,
    Dataset,
    load,
)

# (warn_low, warn_high, error_low, error_high) unless noted. Day counts are calendar
# days for breaks (weekends included, as the library defines them) and pupil days
# for the year.
RULES: dict[Country, dict[str, tuple]] = {
    Country.ENGLAND: {
        "pupil_days": (188, 197, 175, 205),
        "first_day": ((8, 24), (9, 8), (8, 1), (9, 15)),
        "last_day": ((7, 14), (7, 28), (7, 1), (8, 5)),
        "summer": (35, 51, 28, 63),
        "christmas": (12, 20, 9, 24),
        "easter": (14, 23, 9, 25),
        "half_term": (9, 16, 3, 18),
    },
    Country.WALES: {
        "pupil_days": (188, 197, 175, 205),
        "first_day": ((8, 26), (9, 8), (8, 1), (9, 15)),
        "last_day": ((7, 14), (7, 28), (7, 1), (8, 5)),
        "summer": (35, 51, 28, 63),
        "christmas": (12, 20, 9, 24),
        "easter": (14, 23, 9, 25),
        "half_term": (9, 16, 3, 18),
    },
    Country.SCOTLAND: {
        "pupil_days": (184, 192, 175, 200),
        "first_day": ((8, 10), (8, 28), (8, 1), (9, 8)),
        "last_day": ((6, 22), (7, 6), (6, 10), (7, 15)),
        "summer": (42, 56, 35, 63),
        "christmas": (12, 20, 9, 24),
        "easter": (11, 23, 7, 25),
        "half_term": (2, 18, 1, 21),  # February break, or October week (islands: two weeks)
    },
    Country.NORTHERN_IRELAND: {
        "pupil_days": (180, 205, 170, 210),
        "first_day": ((8, 28), (9, 3), (8, 15), (9, 10)),
        "last_day": ((6, 27), (7, 2), (6, 20), (7, 10)),
        "summer": (56, 70, 49, 75),
        "christmas": (9, 20, 7, 24),
        "easter": (7, 21, 4, 25),
        "half_term": (2, 11, 1, 14),
    },
}
TERM_BLOCK = (14, 90, 3, 105)  # calendar days in one teaching block (NI summer ~13 weeks)
OUTLIER_DAYS = 8  # first/last day this far from the region's median is worth a look


@dataclass(frozen=True)
class Finding:
    level: str  # ERROR or WARNING
    authority: str
    academic_year: str
    check: str
    message: str


def _band(value: float, band: tuple, what: str) -> tuple[str, str] | None:
    warn_lo, warn_hi, err_lo, err_hi = band
    if value < err_lo or value > err_hi:
        return (
            "ERROR",
            f"{what} = {value} (expected {warn_lo}-{warn_hi}; impossible outside {err_lo}-{err_hi})",
        )
    if value < warn_lo or value > warn_hi:
        return "WARNING", f"{what} = {value} (usual {warn_lo}-{warn_hi})"
    return None


def _date_band(d: date, band: tuple, what: str) -> tuple[str, str] | None:
    def on(md: tuple[int, int]) -> date:
        # Month-day in the same academic year as d.
        return date(d.year, *md)

    warn_lo, warn_hi, err_lo, err_hi = (on(x) for x in band)
    if d < err_lo or d > err_hi:
        return "ERROR", f"{what} {d:%a %d %b %Y} is implausible (usual {warn_lo:%d %b}-{warn_hi:%d %b})"
    if d < warn_lo or d > warn_hi:
        return "WARNING", f"{what} {d:%a %d %b %Y} is unusual (usual {warn_lo:%d %b}-{warn_hi:%d %b})"
    return None


def _kind_mismatch(h, country: Country) -> str | None:
    """A warning if a *published* break's kind disagrees with the kind its timing
    implies; None when they agree, when the break was named at build time, or when
    either side is OTHER (timing cannot tell, or the source would not say)."""
    if h.inferred or h.kind is BreakKind.OTHER:
        return None
    by_timing = BreakKind(infer_kind(h.start, h.end, country.value)[0])
    if by_timing is BreakKind.OTHER or by_timing is h.kind:
        return None
    return f"{h.name} {h.start}..{h.end} is filed as {h.kind.value}, but its timing says {by_timing.value}"


def check_calendar(cal: Calendar, label: str, data: Dataset) -> tuple[list[Finding], dict]:
    """All checks for one authority (one phase). Returns findings and, per academic
    year, the first and last pupil day (for the regional outlier check)."""
    out: list[Finding] = []
    auth = Authority(cal.authority)
    country = auth.country
    rules = RULES[country]
    edges: dict[str, tuple[date, date]] = {}

    def add(level: str, ay: str, check: str, msg: str) -> None:
        out.append(Finding(level, label, ay, check, msg))

    by_year: dict[str, list] = defaultdict(list)
    for t in cal.terms:
        by_year[t.year].append(t)

    for ay, terms in sorted(by_year.items()):
        terms.sort(key=lambda t: t.start)
        first, last = terms[0].start, terms[-1].end
        edges[ay] = (first, last)
        for hit in (
            _date_band(first, rules["first_day"], "first day of the year"),
            _date_band(last, rules["last_day"], "last day of the year"),
        ):
            if hit:
                add(hit[0], ay, "year edges", hit[1])
        for t in terms:
            if t.start.weekday() >= 5:
                add("ERROR", ay, "term weekday", f"{t.name} starts on a {t.start:%A} ({t.start})")
            if t.end.weekday() >= 5:
                add("ERROR", ay, "term weekday", f"{t.name} ends on a {t.end:%A} ({t.end})")
            hit = _band((t.end - t.start).days + 1, TERM_BLOCK, f"{t.name} length in days")
            if hit:
                add(hit[0], ay, "term length", hit[1])

        # Pupil days, when the whole year is answerable.
        if cal.covers(first) and cal.covers(last):
            days = sum(1 for d in cal.days(first, last) if d.open)
            hit = _band(days, rules["pupil_days"], "pupil days")
            if hit:
                add(hit[0], ay, "pupil days", hit[1])

        # Breaks that belong to this academic year.
        for h in cal.breaks:
            if h.year != ay:
                continue
            # The published kind should agree with when the break falls (edge case #4):
            # a label like "half-term holiday" on a Christmas break is a filing mistake.
            hit = _kind_mismatch(h, country)
            if hit:
                add("WARNING", ay, "break kind", hit)
            if h.kind is BreakKind.SUMMER:
                continue  # checked across years below
            key = h.kind.value if h.kind.value in rules else None
            if key:
                hit = _band(h.days, rules[key], f"{h.name} ({h.kind.value}) length in days")
                if hit:
                    add(hit[0], ay, "break length", hit[1])
            if h.kind is BreakKind.CHRISTMAS and not (
                date(h.start.year, 12, 25) in h and date(h.start.year + 1, 1, 1) in h
            ):
                add("ERROR", ay, "christmas", f"{h.name} {h.start}..{h.end} misses 25 Dec or 1 Jan")
            if h.kind is BreakKind.EASTER and not (3, 10) <= (h.start.month, h.start.day) <= (4, 25):
                add("WARNING", ay, "easter", f"{h.name} starts {h.start}, far from Easter")
            # A half term published as starting on a Friday that is not a bank holiday
            # usually means an inconsistent source in England and Wales (Southend 2027-28). Easter from
            # Good Friday and Scottish February breaks from a Friday are normal.
            if (
                h.kind is BreakKind.HALF_TERM
                and country in (Country.ENGLAND, Country.WALES)
                and h.published_start
                and h.published_start.weekday() == 4
                and not data.bank_holidays.is_bank_holiday(h.published_start, auth.bank_holiday_division)
            ):
                add(
                    "WARNING",
                    ay,
                    "published break start",
                    f"{h.name} is published as starting on Friday {h.published_start}; "
                    "half terms usually start on a Monday (check the source)",
                )

        for c in cal.closures:
            if c.year == ay and c.date.weekday() >= 5:
                add("WARNING", ay, "closure weekday", f"closure {c.name!r} falls on a {c.date:%A} ({c.date})")

    # Summer: from the last day of one year to the first day of the next, when both held.
    years = sorted(edges)
    for a, b in zip(years, years[1:], strict=False):
        if int(b[:4]) != int(a[:4]) + 1:
            continue
        gap = (edges[b][0] - edges[a][1]).days - 1
        hit = _band(gap, rules["summer"], "summer break length in days")
        if hit:
            add(hit[0], a, "summer", hit[1])
    return out, edges


def check_outliers(edges_by_auth: dict[str, tuple[Authority, dict]]) -> list[Finding]:
    """Compare each authority's first/last day with the median of its region (England)
    or country, per academic year."""
    groups: dict[tuple[str, str], list[tuple[str, date, date]]] = defaultdict(list)
    register = {
        r["id"]: r
        for p in (ROOT / "data/authorities").glob("*.json")
        for r in json.loads(p.read_text(encoding="utf-8"))
    }
    for label, (auth, edges) in edges_by_auth.items():
        region = register.get(auth.value, {}).get("region") or auth.country.value
        for ay, (first, last) in edges.items():
            groups[(region, ay)].append((label, first, last))
    out = []
    for (region, ay), rows in groups.items():
        if len(rows) < 4:
            continue
        mid_first = statistics.median_low(r[1] for r in rows)
        mid_last = statistics.median_low(r[2] for r in rows)
        for label, first, last in rows:
            if abs((first - mid_first).days) > OUTLIER_DAYS:
                out.append(
                    Finding(
                        "WARNING",
                        label,
                        ay,
                        "regional outlier",
                        f"starts {first}, {region} usually {mid_first}",
                    )
                )
            if abs((last - mid_last).days) > OUTLIER_DAYS:
                out.append(
                    Finding(
                        "WARNING", label, ay, "regional outlier", f"ends {last}, {region} usually {mid_last}"
                    )
                )
    return out


def source_dataset() -> Dataset:
    """The data as it stands in data/ (before build.py packages it), resolved as the
    build does and read through the library's public route."""
    import build

    records = [build.published_record(r) for r in build.load()]
    policy, errors = build.load_policy()
    if errors:
        raise SystemExit("\n".join(errors))
    raw = build.within_window(build.load_term_dates(), policy["last_academic_year"])
    feed = json.loads(build.BANK_HOLIDAYS.read_text(encoding="utf-8"))
    header = {
        "version": "source",
        "schema_version": 1,
        "last_academic_year": policy["last_academic_year"],
        "licence": build.DATA_LICENCE,
        "attribution": build.DATA_ATTRIBUTION,
    }
    return load(resolve(records, raw, policy, feed, header=header))


def run(only: list[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    edges_by_auth: dict[str, tuple[Authority, dict]] = {}
    data = source_dataset()
    for key in sorted(data.ids):
        if (only and key not in only) or not data.has_term_dates(key):
            continue
        auth = Authority(key)
        if auth.parent is not None and not any(y.inherited_from is None for y in data.calendar(key).years):
            continue  # an area holding only its parent's years adds nothing to check
        base = data.calendar(key)
        for phase in base.phases or (None,):
            cal = data.calendar(key, phase)
            label = auth.value if phase is None else f"{auth.value}[{phase.value}]"
            got, edges = check_calendar(cal, label, data)
            findings += got
            edges_by_auth[label] = (auth, edges)
    findings += check_outliers(edges_by_auth)
    return sorted(findings, key=lambda f: (f.level != "ERROR", f.authority, f.academic_year, f.check))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()

    findings = run(args.only)
    errors = [f for f in findings if f.level == "ERROR"]
    warnings = [f for f in findings if f.level == "WARNING"]
    lines = [
        "# Sense check",
        "",
        f"{len(errors)} errors, {len(warnings)} warnings.",
        "",
        "| Level | Authority | Year | Check | Detail |",
        "| --- | --- | --- | --- | --- |",
    ]
    lines += [
        f"| {f.level} | {f.authority} | {f.academic_year} | {f.check} | {f.message} |" for f in findings
    ]
    report = "\n".join(lines) + "\n"
    if args.report:
        args.report.write_text(report, encoding="utf-8")
    for f in findings:
        print(f"{f.level:7} {f.authority:42} {f.academic_year}  {f.check}: {f.message}")
    print(f"\n{len(errors)} errors, {len(warnings)} warnings")
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
