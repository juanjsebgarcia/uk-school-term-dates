"""Release guards: what has to be true before `make publish`."""

import re
import tomllib

from _helpers import ROOT

PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
README = (ROOT / "README.md").read_text(encoding="utf-8")
CHANGELOG = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_no_runtime_dependencies_on_any_platform():
    assert PYPROJECT["project"]["dependencies"] == []


def test_changelog_has_an_entry_for_this_version():
    version = PYPROJECT["project"]["version"]
    assert re.search(rf"^## \[{re.escape(version)}\] - \d{{4}}-\d{{2}}-\d{{2}}$", CHANGELOG, re.M), version
    assert f"[{version}]: " in CHANGELOG  # the link reference at the bottom


def test_readme_links_work_on_pypi():
    # PyPI renders the README without the repository, so relative links would break.
    for target in re.findall(r"\]\(([^)\s]+)\)", README):
        assert re.match(r"^(https?://|#)", target), f"relative link in README: {target}"


def test_project_urls_and_metadata():
    project = PYPROJECT["project"]
    assert set(project["urls"]) >= {"Homepage", "Source", "Issues", "Changelog"}
    assert project["authors"] and project["license"] == "Apache-2.0 AND CC-BY-4.0"
    assert set(project["license-files"]) == {"LICENSE", "LICENSE-DATA", "NOTICE"}
    assert "Typing :: Typed" in project["classifiers"]
    assert (ROOT / "src/uk_school_term_dates/py.typed").exists()
