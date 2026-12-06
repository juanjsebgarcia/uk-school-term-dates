"""Turn the maintainers' source files into the published, answerable calendar.

The source format (`data/term_dates/<ID>.json`) records what each council publishes.
The published bundle holds the *resolved* calendar, so any reader in any language can
answer "are schools open on D?" with three checks and no rules: D falls in a term, it
is a weekday, and it is not a closure. Everything that takes judgement happens here,
once, at build time:

- breaks: every gap between two held terms, named after the published break it
  contains (or, when the source names none, by its timing, marked `inferred`);
  after the last held term of a year whose successor is not held, an open-ended
  summer break answering to 31 July;
- closures: the council's own, plus (for the countries `policy.json` names) every
  bank holiday falling on a weekday in term, unless listed as an exception;
- calendar areas: the parent's years for every year the area does not list,
  marked `inherited_from`;
- phases: a calendar per phase, plus a combined one (`phase: null`) in which a day is
  a break if any phase is on a break and a closure if any phase is closed.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

#: Raw register `dates_set_by` values are already the published ones.
EVIDENCE_OF_STATUS = {"confirmed": "authority", "provisional": "authority", "corroborated": "schools"}
BROWSER_NOTE = ("Read in a browser", "Verified in a browser")


def easter_sunday(year: int) -> date:
    """Gregorian Easter Sunday (Anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month, day = divmod(h + l_ - 7 * m + 114, 31)
    return date(year, month, day + 1)


def infer_kind(start: date, end: date, country: str) -> tuple[str, str]:
    """Name a gap between two terms that the source did not name. Only the *name* is
    inferred; the dates come from the terms either side."""
    days = {start + timedelta(days=n) for n in range((end - start).days + 1)}
    if any(d.month == 12 and d.day == 25 for d in days):
        return "christmas", "Christmas holiday"
    if any(d.month == 8 for d in days):
        return "summer", "Summer holiday"
    if easter_sunday(start.year) in days or (len(days) >= 7 and start.month in (3, 4)):
        return "easter", "Easter holiday"
    if country == "scotland" and start.month in (9, 10):
        return "half_term", "October holiday"
    if country in ("scotland", "northern_ireland") and start.month == 2:
        return "half_term", "Mid-term break"
    # One week plus weekends is 9 days; a two-week October half term (Surrey, Bromley) is 16.
    if len(days) <= 16 and start.month in (2, 5, 6, 10, 11):
        return "half_term", "Half term"
    return "other", "Break"


def academic_year_of(day: date) -> str:
    start = day.year if day.month >= 8 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def next_year(label: str) -> str:
    start = int(label[:4]) + 1
    return f"{start}-{(start + 1) % 100:02d}"


def _d(s: str) -> date:
    return date.fromisoformat(s)


def merge_spans(spans: Iterable[tuple[date, date]]) -> list[tuple[date, date]]:
    """Merge (start, end) spans that overlap or touch."""
    merged: list[list[date]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1] + timedelta(days=1):
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(a, b) for a, b in merged]


def intersect(a, b) -> list[tuple[date, date]]:
    out = []
    for s1, e1 in a:
        for s2, e2 in b:
            s, e = max(s1, s2), min(e1, e2)
            if s <= e:
                out.append((s, e))
    return sorted(out)


# -- one calendar -------------------------------------------------------------


def phases_in(years: list[dict]) -> list[str]:
    """Phases an authority publishes, base phase first; [] if it has one calendar."""
    found: list[str] = []
    for y in years:
        if y.get("phases"):
            for v in (y["base_phase"], *y["phases"]):
                if v not in found:
                    found.append(v)
    return found


def for_phase(years: list[dict], phase: str | None) -> list[dict]:
    """The years as seen by one phase: its overrides where it has them, else the base."""
    out = []
    for y in years:
        over = (y.get("phases") or {}).get(phase) if phase else None
        if over:
            y = {**y, **{k: v for k, v in over.items() if k in ("terms", "breaks", "closures")}}
        out.append(y)
    return out


def _year_meta(y: dict) -> dict:
    notes = y.get("notes", "")
    corr = y.get("corroboration")
    return {
        "label": y["academic_year"],
        "status": "provisional" if y["status"] == "provisional" else "confirmed",
        "evidence": y.get("_evidence") or EVIDENCE_OF_STATUS[y["status"]],
        "source": {
            "url": y["source"]["url"],
            "retrieved": y["source"]["retrieved"],
            "sha256": y["source"].get("sha256"),
            "checked_by_hand": notes.startswith(BROWSER_NOTE),
        },
        "corroboration": (
            None
            if not corr
            else {
                "basis": corr["basis"],
                "agreed": corr["agreed"],
                "schools": [
                    {k: s.get(k) for k in ("name", "type", "url", "retrieved", "urn", "seed_code")}
                    for s in corr["schools"]
                ],
            }
        ),
        "inherited_from": y.get("_inherited_from"),
        "notes": notes,
    }


