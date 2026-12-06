"""The last academic year a release publishes, and the policy file that sets it."""

import json
import subprocess
import sys

import pytest
from _helpers import ROOT, YEAR, load_script

import uk_school_term_dates as utd
from uk_school_term_dates import DateNotCovered

build = load_script("build")
POLICY = json.loads((ROOT / "data/policy.json").read_text(encoding="utf-8"))
LAST = POLICY["last_academic_year"]
GOOD = {
    "last_academic_year": "2028-29",
    "minimum_years_ahead": 1,
    "bank_holiday_closures": {"england": True, "wales": True, "northern_ireland": True, "scotland": False},
    "bank_holidays_open": {},
}


def test_policy_file_is_valid():
    policy, errors = build.load_policy()
    assert errors == [] and policy == POLICY
    assert POLICY["bank_holiday_closures"]["scotland"] is False  # councils list their own


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        ({"last_academic_year": "2028-30"}, "academic year"),
        ({"last_academic_year": "2028"}, "academic year"),
        ({"minimum_years_ahead": -1}, "non-negative"),
        ({"minimum_years_ahead": True}, "non-negative"),
        ({"bank_holiday_closures": {"england": True}}, "each country"),
        ({"bank_holiday_closures": {**GOOD["bank_holiday_closures"], "wales": "yes"}}, "each country"),
        ({"bank_holidays_open": {"ENGLAND_SURREY": ["2027-05-03"]}}, "reason"),
        ({"bank_holidays_open": {"ENGLAND_SURREY": {"3 May": "x"}}}, "reason"),
        ({"x": 1}, "exactly"),
        ({"window_end": "2028-29"}, "exactly"),
    ],
)
def test_bad_policy_is_rejected(tmp_path, change, fragment):
    path = tmp_path / "policy.json"
    path.write_text(json.dumps({**GOOD, **change}), encoding="utf-8")
    _, errors = build.load_policy(path)
    assert any(fragment in e for e in errors), errors


def test_within_window_drops_later_years_and_empty_authorities():
    years = [dict(YEAR, academic_year=y) for y in ("2026-27", "2027-28", "2028-29", "2029-30")]
    data = {"A": years, "B": [dict(YEAR, academic_year="2030-31")]}
    out = build.within_window(data, "2028-29")
    assert [y["academic_year"] for y in out["A"]] == ["2026-27", "2027-28", "2028-29"]
    assert "B" not in out
    assert [y["academic_year"] for y in data["A"]][-1] == "2029-30"  # input untouched


def test_published_data_stops_at_the_last_academic_year():
    bundle = json.loads((ROOT / "public/uk-school-term-dates.json").read_text(encoding="utf-8"))
    assert bundle["last_academic_year"] == LAST == utd.load().last_academic_year
    labels = [y["label"] for a in bundle["authorities"] for c in a["calendars"] for y in c["years"]]
    assert max(labels) == LAST


def test_raw_data_keeps_years_beyond_it():
    years = json.loads((ROOT / "data/term_dates/ENGLAND_LEICESTERSHIRE.json").read_text(encoding="utf-8"))[
        "years"
    ]
    assert max(y["academic_year"] for y in years) > LAST


def test_past_the_last_academic_year_the_error_says_so():
    cal = utd.calendar("ENGLAND_LEICESTERSHIRE")
    with pytest.raises(DateNotCovered) as e:
        cal.day(f"{int(LAST[:4]) + 1}-10-01")
    assert e.value.beyond_last_academic_year and LAST in str(e.value)


def test_build_is_deterministic():
    """--check twice gives the same answer; nothing depends on today."""
    for _ in range(2):
        out = subprocess.run(
            [sys.executable, str(ROOT / "scripts/build.py"), "--check"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        assert out.returncode == 0, out.stderr


def test_coverage_report_shows_last_year_and_minimum():
    report = load_script("coverage_report")
    report.main()
    text = (ROOT / "docs/coverage.md").read_text(encoding="utf-8")
    assert f"Last academic year published: **{LAST}**" in text
    assert "## Below the minimum" in text
    beyond = text.split("## Held beyond the window")[1].split("##")[0]
    assert "ENGLAND_LEICESTERSHIRE" in beyond


def test_refresh_checklist_mentions_moving_it():
    out = subprocess.run(
        [sys.executable, str(ROOT / "scripts/refresh_checklist.py"), "--today", "2027-08-15"],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert out.returncode == 0, out.stderr
    assert f"`last_academic_year` on one year, {LAST} ->" in out.stdout
