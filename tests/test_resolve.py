"""Build time: how source years become the resolved, answerable calendar."""

import copy
from datetime import date

import pytest
from _helpers import ENGLISH, NI, SCOTTISH, WELSH, YEAR, dataset, make_year, shifted, with_primary_phase

from uk_school_term_dates import (
    Authority,
    BreakKind,
    ClosureKind,
    DateNotCovered,
    Evidence,
    Phase,
    Reason,
    YearStatus,
)


def cal(years, authority=ENGLISH, **kw):
    return dataset({authority.value: years}, **kw).calendar(authority)


# -- breaks ---------------------------------------------------------------------


def test_breaks_run_from_term_to_term_with_the_published_dates_kept():
    c = cal([YEAR])
    half = c.break_on("2026-10-28")
    assert (half.start, half.end) == (date(2026, 10, 24), date(2026, 11, 1))  # weekends included
    assert (half.published_start, half.published_end) == (date(2026, 10, 26), date(2026, 10, 30))
    assert half.name == "Autumn half term" and half.kind is BreakKind.HALF_TERM and not half.inferred


def test_an_unnamed_gap_is_named_by_timing_and_marked_inferred():
    y = copy.deepcopy(YEAR)
    y["breaks"] = [b for b in y["breaks"] if b["kind"] != "christmas"]
    xmas = cal([y]).break_on("2026-12-25")
    assert xmas.inferred and xmas.kind is BreakKind.CHRISTMAS and xmas.published_start is None


def test_a_one_day_published_holiday_does_not_name_the_whole_break():
    y = copy.deepcopy(YEAR)
    y["breaks"].append({"name": "Good Friday", "kind": "other", "start": "2027-03-26", "end": "2027-03-26"})
    y["terms"][3]["end"] = "2027-03-25"
    assert cal([y]).break_on("2027-04-01").name == "Easter"


def test_no_break_is_made_across_a_year_that_is_not_held():
    c = cal([YEAR, shifted(YEAR, 2)])
    assert not c.covers("2028-08-15")
    with pytest.raises(DateNotCovered) as e:
        c.day("2028-03-01")
    assert e.value.missing_academic_year == "2027-28"


def test_summer_after_the_last_held_year_runs_to_31_july_or_the_published_end():
    published = cal([YEAR]).break_on("2027-08-31")  # published summer to 31 August
    assert published.end == date(2027, 8, 31) and published.kind is BreakKind.SUMMER
    y = copy.deepcopy(YEAR)
    y["breaks"] = [b for b in y["breaks"] if b["kind"] != "summer"]
    c = cal([y])
    tail = c.break_on("2027-07-22")
    assert (tail.start, tail.end, tail.inferred) == (date(2027, 7, 22), date(2027, 7, 31), True)
    with pytest.raises(DateNotCovered) as e:
        c.day("2027-08-01")
    assert e.value.missing_academic_year == "2027-28"


def test_summer_between_held_years_ends_the_day_before_the_next_term():
    c = cal([YEAR, shifted(YEAR, 1)])
    s = c.break_on("2027-08-10")
    assert s.end == date(2027, 9, 2) and s.year == "2026-27"


# -- closures -------------------------------------------------------------------


@pytest.mark.parametrize("authority", [ENGLISH, WELSH, NI])
def test_bank_holidays_in_term_become_closures_outside_scotland(authority):
    c = cal([YEAR], authority)
    may = c.day("2027-05-03")
    assert not may.open and may.reason is Reason.CLOSURE
    assert may.closure.kind is ClosureKind.BANK_HOLIDAY and may.closure.name == "Early May bank holiday"
    assert c.day("2027-03-26").closure.name == "Good Friday"


def test_scotland_closes_only_on_what_the_council_lists():
    c = cal([YEAR], SCOTTISH)
    assert c.is_open("2027-05-03")  # a Scottish bank holiday, not listed: a school day
    y = copy.deepcopy(YEAR)
    y["closures"].append({"date": "2027-05-03", "name": "May Day", "kind": "bank_holiday"})
    assert cal([y], SCOTTISH).day("2027-05-03").closure.kind is ClosureKind.BANK_HOLIDAY


def test_a_policy_exception_keeps_schools_open_on_a_bank_holiday():
    c = cal([YEAR], policy={"bank_holidays_open": {ENGLISH.value: {"2027-05-03": "open by agreement"}}})
    assert c.is_open("2027-05-03")
    assert not c.is_open("2027-03-26")


