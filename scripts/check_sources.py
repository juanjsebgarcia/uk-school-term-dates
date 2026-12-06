"""Check that every registered term-date source still answers.

Fetches each source URL in the register and reports the ones that fail, so a dead or
moved council page is noticed within a month. Sources marked `blocked` are expected to
refuse plain fetches and are reported separately rather than as failures.

Usage: python scripts/check_sources.py [--report FILE]
Exit status 1 if any primary source is dead (or any authority has lost every working
source); 0 otherwise. The monthly workflow opens an issue on 1.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _http import _get, download  # noqa: E402  (shared with fetch_sources.py)


def probe(url: str, fmt: str = "html") -> str | None:
    """None if the source can be downloaded the way fetch_sources.py would download it
    (same clients, fallbacks and bot-challenge detection), else the last reason."""
    body, reason = download(url, fmt, get=_get)
    return None if body is not None else reason


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, help="write a Markdown report here")
    args = parser.parse_args()

    records = []
    for path in sorted((ROOT / "data/authorities").glob("*.json")):
        records += json.loads(path.read_text(encoding="utf-8"))
    jobs = [(r["id"], s) for r in records for s in r.get("sources", [])]
    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(lambda job: probe(job[1]["url"], job[1].get("format", "html")), jobs))

    failed, blocked, alive = [], [], set()
    for (rid, source), reason in zip(jobs, results, strict=True):
        if reason is None:
            alive.add(rid)
        elif source.get("fetch") == "blocked":
            blocked.append((rid, source["url"], reason))
        else:
            failed.append((rid, source["url"], reason))
    orphaned = sorted({r["id"] for r in records if r.get("sources")} - alive - {b[0] for b in blocked})
    dead_primary = [
        (rid, s["url"], why)
        for (rid, s), why in zip(jobs, results, strict=True)
        if why is not None and s.get("origin") == "authority" and s.get("fetch") != "blocked"
    ]

    lines = [
        "# Source check",
        "",
        f"{len(jobs)} sources for {len(records)} authorities; {len(failed)} failed, "
        f"{len(blocked)} blocked as expected, {len(orphaned)} authorities with no working source, "
        f"{len(dead_primary)} dead primary sources.",
    ]
    if dead_primary:
        lines += ["", "## Dead primary sources", "", "| Authority | URL | Reason |", "| --- | --- | --- |"]
        lines += [f"| {i} | {u} | {why} |" for i, u, why in dead_primary]
    if orphaned:
        lines += ["", "## Authorities with no working source", ""] + [f"- {i}" for i in orphaned]
    if failed:
        lines += ["", "## Failed sources", "", "| Authority | URL | Reason |", "| --- | --- | --- |"]
        lines += [f"| {i} | {u} | {why} |" for i, u, why in failed]
    if blocked:
        lines += ["", "## Blocked to plain fetches (expected)", ""]
        lines += [f"- {i}: {u} ({why})" for i, u, why in blocked]
    report = "\n".join(lines) + "\n"
    print(report)
    if args.report:
        args.report.write_text(report, encoding="utf-8")
    return 1 if orphaned or dead_primary else 0


if __name__ == "__main__":
    sys.exit(main())
