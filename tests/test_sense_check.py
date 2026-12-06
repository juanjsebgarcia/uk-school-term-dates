"""The sense check: realistic-data rules, and the real data passes with no errors."""

import copy
import importlib.util
import sys
from datetime import date
from pathlib import Path

import pytest
from _helpers import dataset

from uk_school_term_dates import Authority, Country

SCRIPT = Path(__file__).parent.parent / "scripts/sense_check.py"
spec = importlib.util.spec_from_file_location("sense_check", SCRIPT)
sense = importlib.util.module_from_spec(spec)
sys.modules["sense_check"] = sense  # dataclasses look their module up here
spec.loader.exec_module(sense)

ENGLISH = next(a for a in Authority if a.country == Country.ENGLAND)
YEAR = {
    "academic_year": "2026-27",
    "status": "confirmed",
    "terms": [
        {"name": "Autumn 1", "start": "2026-09-02", "end": "2026-10-23"},
        {"name": "Autumn 2", "start": "2026-11-02", "end": "2026-12-18"},
        {"name": "Spring 1", "start": "2027-01-04", "end": "2027-02-12"},
        {"name": "Spring 2", "start": "2027-02-22", "end": "2027-03-25"},
        {"name": "Summer 1", "start": "2027-04-12", "end": "2027-05-28"},
        {"name": "Summer 2", "start": "2027-06-07", "end": "2027-07-22"},
    ],
    "breaks": [
        {"name": "Autumn half term", "kind": "half_term", "start": "2026-10-26", "end": "2026-10-30"},
    ],
    "closures": [],
    "source": {"url": "https://example.gov.uk", "retrieved": "2026-12-05"},
}


def checked(year, authority):
    data = dataset({authority.value: [year]})
    return sense.check_calendar(data.calendar(authority), "X", data)[0]


def findings(year):
    return checked(year, ENGLISH)


def test_a_normal_english_year_is_clean():
    assert findings(YEAR) == []


@pytest.mark.parametrize(
    ("value", "expected"),
    [(195, None), (198, "WARNING"), (170, "ERROR"), (210, "ERROR")],
)
def test_band(value, expected):
    hit = sense._band(value, (188, 197, 175, 205), "pupil days")
    assert (hit[0] if hit else None) == expected


def test_term_starting_at_a_weekend_is_an_error():
    y = copy.deepcopy(YEAR)
    y["terms"][0]["start"] = "2026-09-05"  # Saturday
    got = [f for f in findings(y) if f.check == "term weekday"]
    assert got and got[0].level == "ERROR"


def test_friday_half_term_start_is_flagged():
    y = copy.deepcopy(YEAR)
    y["terms"][0]["end"] = "2026-10-22"
    y["breaks"][0]["start"] = "2026-10-23"  # Friday, not a bank holiday
    assert any(f.check == "published break start" for f in findings(y))


def test_year_ending_in_june_in_england_is_implausible():
    y = copy.deepcopy(YEAR)
    y["terms"][-1]["end"] = "2027-06-18"
    got = [f for f in findings(y) if f.check == "year edges"]
    assert got and got[0].level == "ERROR"


def test_christmas_must_span_christmas_and_new_year():
    y = copy.deepcopy(YEAR)
    y["breaks"].append({"name": "Christmas", "kind": "christmas", "start": "2026-12-19", "end": "2027-01-03"})
    assert not any(f.check == "christmas" for f in findings(y))
    y["terms"][1]["end"] = "2026-12-29"
    y["terms"][2]["start"] = "2027-01-04"
    y["breaks"][-1] = {"name": "Christmas", "kind": "christmas", "start": "2026-12-30", "end": "2027-01-03"}
    assert any(f.check == "christmas" and f.level == "ERROR" for f in findings(y))


def test_real_data_has_no_errors():
    errors = [f for f in sense.run() if f.level == "ERROR"]
    assert errors == [], "\n".join(f"{f.authority} {f.academic_year} {f.check}: {f.message}" for f in errors)


def test_rules_cover_every_country():
    assert set(sense.RULES) == set(Country)
    assert date(2027, 1, 1)  # keep the import used


# -- published break kind vs its timing (edge case #4) --------------------------------------


SCOTTISH = next(a for a in Authority if a.country == Country.SCOTLAND and not a.is_calendar_area)
NI = next(a for a in Authority if a.country == Country.NORTHERN_IRELAND)


def kind_findings(year, authority=ENGLISH):
    return [f for f in checked(year, authority) if f.check == "break kind"]


def with_christmas(kind, name="Christmas holiday"):
    y = copy.deepcopy(YEAR)
    y["breaks"].append({"name": name, "kind": kind, "start": "2026-12-21", "end": "2027-01-01"})
    return y


def test_mislabelled_christmas_is_warned_with_both_kinds():
    got = kind_findings(with_christmas("half_term", "Half-term holiday"))
    assert len(got) == 1 and got[0].level == "WARNING"
    assert "filed as half_term" in got[0].message and "timing says christmas" in got[0].message


def test_correctly_filed_holiday_is_not_warned():
    assert kind_findings(with_christmas("christmas")) == []


def test_published_other_is_never_warned():
    assert kind_findings(with_christmas("other", "Winter break")) == []


def test_unnamed_gaps_are_not_warned():
    # The Christmas gap here is unpublished, so the build named it; nothing to compare.
    assert kind_findings(YEAR) == []


def test_easter_filed_as_half_term_is_warned():
    y = copy.deepcopy(YEAR)
    y["breaks"].append(
        {"name": "Spring half-term", "kind": "half_term", "start": "2027-03-29", "end": "2027-04-09"}
    )
    got = kind_findings(y)
    assert len(got) == 1 and "timing says easter" in got[0].message


def test_two_week_english_october_half_term_is_not_warned():
    y = copy.deepcopy(YEAR)
    y["terms"][0]["end"] = "2026-10-16"
    y["breaks"][0] = {
        "name": "Autumn half term",
        "kind": "half_term",
        "start": "2026-10-19",
        "end": "2026-10-30",
    }
    assert kind_findings(y) == []


def test_scottish_october_week_and_february_mid_term_are_not_warned():
    y = copy.deepcopy(YEAR)
    y["breaks"][0] = {
        "name": "October week",
        "kind": "half_term",
        "start": "2026-10-26",
        "end": "2026-10-30",
    }
    y["breaks"].append({"name": "Mid-term", "kind": "half_term", "start": "2027-02-15", "end": "2027-02-19"})
    assert kind_findings(y, SCOTTISH) == []


def test_northern_ireland_february_mid_term_is_not_warned():
    y = copy.deepcopy(YEAR)
    y["breaks"].append({"name": "Mid-term", "kind": "half_term", "start": "2027-02-15", "end": "2027-02-19"})
    assert [f for f in kind_findings(y, NI) if "Mid-term" in f.message] == []


def test_real_data_has_no_kind_mismatches():
    assert [f for f in sense.run() if f.check == "break kind"] == []
