"""schema/bundle.schema.json: the published bundle validates, broken bundles do not, and the
schema's enums stay in step with the build's constants."""

import copy
import json

import pytest
from _helpers import ROOT, load_script
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

build = load_script("build")

TERM_SCHEMA = json.loads((ROOT / "schema/term-dates.schema.json").read_text(encoding="utf-8"))
BUNDLE_SCHEMA = json.loads((ROOT / "schema/bundle.schema.json").read_text(encoding="utf-8"))
REGISTRY = Registry().with_resources(
    [(s["$id"], Resource.from_contents(s)) for s in (TERM_SCHEMA, BUNDLE_SCHEMA)]
)
VALIDATOR = Draft202012Validator(BUNDLE_SCHEMA, registry=REGISTRY)
BUNDLE = json.loads((ROOT / "public/uk-school-term-dates.json").read_text(encoding="utf-8"))


def errors(bundle):
    return [e.message for e in VALIDATOR.iter_errors(bundle)]


def test_schemas_are_valid_json_schema():
    Draft202012Validator.check_schema(BUNDLE_SCHEMA)
    Draft202012Validator.check_schema(TERM_SCHEMA)


def test_published_bundle_validates():
    assert errors(BUNDLE) == []


def test_schema_ids_are_siblings():
    assert BUNDLE_SCHEMA["$id"].rsplit("/", 1)[0] == TERM_SCHEMA["$id"].rsplit("/", 1)[0]
    assert "uk-school-term-dates" in BUNDLE_SCHEMA["$id"]


def mutate(fn):
    b = copy.deepcopy(BUNDLE)
    fn(b)
    return b


def first_year(b):
    return next(a for a in b["authorities"] if a["calendars"])["calendars"][0]["years"][0]


@pytest.mark.parametrize(
    "breakage",
    [
        pytest.param(lambda b: b.pop("version"), id="no version"),
        pytest.param(lambda b: b.update(version="1.0.0"), id="not calver"),
        pytest.param(lambda b: b.update(schema_version=2), id="unknown schema_version"),
        pytest.param(lambda b: b.update(extra=1), id="unknown top-level key"),
        pytest.param(lambda b: b.pop("last_academic_year"), id="no last academic year"),
        pytest.param(lambda b: b["authorities"][0].pop("name"), id="authority without name"),
        pytest.param(lambda b: b["authorities"][0].update(country="mars"), id="bad country"),
        pytest.param(lambda b: b["authorities"][0].update(dates_set_by="maybe"), id="bad dates_set_by"),
        pytest.param(lambda b: b["authorities"][0].update(typo=1), id="unknown authority key"),
        pytest.param(lambda b: b["authorities"][0].update(school_discretion_days=-1), id="negative days"),
        pytest.param(lambda b: b["authorities"][0].update(abolished_on="1 April 2027"), id="bad abolished"),
        pytest.param(lambda b: b["authorities"][0]["calendars"][0].update(phase="any"), id="phase any"),
        pytest.param(lambda b: first_year(b).update(status="corroborated"), id="source status leaked"),
        pytest.param(lambda b: first_year(b).update(evidence="rumour"), id="bad evidence"),
        pytest.param(lambda b: first_year(b)["breaks"][0].update(kind="october_week"), id="old break kind"),
        pytest.param(lambda b: first_year(b)["breaks"][0].pop("inferred"), id="break without inferred"),
        pytest.param(
            lambda b: first_year(b)["closures"].append({"date": "2027-05-03", "kind": "x", "name": ""}),
            id="bad closure kind",
        ),
        pytest.param(lambda b: first_year(b).update(bank_holidays_open=[]), id="old field"),
        pytest.param(lambda b: b["bank_holidays"]["divisions"].pop("scotland"), id="missing division"),
        pytest.param(
            lambda b: b["bank_holidays"]["divisions"]["scotland"][0].update(date="2027/01/01"),
            id="bad bank holiday date",
        ),
    ],
)
def test_broken_bundles_are_rejected(breakage):
    assert errors(mutate(breakage)), "schema accepted a broken bundle"


def _enum(path):
    node = BUNDLE_SCHEMA["$defs"]
    for key in path:
        node = node[key]
    return set(node["enum"])


def test_enums_match_build_constants():
    assert _enum(["authority", "properties", "dates_set_by"]) == build.DATES_SET_BY
    assert _enum(["authority", "properties", "country"]) == set(build.COUNTRIES)
    year = BUNDLE_SCHEMA["$defs"]["year"]["properties"]
    assert set(year["breaks"]["items"]["properties"]["kind"]["enum"]) == build.BREAK_KINDS
    assert set(year["closures"]["items"]["properties"]["kind"]["enum"]) == build.CLOSURE_KINDS


def test_every_authority_key_is_described():
    schema_keys = set(BUNDLE_SCHEMA["$defs"]["authority"]["properties"])
    seen = {k for a in BUNDLE["authorities"] for k in a}
    assert seen == schema_keys
