"""Downloading council pages: shared by fetch_sources.py and check_sources.py so both
apply the same clients, courtesy delay, challenge detection and decompression."""

from __future__ import annotations

import gzip
import re
import subprocess
import threading
import time
import urllib.parse
import urllib.request
from collections.abc import Callable

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/130 Safari/537.36"
)


# Bot-protection pages are recognised by their own markers, not by a page merely
# mentioning "captcha" (many council pages load a reCAPTCHA script for a form).
CHALLENGE_TITLE = re.compile(
    rb"just a moment|attention required|access denied|bot verification|security check|"
    rb"checking your browser|verify you are human|performing security verification|request rejected|"
    rb"(complete|solve) the captcha",
    re.I,
)
CHALLENGE_BODY = re.compile(
    rb"_cf_chl_opt|cf-chl-widget|_Incapsula_Resource|Incapsula incident ID|"
    rb"Request unsuccessful\. Incapsula|Imperva",
    re.I,
)
TITLE = re.compile(rb"<title[^>]*>(.*?)</title>", re.I | re.S)


def _is_challenge(body: bytes) -> bool:
    """A bot-protection page served with 200 instead of the real page: its <title>
    is a challenge title, or (for a small page) it carries a challenge platform's
    own markers. Real pages are large and titled after their content."""
    if len(body) >= 60_000:
        return False
    head = body[:60_000]
    title = TITLE.search(head)
    if title and CHALLENGE_TITLE.search(title.group(1)):
        return True
    if not title and CHALLENGE_TITLE.search(head[:2_000]):
        return True  # untitled stub pages ("Just a moment...")
    return bool(CHALLENGE_BODY.search(head))


def _gunzip(body: bytes) -> bytes:
    """Some servers gzip whether or not the client asked (Wirral)."""
    if body[:2] == b"\x1f\x8b":
        try:
            return gzip.decompress(body)
        except OSError:
            return body
    return body


def _get(url: str, how: str, agent: str) -> tuple[bytes | None, str]:
    if how == "urllib":
        req = urllib.request.Request(url, headers={"User-Agent": agent})
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.read(), ""
        except Exception as e:  # noqa: BLE001 - every failure is reported, none is fatal
            return None, f"urllib ({agent[:10]}): {str(e)[:150]}"
    try:
        out = subprocess.run(
            ["curl", "-sfL", "--compressed", "--max-time", "45", "-A", agent, url],
            capture_output=True,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, f"curl: {type(e).__name__}"
    if out.returncode == 0 and out.stdout:
        return out.stdout, ""
    return None, f"curl ({agent[:10]}): exit {out.returncode}"


# Clients tried in turn: a standard browser User-Agent first, then a generic client
# (a few sites serve only one of them); curl last, because it uses the system's
# certificate store, which can be newer than Python's.
ATTEMPTS = [("urllib", UA), ("urllib", "curl/8.7.1"), ("curl", UA), ("curl", "curl/8.7.1")]


# Courtesy: at least this many seconds between requests to the same host.
POLITE_DELAY = 1.0
_next_allowed: dict[str, float] = {}
_lock = threading.Lock()


def polite_wait(url: str, delay: float = POLITE_DELAY, clock=time.monotonic, sleep=time.sleep) -> None:
    """Wait until `delay` seconds have passed since the last request to this host."""
    host = urllib.parse.urlsplit(url).hostname or ""
    with _lock:
        now = clock()
        start = max(now, _next_allowed.get(host, 0.0))
        _next_allowed[host] = start + delay
    if start > now:
        sleep(start - now)


def download(url: str, fmt: str, get: Callable = _get) -> tuple[bytes | None, str]:
    """(body, "") on success, (None, reason of the last failure) otherwise. HTML that
    is a bot-challenge page counts as a failure, so the next client is tried. Real
    network requests to one host are spaced by POLITE_DELAY."""
    reason = ""
    for how, agent in ATTEMPTS:
        if get is _get:
            polite_wait(url)
        body, why = get(url, how, agent)
        if body is not None:
            body = _gunzip(body)
            if fmt == "html" and _is_challenge(body):
                why = f"{how} ({agent[:10]}): bot-challenge page"
            else:
                return body, ""
        reason = why
    return None, reason