def _best_published(published: list[dict], start: date, end: date) -> dict | None:
    """The published break that names the gap start..end: the one overlapping it most
    (ties: the longer one), so a one-day "Good Friday holiday" listed beside "Spring
    holiday" does not name the whole Easter break."""

    def overlap(p: dict) -> int:
        return (min(end, p["_end"]) - max(start, p["_start"])).days + 1

    hits = [p for p in published if p["_start"] <= end and start <= p["_end"]]
    if not hits:
        return None
    return max(hits, key=lambda p: (overlap(p), (p["_end"] - p["_start"]).days))


def _break(name: str, kind: str, start: date, end: date, published: dict | None) -> dict:
    return {
        "name": name,
        "kind": kind,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "published_start": published["start"] if published else None,
        "published_end": published["end"] if published else None,
        "inferred": published is None,
    }


def resolve_calendar(
    years: list[dict],
    country: str,
    bank_days: dict[str, str],
    close_on_bank_holidays: bool,
    open_exceptions: set[str],
    bank_coverage: tuple[date, date],
) -> list[dict]:
    """One phase (or the only calendar) of one authority: resolved years."""
    years = sorted(years, key=lambda y: y["academic_year"])
    held = {y["academic_year"] for y in years}
    terms = sorted(
        ((_d(t["start"]), _d(t["end"]), t["name"], y["academic_year"]) for y in years for t in y["terms"]),
    )
    published = [
        {**b, "_start": _d(b["start"]), "_end": _d(b["end"]), "_year": y["academic_year"]}
        for y in years
        for b in y.get("breaks", [])
    ]
    out = {y["academic_year"]: {**_year_meta(y), "terms": [], "breaks": [], "closures": []} for y in years}
    for s, e, name, ay in terms:
        out[ay]["terms"].append({"name": name, "start": s.isoformat(), "end": e.isoformat()})

    # Breaks between consecutive held terms (never across a year we do not hold).
    for (_, pe, _, pay), (ns, _, _, nay) in zip(terms, terms[1:], strict=False):
        if nay not in (pay, next_year(pay)):
            continue
        start, end = pe + timedelta(days=1), ns - timedelta(days=1)
        if start > end:
            continue
        match = _best_published(published, start, end)
        if match:
            out[pay]["breaks"].append(_break(match["name"], match["kind"], start, end, match))
        else:
            kind, name = infer_kind(start, end, country)
            out[pay]["breaks"].append(_break(name, kind, start, end, None))

    # After the last term of a year whose successor we do not hold: the summer break,
    # open-ended to 31 July (or the published summer's end, if later).
    for ay in held:
        if next_year(ay) in held:
            continue
        last = max(e for _, e, _, y in terms if y == ay)
        if last.month not in (6, 7):
            continue  # not a summer term ending: say nothing past it
        start = last + timedelta(days=1)
        july = date(int(ay[:4]) + 1, 7, 31)
        summer = next(
            (p for p in published if p["_year"] == ay and p["kind"] == "summer" and p["_end"] >= start),
            None,
        )
        end = max(july, summer["_end"]) if summer else july
        if start <= end:
            name = summer["name"] if summer else "Summer holiday"
            out[ay]["breaks"].append(_break(name, "summer", start, end, summer))

    # Closures: the council's own inside a term, plus bank holidays where the rule applies.
    for y in years:
        ay = y["academic_year"]
        spans = [(s, e) for s, e, _, a in terms if a == ay]

        def inside(d: date, spans: list = spans) -> bool:
            return any(s <= d <= e for s, e in spans)

        closures = {c["date"]: dict(c) for c in y.get("closures", []) if inside(_d(c["date"]))}
        if close_on_bank_holidays:
            first, last = spans[0][0], spans[-1][1]
            if not (bank_coverage[0] <= first and last <= bank_coverage[1]):
                raise ValueError(f"{ay}: bank holidays are not published for the whole year")
            for d, name in bank_days.items():
                day = _d(d)
                if day.weekday() < 5 and inside(day) and d not in closures and d not in open_exceptions:
                    closures[d] = {"date": d, "name": name, "kind": "bank_holiday"}
        out[ay]["closures"] = [
            {"date": c["date"], "kind": c["kind"], "name": c.get("name", "")}
            for c in sorted(closures.values(), key=lambda c: c["date"])
        ]
    for y in out.values():
        y["breaks"].sort(key=lambda b: b["start"])
    return [out[k] for k in sorted(out)]


def coverage(years: list[dict]) -> list[tuple[date, date]]:
    return merge_spans((_d(x["start"]), _d(x["end"])) for y in years for x in (*y["terms"], *y["breaks"]))


