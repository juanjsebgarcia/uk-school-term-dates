"""Write the human checklist for a data refresh, as Markdown.

The twice-yearly refresh (2 March, 2 September) is automated, but some of it is not:
councils whose sites block automated fetches were read in a browser and must be
re-checked by hand, some councils will still lack next year's dates, open data
questions may have been answered, and a release has to be cut. A scheduled workflow
runs this script about two weeks before each refresh and opens a GitHub issue with
the output, so none of it depends on memory.

Usage: python scripts/refresh_checklist.py [--today YYYY-MM-DD] [--output FILE]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BROWSER_NOTE = re.compile(r"^(Read|Verified) in a browser")


def upcoming_academic_year(today: date) -> str:
    """The academic year that starts on the next 1 September (this one, if today is
    on or before it)."""
    start = today.year if (today.month, today.day) <= (9, 1) else today.year + 1
    return f"{start}-{(start + 1) % 100:02d}"


def load() -> tuple[list[dict], dict[str, list[dict]]]:
    register = [
        r
        for p in sorted((ROOT / "data/authorities").glob("*.json"))
        for r in json.loads(p.read_text(encoding="utf-8"))
    ]
    term_dates = {
        p.stem: json.loads(p.read_text(encoding="utf-8"))["years"]
        for p in sorted((ROOT / "data/term_dates").glob("*.json"))
    }
    return register, term_dates


def release_version(today: date) -> str:
    """The CalVer version of the release that follows this checklist's refresh: the
    refresh runs early the next month (March, September)."""
    year, month = (today.year, today.month + 1) if today.month < 12 else (today.year + 1, 1)
    return f"{year}.{month}.0"


def browser_read(
    register: list[dict], term_dates: dict[str, list[dict]]
) -> list[tuple[str, list[str], list[str]]]:
    """(authority, academic years read by hand, source URLs to re-check), for every
    authority with a year that could not be fetched automatically."""
    out = []
    for r in register:
        years = [
            y["academic_year"]
            for y in term_dates.get(r["id"], [])
            if BROWSER_NOTE.match(y.get("notes", "")) or not y["source"].get("sha256")
        ]
        if years:
            blocked = [s["url"] for s in r.get("sources", []) if s.get("fetch") in ("blocked", "js")]
            urls = blocked or [s["url"] for s in r.get("sources", []) if s.get("origin") == "authority"]
            out.append((r["id"], sorted(years), urls))
    return out


def missing_year(register: list[dict], term_dates: dict[str, list[dict]], wanted: str) -> list[str]:
    """Authorities that set dates but do not hold `wanted`. An area that lacks it is
    covered by its parent, so it is listed only if its parent lacks it too."""
    held = {aid: {y["academic_year"] for y in ys} for aid, ys in term_dates.items()}
    out = []
    for r in register:
        if r.get("dates_set_by") == "nobody":
            continue
        owner = r.get("parent") or r["id"]
        if wanted not in held.get(r["id"], set()) and wanted not in held.get(owner, set()):
            out.append(r["id"])
    return out


def corroborated_years(term_dates: dict[str, list[dict]]) -> list[tuple[str, str]]:
    """Years established from schools rather than the council's own publication."""
    return sorted(
        (aid, y["academic_year"])
        for aid, years in term_dates.items()
        for y in years
        if y.get("status") == "corroborated"
    )


def open_questions() -> list[str]:
    path = ROOT / "docs/open-data-questions.md"
    if not path.exists():
        return []
    return [
        line[3:].strip() for line in path.read_text(encoding="utf-8").splitlines() if line.startswith("## ")
    ]


def render(today: date) -> str:
    register, term_dates = load()
    wanted = upcoming_academic_year(today)
    by_hand = browser_read(register, term_dates)
    missing = missing_year(register, term_dates, wanted)
    questions = open_questions()
    corroborated = corroborated_years(term_dates)
    policy = json.loads((ROOT / "data/policy.json").read_text(encoding="utf-8"))
    window = policy["last_academic_year"]
    moved = f"{int(window[:4]) + 1}-{(int(window[:4]) + 2) % 100:02d}"
    lines = [
        f"Data refresh checklist for {today:%B %Y}. The automated refresh runs on 2 March "
        "and 2 September and opens a pull request; these are the steps it cannot do.",
        "",
        f"Last academic year published: {window} (`data/policy.json`).",
        "",
        f"## 1. Re-check by hand ({len(by_hand)} authorities)",
        "",
        "These sites block automated fetches, so their dates were read in a browser and "
        "the refresh cannot see changes. Open each page, compare with "
        "`data/term_dates/<ID>.json`, and add any newly published year.",
        "",
    ]
    lines += [f"- [ ] `{aid}` ({', '.join(years)}): {' '.join(urls)}" for aid, years, urls in by_hand] or [
        "- none"
    ]
    lines += [
        "",
        f"## 2. Still missing {wanted} ({len(missing)} authorities)",
        "",
        "Councils usually publish the following year's dates in the spring. Check after "
        "the refresh pull request whether these are still missing.",
        "",
    ]
    lines += [f"- [ ] `{aid}`" for aid in missing] or ["- none"]
    lines += [
        "",
        f"## 3. Corroborated years ({len(corroborated)})",
        "",
        "These years come from at least three of the council's own schools because the "
        "council's page no longer showed them. If the council publishes them again, "
        "replace them with the council's dates and set the status back to `published`.",
        "",
    ]
    lines += [f"- [ ] `{aid}` {ay}" for aid, ay in corroborated] or ["- none"]
    lines += [
        "",
        f"## 4. Open data questions ({len(questions)})",
        "",
        "See `docs/open-data-questions.md` and the issues labelled `data question`; close "
        "any that the new data settles.",
        "",
    ]
    lines += [f"- [ ] {q}" for q in questions] or ["- none"]
    lines += [
        "",
        "## 5. Release",
        "",
        "- [ ] Review and merge the refresh pull request (check its discrepancies, sense "
        "check and coverage report).",
        f"- [ ] September only: move `last_academic_year` on one year, {window} -> "
        f"{moved} in `data/policy.json`, then `make data` (the new year's dates must already be in).",
        f"- [ ] Bump `version` in `pyproject.toml` (CalVer `YYYY.M.PATCH`, e.g. `{release_version(today)}`).",
        "- [ ] Add a `CHANGELOG.md` entry: what data changed.",
        "- [ ] `make publish-test`, install from TestPyPI and try it, then `make publish`.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    text = render(args.today)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
