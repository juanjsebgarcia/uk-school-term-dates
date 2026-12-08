"""Download every source in the register and decide which authorities need extracting.

For each authority it fetches every source it can, saves it under .cache/sources/<ID>/,
records a hash of its *text* (tags, scripts and whitespace stripped, so cosmetic page
changes do not count), and marks the authority `due` when any of these is true:

  - there is no data/term_dates/<ID>.json yet;
  - the file lacks the academic year after the current one (the next year's dates are
    usually published in spring, so this catches them as soon as they appear);
  - the hash of any source differs from the one recorded at the last extraction.

Writes .cache/manifest.json for the extraction agent (UKSTD_CACHE moves the whole cache
folder elsewhere, e.g. to keep downloaded pages in a separate archive). With --force every authority is
due. --group limits the run to one register file (england_north); --only further limits
it to the register files or ids named.

Usage: python scripts/fetch_sources.py [--group FILE] [--only NAME ...] [--force]
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _http import UA, _get, _gunzip, _is_challenge, download  # noqa: E402, F401

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path(os.environ.get("UKSTD_CACHE") or ROOT / ".cache")


def academic_year(day: date) -> str:
    start = day.year if day.month >= 8 else day.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def next_academic_year(day: date) -> str:
    start = int(academic_year(day)[:4]) + 1
    return f"{start}-{(start + 1) % 100:02d}"


def text_of(raw: bytes, fmt: str, path: Path) -> str:
    """Readable text of a fetched document, for hashing and for the agent."""
    if fmt == "pdf":
        try:
            out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True, timeout=60)
            return out.stdout.decode("utf-8", "replace")
        except (OSError, subprocess.TimeoutExpired):
            return ""
    if fmt in ("html", "json", "csv", "ics"):
        t = raw.decode("utf-8", "replace")
        if fmt == "html":
            t = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", t)
            t = re.sub(r"(?s)<[^>]+>", " ", t)
            t = html.unescape(t)
        return re.sub(r"\s+", " ", t).strip()
    return ""  # docx/xlsx: the agent reads the saved file itself


DATE_TOKEN = re.compile(
    r"\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\b"
    r"|\b\d{1,2}(?:st|nd|rd|th)?\b|\b(?:19|20)\d\d\b"
)


def fingerprint(text: str) -> str:
    """A hash of a page's dates only: weekday and month names, day numbers and years,
    in order. Navigation, cookie banners and wording changes do not move it; a changed
    date does. (A "last updated" date also does, which is a fair reason to look.)"""
    tokens = DATE_TOKEN.findall(text.lower())
    return hashlib.sha256(" ".join(tokens).encode()).hexdigest()


def fetch(aid: str, i: int, source: dict) -> dict:
    result = {"url": source["url"], "format": source["format"], "origin": source["origin"]}
    if source.get("fetch") == "blocked":
        return result | {"status": "skipped", "reason": "marked blocked; use another source or a browser"}
    raw, reason = download(source["url"], source["format"], get=_get)
    if raw is None:
        return result | {"status": "failed", "reason": reason}
    folder = CACHE / "sources" / aid
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{i}.{source['format']}"
    path.write_bytes(raw)
    text = text_of(raw, source["format"], path)
    if text:
        path.with_suffix(".txt").write_text(text, encoding="utf-8")
    if text:
        digest = fingerprint(text)
        legacy = hashlib.sha256(text.encode()).hexdigest()  # pre-fingerprint hash
    else:  # binary with no readable text (docx, xlsx): hash the bytes
        digest = legacy = hashlib.sha256(raw.decode("latin-1").encode()).hexdigest()
    return result | {
        "status": "ok",
        "path": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "sha256": digest,
        # Accepted as "unchanged" too, so data written before fingerprints still matches.
        "sha256_legacy": legacy,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", help="one register file stem, e.g. england_north")
    parser.add_argument("--only", nargs="*", default=[], help="register file stems or authority ids")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    authorities = []
    for path in sorted((ROOT / "data/authorities").glob("*.json")):
        if args.group and path.stem != args.group:
            continue
        for r in json.loads(path.read_text(encoding="utf-8")):
            if not args.only or path.stem in args.only or r["id"] in args.only:
                authorities.append(r)

    jobs = [(r["id"], i, s) for r in authorities for i, s in enumerate(r.get("sources", []))]
    with ThreadPoolExecutor(max_workers=12) as pool:
        fetched = list(pool.map(lambda j: fetch(*j), jobs))

    today = date.today()
    wanted = next_academic_year(today)
    look_ahead = today.month < 8  # 1 January to 31 July
    manifest = {"generated": date.today().isoformat(), "next_academic_year": wanted, "authorities": {}}
    for r in authorities:
        aid = r["id"]
        sources = [f for (jid, _, _), f in zip(jobs, fetched, strict=True) if jid == aid]
        data_file = ROOT / "data/term_dates" / f"{aid}.json"
        reasons = []
        if args.force:
            reasons.append("forced")
        unverifiable = []
        if not data_file.exists():
            reasons.append("no term dates yet")
        else:
            years = json.loads(data_file.read_text(encoding="utf-8"))["years"]
            # Next year's dates are published from spring; before 1 January a missing
            # next year is expected, not a reason to re-extract.
            if look_ahead and wanted not in {y["academic_year"] for y in years}:
                reasons.append(f"missing {wanted}")
            for y in years:
                url, held = y["source"]["url"], y["source"].get("sha256")
                now = next((s for s in sources if s["url"] == url and s["status"] == "ok"), None)
                if held is None:
                    # No fingerprint was recorded (read in a browser, say): unknown,
                    # not changed. Re-extract only if the source can be read now.
                    if now:
                        reasons.append(f"no fingerprint for {y['academic_year']}; source readable now")
                    else:
                        unverifiable.append(y["academic_year"])
                elif now and held not in (now["sha256"], now.get("sha256_legacy")):
                    reasons.append(f"source changed: {url}")
        reasons = list(dict.fromkeys(reasons))
        manifest["authorities"][aid] = {
            "due": bool(reasons),
            "reasons": reasons,
            "unverifiable_years": unverifiable,
            "sources": sources,
        }

    CACHE.mkdir(exist_ok=True)
    (CACHE / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    due = [a for a, m in manifest["authorities"].items() if m["due"]]
    failed = sum(s["status"] == "failed" for m in manifest["authorities"].values() for s in m["sources"])
    print(f"{len(authorities)} authorities, {len(due)} due, {failed} source fetches failed")
    for aid in due:
        print(f"  {aid}: {'; '.join(manifest['authorities'][aid]['reasons'])}")
    blind = {
        a: m["unverifiable_years"] for a, m in manifest["authorities"].items() if m["unverifiable_years"]
    }
    if blind:
        print(f"{len(blind)} authorities have years no automated fetch can check (re-check by hand):")
        for aid, ys in blind.items():
            print(f"  {aid}: {', '.join(ys)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
