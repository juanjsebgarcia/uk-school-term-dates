"""Validate the data and build every generated file from it.

Reads data/authorities/*.json, data/term_dates/*.json, data/policy.json and the
bank-holiday snapshot data/bank_holidays.json, and writes:
  src/uk_school_term_dates/authorities.py   the Authority enum, Country enum and the sets
  src/uk_school_term_dates/phases.py        the Phase enum, from data/phases.json
  schema/term-dates.schema.json             its phase enums, from data/phases.json
  public/uk-school-term-dates.json          the resolved bundle for any language
                                            (scripts/resolve.py), also shipped in the package

Usage: python scripts/build.py [--check | --validate-only]
--check  fail if the generated files are out of date instead of writing them (for CI).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from resolve import resolve  # noqa: E402

# UKSTD_ROOT lets CI run a read-only copy of this script against the checkout.
ROOT = Path(os.environ.get("UKSTD_ROOT") or Path(__file__).resolve().parent.parent)
REGISTER = ROOT / "data/authorities"
ENUM_OUT = ROOT / "src/uk_school_term_dates/authorities.py"
PHASES_IN = ROOT / "data/phases.json"
PHASES_OUT = ROOT / "src/uk_school_term_dates/phases.py"
SCHEMA_PATH = ROOT / "schema/term-dates.schema.json"
TERM_DATES = ROOT / "data/term_dates"
POLICY = ROOT / "data/policy.json"
# The data's licence and required attribution (kept equal to the library's
# uk_school_term_dates.licence by a test).
DATA_LICENCE = "CC-BY-4.0"
DATA_ATTRIBUTION = (
    "Data: uk-school-term-dates by Juan Garcia Alvite, CC BY 4.0, "
    "https://github.com/juanjsebgarcia/uk-school-term-dates. Contains public sector "
    "information licensed under the Open Government Licence v3.0."
)
BANK_HOLIDAYS = ROOT / "data/bank_holidays.json"
BUNDLE_OUT = ROOT / "public/uk-school-term-dates.json"
PACKAGED_BUNDLE = ROOT / "src/uk_school_term_dates/data/uk-school-term-dates.json"
BUNDLE_SCHEMA = ROOT / "schema/bundle.schema.json"
SCHEMA_VERSION = 1
FEED_DIVISION = {
    "england": "england-and-wales",
    "wales": "england-and-wales",
    "scotland": "scotland",
    "northern_ireland": "northern-ireland",
}
BANK_HOLIDAY_DATES = {
    k: {e["date"] for e in v["events"]}
    for k, v in json.loads(BANK_HOLIDAYS.read_text(encoding="utf-8")).items()
}
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
VERSION_RE = re.compile(r"^20\d{2}\.(1[0-2]|[1-9])\.(0|[1-9]\d*)$")
BREAK_KINDS = {"half_term", "christmas", "easter", "summer", "other"}
YEAR_STATUS = {"confirmed", "provisional", "corroborated"}
CLOSURE_KINDS = {"bank_holiday", "in_service", "local_holiday", "other"}
# Calendar phases: one source of truth, data/phases.json. The Phase enum (plus
# ANY), this set and the schema's phase enums are all generated from it.
PHASE_RECORDS: list[dict] = json.loads(PHASES_IN.read_text(encoding="utf-8"))
PHASES = {v["value"] for v in PHASE_RECORDS}
PHASE_ID_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")

COUNTRIES = {
    "england": "ENGLAND",
    "scotland": "SCOTLAND",
    "wales": "WALES",
    "northern_ireland": "NORTHERN_IRELAND",
}
DIVISION = {
    "england": "ENGLAND_AND_WALES",
    "wales": "ENGLAND_AND_WALES",
    "scotland": "SCOTLAND",
    "northern_ireland": "NORTHERN_IRELAND",
}
REQUIRED = ("id", "country", "name", "place_name", "authority_type", "dates_set_by", "scope", "sources")
SOURCE_REQUIRED = ("url", "publisher", "origin", "format", "academic_years", "checked", "fetch")
DATES_SET_BY = {"authority", "authority_recommended", "sole_school", "nobody"}
ORIGINS = {"authority", "other_official"}
FORMATS = {"html", "pdf", "docx", "xlsx", "csv", "json", "ics"}
FETCH = {"ok", "js", "blocked", "redirect"}
# Aggregators and other unofficial hosts that must never appear as a source.
BANNED_HOSTS = (
    "termdates.co.uk",
    "schoolholidays.co.uk",
    "schoolholidayseurope.eu",
    "schoolguide.co.uk",
    "savemyexams.com",
    "netmums.com",
    "mumsnet.com",
    "wikipedia.org",
    "apify.com",
    "holidayextras.com",
    "eparenting.co.uk",
    "housemait",
    "publicholidays",
)
ID_RE = re.compile(r"^(ENGLAND|SCOTLAND|WALES|NORTHERN_IRELAND)(_[A-Z0-9]+)+$")
YEAR_RE = re.compile(r"^\d{4}-\d{2}$")


def load() -> list[dict]:
    records = []
    for path in sorted(REGISTER.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise SystemExit(f"{path.name}: expected a JSON array")
        for record in data:
            record["_file"] = path.name
            records.append(record)
    return records


def validate(records: list[dict]) -> list[str]:
    errors: list[str] = []
    seen: dict[str, str] = {}
    for r in records:
        where = f"{r['_file']}:{r.get('id', '?')}"
        for key in REQUIRED:
            if key not in r:
                errors.append(f"{where}: missing {key}")
        rid, country = r.get("id", ""), r.get("country", "")
        if not ID_RE.match(rid):
            errors.append(f"{where}: id does not match {ID_RE.pattern}")
        if country not in COUNTRIES:
            errors.append(f"{where}: unknown country {country!r}")
        elif not rid.startswith(COUNTRIES[country] + "_"):
            errors.append(f"{where}: id prefix does not match country {country}")
        if rid in seen:
            errors.append(f"{where}: duplicate id (also in {seen[rid]})")
        seen[rid] = r["_file"]
        sdd = r.get("school_discretion_days")
        if sdd is not None and (isinstance(sdd, bool) or not isinstance(sdd, int) or sdd < 0):
            errors.append(f"{where}: school_discretion_days must be a non-negative integer or null")
        if r.get("dates_set_by") not in DATES_SET_BY:
            errors.append(f"{where}: dates_set_by must be one of {sorted(DATES_SET_BY)}")
        sole = r.get("sole_school")
        if r.get("dates_set_by") == "sole_school":
            if not isinstance(sole, dict):
                errors.append(f"{where}: dates_set_by sole_school needs a sole_school record")
            else:
                extra = sorted(set(sole) - {"name", "urn", "url"})
                if extra:
                    errors.append(f"{where}: sole_school has unknown keys {extra}")
                if not isinstance(sole.get("name"), str) or not sole.get("name", "").strip():
                    errors.append(f"{where}: sole_school.name is required")
                urn = sole.get("urn")
                if urn is not None and (isinstance(urn, bool) or not isinstance(urn, int) or urn <= 0):
                    errors.append(f"{where}: sole_school.urn must be a positive integer or null")
                u = urlparse(sole.get("url") or "")
                if u.scheme not in ("http", "https") or not u.hostname:
                    errors.append(f"{where}: sole_school.url must be an http(s) URL")
        elif sole is not None:
            errors.append(f"{where}: sole_school is only allowed with dates_set_by sole_school")
        if "abolished_on" in r:
            try:
                _iso(r["abolished_on"])
            except ValueError:
                errors.append(f"{where}: abolished must be YYYY-MM-DD")
        succ, planned = r.get("successors", []), r.get("planned_successors", [])
        if not isinstance(succ, list) or not all(isinstance(x, str) for x in succ):
            errors.append(f"{where}: successors must be a list of authority ids")
        if not isinstance(planned, list) or not all(isinstance(x, str) and x.strip() for x in planned):
            errors.append(f"{where}: planned_successors must be a list of names")
        if (succ or planned) and "abolished_on" not in r:
            errors.append(f"{where}: successors given but no abolished date")
        sources = r.get("sources") or []
        if not sources and r.get("dates_set_by") != "nobody":
            errors.append(f"{where}: no sources")
        for i, s in enumerate(sources):
            sw = f"{where} source[{i}]"
            for key in SOURCE_REQUIRED:
                if key not in s:
                    errors.append(f"{sw}: missing {key}")
            host = urlparse(s.get("url", "")).hostname or ""
            if urlparse(s.get("url", "")).scheme not in ("http", "https") or not host:
                errors.append(f"{sw}: bad url {s.get('url')!r}")
            if any(b in host for b in BANNED_HOSTS):
                errors.append(f"{sw}: unofficial host {host}")
            if s.get("origin") not in ORIGINS:
                errors.append(f"{sw}: origin {s.get('origin')!r}")
            if s.get("format") not in FORMATS:
                errors.append(f"{sw}: format {s.get('format')!r}")
            if s.get("fetch") not in FETCH:
                errors.append(f"{sw}: fetch {s.get('fetch')!r}")
            for y in s.get("academic_years", []):
                if not YEAR_RE.match(y):
                    errors.append(f"{sw}: academic year {y!r} is not YYYY-YY")
            try:
                date.fromisoformat(s.get("checked") or "")
            except (TypeError, ValueError):
                errors.append(f"{sw}: checked {s.get('checked')!r} is not a date")
    ids = {r.get("id") for r in records}
    by_id = {r.get("id"): r for r in records}
    for r in records:
        where = f"{r['_file']}:{r.get('id')}"
        parent, is_calendar_area = r.get("parent"), r.get("authority_type") == "calendar_area"
        if parent is None:
            if is_calendar_area:
                errors.append(f"{where}: an area needs a parent authority")
            continue
        if not is_calendar_area:
            errors.append(f"{where}: only an area (authority_type 'calendar_area') has a parent")
        p = by_id.get(parent) if isinstance(parent, str) else None
        if p is None:
            errors.append(f"{where}: parent {parent!r} is not in the register")
        elif p.get("parent") is not None or p.get("authority_type") == "calendar_area":
            errors.append(f"{where}: parent {parent!r} is itself an area; areas do not nest")
        elif p.get("country") != r.get("country"):
            errors.append(f"{where}: parent {parent!r} is in another country")
    for r in records:
        for x in r.get("successors", []) if isinstance(r.get("successors", []), list) else []:
            if x not in ids:
                errors.append(
                    f"{r['_file']}:{r.get('id')}: successor {x!r} is not in the register "
                    "(list it under planned_successors until it exists)"
                )
    return errors


def validate_phases(records: list[dict]) -> list[str]:
    """data/phases.json: unique UPPER_SNAKE ids, value == id lowercased, a description,
    and never ANY (always generated, it combines the others)."""
    errors: list[str] = []
    if not isinstance(records, list):
        return ["phases.json: expected a JSON array"]
    seen: set[str] = set()
    for i, v in enumerate(records):
        where = f"phases.json[{i}]"
        if not isinstance(v, dict) or set(v) != {"id", "value", "description"}:
            errors.append(f"{where}: needs exactly the keys id, value, description")
            continue
        vid, value, desc = v["id"], v["value"], v["description"]
        if not isinstance(vid, str) or not PHASE_ID_RE.match(vid):
            errors.append(f"{where}: id {vid!r} must be UPPER_SNAKE")
        elif vid == "ANY":
            errors.append(f"{where}: ANY is built in; do not list it")
        if value != (vid.lower() if isinstance(vid, str) else None):
            errors.append(f"{where}: value must be the id in lower case")
        if not isinstance(desc, str) or not desc.strip():
            errors.append(f"{where}: description is required")
        elif '"' in desc or "\\" in desc:
            errors.append(f"{where}: description must not contain double quotes or backslashes")
        if vid in seen:
            errors.append(f"{where}: duplicate id {vid}")
        seen.add(vid)
    return errors


def render_phases(records: list[dict]) -> str:
    out = [
        '"""School phases: primary and secondary calendars where they differ.',
        "",
        "Generated by scripts/build.py from data/phases.json. Do not edit by hand.",
        '"""',
        "",
        "from __future__ import annotations",
        "",
        "from enum import StrEnum",
        "",
        "",
        "class Phase(StrEnum):",
        '    """School phase, for authorities whose primary and secondary schools follow',
        "    different dates (Stockport, Tameside). `Calendar.phases` lists what an",
        "    authority publishes; most publish one calendar for every phase.",
        "",
        "    ANY, the explicit spelling of `phase=None` (the default), combines them: a day",
        "    is a break if it is one for *any* phase, and schools are open only if they are",
        "    open for *every* phase. Asking for a phase of an authority with one calendar",
        "    gives that calendar (its dates apply to every phase). Differences by place are",
        "    not phases: they are calendar areas (see `Authority.is_calendar_area`).",
        '    """',
        "",
        '    ANY = "any"',
        '    """Every phase the authority publishes, combined ("could a child here be off?")."""',
    ]
    for v in records:
        out.append(f'    {v["id"]} = "{v["value"]}"')
        out.append(f'    """{v["description"]}"""')
    out.append("")
    return "\n".join(out)


