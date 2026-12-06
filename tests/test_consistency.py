"""Small invariants across the package."""

from datetime import date, datetime

import pytest
from _helpers import ENGLISH, YEAR, dataset

CAL = dataset({ENGLISH.value: [YEAR]}).calendar(ENGLISH)


@pytest.mark.parametrize("day", ["2026-10-28", date(2026, 10, 28), datetime(2026, 10, 28, 9, 30)])
def test_break_and_term_contains_accept_date_like(day):
    half_term = CAL.break_on("2026-10-28")
    assert day in half_term
    assert day not in CAL.terms[0]
    assert None not in half_term and "not a date" not in half_term


def test_py_typed_ships_with_the_package():
    from importlib.resources import files

    assert files("uk_school_term_dates").joinpath("py.typed").is_file()


def test_generated_header_names_the_real_script():
    from _helpers import ROOT

    head = (ROOT / "src/uk_school_term_dates/authorities.py").read_text(encoding="utf-8")[:300]
    assert "scripts/build.py" in head and "build_enum" not in head
