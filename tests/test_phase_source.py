"""E: data/phases.json is the one source of truth for calendar phases; the enum,
the validator and the JSON Schema are generated from it."""

from __future__ import annotations

import json

import pytest
from _helpers import ROOT, load_script

from uk_school_term_dates import Phase, phases

build = load_script("build")
RECORDS = json.loads((ROOT / "data/phases.json").read_text(encoding="utf-8"))


def test_enum_is_any_plus_the_file_in_order():
    assert [v.name for v in Phase] == ["ANY", *[r["id"] for r in RECORDS]]
    assert [v.value for v in Phase] == ["any", *[r["value"] for r in RECORDS]]


def test_validator_set_is_the_file():
    assert build.PHASES == {r["value"] for r in RECORDS}


def test_schema_enums_are_the_file():
    schema = json.loads((ROOT / "schema/term-dates.schema.json").read_text(encoding="utf-8"))
    props = schema["$defs"]["year"]["properties"]
    values = [r["value"] for r in RECORDS]
    assert props["base_phase"]["enum"] == values
    assert props["phases"]["propertyNames"]["enum"] == values


def test_generated_module_is_up_to_date_with_docstrings():
    assert (ROOT / "src/uk_school_term_dates/phases.py").read_text(encoding="utf-8") == build.render_phases(
        RECORDS
    )
    source = (ROOT / "src/uk_school_term_dates/phases.py").read_text(encoding="utf-8")
    for r in RECORDS:
        assert f'    """{r["description"]}"""' in source
    assert phases.Phase is Phase


def test_render_schema_is_a_fixed_point():
    assert build.render_schema(RECORDS) == (ROOT / "schema/term-dates.schema.json").read_text(
        encoding="utf-8"
    )


@pytest.mark.parametrize(
    ("records", "fragment"),
    [
        ({}, "expected a JSON array"),
        ([{"id": "X", "value": "x"}], "needs exactly the keys id, value, description"),
        ([{"id": "lower", "value": "lower", "description": "d"}], "must be UPPER_SNAKE"),
        ([{"id": "ANY", "value": "any", "description": "d"}], "ANY is built in"),
        ([{"id": "INFANT", "value": "infants", "description": "d"}], "value must be the id in lower case"),
        ([{"id": "INFANT", "value": "infant", "description": " "}], "description is required"),
        ([{"id": "INFANT", "value": "infant", "description": 'say "hi"'}], "must not contain double quotes"),
        (
            [
                {"id": "INFANT", "value": "infant", "description": "d"},
                {"id": "INFANT", "value": "infant", "description": "d"},
            ],
            "duplicate id INFANT",
        ),
    ],
)
def test_phases_file_validation(records, fragment):
    errors = build.validate_phases(records)
    assert any(fragment in e for e in errors), errors


def test_the_real_file_is_valid():
    assert build.validate_phases(RECORDS) == []


def test_adding_a_phase_flows_to_enum_and_schema():
    extra = [*RECORDS, {"id": "INFANT", "value": "infant", "description": "Infant schools."}]
    assert '    INFANT = "infant"\n    """Infant schools."""' in build.render_phases(extra)
    schema = json.loads(build.render_schema(extra))
    assert schema["$defs"]["year"]["properties"]["base_phase"]["enum"][-1] == "infant"
