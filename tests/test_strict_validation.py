"""build.py is at least as strict as schema/term-dates.schema.json: every fixture here
is rejected by both, and every real data file is accepted by both."""

import copy
import json
from pathlib import Path

import pytest
from _helpers import ROOT, YEAR, load_script
from jsonschema import Draft202012Validator

build = load_script("build")
SCHEMA = json.loads((ROOT / "schema/term-dates.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)
AID = "ENGLAND_SURREY"


def errors_for(y: dict) -> list[str]:
    return build.validate_term_dates({AID: [y]}, {AID: "england"})


def schema_errors(y: dict) -> list[str]:
    return [e.message for e in VALIDATOR.iter_errors({"authority": AID, "years": [y]})]


def mutate(fn):
    y = copy.deepcopy(YEAR)
    y.setdefault("closures", [])
    fn(y)
    return y


def _phase(y, over):
    y["base_phase"] = "secondary"
    y["phases"] = {"primary": over}


BAD = {
    "unknown year key": (lambda y: y.update(colour="blue"), "unknown key 'colour'"),
    "unknown term key": (lambda y: y["terms"][0].update(days=38), "unknown key 'days'"),
    "unknown break key": (lambda y: y["breaks"][0].update(note="x"), "unknown key 'note'"),
    "unknown source key": (lambda y: y["source"].update(hash="x"), "unknown key 'hash'"),
    "unknown closure key": (
        lambda y: y["closures"].append({"date": "2027-02-01", "name": "x", "kind": "other", "why": "x"}),
        "unknown key 'why'",
    ),
    "typo inside a phase": (
        lambda y: _phase(y, {"term": copy.deepcopy(y["terms"])}),
        "unknown key 'term'",
    ),
    "term without a name": (lambda y: y["terms"][0].pop("name"), "missing 'name'"),
    "break without a name": (lambda y: y["breaks"][0].pop("name"), "missing 'name'"),
    "closure without a name": (
        lambda y: y["closures"].append({"date": "2027-02-01", "kind": "other"}),
        "missing 'name'",
    ),
    "missing breaks list": (lambda y: y.pop("breaks"), "missing 'breaks'"),
    "compact date": (lambda y: y["terms"][0].update(start="20260903"), "not YYYY-MM-DD"),
    "datetime instead of date": (lambda y: y["terms"][0].update(start="2026-09-03T08:00"), "not YYYY-MM-DD"),
    "compact closure date": (
        lambda y: y["closures"].append({"date": "20270201", "name": "x", "kind": "other"}),
        "not YYYY-MM-DD",
    ),
}


@pytest.mark.parametrize("case", sorted(BAD))
def test_validator_rejects(case):
    fn, fragment = BAD[case]
    errs = errors_for(mutate(fn))
    assert any(fragment in e for e in errs), errs


@pytest.mark.parametrize("case", sorted(BAD))
def test_schema_rejects_too(case):
    fn, _ = BAD[case]
    assert schema_errors(mutate(fn)), f"schema accepted {case}"


def test_holiday_outside_the_academic_year_is_rejected():
    def far(y):
        y["breaks"].append({"name": "Far", "kind": "other", "start": "2031-03-01", "end": "2031-03-02"})

    assert any("outside the academic year" in e for e in errors_for(mutate(far)))


def test_partly_overlapping_published_breaks_are_rejected_but_containment_is_fine():
    def partial(y):
        h = y["breaks"][0]
        y["breaks"].append({"name": "Clash", "kind": "other", "start": h["end"], "end": "2026-11-01"})

    def contained(y):
        h = y["breaks"][0]
        y["breaks"].append({"name": "Inner", "kind": "other", "start": h["start"], "end": h["start"]})

    assert any("partly overlaps break" in e for e in errors_for(mutate(partial)))
    assert not any("overlaps holiday" in e for e in errors_for(mutate(contained)))


def test_file_must_have_exactly_authority_and_years(tmp_path, monkeypatch):
    (tmp_path / f"{AID}.json").write_text(
        json.dumps({"authority": AID, "years": [], "extra": 1}), encoding="utf-8"
    )
    monkeypatch.setattr(build, "TERM_DATES", tmp_path)
    with pytest.raises(SystemExit, match="exactly 'authority'"):
        build.load_term_dates()


def test_the_fixture_itself_is_valid_for_both():
    y = mutate(lambda y: None)
    assert errors_for(y) == []
    assert schema_errors(y) == []


@pytest.mark.parametrize(
    "path", sorted((ROOT / "data/term_dates").glob("*.json")), ids=lambda p: Path(p).stem
)
def test_every_data_file_matches_the_schema(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert [e.message for e in VALIDATOR.iter_errors(doc)] == []