def combine(phase_years: list[list[dict]]) -> list[dict]:
    """The combined calendar of several phases ("could a child here be off?"): in a
    term only where every phase is; a break wherever any phase is on one; closed on
    any phase's closure. Built from merged spans, so every lookup agrees."""
    base = phase_years[0]
    cov = coverage(base)
    for ys in phase_years[1:]:
        cov = intersect(cov, coverage(ys))
    term_spans = [(_d(t["start"]), _d(t["end"])) for y in base for t in y["terms"]]
    for ys in phase_years[1:]:
        term_spans = intersect(term_spans, [(_d(t["start"]), _d(t["end"])) for y in ys for t in y["terms"]])
    base_terms = [(_d(t["start"]), _d(t["end"]), t["name"], y["label"]) for y in base for t in y["terms"]]
    every_break = [
        (_d(b["start"]), _d(b["end"]), b, y["label"]) for ys in phase_years for y in ys for b in y["breaks"]
    ]
    every_closure = {}
    for ys in phase_years:
        for y in ys:
            for c in y["closures"]:
                every_closure.setdefault(c["date"], c)
    out = {
        y["label"]: {**{k: v for k, v in y.items()}, "terms": [], "breaks": [], "closures": []} for y in base
    }
    for s, e in term_spans:
        _, _, name, ay = next(t for t in base_terms if t[0] <= s <= t[1])
        out[ay]["terms"].append({"name": name, "start": s.isoformat(), "end": e.isoformat()})
        for d, c in every_closure.items():
            if s <= _d(d) <= e:
                out[ay]["closures"].append(c)
    for s, e in intersect(merge_spans((b[0], b[1]) for b in every_break), cov):
        hits = [b for b in every_break if b[0] <= e and s <= b[1]]
        best = max(hits, key=lambda b: ((min(e, b[1]) - max(s, b[0])).days, (b[1] - b[0]).days))
        b = best[2]
        out[best[3]]["breaks"].append({**b, "start": s.isoformat(), "end": e.isoformat()})
    for y in out.values():
        y["terms"].sort(key=lambda t: t["start"])
        y["breaks"].sort(key=lambda b: b["start"])
        y["closures"].sort(key=lambda c: c["date"])
    return [out[k] for k in sorted(out)]


# -- the bundle ---------------------------------------------------------------

DIVISION = {
    "england": "england-and-wales",
    "wales": "england-and-wales",
    "scotland": "scotland",
    "northern_ireland": "northern-ireland",
}


def bank_holiday_table(feed: dict) -> dict:
    """GOV.UK's feed -> {division: [{date, name}]} and whole-year coverage."""
    table = {
        division: [
            {"date": e["date"], "name": e["title"]} for e in sorted(body["events"], key=lambda e: e["date"])
        ]
        for division, body in sorted(feed.items())
    }
    years = [int(e["date"][:4]) for events in table.values() for e in events]
    return {"first_year": min(years), "last_year": max(years), "divisions": table}


def resolve_authority(
    record: dict, raw: dict[str, list[dict]], policy: dict, bank: dict, children: list[str]
) -> dict:
    aid, country = record["id"], record["country"]
    own = list(raw.get(aid) or [])
    parent = record.get("parent")
    if parent:
        mine = {y["academic_year"] for y in own}
        own += [
            {**y, "_inherited_from": parent} for y in raw.get(parent) or [] if y["academic_year"] not in mine
        ]
    if record.get("dates_set_by") == "sole_school":
        own = [{**y, "_evidence": "sole_school"} for y in own]
    division = DIVISION[country]
    bank_days = {e["date"]: e["name"] for e in bank["divisions"][division]}
    bank_cov = (date(bank["first_year"], 1, 1), date(bank["last_year"], 12, 31))
    rule = policy["bank_holiday_closures"][country]
    exceptions = set(policy.get("bank_holidays_open", {}).get(aid, {}))
    calendars = []
    if own:
        phases = phases_in(own)
        args = (country, bank_days, rule, exceptions, bank_cov)
        if phases:
            per = [resolve_calendar(for_phase(own, p), *args) for p in phases]
            calendars.append({"phase": None, "years": combine(per)})
            calendars += [{"phase": p, "years": ys} for p, ys in zip(phases, per, strict=True)]
        else:
            calendars.append({"phase": None, "years": resolve_calendar(own, *args)})
    ss = record.get("sole_school")
    return {
        "id": aid,
        "name": record["name"],
        "place_name": record["place_name"],
        "country": country,
        "region": record.get("region"),
        "gss_code": record.get("gss_code"),
        "authority_type": record["authority_type"],
        "parent": parent,
        "calendar_areas": sorted(children),
        "dates_set_by": record["dates_set_by"],
        "sole_school": None if not ss else {"name": ss["name"], "urn": ss.get("urn"), "url": ss["url"]},
        "abolished_on": record.get("abolished_on"),
        "successors": list(record.get("successors") or []),
        "planned_successors": list(record.get("planned_successors") or []),
        "school_discretion_days": record.get("school_discretion_days"),
        "scope": record.get("scope"),
        "calendars": calendars,
    }


def resolve(
    records: list[dict], raw: dict[str, list[dict]], policy: dict, feed: dict, *, header: dict
) -> dict:
    """The published bundle. `raw` must already be limited to the window."""
    bank = bank_holiday_table(feed)
    children: dict[str, list[str]] = {}
    for r in records:
        if r.get("parent"):
            children.setdefault(r["parent"], []).append(r["id"])
    return {
        **header,
        "authorities": [
            resolve_authority(r, raw, policy, bank, children.get(r["id"], []))
            for r in sorted(records, key=lambda r: r["id"])
        ],
        "bank_holidays": bank,
    }
