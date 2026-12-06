"""scripts/build.py: one test per validation error, constant parity, and freshness of outputs."""

import copy
import json
import subprocess
import sys

import pytest
from _helpers import ROOT, YEAR, load_script

from uk_school_term_dates import BankHolidayDivision, BreakKind, ClosureKind, Country, Phase

build = load_script("build")

SOURCE = {
    "url": "https://www.surreycc.gov.uk/schools-and-learning/schools/term-dates",
    "publisher": "Surrey County Council",
    "origin": "authority",
    "format": "html",
    "academic_years": ["2026-27", "2027-28"],
    "checked": "2026-12-05",
    "fetch": "ok",
    "notes": "",
}
RECORD = {
    "_file": "england_south.json",
    "id": "ENGLAND_SURREY",
    "country": "england",
    "name": "Surrey County Council",
    "place_name": "Surrey",
    "authority_type": "county",
    "region": "South East",
    "gss_code": "E10000030",
    "dfe_la_code": 936,
    "dates_set_by": "authority",
    "scope": "Community schools.",
    "pending_changes": None,
    "sources": [SOURCE],
    "notes": "",
}


def record(**changes):
    r = copy.deepcopy(RECORD)
    for k, v in changes.items():
        if v is _DROP:
            del r[k]
        else:
            r[k] = v
    return r


def source(**changes):
    s = copy.deepcopy(SOURCE)
    for k, v in changes.items():
        if v is _DROP:
            del s[k]
        else:
            s[k] = v
    return record(sources=[s])


_DROP = object()


def only_error(errors, fragment):
    assert len(errors) == 1, errors
    assert fragment in errors[0], errors
    return errors[0]


# -- validate(): the register ----------------------------------------------------------------


def test_good_record_is_valid():
    assert build.validate([record()]) == []
    assert build.validate([record(dates_set_by="nobody", sources=[])]) == []
    assert (
        build.validate(
            [record(school_discretion_days=0), record(id="ENGLAND_DEVON", school_discretion_days=3)]
        )
        == []
    )


@pytest.mark.parametrize("key", build.REQUIRED)
def test_missing_required_key(key):
    errors = build.validate([record(**{key: _DROP})])
    assert f"england_south.json:{RECORD['id'] if key != 'id' else '?'}: missing {key}" in errors


@pytest.mark.parametrize(
    "bad", ["ENGLAND", "england_surrey", "ENGLAND_SURREY-X", "ENGLAND_SÜRREY", "UK_SURREY", ""]
)
def test_id_pattern(bad):
    errors = build.validate([record(id=bad)])
    assert any("id does not match" in e for e in errors), errors


def test_unknown_country():
    only_error(build.validate([record(country="cornwall")]), "unknown country 'cornwall'")


def test_id_prefix_must_match_country():
    only_error(build.validate([record(country="wales")]), "id prefix does not match country wales")


def test_duplicate_id():
    errors = build.validate([record(), record(_file="other.json")])
    e = only_error(errors, "duplicate id (also in england_south.json)")
    assert e.startswith("other.json:ENGLAND_SURREY")


@pytest.mark.parametrize("bad", [-1, "2", 1.5])
def test_school_discretion_days(bad):
    only_error(
        build.validate([record(school_discretion_days=bad)]), "school_discretion_days must be a non-negative"
    )


def test_school_discretion_days_rejects_bool():
    only_error(build.validate([record(school_discretion_days=True)]), "school_discretion_days")


@pytest.mark.parametrize("bad", ["maybe", None, "SET"])
def test_dates_set_by(bad):
    only_error(
        build.validate([record(dates_set_by=bad)]),
        f"dates_set_by must be one of {sorted(build.DATES_SET_BY)}",
    )


@pytest.mark.parametrize("empty", [[], None])
def test_no_sources_unless_status_none(empty):
    only_error(build.validate([record(sources=empty)]), "no sources")


