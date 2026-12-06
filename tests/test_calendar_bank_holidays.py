"""Calendar.is_bank_holiday / bank_holiday_on: the bank-holiday question on its own,
independent of whether schools are open, from the calendar's own data release."""

import copy
import json

import pytest
from _helpers import ROOT

import uk_school_term_dates as utd
from uk_school_term_dates import Authority, BankHolidayDivision, DateNotCovered

BUNDLE = json.loads((ROOT / "public/uk-school-term-dates.json").read_text(encoding="utf-8"))


def test_scottish_bank_holiday_can_be_a_school_day():
    edinburgh = utd.calendar(Authority.SCOTLAND_EDINBURGH)
    assert edinburgh.is_bank_holiday("2026-11-30")
    assert edinburgh.bank_holiday_on("2026-11-30").name.startswith("St Andrew")
    assert edinburgh.is_open("2026-11-30")  # the council keeps it as a school day


def test_english_bank_holiday_in_term_is_closed_and_a_bank_holiday():
    surrey = utd.calendar(Authority.ENGLAND_SURREY)
    assert surrey.is_bank_holiday("2027-05-03")
    assert not surrey.is_open("2027-05-03")
    assert not surrey.is_bank_holiday("2027-05-04")
    assert surrey.bank_holiday_on("2027-05-04") is None


def test_division_follows_the_authority():
    assert utd.calendar(Authority.SCOTLAND_GLASGOW).bank_holiday_division is BankHolidayDivision.SCOTLAND
    cardiff = utd.calendar(Authority.WALES_CARDIFF)
    assert cardiff.bank_holiday_division is BankHolidayDivision.ENGLAND_AND_WALES
    ni = utd.calendar(Authority.NORTHERN_IRELAND_EDUCATION_AUTHORITY)
    assert ni.bank_holiday_division is BankHolidayDivision.NORTHERN_IRELAND
    assert ni.is_bank_holiday("2027-03-17")  # St Patrick's Day
    assert not utd.calendar(Authority.ENGLAND_SURREY).is_bank_holiday("2027-03-17")


def test_works_beyond_term_dates_but_not_beyond_the_table():
    surrey = utd.calendar(Authority.ENGLAND_SURREY)
    first, last = utd.load().bank_holidays.coverage
    assert surrey.is_bank_holiday(f"{last.year}-12-25")  # past the term-date window
    with pytest.raises(DateNotCovered):
        surrey.is_bank_holiday(f"{last.year + 1}-01-01")
    with pytest.raises(DateNotCovered):
        surrey.bank_holiday_on(f"{first.year - 1}-12-25")


def test_phase_calendars_answer_too():
    primary = utd.calendar(Authority.ENGLAND_STOCKPORT, phase=utd.Phase.PRIMARY)
    assert primary.is_bank_holiday("2027-05-31")


def test_a_loaded_bundle_uses_its_own_table():
    raw = copy.deepcopy(BUNDLE)
    events = raw["bank_holidays"]["divisions"]["scotland"]
    raw["bank_holidays"]["divisions"]["scotland"] = [e for e in events if e["date"] != "2026-11-30"]
    data = utd.load(raw)
    assert not data.calendar(Authority.SCOTLAND_EDINBURGH).is_bank_holiday("2026-11-30")
    assert utd.calendar(Authority.SCOTLAND_EDINBURGH).is_bank_holiday("2026-11-30")  # packaged unchanged
