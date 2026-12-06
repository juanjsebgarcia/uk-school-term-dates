"""Refresh the bundled bank-holiday snapshot from GOV.UK.

GOV.UK's feed covers a rolling window of years and drops old ones, so this merges
rather than overwrites: every year present in the new feed replaces that year in the
snapshot (so a moved or cancelled holiday disappears), and years the feed has dropped
are kept.

Usage: python scripts/update_bank_holidays.py [--feed FILE]
Exit status 0 whether or not anything changed; prints what changed.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

FEED_URL = "https://www.gov.uk/bank-holidays.json"
SNAPSHOT = Path(__file__).resolve().parent.parent / "data/bank_holidays.json"
DIVISIONS = ("england-and-wales", "scotland", "northern-ireland")


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "uk-school-term-dates (bank holiday sync)"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def validate(feed: dict) -> None:
    if set(feed) != set(DIVISIONS):
        raise ValueError(f"unexpected divisions: {sorted(feed)}")
    for division, body in feed.items():
        events = body.get("events")
        if not events:
            raise ValueError(f"{division}: no events")
        for event in events:
            date.fromisoformat(event["date"])
            if not event.get("title"):
                raise ValueError(f"{division}: event without a title on {event['date']}")


def merge(old: dict, new: dict) -> dict:
    merged = {}
    for division in DIVISIONS:
        new_events = new[division]["events"]
        new_years = {e["date"][:4] for e in new_events}
        kept = [e for e in old.get(division, {}).get("events", []) if e["date"][:4] not in new_years]
        events = sorted(kept + new_events, key=lambda e: (e["date"], e["title"]))
        merged[division] = {"division": division, "events": events}
    return merged


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", type=Path, help="read the feed from a file instead of GOV.UK")
    args = parser.parse_args()

    feed = json.loads(args.feed.read_text(encoding="utf-8")) if args.feed else fetch(FEED_URL)
    validate(feed)
    old = json.loads(SNAPSHOT.read_text(encoding="utf-8")) if SNAPSHOT.exists() else {}
    merged = merge(old, feed)

    if merged == old:
        print("bank holidays: no change")
        return 0
    for division in DIVISIONS:
        before = {(e["date"], e["title"]) for e in old.get(division, {}).get("events", [])}
        after = {(e["date"], e["title"]) for e in merged[division]["events"]}
        for d, t in sorted(after - before):
            print(f"+ {division} {d} {t}")
        for d, t in sorted(before - after):
            print(f"- {division} {d} {t}")
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    SNAPSHOT.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