@pytest.mark.parametrize("key", build.SOURCE_REQUIRED)
def test_source_missing_key(key):
    errors = build.validate([source(**{key: _DROP})])
    assert f"england_south.json:ENGLAND_SURREY source[0]: missing {key}" in errors


@pytest.mark.parametrize(
    "url", ["ftp://www.surreycc.gov.uk/x", "www.surreycc.gov.uk/x", "https://", "", None]
)
def test_bad_url(url):
    errors = build.validate([source(url=url)])
    assert any("bad url" in e for e in errors), errors


@pytest.mark.parametrize("host", build.BANNED_HOSTS)
def test_banned_hosts(host):
    url = f"https://www.{host}.example/term-dates" if "." not in host else f"https://www.{host}/term-dates"
    only_error(build.validate([source(url=url)]), "unofficial host")


def test_banned_host_as_a_subdomain_match():
    only_error(
        build.validate([source(url="https://surrey.termdates.co.uk/")]),
        "unofficial host surrey.termdates.co.uk",
    )


@pytest.mark.parametrize(
    ("field", "value", "fragment"),
    [
        ("origin", "tertiary", "origin 'tertiary'"),
        ("format", "doc", "format 'doc'"),
        ("format", "HTML", "format 'HTML'"),
        ("fetch", "maybe", "fetch 'maybe'"),
        ("academic_years", ["2026-2027"], "academic year '2026-2027' is not YYYY-YY"),
        ("academic_years", ["26-27"], "academic year '26-27' is not YYYY-YY"),
        ("checked", "05/12/2026", "checked '05/12/2026' is not a date"),
        ("checked", "", "checked '' is not a date"),
    ],
)
def test_source_fields(field, value, fragment):
    only_error(build.validate([source(**{field: value})]), fragment)


def test_source_checked_null_is_reported_not_raised():
    only_error(build.validate([source(checked=None)]), "is not a date")


@pytest.mark.parametrize("origin", sorted(build.ORIGINS))
@pytest.mark.parametrize("fmt", sorted(build.FORMATS))
def test_every_allowed_origin_and_format(origin, fmt):
    assert build.validate([source(origin=origin, format=fmt)]) == []


@pytest.mark.parametrize("fetch", sorted(build.FETCH))
def test_every_allowed_fetch(fetch):
    assert build.validate([source(fetch=fetch)]) == []


# -- validate_term_dates() ---------------------------------------------------------------------

KNOWN = {"ENGLAND_SURREY": "england", "SCOTLAND_FIFE": "scotland"}


def year(**changes):
    y = copy.deepcopy(YEAR)
    for k, v in changes.items():
        if v is _DROP:
            del y[k]
        else:
            y[k] = v
    return y


def check(*years, aid="ENGLAND_SURREY"):
    return build.validate_term_dates({aid: list(years)}, KNOWN)


def test_good_year_is_valid():
    assert check(year()) == []
    nxt = year(academic_year="2027-28")
    nxt["terms"] = [{"name": "Autumn", "start": "2027-09-02", "end": "2027-12-17"}]
    nxt["breaks"], nxt["closures"] = [], []
    assert check(year(), nxt) == []


def test_not_in_register():
    only_error(
        build.validate_term_dates({"ENGLAND_NOWHERE": [year()]}, KNOWN),
        "term_dates/ENGLAND_NOWHERE.json: not in",
    )


@pytest.mark.parametrize("ay", ["2026-2027", "2026", "", "26-27"])
def test_academic_year_format(ay):
    only_error(check(year(academic_year=ay)), "academic_year must be YYYY-YY")


def test_academic_year_missing():
    only_error(check(year(academic_year=_DROP)), "academic_year must be YYYY-YY")


def test_academic_year_halves_must_be_consecutive():
    errors = check(year(academic_year="2026-28"))
    assert any("academic_year" in e for e in errors), errors


@pytest.mark.parametrize("status", ["draft", None, "Published"])
def test_status(status):
    only_error(check(year(status=status)), f"status must be one of {sorted(build.YEAR_STATUS)}")