def test_the_councils_own_closure_wins_over_the_bank_holiday_name():
    y = copy.deepcopy(YEAR)
    y["closures"].append({"date": "2027-05-03", "name": "Staff day", "kind": "in_service"})
    assert cal([y]).day("2027-05-03").closure.kind is ClosureKind.IN_SERVICE


def test_closures_outside_terms_are_not_published():
    y = copy.deepcopy(YEAR)
    y["closures"].append({"date": "2026-09-01", "name": "INSET", "kind": "in_service"})
    assert all(c.date != date(2026, 9, 1) for c in cal([y]).closures)


def test_a_year_the_bank_holidays_do_not_reach_fails_the_build():
    resolve = __import__("_helpers").load_script("resolve")
    with pytest.raises(ValueError, match="bank holidays"):
        resolve.resolve_calendar(
            [shifted(YEAR, 10)], "england", {}, True, set(), (date(2021, 1, 1), date(2029, 12, 31))
        )


# -- provenance -------------------------------------------------------------------


def test_status_and_evidence():
    prov = dict(YEAR, status="provisional")
    y = cal([prov]).year("2026-27")
    assert y.status is YearStatus.PROVISIONAL and y.provisional and y.evidence is Evidence.AUTHORITY
    sole = Authority.ENGLAND_CITY_OF_LONDON
    assert cal([YEAR], sole).year("2026-27").evidence is Evidence.SOLE_SCHOOL


def test_checked_by_hand_comes_from_the_notes():
    y = dict(YEAR, notes="Read in a browser: the site blocks downloads.")
    assert cal([y]).year("2026-27").source.checked_by_hand
    assert not cal([YEAR]).year("2026-27").source.checked_by_hand


# -- calendar areas -----------------------------------------------------------------

ARRAN, NA = Authority.SCOTLAND_NORTH_AYRSHIRE_ARRAN, Authority.SCOTLAND_NORTH_AYRSHIRE


def test_an_area_inherits_its_parents_years_and_says_so():
    own = copy.deepcopy(YEAR)
    own["breaks"][0].update(start="2026-10-19")
    own["terms"][0]["end"] = "2026-10-16"
    data = dataset({NA.value: [YEAR, shifted(YEAR, 1)], ARRAN.value: [own]})
    c = data.calendar(ARRAN)
    assert [(y.label, y.inherited_from) for y in c.years] == [("2026-27", None), ("2027-28", NA)]
    assert c.break_on("2026-10-19") and not data.calendar(NA).break_on("2026-10-19")


# -- phases ---------------------------------------------------------------------------


def test_phases_get_their_own_calendars_and_a_combined_one():
    data = dataset({ENGLISH.value: [with_primary_phase()]})
    combined, primary, secondary = (data.calendar(ENGLISH, p) for p in (None, Phase.PRIMARY, Phase.SECONDARY))
    assert combined.phases == (Phase.SECONDARY, Phase.PRIMARY)
    assert data.calendar(ENGLISH, Phase.ANY) is combined
    # 8 June 2027: secondaries back, primaries on their Whit break.
    assert secondary.is_open("2027-06-08") and not primary.is_open("2027-06-08")
    d = combined.day("2027-06-08")
    assert not d.open and d.reason is Reason.TERM_BREAK and d.phase is Phase.PRIMARY
    # 27 July: secondaries finished on the 21st, primaries in until the 28th.
    assert combined.day("2027-07-27").phase is Phase.SECONDARY
    assert combined.day("2026-10-01").phase is None  # both open: nothing differs


def test_combined_lookups_agree_with_each_other():
    c = dataset({ENGLISH.value: [with_primary_phase()]}).calendar(ENGLISH)
    for d in c.days(c.coverage[0][0], c.coverage[-1][1]):
        assert (d.term is None) == (c.break_on(d.date) is not None)
        assert d.school_break == c.break_on(d.date) and d.term == c.term_on(d.date)


def test_asking_a_single_calendar_authority_for_a_phase_gives_its_calendar():
    data = dataset({ENGLISH.value: [YEAR]})
    assert data.calendar(ENGLISH, Phase.PRIMARY) is not None
    assert data.calendar(ENGLISH, Phase.PRIMARY).phase is None


def test_mid_year_inline_variants_are_simply_data():
    y = make_year("2026-27", terms=[("T", "2026-09-01", "2027-07-20")])
    assert cal([y]).year("2026-27").terms[0].name == "T"