def render_schema(records: list[dict]) -> str:
    """schema/term-dates.schema.json with its phase enums set from data/phases.json."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    values = [v["value"] for v in records]
    props = schema["$defs"]["year"]["properties"]
    props["base_phase"]["enum"] = values
    props["phases"]["propertyNames"]["enum"] = values
    return json.dumps(schema, indent=2, ensure_ascii=False) + "\n"


ENUM_HEADER = '''"""Every UK body that publishes common state-school term dates.

Generated by scripts/build.py from data/authorities/*.json. Do not edit by hand.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from .bank_holidays import BankHolidayDivision


class Country(StrEnum):
    ENGLAND = "england"
    SCOTLAND = "scotland"
    WALES = "wales"
    NORTHERN_IRELAND = "northern_ireland"


class Region(StrEnum):
    """England's nine ONS regions (`Authority.region`; None outside England)."""

    NORTH_EAST = "North East"
    NORTH_WEST = "North West"
    YORKSHIRE_AND_THE_HUMBER = "Yorkshire and The Humber"
    EAST_MIDLANDS = "East Midlands"
    WEST_MIDLANDS = "West Midlands"
    EAST_OF_ENGLAND = "East of England"
    LONDON = "London"
    SOUTH_EAST = "South East"
    SOUTH_WEST = "South West"


class DatesSetBy(StrEnum):
    """Who sets the term dates published for an authority."""

    AUTHORITY = "authority"
    """The authority sets dates its maintained schools must follow."""
    AUTHORITY_RECOMMENDED = "authority_recommended"
    """The authority publishes dates as a recommendation only."""
    SOLE_SCHOOL = "sole_school"
    """The area has a single state school, whose own calendar is the area's
    calendar (see `Authority.sole_school`)."""
    NOBODY = "nobody"
    """No common dates: the authority's schools each set their own."""


@dataclass(frozen=True, slots=True)
class SoleSchool:
    """The only state school in an authority's area."""

    name: str
    urn: int | None
    """DfE unique reference number (England), if known."""
    url: str
    """The school's own term-dates page."""


@dataclass(frozen=True, slots=True)
class _Info:
    display_name: str
    place_name: str
    country: Country
    region: Region | None
    gss_code: str | None
    authority_type: str
    parent: str | None
    dates_set_by: DatesSetBy
    sole_school: SoleSchool | None
    abolished_on: date | None
    successors: tuple[str, ...]
    planned_successors: tuple[str, ...]
    school_discretion_days: int | None


_DIVISION = {
    Country.ENGLAND: BankHolidayDivision.ENGLAND_AND_WALES,
    Country.WALES: BankHolidayDivision.ENGLAND_AND_WALES,
    Country.SCOTLAND: BankHolidayDivision.SCOTLAND,
    Country.NORTHERN_IRELAND: BankHolidayDivision.NORTHERN_IRELAND,
}


def _norm(text: str) -> str:
    text = text.lower().replace("&", " and ").replace("_", " ")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


class Authority(StrEnum):
    """One member per education authority, or per calendar area within one (see
    `is_calendar_area`); the value equals the name. `display_name` is the authority's
    own name ("Surrey County Council"), `place_name` the place ("Surrey").

    In code, use exact keys: the member, its id string (`Authority("ENGLAND_SURREY")`)
    or `Authority.by_gss("E10000030")`; filter with a comprehension, e.g.
    `[a for a in Authority if a.region is Region.LONDON]`. For text a person typed,
    `Authority.search("kingston")` returns every match for them to pick from.
    """

'''

ENUM_METHODS = '''
    @property
    def _info(self) -> _Info:
        return _INFO[self]

    @property
    def display_name(self) -> str:
        """The authority's own name, e.g. "Surrey County Council"."""
        return self._info.display_name

    @property
    def place_name(self) -> str:
        """The place, e.g. "Surrey"."""
        return self._info.place_name

    @property
    def country(self) -> Country:
        return self._info.country

    @property
    def region(self) -> Region | None:
        """The ONS region (England only), e.g. Region.LONDON; None elsewhere."""
        return self._info.region

    @property
    def gss_code(self) -> str | None:
        """The ONS GSS code of the area, e.g. "E10000030"; None for a calendar area."""
        return self._info.gss_code

    @property
    def authority_type(self) -> str:
        """What kind of body or area it is, e.g. "county", "london_borough", "calendar_area"."""
        return self._info.authority_type

    @property
    def bank_holiday_division(self) -> BankHolidayDivision:
        """The bank-holiday division the authority falls in."""
        return _DIVISION[self._info.country]

    @property
    def dates_set_by(self) -> DatesSetBy:
        """Who sets the published dates: the authority (binding or recommended), the
        area's only state school, or nobody (no common dates)."""
        return self._info.dates_set_by

    @property
    def sole_school(self) -> SoleSchool | None:
        """For DatesSetBy.SOLE_SCHOOL, the school whose calendar is used; else None."""
        return self._info.sole_school

    @property
    def school_discretion_days(self) -> int | None:
        """How many extra closure days the council lets each school choose for itself.

        Some councils publish their dates as a framework and leave a few days to each
        school (Plymouth's February "occasional days", Devon's two dropped days,
        Hertfordshire's festival days). Those days are a school's decision, so they are
        not in the data, and on them an "open" answer may be wrong for a particular
        school. None means the council publishes none (or we know of none); it does not
        cover INSET days, which every school in England and Wales chooses (5 a year)
        unless the council fixes them."""
        return self._info.school_discretion_days

    @property
    def abolished_on(self) -> date | None:
        """The date the authority ceases to exist, if it is being abolished.

        Members are never removed: an abolished authority keeps its historical term
        dates. Getting a calendar for one after this date warns."""
        return self._info.abolished_on

    @property
    def successors(self) -> tuple[Authority, ...]:
        """Authorities that replace this one, once they exist as members."""
        return tuple(Authority(x) for x in self._info.successors)

    @property
    def planned_successors(self) -> tuple[str, ...]:
        """Names of replacement councils that do not exist yet (no member yet)."""
        return self._info.planned_successors

    @property
    def parent(self) -> Authority | None:
        """For a calendar area, the authority it belongs to; otherwise None."""
        p = self._info.parent
        return Authority(p) if p else None

    @property
    def is_calendar_area(self) -> bool:
        """True for a calendar area: part of an authority whose schools follow their
        own dates in some years (Arran in North Ayrshire). An area's calendar inherits
        its parent's dates for every year it does not list."""
        return self._info.parent is not None

    @property
    def calendar_areas(self) -> tuple[Authority, ...]:
        """The calendar areas within this authority (none for most)."""
        return tuple(a for a in Authority if a._info.parent == self.value)

    @classmethod
    def search(cls, text: str) -> tuple[Authority, ...]:
        """For human input (CLI prompts, forms, notebooks) where a person picks from
        the matches. Production code should use exact keys instead: the Authority
        member, its id string, or `Authority.by_gss(...)` when joining with ONS or DfE
        data.

        Returns every authority whose own name or place name contains the text as
        whole words, or as the start of a word ("kings" matches "Kingston"), ignoring
        case, punctuation and "&" vs "and"; sorted by id. It never chooses: ambiguous
        text returns all matches, e.g. search("kingston") gives
        ENGLAND_KINGSTON_UPON_HULL and ENGLAND_KINGSTON_UPON_THAMES. Empty text
        matches nothing."""
        q = _norm(text)
        if not q:
            return ()
        pattern = re.compile(r"(?:^| )" + re.escape(q))
        hits = [a for a in cls if any(pattern.search(_norm(n)) for n in (a.display_name, a.place_name))]
        return tuple(sorted(hits, key=lambda a: a.value))

    @classmethod
    def by_gss(cls, code: str) -> Authority:
        """The authority with this ONS GSS code (e.g. "E10000030"). Raises LookupError."""
        hit = [a for a in cls if a.gss_code and a.gss_code.upper() == code.strip().upper()]
        if not hit:
            raise LookupError(f"no authority has GSS code {code!r}")
        return next((a for a in hit if not a.is_calendar_area), hit[0])

'''


def render_enum(records: list[dict]) -> str:
    by_country: dict[str, list[str]] = defaultdict(list)
    by_region: dict[str, list[str]] = defaultdict(list)
    for r in records:
        by_country[r["country"]].append(r["id"])
        if r.get("region"):
            by_region[r["region"]].append(r["id"])
    out = [ENUM_HEADER.rstrip("\n")]
    out += [f'    {r["id"]} = "{r["id"]}"  # {r["name"]}' for r in records]
    out.append(ENUM_METHODS.rstrip("\n"))
    out += ["", "", "_INFO: dict[Authority, _Info] = {"]
    for r in records:
        ss = r.get("sole_school")
        sole = f"SoleSchool({ss['name']!r}, {ss.get('urn')!r}, {ss['url']!r})" if ss else "None"
        ab = f"date.fromisoformat({r['abolished_on']!r})" if r.get("abolished_on") else "None"
        region = f"Region({r['region']!r})" if r.get("region") else "None"
        out.append(
            f"    Authority.{r['id']}: _Info({r['name']!r}, {r['place_name']!r}, "
            f"Country({r['country']!r}), {region}, "
            f"{r.get('gss_code')!r}, "
            f"{r['authority_type']!r}, {r.get('parent')!r}, DatesSetBy({r['dates_set_by']!r}), "
            f"{sole}, {ab}, {tuple(r.get('successors') or ())!r}, "
            f"{tuple(r.get('planned_successors') or ())!r}, {r.get('school_discretion_days')!r}),"
        )
    out += ["}", ""]
    for key, const in COUNTRIES.items():
        members = ", ".join(f"Authority.{i}" for i in sorted(by_country.get(key, [])))
        out.append(f"{const}: frozenset[Authority] = frozenset({{{members}}})")
    out.append("UK: frozenset[Authority] = frozenset(Authority)")
    out += [
        "",
        "#: England by ONS region, e.g. REGIONS[Region.LONDON].",
        "REGIONS: dict[Region, frozenset[Authority]] = {",
    ]
    for region in sorted(by_region):
        members = ", ".join(f"Authority.{i}" for i in sorted(by_region[region]))
        out.append(f"    Region({region!r}): frozenset({{{members}}}),")
    out += ["}", ""]
    return "\n".join(out)


def published_record(record: dict) -> dict:
    """A register record as shipped in the package and the bundle: the free-text
    `notes` (on the record and on each source) are working notes for maintainers and
    stay in data/authorities only."""
    out = {k: v for k, v in record.items() if not k.startswith("_") and k != "notes"}
    out["sources"] = [{k: v for k, v in s.items() if k != "notes"} for s in record.get("sources", [])]
    return out


def dump(data: object) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


POLICY_KEYS = {"last_academic_year", "minimum_years_ahead", "bank_holiday_closures", "bank_holidays_open"}


def load_policy(path: Path = POLICY) -> tuple[dict, list[str]]:
    """data/policy.json: the last academic year the release publishes, the minimum every
    authority should hold, which countries close schools on every bank holiday in term
    (England, Wales, Northern Ireland; not Scotland, whose councils list their own),
    and per-authority exceptions to that rule (`{"ID": {"YYYY-MM-DD": "why"}}`).
    Deterministic on purpose (no "today"): moved by hand each September with the
    refresh, so `--check` is stable."""
    errors: list[str] = []
    try:
        policy = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return {}, [f"{path.name}: cannot read ({e})"]
    if not isinstance(policy, dict) or set(policy) != POLICY_KEYS:
        return {}, [f"{path.name}: must have exactly {sorted(POLICY_KEYS)}"]
    pt, ahead = policy["last_academic_year"], policy["minimum_years_ahead"]
    if not isinstance(pt, str) or not YEAR_RE.match(pt) or (int(pt[:4]) + 1) % 100 != int(pt[5:]):
        errors.append(f"{path.name}: last_academic_year must be an academic year YYYY-YY, not {pt!r}")
    if isinstance(ahead, bool) or not isinstance(ahead, int) or ahead < 0:
        errors.append(f"{path.name}: minimum_years_ahead must be a non-negative integer")
    rule = policy["bank_holiday_closures"]
    if (
        not isinstance(rule, dict)
        or set(rule) != set(COUNTRIES)
        or not all(isinstance(v, bool) for v in rule.values())
    ):
        errors.append(f"{path.name}: bank_holiday_closures must map each country to true or false")
    opens = policy["bank_holidays_open"]
    if not isinstance(opens, dict):
        errors.append(f"{path.name}: bank_holidays_open must be an object")
    else:
        for aid, days in opens.items():
            if not isinstance(days, dict) or not all(
                DATE_RE.match(str(d)) and isinstance(w, str) and w.strip() for d, w in days.items()
            ):
                errors.append(f"{path.name}: bank_holidays_open[{aid!r}] must map YYYY-MM-DD to a reason")
    return policy, errors


def within_window(term_dates: dict[str, list[dict]], last_academic_year: str) -> dict[str, list[dict]]:
    """Only the academic years up to and including `last_academic_year`; authorities left
    with none are dropped. The raw data files keep later years for when the window moves."""
    out = {}
    for aid, years in term_dates.items():
        kept = [y for y in years if y["academic_year"] <= last_academic_year]
        if kept:
            out[aid] = kept
    return out


def load_term_dates() -> dict[str, list[dict]]:
    """data/term_dates/<ID>.json -> {ID: [academic year, ...]}, years in order."""
    out = {}
    for path in sorted(TERM_DATES.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if doc.get("authority") != path.stem:
            raise SystemExit(f"{path.name}: authority {doc.get('authority')!r} does not match file name")
        if set(doc) != {"authority", "years"} or not isinstance(doc["years"], list):
            raise SystemExit(f"{path.name}: must have exactly 'authority' and a 'years' array")
        out[path.stem] = sorted(doc["years"], key=lambda y: y["academic_year"])
    return out


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
YEAR_KEYS = {
    "academic_year",
    "status",
    "notes",
    "terms",
    "breaks",
    "closures",
    "source",
    "base_phase",
    "phases",
    "corroboration",
}
CORROBORATION_KEYS = {"basis", "agreed", "schools"}
SCHOOL_KEYS = {"name", "type", "url", "retrieved", "urn", "seed_code", "sha256"}
SCHOOL_REQUIRED = {"name", "type", "url", "retrieved"}
MIN_CORROBORATING_SCHOOLS = 3
# academic_year, status, terms and source have their own, more specific messages.
YEAR_REQUIRED = {"breaks"}
PHASE_KEYS = {"terms", "breaks", "closures"}


def _iso(value: object) -> date:
    """A YYYY-MM-DD date and nothing looser (no compact 20260903, no datetimes)."""
    if not isinstance(value, str) or not DATE_RE.match(value):
        raise ValueError(f"not YYYY-MM-DD: {value!r}")
    return date.fromisoformat(value)


def _keys(obj: object, where: str, allowed: set[str], required: set[str], errors: list[str]) -> bool:
    """Exact keys, as strict as the JSON Schema. False if obj is not an object."""
    if not isinstance(obj, dict):
        errors.append(f"{where}: must be an object")
        return False
    for k in sorted(set(obj) - allowed):
        errors.append(f"{where}: unknown key {k!r}")
    for k in sorted(required - set(obj)):
        errors.append(f"{where}: missing {k!r}")
    for k in sorted(required & {"name"}):
        if k in obj and (not isinstance(obj[k], str) or not obj[k].strip()):
            errors.append(f"{where}: {k} must be a non-empty string")
    return True


def _validate_corroboration(y: dict, where: str, errors: list[str]) -> None:
    """A corroborated year must list at least three distinct schools; no other year may."""
    corr = y.get("corroboration")
    if y.get("status") != "corroborated":
        if corr is not None:
            errors.append(f"{where}: corroboration is only allowed when status is 'corroborated'")
        return
    if corr is None:
        errors.append(f"{where}: a corroborated year needs a corroboration listing its schools")
        return
    if not _keys(corr, f"{where} corroboration", CORROBORATION_KEYS, CORROBORATION_KEYS, errors):
        return
    for k in ("basis", "agreed"):
        if k in corr and (not isinstance(corr[k], str) or not corr[k].strip()):
            errors.append(f"{where} corroboration: {k} must be a non-empty string")
    schools = corr.get("schools")
    if not isinstance(schools, list):
        errors.append(f"{where} corroboration: schools must be an array")
        return
    if len(schools) < MIN_CORROBORATING_SCHOOLS:
        errors.append(
            f"{where} corroboration: needs at least {MIN_CORROBORATING_SCHOOLS} schools, has {len(schools)}"
        )
    seen_names, seen_urls = set(), set()
    for i, sch in enumerate(schools):
        sw = f"{where} corroboration school[{i}]"
        if not _keys(sch, sw, SCHOOL_KEYS, SCHOOL_REQUIRED, errors):
            continue
        for k in ("name", "type", "url"):
            if k in sch and (not isinstance(sch[k], str) or not sch[k].strip()):
                errors.append(f"{sw}: {k} must be a non-empty string")
        url = sch.get("url", "")
        if isinstance(url, str) and not url.startswith(("http://", "https://")):
            errors.append(f"{sw}: url must be http(s)")
        if sch.get("retrieved"):
            try:
                _iso(sch["retrieved"])
            except (TypeError, ValueError):
                errors.append(f"{sw}: retrieved must be YYYY-MM-DD")
        for k in ("urn", "seed_code", "sha256"):
            if sch.get(k) is not None and not isinstance(sch[k], str):
                errors.append(f"{sw}: {k} must be a string or null")
        name, u = sch.get("name"), sch.get("url")
        if name in seen_names or u in seen_urls:
            errors.append(f"{sw}: schools must be distinct ({name!r} repeated)")
        seen_names.add(name)
        seen_urls.add(u)


def _span(item: dict, where: str, errors: list[str]) -> tuple[date, date] | None:
    try:
        start, end = _iso(item["start"]), _iso(item["end"])
    except (KeyError, ValueError):
        errors.append(f"{where}: start/end missing or not YYYY-MM-DD")
        return None
    if end < start:
        errors.append(f"{where}: ends before it starts")
    return start, end


def _validate_calendar(
    where: str, first_year: int, y: dict, errors: list[str], division: str | None = None
) -> list[tuple[date, date, str]]:
    """Check one calendar (a year, or one phase of it); return its terms."""
    terms = []
    for t in y.get("terms", []):
        if not _keys(t, f"{where} term", {"name", "start", "end"}, {"name"}, errors):
            continue
        span = _span(t, f"{where} term {t.get('name')!r}", errors)
        if span:
            terms.append((*span, t.get("name", "")))
    if not terms:
        errors.append(f"{where}: no terms")
        return []
    terms.sort()
    for a, b in zip(terms, terms[1:], strict=False):
        if b[0] <= a[1]:
            errors.append(f"{where}: terms {a[2]!r} and {b[2]!r} overlap")
    lo, hi = date(first_year, 8, 1), date(first_year + 1, 7, 31)
    if terms[0][0] < lo or terms[-1][1] > hi:
        errors.append(f"{where}: terms fall outside {lo}..{hi}")
    published: list[tuple[date, date, str]] = []
    window = (date(first_year, 8, 1), date(first_year + 1, 9, 30))
    for h in y.get("breaks", []):
        hw = f"{where} break {h.get('name')!r}" if isinstance(h, dict) else f"{where} break"
        if not _keys(h, hw, {"name", "kind", "start", "end"}, {"name"}, errors):
            continue
        if h.get("kind") not in BREAK_KINDS:
            errors.append(f"{hw}: kind must be one of {sorted(BREAK_KINDS)}")
        span = _span(h, hw, errors)
        if not span:
            continue
        if any(s <= span[1] and span[0] <= e for s, e, _ in terms):
            errors.append(f"{hw}: overlaps a term")
        if span[0] < window[0] or span[1] > window[1]:
            errors.append(f"{hw}: falls outside the academic year ({window[0]}..{window[1]})")
        for s0, e0, n0 in published:
            overlap = s0 <= span[1] and span[0] <= e0
            contained = (s0 <= span[0] and span[1] <= e0) or (span[0] <= s0 and e0 <= span[1])
            if overlap and not contained:
                errors.append(f"{hw}: partly overlaps break {n0!r}")
        published.append((*span, h.get("name", "")))
    for c in y.get("closures", []):
        if not _keys(c, f"{where} closure", {"date", "name", "kind"}, {"name"}, errors):
            continue
        try:
            day = _iso(c["date"])
        except (KeyError, ValueError):
            errors.append(f"{where} closure: date missing or not YYYY-MM-DD")
            continue
        kind = c.get("kind")
        if kind not in CLOSURE_KINDS:
            errors.append(f"{where} closure {day}: kind must be one of {sorted(CLOSURE_KINDS)}")
        inside = any(s <= day <= e for s, e, _ in terms)
        if kind == "in_service":
            # Staff days may sit next to a holiday or before term; keep them in the year.
            if not date(first_year, 8, 1) <= day <= date(first_year + 1, 8, 31):
                errors.append(f"{where} closure {day}: in-service day outside the academic year")
        elif not inside:
            errors.append(f"{where} closure {day}: not inside a term")
        if (
            kind == "bank_holiday"
            and division
            and day.isoformat() not in BANK_HOLIDAY_DATES.get(division, set())
        ):
            errors.append(f"{where} closure {day}: kind bank_holiday but not a bank holiday in {division}")
    return terms


def validate_term_dates(term_dates: dict[str, list[dict]], known: dict[str, str]) -> list[str]:
    """`known` maps each registered authority id to its country."""
    """Structural checks that catch most extraction mistakes before they ship."""
    errors: list[str] = []
    for aid, years in term_dates.items():
        if aid not in known:
            errors.append(f"term_dates/{aid}.json: not in the authority register")
        all_terms: list[tuple[date, date, str]] = []
        for y in years:
            ay = y.get("academic_year", "")
            where = f"{aid} {ay}"
            if not YEAR_RE.match(ay) or (int(ay[:4]) + 1) % 100 != int(ay[5:]):
                errors.append(f"{where}: academic_year must be YYYY-YY with consecutive years")
                continue
            first_year = int(ay[:4])
            _keys(y, where, YEAR_KEYS, YEAR_REQUIRED, errors)
            if "notes" in y and not isinstance(y["notes"], str):
                errors.append(f"{where}: notes must be a string")
            if y.get("status") not in YEAR_STATUS:
                errors.append(f"{where}: status must be one of {sorted(YEAR_STATUS)}")
            src = y.get("source") or {}
            if not src.get("url") or not src.get("retrieved"):
                errors.append(f"{where}: source.url and source.retrieved are required")
            if isinstance(src, dict):
                _keys(src, f"{where} source", {"url", "retrieved", "sha256"}, set(), errors)
                if src.get("retrieved"):
                    try:
                        _iso(src["retrieved"])
                    except ValueError:
                        errors.append(f"{where} source: retrieved must be YYYY-MM-DD")
            _validate_corroboration(y, where, errors)
            division = FEED_DIVISION.get(known.get(aid, ""))
            terms = _validate_calendar(where, first_year, y, errors, division)
            phases = y.get("phases")
            if phases:
                base = y.get("base_phase")
                if base not in PHASES:
                    errors.append(f"{where}: base_phase must be one of {sorted(PHASES)}")
                for name, over in phases.items():
                    if not _keys(over, f"{where} [{name}]", PHASE_KEYS, set(), errors):
                        continue
                    if name not in PHASES or name == base:
                        errors.append(
                            f"{where}: phase {name!r} must be one of {sorted(PHASES)}, not the base"
                        )
                    keys = ("terms", "breaks", "closures")
                    merged = {**y, **{k: v for k, v in over.items() if k in keys}}
                    _validate_calendar(f"{where} [{name}]", first_year, merged, errors, division)
            elif "base_phase" in y:
                errors.append(f"{where}: base_phase without phases")
            all_terms += terms
        all_terms.sort()
        for a, b in zip(all_terms, all_terms[1:], strict=False):
            if b[0] <= a[1]:
                errors.append(f"{aid}: terms {a[2]!r} and {b[2]!r} overlap across years")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="validate the data and write nothing (safe while several extractors run at once)",
    )
    args = parser.parse_args()

    errors = validate_phases(PHASE_RECORDS)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"{len(errors)} error(s)", file=sys.stderr)
        return 1

    records = sorted(load(), key=lambda r: r.get("id", ""))
    errors = validate(records)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"{len(errors)} error(s)", file=sys.stderr)
        return 1

    policy, errors = load_policy()
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    term_dates = load_term_dates()
    errors = validate_term_dates(term_dates, {r["id"]: r["country"] for r in records})
    if errors:
        print("\n".join(errors), file=sys.stderr)
        print(f"{len(errors)} error(s)", file=sys.stderr)
        return 1

    clean = [published_record(r) for r in records]
    if not VERSION_RE.match(VERSION):
        print(f"pyproject version {VERSION!r} is not CalVer YYYY.M.PATCH (e.g. 2026.12.0)", file=sys.stderr)
        return 1
    known = {r["id"] for r in records}
    for aid in policy["bank_holidays_open"]:
        if aid not in known:
            errors.append(f"policy.json: bank_holidays_open names unknown authority {aid}")
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    published = within_window(term_dates, policy["last_academic_year"])
    header = {
        "version": VERSION,
        "schema_version": SCHEMA_VERSION,
        "last_academic_year": policy["last_academic_year"],
        "licence": DATA_LICENCE,
        "attribution": DATA_ATTRIBUTION,
    }
    try:
        bundle = resolve(
            clean, published, policy, json.loads(BANK_HOLIDAYS.read_text(encoding="utf-8")), header=header
        )
    except ValueError as e:
        print(f"cannot resolve: {e}", file=sys.stderr)
        return 1
    if args.validate_only:
        print(f"valid: {len(records)} authorities, term dates for {len(term_dates)}")
        return 0
    outputs = {
        ENUM_OUT: render_enum(records),
        PHASES_OUT: render_phases(PHASE_RECORDS),
        SCHEMA_PATH: render_schema(PHASE_RECORDS),
        BUNDLE_OUT: dump(bundle),
        PACKAGED_BUNDLE: dump(bundle),
    }
    if args.check:
        stale = [p for p, text in outputs.items() if not p.exists() or p.read_text(encoding="utf-8") != text]
        for p in stale:
            print(f"out of date: {p.relative_to(ROOT)} (run scripts/build.py)", file=sys.stderr)
        return 1 if stale else 0
    for path, text in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    counts = defaultdict(int)
    for r in records:
        counts[r["country"]] += 1
    print(f"{len(records)} authorities: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    print(f"last academic year {policy['last_academic_year']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