@pytest.mark.parametrize(
    "src",
    [
        _DROP,
        {},
        {"url": "https://x.gov.uk"},
        {"retrieved": "2026-12-05"},
        {"url": "", "retrieved": "2026-12-05"},
    ],
)
def test_source_url_and_retrieved(src):
    only_error(check(year(source=src)), "source.url and source.retrieved are required")


def _term(name, start, end):
    return {"name": name, "start": start, "end": end}


@pytest.mark.parametrize(
    "bad",
    [
        {"name": "T"},
        {"name": "T", "start": "2026-09-03"},
        {"name": "T", "start": "3 Sep 2026", "end": "2026-10-23"},
    ],
)
def test_term_start_end_missing_or_malformed(bad):
    y = year(terms=[bad, *YEAR["terms"][1:]])
    only_error(check(y), "term 'T': start/end missing or not YYYY-MM-DD")


def test_term_ends_before_it_starts():
    y = year(terms=[_term("Backwards", "2026-10-23", "2026-09-03"), *YEAR["terms"][1:]])
    only_error(check(y), "term 'Backwards': ends before it starts")


def test_no_terms():
    only_error(check(year(terms=[])), "2026-27: no terms")
    only_error(check(year(terms=_DROP)), "no terms")


def test_terms_overlap():
    y = year(terms=[*YEAR["terms"], _term("Extra", "2026-10-23", "2026-10-30")])
    errors = check(y)
    assert any("terms 'Autumn 1' and 'Extra' overlap" in e for e in errors), errors


@pytest.mark.parametrize(("start", "end"), [("2026-07-31", "2026-10-23"), ("2027-06-07", "2027-08-01")])
def test_terms_outside_the_academic_year(start, end):
    y = year(terms=[_term("Odd", start, end)], breaks=[], closures=[])
    only_error(check(y), "terms fall outside 2026-08-01..2027-07-31")


def test_terms_on_the_academic_year_edges_are_fine():
    y = year(terms=[_term("All", "2026-08-01", "2027-07-31")], breaks=[], closures=[])
    assert check(y) == []


def test_break_kind():
    y = year()
    y["breaks"][0]["kind"] = "halfterm"
    only_error(check(y), "break 'Autumn half term': kind must be one of")


def test_break_dates():
    y = year()
    del y["breaks"][0]["end"]
    only_error(check(y), "break 'Autumn half term': start/end missing or not YYYY-MM-DD")
    y = year()
    y["breaks"][0]["end"] = "2026-10-25"
    only_error(check(y), "break 'Autumn half term': ends before it starts")


@pytest.mark.parametrize(
    ("start", "end"),
    [("2026-10-23", "2026-10-30"), ("2026-10-26", "2026-11-02"), ("2026-09-01", "2027-08-31")],
)
def test_break_overlaps_a_term(start, end):
    y = year()
    y["breaks"][0].update(start=start, end=end)
    errors = check(y)
    assert any("break 'Autumn half term': overlaps a term" in e for e in errors), errors


@pytest.mark.parametrize(
    "bad", [{"name": "x", "kind": "other"}, {"date": "1 Feb", "name": "x", "kind": "other"}]
)
def test_closure_date(bad):
    only_error(check(year(closures=[bad])), "closure: date missing or not YYYY-MM-DD")


@pytest.mark.parametrize("kind", [None, "inset", "OTHER"])
def test_closure_kind(kind):
    c = {"date": "2027-02-01", "name": "x"} | ({"kind": kind} if kind else {})
    only_error(
        check(year(closures=[c])),
        "closure 2027-02-01: kind must be one of ['bank_holiday', 'in_service', 'local_holiday', 'other']",
    )


@pytest.mark.parametrize("kind", ["local_holiday", "other"])
@pytest.mark.parametrize("day", ["2026-09-02", "2026-10-28", "2027-07-22"])
def test_closure_outside_terms(kind, day):
    only_error(
        check(year(closures=[{"date": day, "name": "x", "kind": kind}])), f"closure {day}: not inside a term"
    )


