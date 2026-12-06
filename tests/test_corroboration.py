"""Evidence.SCHOOLS: years established from schools bound by the council's dates
(source status "corroborated")."""

import copy
import json
from datetime import date

import pytest
from _helpers import ENGLISH, ROOT, YEAR, dataset, load_script
from jsonschema import Draft202012Validator

from uk_school_term_dates import CorroboratingSchool, Corroboration, Evidence, Year, YearStatus

build = load_script("build")
KNOWN = {"ENGLAND_SURREY": "england"}


def school(n: int, **changes) -> dict:
    s = {
        "name": f"Example Primary {n}",
        "urn": f"10000{n}",
        "type": "Community school",
        "url": f"https://school{n}.example.sch.uk/term-dates",
        "retrieved": "2026-12-06",
        "sha256": "ab" * 32,
    }
    s.update(changes)
    return s


def corroborated(**changes) -> dict:
    y = copy.deepcopy(YEAR)
    y["status"] = "corroborated"
    y["corroboration"] = {
        "basis": "Council page no longer shows 2026-27.",
        "agreed": "all holidays and term dates",
        "schools": [school(1), school(2), school(3)],
    }
    for k, v in changes.items():
        y["corroboration"][k] = v
    return y


def check(y) -> list[str]:
    return build.validate_term_dates({"ENGLAND_SURREY": [y]}, KNOWN)


# -- validator ---------------------------------------------------------------------------


def test_a_well_formed_corroborated_year_is_valid():
    assert check(corroborated()) == []


def test_corroborated_without_corroboration_is_rejected():
    y = corroborated()
    del y["corroboration"]
    errors = check(y)
    assert any("needs a corroboration" in e for e in errors), errors


def test_corroboration_on_a_published_year_is_rejected():
    y = corroborated()
    y["status"] = "confirmed"
    assert any("only allowed when status is 'corroborated'" in e for e in check(y))


def test_fewer_than_three_schools_is_rejected():
    errors = check(corroborated(schools=[school(1), school(2)]))
    assert any("at least 3 schools" in e for e in errors), errors


def test_schools_must_be_distinct():
    errors = check(corroborated(schools=[school(1), school(1), school(2)]))
    assert any("must be distinct" in e for e in errors), errors


@pytest.mark.parametrize(
    ("bad", "fragment"),
    [
        (school(3, name=""), "name must be a non-empty string"),
        (school(3, url="ftp://x"), "url must be http(s)"),
        (school(3, retrieved="6 Dec 2026"), "retrieved must be YYYY-MM-DD"),
        (school(3, urn=12345), "urn must be a string or null"),
        (school(3, typo=1), "unknown key 'typo'"),
        ({k: v for k, v in school(3).items() if k != "type"}, "missing 'type'"),
    ],
)
def test_bad_school_records(bad, fragment):
    errors = check(corroborated(schools=[school(1), school(2), bad]))
    assert any(fragment in e for e in errors), errors


def test_blank_basis_is_rejected():
    assert any("basis must be a non-empty string" in e for e in check(corroborated(basis=" ")))


# -- schema agrees with the validator ------------------------------------------------------

SCHEMA = json.loads((ROOT / "schema/term-dates.schema.json").read_text(encoding="utf-8"))
YEAR_SCHEMA = {**SCHEMA, **SCHEMA["$defs"]["year"]}


def schema_errors(y) -> list[str]:
    return [e.message for e in Draft202012Validator(YEAR_SCHEMA).iter_errors(y)]


def test_schema_accepts_a_corroborated_year():
    assert schema_errors(corroborated()) == []


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda y: y.pop("corroboration"), id="missing corroboration"),
        pytest.param(lambda y: y.update(status="confirmed"), id="corroboration on published"),
        pytest.param(lambda y: y["corroboration"]["schools"].pop(), id="two schools"),
        pytest.param(lambda y: y["corroboration"]["schools"][0].pop("url"), id="school without url"),
    ],
)
def test_schema_rejects_what_the_validator_rejects(mutate):
    y = corroborated()
    mutate(y)
    assert schema_errors(y), "schema accepted it"
    assert check(y), "validator accepted it"


# -- library -----------------------------------------------------------------------------------


def cal(y):
    return dataset({ENGLISH.value: [y]}).calendar(ENGLISH)


def test_year_exposes_the_corroboration():
    y = cal(corroborated()).year("2026-27")
    assert isinstance(y, Year)
    assert y.status is YearStatus.CONFIRMED and y.evidence is Evidence.SCHOOLS and not y.provisional
    assert isinstance(y.corroboration, Corroboration)
    assert y.corroboration.agreed == "all holidays and term dates"
    first = y.corroboration.schools[0]
    assert isinstance(first, CorroboratingSchool)
    assert (first.name, first.urn, first.retrieved) == ("Example Primary 1", "100001", date(2026, 12, 6))
    assert len(y.corroboration.schools) == 3


def test_published_years_have_no_corroboration():
    y = cal(copy.deepcopy(YEAR)).year("2026-27")
    assert y.corroboration is None and y.evidence is Evidence.AUTHORITY


def test_day_reports_its_years_evidence():
    assert cal(corroborated()).day("2026-10-14").year.evidence is Evidence.SCHOOLS


def test_source_status_values():
    assert build.YEAR_STATUS == {"confirmed", "provisional", "corroborated"}
    assert {s.value for s in YearStatus} == {"confirmed", "provisional"}
