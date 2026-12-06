"""Code is Apache-2.0 (with NOTICE); data is CC BY 4.0 with one required attribution,
the same everywhere it appears."""

import json

from _helpers import ROOT, load_script

import uk_school_term_dates as pkg
from uk_school_term_dates import load

build = load_script("build")
BUNDLE = json.loads((ROOT / "public/uk-school-term-dates.json").read_text(encoding="utf-8"))


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_library_and_build_agree():
    assert pkg.DATA_LICENCE == build.DATA_LICENCE == "CC-BY-4.0"
    assert pkg.DATA_ATTRIBUTION == build.DATA_ATTRIBUTION
    assert "CC BY 4.0" in pkg.DATA_ATTRIBUTION and "Open Government Licence v3.0" in pkg.DATA_ATTRIBUTION


def test_bundle_carries_licence_and_attribution():
    assert BUNDLE["licence"] == pkg.DATA_LICENCE
    assert BUNDLE["attribution"] == pkg.DATA_ATTRIBUTION
    b = load(BUNDLE)
    assert (b.licence, b.attribution) == (pkg.DATA_LICENCE, pkg.DATA_ATTRIBUTION)


def test_licence_files():
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "Apache License" in licence and "Version 2.0, January 2004" in licence
    assert "END OF TERMS AND CONDITIONS" in licence
    data = (ROOT / "LICENSE-DATA").read_text(encoding="utf-8")
    assert "Attribution 4.0 International" in data
    notice = (ROOT / "NOTICE").read_text(encoding="utf-8")
    assert "Copyright 2026 Juan Garcia Alvite" in notice
    # The required attribution appears (modulo line wrapping) in NOTICE, LICENSE-DATA and README.
    for name in ("NOTICE", "LICENSE-DATA", "README.md"):
        text = _flat((ROOT / name).read_text(encoding="utf-8")).replace("> ", "")
        core = "Data: uk-school-term-dates by Juan Garcia Alvite, CC BY 4.0,"
        assert core in text, f"{name} lacks the attribution"
        assert "Open Government Licence v3.0" in text, f"{name} lacks the OGL statement"


def test_no_mit_left():
    for name in ("README.md", "CHANGELOG.md", "pyproject.toml", "NOTICE"):
        assert " MIT" not in (ROOT / name).read_text(encoding="utf-8"), name