@pytest.mark.parametrize("day", ["2026-08-01", "2026-09-02", "2026-10-28", "2027-08-31"])
def test_in_service_day_may_sit_outside_terms_within_the_year(day):
    assert check(year(closures=[{"date": day, "name": "INSET", "kind": "in_service"}])) == []


@pytest.mark.parametrize("day", ["2026-07-31", "2027-09-01"])
def test_in_service_day_outside_the_academic_year(day):
    only_error(
        check(year(closures=[{"date": day, "name": "INSET", "kind": "in_service"}])),
        f"closure {day}: in-service day outside the academic year",
    )


def bh(day, name="Early May bank holiday"):
    return {"date": day, "name": name, "kind": "bank_holiday"}


def test_bank_holiday_closure_good():
    assert check(year(closures=[bh("2027-05-03")])) == []


def test_bank_holiday_closure_must_be_a_bank_holiday_in_the_division():
    only_error(
        check(year(closures=[bh("2027-05-04", "Not one")])),
        "closure 2027-05-04: kind bank_holiday but not a bank holiday in england-and-wales",
    )
    standrew = year(closures=[bh("2026-11-30", "St Andrew's Day")])
    only_error(check(standrew), "not a bank holiday in england-and-wales")
    assert check(standrew, aid="SCOTLAND_FIFE") == []


def test_bank_holidays_open_is_no_longer_a_field():
    errors = check(year(bank_holidays_open=[{"date": "2027-05-03", "name": "x"}]))
    assert any("unknown key 'bank_holidays_open'" in e for e in errors), errors


def _phase_year(**over):
    y = year(base_phase="secondary")
    y["phases"] = {"primary": over or {"terms": copy.deepcopy(YEAR["terms"])}}
    return y


def test_phases_good():
    assert check(_phase_year()) == []
    assert check(_phase_year(closures=[{"date": "2027-02-02", "name": "x", "kind": "other"}])) == []


@pytest.mark.parametrize("base", [None, "any", "infants"])
def test_base_phase_must_be_known(base):
    y = _phase_year()
    if base is None:
        del y["base_phase"]
    else:
        y["base_phase"] = base
    only_error(check(y), f"base_phase must be one of {sorted(build.PHASES)}")


@pytest.mark.parametrize("name", ["secondary", "any", "infants"])
def test_phase_name_must_be_known_and_not_the_base(name):
    y = _phase_year()
    y["phases"] = {name: {"terms": copy.deepcopy(YEAR["terms"])}}
    only_error(check(y), f"phase {name!r} must be one of")


def test_phase_calendar_is_validated_like_a_year():
    errors = check(_phase_year(terms=[_term("Bad", "2026-10-23", "2026-09-03")]))
    assert any("2026-27 [primary] term 'Bad': ends before it starts" in e for e in errors), errors
    errors = check(_phase_year(closures=[{"date": "2026-10-28", "name": "x", "kind": "other"}]))
    only_error(errors, "2026-27 [primary] closure 2026-10-28: not inside a term")
    errors = check(_phase_year(terms=[]))
    only_error(errors, "[primary]: no terms")


def test_phase_inherits_unreplaced_lists():
    # The base closure 2027-02-01 is checked against the phase's terms too.
    terms = [t for t in copy.deepcopy(YEAR["terms"]) if t["name"] != "Spring 1"]
    errors = check(_phase_year(terms=terms))
    only_error(errors, "[primary] closure 2027-02-01: not inside a term")


def test_base_phase_without_phases():
    only_error(check(year(base_phase="secondary")), "base_phase without phases")
    only_error(check(year(base_phase="secondary", phases={})), "base_phase without phases")


def test_phase_closures_are_validated():
    errors = check(_phase_year(closures=[bh("2027-05-04", "Not one")]))
    assert any("not a bank holiday" in e for e in errors), errors


