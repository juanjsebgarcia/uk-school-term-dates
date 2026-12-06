from uk_school_term_dates import ENGLAND, NORTHERN_IRELAND, REGIONS, SCOTLAND, UK, WALES, Authority, Country


def test_country_sets_partition_uk():
    sets = [ENGLAND, SCOTLAND, WALES, NORTHERN_IRELAND]
    assert frozenset().union(*sets) == UK
    assert sum(len(s) for s in sets) == len(UK)


def test_member_prefix_matches_country():
    for a in Authority:
        assert a.name.startswith(a.country.name + "_")
        assert a.value == a.name


def test_regions_are_english():
    for members in REGIONS.values():
        assert members <= ENGLAND


def test_division_follows_country():
    for a in Authority:
        expected = {
            Country.ENGLAND: "england-and-wales",
            Country.WALES: "england-and-wales",
            Country.SCOTLAND: "scotland",
            Country.NORTHERN_IRELAND: "northern-ireland",
        }[a.country]
        assert a.bank_holiday_division == expected


def test_version_is_calver():
    import re

    import uk_school_term_dates

    assert re.match(r"^20\d{2}\.(1[0-2]|[1-9])\.\d+$", uk_school_term_dates.__version__)


def _build():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("build", Path(__file__).parent.parent / "scripts/build.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    return build


def test_build_vocabularies_match_the_enums():
    from uk_school_term_dates import BreakKind, ClosureKind, DatesSetBy, Phase

    build = _build()
    assert build.BREAK_KINDS == {k.value for k in BreakKind}
    assert build.CLOSURE_KINDS == {k.value for k in ClosureKind}
    assert build.DATES_SET_BY == {k.value for k in DatesSetBy}
    assert build.PHASES == {v.value for v in Phase} - {"any"}


# -- lookups and register properties ----------------------------------------------

import pytest  # noqa: E402

from uk_school_term_dates import DatesSetBy  # noqa: E402


@pytest.mark.parametrize(
    "text, expected",
    [
        ("surrey", {Authority.ENGLAND_SURREY}),
        ("Surrey County Council", {Authority.ENGLAND_SURREY}),
        ("kingston", {Authority.ENGLAND_KINGSTON_UPON_HULL, Authority.ENGLAND_KINGSTON_UPON_THAMES}),
        ("Kingston upon Thames", {Authority.ENGLAND_KINGSTON_UPON_THAMES}),
        ("kings", {Authority.ENGLAND_KINGSTON_UPON_HULL, Authority.ENGLAND_KINGSTON_UPON_THAMES}),
        ("Brighton & Hove", {Authority.ENGLAND_BRIGHTON_AND_HOVE}),
        ("arran", {Authority.SCOTLAND_NORTH_AYRSHIRE_ARRAN}),
        ("edinburgh", {Authority.SCOTLAND_EDINBURGH}),
    ],
)
def test_search_returns_every_match(text, expected):
    assert set(Authority.search(text)) == expected


def test_search_is_sorted_and_never_chooses():
    got = Authority.search("KINGSTON")
    assert got == (Authority.ENGLAND_KINGSTON_UPON_HULL, Authority.ENGLAND_KINGSTON_UPON_THAMES)
    north_ayrshire = Authority.search("North Ayrshire")
    assert Authority.SCOTLAND_NORTH_AYRSHIRE in north_ayrshire and list(north_ayrshire) == sorted(
        north_ayrshire
    )


@pytest.mark.parametrize("text", ["nowhere at all", "", "   ", "ston"])  # "ston" is mid-word
def test_search_with_no_match_is_empty(text):
    assert Authority.search(text) == ()


def test_every_authority_finds_itself_by_own_name():
    for a in Authority:
        assert a in Authority.search(a.display_name)
        assert a in Authority.search(a.place_name)


def test_by_gss_round_trips():
    for a in Authority:
        if a.gss_code and not a.is_calendar_area:
            assert Authority.by_gss(a.gss_code) is a
            assert Authority.by_gss(a.gss_code.lower()) is a
    with pytest.raises(LookupError):
        Authority.by_gss("E99999999")


def test_region_is_an_enum_in_england_only():
    from uk_school_term_dates import Region

    london = [a for a in Authority if a.region is Region.LONDON]
    assert Authority.ENGLAND_CAMDEN in london and len(london) == 33
    assert set(london) == REGIONS[Region.LONDON] == REGIONS["London"]
    assert len(Region) == 9 and set(REGIONS) == set(Region)
    for a in Authority:
        assert (a.region is None) == (a.country is not Country.ENGLAND), a
    assert not hasattr(Authority, "in_region") and not hasattr(Authority, "in_country")
    assert Authority.find is str.find  # only the str method: no guessing lookup


def test_register_properties():
    s = Authority.ENGLAND_SURREY
    assert s.name == "ENGLAND_SURREY"  # the enum name; the authority's own name is display_name
    assert s.display_name == "Surrey County Council"
    assert s.place_name == "Surrey"
    assert s.gss_code == "E10000030"
    assert s.region is __import__("uk_school_term_dates").Region.SOUTH_EAST
    assert s.dates_set_by is DatesSetBy.AUTHORITY
    assert Authority.ENGLAND_CITY_OF_LONDON.dates_set_by is DatesSetBy.SOLE_SCHOOL
    assert Authority.ENGLAND_CITY_OF_LONDON.sole_school.name
    assert Authority.ENGLAND_PLYMOUTH.school_discretion_days == 3
    assert s.school_discretion_days is None


def test_parent_and_calendar_areas_agree():
    arran = Authority.SCOTLAND_NORTH_AYRSHIRE_ARRAN
    assert arran.is_calendar_area and arran.parent is Authority.SCOTLAND_NORTH_AYRSHIRE
    assert Authority.SCOTLAND_NORTH_AYRSHIRE.calendar_areas == (arran,)
    for a in Authority:
        for child in a.calendar_areas:
            assert child.parent is a
