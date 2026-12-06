"""Loading data releases, and the bank-holiday reference table."""

import json
from datetime import date

import pytest
from _helpers import ROOT

import uk_school_term_dates as utd
from uk_school_term_dates import BankHolidayDivision, DateNotCovered, UnsupportedBundle

PUBLIC = ROOT / "public/uk-school-term-dates.json"


def test_packaged_data_is_the_public_bundle():
    packaged = (ROOT / "src/uk_school_term_dates/data/uk-school-term-dates.json").read_text(encoding="utf-8")
    assert packaged == PUBLIC.read_text(encoding="utf-8")


def test_load_from_path_or_dict_matches_the_packaged_data():
    a, b = utd.load(PUBLIC), utd.load(json.loads(PUBLIC.read_text(encoding="utf-8")))
    p = utd.load()
    assert a.version == b.version == p.version and a.ids == p.ids
    assert utd.load() is p  # cached
    assert a.calendar("ENGLAND_SURREY").coverage == p.calendar("ENGLAND_SURREY").coverage


def test_header():
    d = utd.load()
    assert d.schema_version == 1 and d.licence == "CC-BY-4.0" and "CC BY 4.0" in d.attribution
    assert d.last_academic_year == json.loads((ROOT / "data/policy.json").read_text())["last_academic_year"]


@pytest.mark.parametrize(
    "raw, fragment",
    [
        ([], "not a uk-school-term-dates bundle"),
        ({}, "no schema_version"),
        ({"schema_version": 2}, "Upgrade"),
    ],
)
def test_unsupported_bundles(raw, fragment):
    with pytest.raises(UnsupportedBundle, match=fragment):
        utd.Dataset(raw) if not isinstance(raw, dict) else utd.load(raw)


def test_incomplete_bundle(tmp_path):
    with pytest.raises(UnsupportedBundle, match="missing"):
        utd.load({"schema_version": 1})
    bad = tmp_path / "x.json"
    bad.write_text("{nope", encoding="utf-8")
    with pytest.raises(UnsupportedBundle, match="not JSON"):
        utd.load(bad)


def test_a_newer_bundle_may_name_authorities_the_enum_does_not_know():
    raw = json.loads(PUBLIC.read_text(encoding="utf-8"))
    surrey = next(a for a in raw["authorities"] if a["id"] == "ENGLAND_SURREY")
    raw["authorities"].append({**surrey, "id": "ENGLAND_NEW_UNITARY", "name": "New Unitary Council"})
    c = utd.load(raw).calendar("ENGLAND_NEW_UNITARY")
    assert c.authority == "ENGLAND_NEW_UNITARY" and c.name == "New Unitary Council"


# -- bank holidays ---------------------------------------------------------------

BH = utd.load().bank_holidays
EW, SC, NI = (
    BankHolidayDivision.ENGLAND_AND_WALES,
    BankHolidayDivision.SCOTLAND,
    BankHolidayDivision.NORTHERN_IRELAND,
)


def test_bank_holiday_lookups():
    assert BH.on("2027-05-03", EW).name == "Early May bank holiday"
    assert BH.on("2026-11-30", SC).name.startswith("St Andrew")
    assert BH.on("2026-11-30", EW) is None
    assert BH.is_bank_holiday("2027-03-17", NI) and not BH.is_bank_holiday("2027-03-17", "england-and-wales")
    assert [b.date for b in BH.list(EW, 2027)][0] == date(2027, 1, 1)


def test_bank_holidays_never_guess_past_the_table():
    first, last = BH.coverage
    assert first.month == first.day == 1 and (last.month, last.day) == (12, 31)
    with pytest.raises(DateNotCovered):
        BH.on(date(last.year + 1, 1, 1), EW)
    with pytest.raises(DateNotCovered):
        BH.list(EW, last.year + 1)