def test_terms_overlap_across_years():
    errors = check(year(), year())
    assert any("ENGLAND_SURREY: terms 'Autumn 1' and 'Autumn 1' overlap across years" in e for e in errors), (
        errors
    )


# -- loading and main() --------------------------------------------------------------------------


def test_load_rejects_a_non_array(tmp_path, monkeypatch):
    (tmp_path / "bad.json").write_text("{}")
    monkeypatch.setattr(build, "REGISTER", tmp_path)
    with pytest.raises(SystemExit, match="bad.json: expected a JSON array"):
        build.load()


def test_load_tags_each_record_with_its_file(tmp_path, monkeypatch):
    (tmp_path / "a.json").write_text(json.dumps([{"id": "X"}]))
    monkeypatch.setattr(build, "REGISTER", tmp_path)
    assert build.load() == [{"id": "X", "_file": "a.json"}]


def test_load_term_dates_rejects_a_mismatched_file_name(tmp_path, monkeypatch):
    (tmp_path / "ENGLAND_SURREY.json").write_text(json.dumps({"authority": "ENGLAND_KENT", "years": []}))
    monkeypatch.setattr(build, "TERM_DATES", tmp_path)
    with pytest.raises(SystemExit, match="does not match file name"):
        build.load_term_dates()


def test_load_term_dates_sorts_years(tmp_path, monkeypatch):
    years = [{"academic_year": "2027-28"}, {"academic_year": "2026-27"}]
    (tmp_path / "ENGLAND_SURREY.json").write_text(json.dumps({"authority": "ENGLAND_SURREY", "years": years}))
    monkeypatch.setattr(build, "TERM_DATES", tmp_path)
    assert [y["academic_year"] for y in build.load_term_dates()["ENGLAND_SURREY"]] == ["2026-27", "2027-28"]


def test_main_reports_register_errors(monkeypatch, capsys):
    monkeypatch.setattr(build, "load", lambda: [record(country="cornwall")])
    monkeypatch.setattr(sys, "argv", ["build.py", "--validate-only"])
    assert build.main() == 1
    assert "unknown country" in capsys.readouterr().err


def test_main_reports_term_date_errors(monkeypatch, capsys):
    monkeypatch.setattr(build, "load", lambda: [record()])
    monkeypatch.setattr(build, "load_term_dates", lambda: {"ENGLAND_SURREY": [year(status="draft")]})
    monkeypatch.setattr(sys, "argv", ["build.py", "--validate-only"])
    assert build.main() == 1
    assert "1 error(s)" in capsys.readouterr().err


def test_main_rejects_a_non_calver_version(monkeypatch, capsys):
    monkeypatch.setattr(build, "load", lambda: [record()])
    monkeypatch.setattr(build, "load_term_dates", lambda: {"ENGLAND_SURREY": [year()]})
    monkeypatch.setattr(build, "VERSION", "1.0.0")
    monkeypatch.setattr(sys, "argv", ["build.py", "--validate-only"])
    assert build.main() == 1
    assert "not CalVer" in capsys.readouterr().err


def test_main_validate_only_writes_nothing(monkeypatch, capsys):
    monkeypatch.setattr(build, "load", lambda: [record()])
    monkeypatch.setattr(build, "load_term_dates", lambda: {"ENGLAND_SURREY": [year()]})
    monkeypatch.setattr(sys, "argv", ["build.py", "--validate-only"])
    assert build.main() == 0
    assert "valid: 1 authorities, term dates for 1" in capsys.readouterr().out


@pytest.mark.parametrize("v", ["2026.12.0", "2027.1.0", "2027.3.12", "2099.10.1"])
def test_calver_accepts(v):
    assert build.VERSION_RE.match(v)


@pytest.mark.parametrize(
    "v", ["2026.13.0", "2026.0.1", "2026.03.0", "2026.12", "1999.1.0", "2026.1.01", "v2026.1.0", "26.1.0"]
)
def test_calver_rejects(v):
    assert not build.VERSION_RE.match(v)


