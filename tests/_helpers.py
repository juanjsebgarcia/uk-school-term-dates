"""Shared builders for synthetic calendars, and a loader for the scripts/ modules."""

from __future__ import annotations

import copy
import importlib.util
import sys
from pathlib import Path

from uk_school_term_dates import Authority

ROOT = Path(__file__).resolve().parent.parent

ENGLISH = Authority.ENGLAND_SURREY
SCOTTISH = Authority.SCOTLAND_FIFE
WELSH = Authority.WALES_CARDIFF
NI = Authority.NORTHERN_IRELAND_EDUCATION_AUTHORITY


def load_script(name: str):
    """Import scripts/<name>.py as a module (cached, so module-level work runs once)."""
    key = f"_script_{name}"
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, ROOT / "scripts" / f"{name}.py")
        module = importlib.util.module_from_spec(spec)
        sys.modules[key] = module
        spec.loader.exec_module(module)
    return sys.modules[key]


def make_year(
    academic_year: str,
    terms: list[tuple[str, str, str]],
    breaks: list[tuple[str, str, str, str]] = (),
    closures: list[tuple[str, str, str]] = (),
    **extra,
) -> dict:
    """One academic year in the source format. terms: (name, start, end); breaks:
    (name, kind, start, end); closures: (date, name, kind)."""
    y = {
        "academic_year": academic_year,
        "status": "confirmed",
        "terms": [{"name": n, "start": s, "end": e} for n, s, e in terms],
        "breaks": [{"name": n, "kind": k, "start": s, "end": e} for n, k, s, e in breaks],
        "source": {"url": "https://example.gov.uk/term-dates", "retrieved": "2026-12-05"},
    }
    if closures:
        y["closures"] = [{"date": d, "name": n, "kind": k} for d, n, k in closures]
    y.update(extra)
    return y


# An English year, Surrey-like. Weekdays: 2026-09-03 Thu, 2026-10-23 Fri, 2027-03-26 Fri
# (Good Friday, in term), 2027-05-03 Mon (Early May bank holiday), 2027-07-21 Wed.
YEAR = make_year(
    "2026-27",
    terms=[
        ("Autumn 1", "2026-09-03", "2026-10-23"),
        ("Autumn 2", "2026-11-02", "2026-12-18"),
        ("Spring 1", "2027-01-04", "2027-02-12"),
        ("Spring 2", "2027-02-22", "2027-03-26"),
        ("Summer 1", "2027-04-12", "2027-05-28"),
        ("Summer 2", "2027-06-07", "2027-07-21"),
    ],
    breaks=[
        ("Autumn half term", "half_term", "2026-10-26", "2026-10-30"),
        ("Christmas", "christmas", "2026-12-21", "2027-01-01"),
        ("Spring half term", "half_term", "2027-02-15", "2027-02-19"),
        ("Easter", "easter", "2027-03-29", "2027-04-09"),
        ("Summer half term", "half_term", "2027-05-31", "2027-06-04"),
        ("Summer", "summer", "2027-07-22", "2027-08-31"),
    ],
    closures=[("2027-02-01", "Extra day", "other")],
)


def shifted(year: dict, years: int) -> dict:
    """The year moved forward by whole calendar years (same day of the month)."""
    y = copy.deepcopy(year)
    a = int(y["academic_year"][:4]) + years
    y["academic_year"] = f"{a}-{(a + 1) % 100:02d}"

    def move(s: str) -> str:
        return f"{int(s[:4]) + years}{s[4:]}"

    for item in y["terms"] + y["breaks"]:
        item["start"], item["end"] = move(item["start"]), move(item["end"])
    for c in y.get("closures", []):
        c["date"] = move(c["date"])
    return y


def with_primary_phase(year: dict = YEAR) -> dict:
    """Stockport-style: secondary is the base; primaries get a two-week Whit break and
    finish a week later (to 28 July, with no published summer)."""
    y = copy.deepcopy(year)
    y["base_phase"] = "secondary"
    terms = copy.deepcopy(year["terms"])
    terms[-1] = {"name": "Summer 2", "start": "2027-06-14", "end": "2027-07-28"}
    hol = [h for h in copy.deepcopy(year["breaks"]) if h["kind"] != "summer"]
    hol[-1] = {"name": "Whit holiday", "kind": "half_term", "start": "2027-05-31", "end": "2027-06-11"}
    y["phases"] = {"primary": {"terms": terms, "breaks": hol}}
    return y


def dataset(
    term_dates: dict,
    *,
    register: dict | None = None,
    policy: dict | None = None,
    last_academic_year: str = "2028-29",
):
    """A Dataset resolved the way the build resolves it, from the real register (with
    `register` overrides: {id: {field: value}}), the real bank holidays, and the given
    source-format years ({id: [year, ...]}). Every other authority has no dates."""
    import json

    from uk_school_term_dates import load

    build = load_script("build")
    resolve = load_script("resolve")
    records = [build.published_record(r) for r in build.load()]
    for r in records:
        r.update((register or {}).get(r["id"], {}))
    pol = json.loads((ROOT / "data/policy.json").read_text(encoding="utf-8"))
    pol.update(policy or {})
    feed = json.loads((ROOT / "data/bank_holidays.json").read_text(encoding="utf-8"))
    header = {
        "version": "2026.12.0",
        "schema_version": 1,
        "last_academic_year": last_academic_year,
        "licence": "CC-BY-4.0",
        "attribution": "test",
    }
    raw = build.within_window(term_dates, last_academic_year)
    return load(resolve.resolve(records, raw, pol, feed, header=header))
