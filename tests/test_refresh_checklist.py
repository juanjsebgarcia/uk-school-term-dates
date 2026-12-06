"""scripts/refresh_checklist.py: the human checklist opened as an issue before each refresh."""

from datetime import date

import pytest
from _helpers import ROOT, load_script

checklist = load_script("refresh_checklist")


@pytest.mark.parametrize(
    ("today", "wanted"),
    [
        ("2027-02-15", "2027-28"),
        ("2027-08-15", "2027-28"),
        ("2027-09-01", "2027-28"),
        ("2027-09-02", "2028-29"),
        ("2027-12-31", "2028-29"),
    ],
)
def test_upcoming_academic_year(today, wanted):
    assert checklist.upcoming_academic_year(date.fromisoformat(today)) == wanted


@pytest.mark.parametrize(
    ("today", "version"),
    [("2027-02-15", "2027.3.0"), ("2027-08-15", "2027.9.0"), ("2027-12-10", "2028.1.0")],
)
def test_release_version_is_the_month_after(today, version):
    assert checklist.release_version(date.fromisoformat(today)) == version


REGISTER = [
    {
        "id": "ENGLAND_A",
        "dates_set_by": "authority",
        "sources": [{"url": "https://a.gov.uk", "origin": "authority"}],
    },
    {
        "id": "ENGLAND_B",
        "dates_set_by": "authority",
        "sources": [
            {"url": "https://b.gov.uk/page", "origin": "authority", "fetch": "blocked"},
            {"url": "https://b.gov.uk/x.pdf", "origin": "other_official", "fetch": "ok"},
        ],
    },
    {"id": "ENGLAND_NONE", "dates_set_by": "nobody", "sources": []},
    {"id": "SCOTLAND_P", "dates_set_by": "authority", "sources": []},
    {"id": "SCOTLAND_P_ISLAND", "dates_set_by": "authority", "parent": "SCOTLAND_P", "sources": []},
]


def year(ay, *, sha=True, notes=""):
    src = {"url": "https://x.gov.uk", "retrieved": "2026-12-05"}
    if sha:
        src["sha256"] = "0" * 64
    return {"academic_year": ay, "source": src, "notes": notes}


TERM_DATES = {
    "ENGLAND_A": [year("2026-27"), year("2027-28")],
    "ENGLAND_B": [year("2026-27", sha=False, notes="Read in a browser; the site blocks automated fetches.")],
    "SCOTLAND_P": [year("2026-27"), year("2027-28")],
    "SCOTLAND_P_ISLAND": [year("2026-27")],
}


def test_browser_read_lists_blocked_sources():
    got = checklist.browser_read(REGISTER, TERM_DATES)
    assert got == [("ENGLAND_B", ["2026-27"], ["https://b.gov.uk/page"])]


def test_missing_year_skips_none_and_inherited():
    # ENGLAND_B lacks 2027-28; the island inherits it from its parent; NONE publishes none.
    assert checklist.missing_year(REGISTER, TERM_DATES, "2027-28") == ["ENGLAND_B"]
    assert set(checklist.missing_year(REGISTER, TERM_DATES, "2028-29")) == {
        "ENGLAND_A",
        "ENGLAND_B",
        "SCOTLAND_P",
        "SCOTLAND_P_ISLAND",
    }


def test_open_questions_are_the_doc_headings():
    qs = checklist.open_questions()
    text = (ROOT / "docs/open-data-questions.md").read_text(encoding="utf-8")
    headings = [line[3:].strip() for line in text.splitlines() if line.startswith("## ")]
    assert qs == headings  # every open question in the doc, and nothing else


def test_render_on_real_data(tmp_path):
    out = tmp_path / "c.md"
    assert checklist.main(["--today", "2027-02-15", "--output", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    for heading in (
        "## 1. Re-check by hand",
        "## 2. Still missing 2027-28",
        "## 3. Corroborated years",
        "## 4. Open data questions",
    ):
        assert heading in text
    assert "`2027.3.0`" in text and "make publish" in text
    assert "SCOTLAND_NORTH_AYRSHIRE_ARRAN" not in text.split("## 2.")[1].split("## 3.")[0]


def test_render_to_stdout(capsys):
    assert checklist.main(["--today", "2027-08-15"]) == 0
    assert "Data refresh checklist for August 2027" in capsys.readouterr().out