def test_pyproject_version_is_calver():
    assert build.VERSION_RE.match(build.VERSION)


# -- parity between build constants, enums and the schema ---------------------------------------


def test_constants_match_the_enums():
    assert build.BREAK_KINDS == {k.value for k in BreakKind}
    assert build.CLOSURE_KINDS == {k.value for k in ClosureKind}
    assert build.PHASES == {v.value for v in Phase} - {Phase.ANY.value}
    assert set(build.COUNTRIES) == {c.value for c in Country}
    assert {c: Country(c).name for c in build.COUNTRIES} == build.COUNTRIES
    assert {c: BankHolidayDivision[n].value for c, n in build.DIVISION.items()} == build.FEED_DIVISION
    assert set(build.BANK_HOLIDAY_DATES) == {d.value for d in BankHolidayDivision}


def test_constants_match_the_json_schema():
    schema = json.loads((ROOT / "schema/term-dates.schema.json").read_text())
    props = schema["$defs"]["year"]["properties"]
    assert set(props["status"]["enum"]) == build.YEAR_STATUS
    assert set(props["breaks"]["items"]["properties"]["kind"]["enum"]) == build.BREAK_KINDS
    assert set(props["closures"]["items"]["properties"]["kind"]["enum"]) == build.CLOSURE_KINDS
    assert set(props["base_phase"]["enum"]) == build.PHASES
    assert set(props["phases"]["propertyNames"]["enum"]) == build.PHASES


# -- the generated files are up to date ------------------------------------------------------------


def test_real_data_is_valid():
    records = sorted(build.load(), key=lambda r: r.get("id", ""))
    assert build.validate(records) == []
    assert build.validate_term_dates(build.load_term_dates(), {r["id"]: r["country"] for r in records}) == []


def test_generated_enum_matches_the_register():
    records = sorted(build.load(), key=lambda r: r.get("id", ""))
    assert build.ENUM_OUT.read_text() == build.render_enum(records)


def test_build_check_passes():
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts/build.py"), "--check"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 0, out.stderr


def test_bundle_carries_the_version():
    bundle = json.loads(build.BUNDLE_OUT.read_text())
    assert bundle["version"] == build.VERSION and bundle["schema_version"] == build.SCHEMA_VERSION
    assert set(bundle) == {
        "version",
        "schema_version",
        "licence",
        "attribution",
        "last_academic_year",
        "authorities",
        "bank_holidays",
    }
    assert bundle["last_academic_year"] == build.load_policy()[0]["last_academic_year"]


# -- sole_school ---------------------------------------------------------------------------------


def test_sole_school_record_is_valid():
    rec = record(
        dates_set_by="sole_school",
        sole_school={"name": "The Only School", "urn": 123456, "url": "https://school.example.sch.uk/terms"},
    )
    assert build.validate([rec]) == []


@pytest.mark.parametrize(
    ("sole", "fragment"),
    [
        (None, "needs a sole_school record"),
        ({"name": "", "urn": 1, "url": "https://x.sch.uk"}, "sole_school.name is required"),
        ({"name": "X", "urn": True, "url": "https://x.sch.uk"}, "sole_school.urn"),
        ({"name": "X", "urn": 1, "url": "not a url"}, "sole_school.url"),
        ({"name": "X", "urn": 1, "url": "https://x.sch.uk", "extra": 1}, "unknown keys"),
    ],
)
def test_sole_school_record_errors(sole, fragment):
    rec = record(dates_set_by="sole_school")
    if sole is not None:
        rec["sole_school"] = sole
    only_error(build.validate([rec]), fragment)


def test_sole_school_only_with_its_status():
    rec = record(sole_school={"name": "X", "urn": 1, "url": "https://x.sch.uk"})
    only_error(build.validate([rec]), "only allowed with dates_set_by sole_school")
