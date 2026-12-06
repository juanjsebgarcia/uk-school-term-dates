"""scripts/fetch_sources.py, check_sources.py and coverage_report.py, with no network."""

import gzip
import hashlib
import json
import subprocess
import urllib.error
from datetime import date
from pathlib import Path

import pytest
from _helpers import load_script

fs = load_script("fetch_sources")
cs = load_script("check_sources")
cr = load_script("coverage_report")


# -- academic years ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("day", "ay", "nxt"),
    [
        ("2026-07-31", "2025-26", "2026-27"),
        ("2026-08-01", "2026-27", "2027-28"),
        ("2026-12-05", "2026-27", "2027-28"),
        ("2027-03-01", "2026-27", "2027-28"),
        ("1999-09-01", "1999-00", "2000-01"),
        ("2098-09-01", "2098-99", "2099-00"),
    ],
)
def test_academic_year_and_next(day, ay, nxt):
    d = date.fromisoformat(day)
    assert fs.academic_year(d) == ay == cr.academic_year(d)
    assert fs.next_academic_year(d) == nxt


# -- text_of ------------------------------------------------------------------------------------


def test_text_of_html_strips_tags_scripts_styles_and_entities(tmp_path):
    raw = b"""<html><head><style>p{color:red}</style><script>var x = "<b>no</b>";</script></head>
    <body><h1>Term&nbsp;dates</h1><noscript>enable JS</noscript><svg><text>logo</text></svg>
    <p>Autumn &amp; Spring:\n\n 3 September</p><SCRIPT type="x">hidden()</SCRIPT></body></html>"""
    assert (
        fs.text_of(raw, "html", tmp_path / "x.html") == "Term dates Autumn & Spring: 3 September"
    )  # &nbsp; folds to a space


def test_text_of_html_is_whitespace_insensitive(tmp_path):
    a = fs.text_of(b"<p>Term   dates</p>\n\n<p>2026</p>", "html", tmp_path / "a")
    b = fs.text_of(b"<div>Term dates</div><div>2026</div>", "html", tmp_path / "b")
    assert a == b == "Term dates 2026"


@pytest.mark.parametrize("fmt", ["ics", "json", "csv"])
def test_text_of_plain_formats_only_collapse_whitespace(fmt, tmp_path):
    raw = b"BEGIN:VEVENT\r\nSUMMARY:<Half term>\r\n\r\nDTSTART:20261026\r\nEND:VEVENT\r\n"
    assert (
        fs.text_of(raw, fmt, tmp_path / "x") == "BEGIN:VEVENT SUMMARY:<Half term> DTSTART:20261026 END:VEVENT"
    )


def test_text_of_bad_utf8_is_replaced_not_raised(tmp_path):
    assert fs.text_of(b"caf\xe9 <b>term</b>", "html", tmp_path / "x") == "caf� term"


@pytest.mark.parametrize("fmt", ["docx", "xlsx", "zip"])
def test_text_of_binary_formats_is_empty(fmt, tmp_path):
    assert fs.text_of(b"PK\x03\x04...", fmt, tmp_path / "x") == ""


def test_text_of_pdf_uses_pdftotext(monkeypatch, tmp_path):
    calls = []

    def fake_run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, stdout=b"Autumn term\n", stderr=b"")

    monkeypatch.setattr(fs.subprocess, "run", fake_run)
    assert fs.text_of(b"%PDF", "pdf", tmp_path / "x.pdf") == "Autumn term\n"
    assert calls[0][:3] == ["pdftotext", "-layout", str(tmp_path / "x.pdf")]


@pytest.mark.parametrize("exc", [OSError("no pdftotext"), subprocess.TimeoutExpired("pdftotext", 60)])
def test_text_of_pdf_without_pdftotext_is_empty(monkeypatch, tmp_path, exc):
    def fake_run(cmd, **kw):
        raise exc

    monkeypatch.setattr(fs.subprocess, "run", fake_run)
    assert fs.text_of(b"%PDF", "pdf", tmp_path / "x.pdf") == ""


# -- _is_challenge and _gunzip --------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        b"<title>Just a moment...</title>",
        b"<p>Please complete the CAPTCHA</p>",
        b"Attention Required! | Cloudflare",
        b"Checking your browser before accessing",
        b"<script src='/_Incapsula_Resource?x'></script>",
        b"<div id='cf-chl-widget'></div>",
        b"Access Denied",
        b"bot verification",
    ],
)
def test_challenge_pages_are_detected(body):
    assert fs._is_challenge(body)


REAL_PAGE_WITH_RECAPTCHA = (
    b"<html><head><title>School term dates | Example Council</title>"
    b"<script src='https://www.google.com/recaptcha/api.js'></script></head>"
    b"<body><h1>School term dates</h1><p>Autumn term: Wednesday 2 September 2026</p>"
    b"<form class='g-recaptcha'>Contact us (protected by reCAPTCHA)</form>"
    b"<p>Access denied? Contact the admissions team.</p></body></html>"
)


def test_a_term_page_that_loads_recaptcha_is_not_a_challenge():
    assert not fs._is_challenge(REAL_PAGE_WITH_RECAPTCHA)


def test_challenge_titles_count_even_with_a_body():
    assert fs._is_challenge(
        b"<html><head><title>Attention Required! | Cloudflare</title></head><body>x</body>"
    )
    assert fs._is_challenge(b"<title>Access denied</title><p>Incapsula incident ID: 123</p>")
    assert fs._is_challenge(b"<html><title>Bot Verification</title><div class='g-recaptcha'></div>")


def test_cloudflare_challenge_script_is_a_challenge_but_its_beacon_is_not():
    assert fs._is_challenge(b"<title>Term dates</title><script>window._cf_chl_opt={cvId:'3'}</script>")
    assert not fs._is_challenge(
        b"<title>Term dates</title><script src='/cdn-cgi/challenge-platform/scripts/jsd/main.js'></script>"
    )


def test_real_pages_are_not_challenges():
    assert not fs._is_challenge(b"<h1>Term dates 2026 to 2027</h1>")
    assert not fs._is_challenge(b"")


def test_large_pages_are_never_challenges():
    assert not fs._is_challenge(b"Just a moment" + b"x" * 60_000)
    assert fs._is_challenge(b"Just a moment" + b"x" * (60_000 - 14))


def test_gunzip():
    plain = b"<html>term dates</html>"
    assert fs._gunzip(gzip.compress(plain)) == plain
    assert fs._gunzip(plain) == plain
    broken = b"\x1f\x8b" + b"not really gzip"
    assert fs._gunzip(broken) == broken
    assert fs._gunzip(b"") == b""


# -- fetch() with a fake _get ---------------------------------------------------------------------


@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setattr(fs, "ROOT", tmp_path)
    monkeypatch.setattr(fs, "CACHE", tmp_path / ".cache")
    return tmp_path


def fake_get(responses):
    """responses: list of (body, why) returned in order; records the attempts."""
    calls = []

    def _get(url, how, agent):
        calls.append((how, agent))
        return responses[len(calls) - 1]

    return _get, calls


SOURCE = {"url": "https://example.gov.uk/terms", "format": "html", "origin": "authority", "fetch": "ok"}


def test_fetch_skips_blocked_sources(sandbox, monkeypatch):
    get, calls = fake_get([])
    monkeypatch.setattr(fs, "_get", get)
    r = fs.fetch("ENGLAND_SURREY", 0, SOURCE | {"fetch": "blocked"})
    assert r["status"] == "skipped" and calls == []


def test_fetch_saves_text_and_hashes_it(sandbox, monkeypatch):
    get, calls = fake_get([(b"<p>Autumn   term</p>", "")])
    monkeypatch.setattr(fs, "_get", get)
    r = fs.fetch("ENGLAND_SURREY", 2, SOURCE)
    assert r == {
        "url": SOURCE["url"],
        "format": "html",
        "origin": "authority",
        "status": "ok",
        "path": ".cache/sources/ENGLAND_SURREY/2.html",
        "sha256": fs.fingerprint("Autumn term"),
        "sha256_legacy": hashlib.sha256(b"Autumn term").hexdigest(),
    }
    assert (sandbox / ".cache/sources/ENGLAND_SURREY/2.html").read_bytes() == b"<p>Autumn   term</p>"
    assert (sandbox / ".cache/sources/ENGLAND_SURREY/2.txt").read_text() == "Autumn term"
    assert calls == [("urllib", fs.UA)]


def test_fetch_gunzips_before_saving(sandbox, monkeypatch):
    get, _ = fake_get([(gzip.compress(b"<p>Hi</p>"), "")])
    monkeypatch.setattr(fs, "_get", get)
    fs.fetch("X", 0, SOURCE)
    assert (sandbox / ".cache/sources/X/0.html").read_bytes() == b"<p>Hi</p>"


def test_fetch_falls_back_through_every_client_past_a_challenge(sandbox, monkeypatch):
    get, calls = fake_get(
        [(None, "urllib: 403"), (b"Just a moment...", ""), (None, "curl: exit 22"), (b"<p>ok</p>", "")]
    )
    monkeypatch.setattr(fs, "_get", get)
    r = fs.fetch("X", 0, SOURCE)
    assert r["status"] == "ok"
    assert calls == [("urllib", fs.UA), ("urllib", "curl/8.7.1"), ("curl", fs.UA), ("curl", "curl/8.7.1")]


def test_fetch_reports_the_last_failure(sandbox, monkeypatch):
    get, _ = fake_get([(None, "a"), (None, "b"), (b"Just a moment", ""), (None, "curl (curl/8.7.1): exit 6")])
    monkeypatch.setattr(fs, "_get", get)
    r = fs.fetch("X", 0, SOURCE)
    assert r["status"] == "failed" and r["reason"] == "curl (curl/8.7.1): exit 6"
    assert not (sandbox / ".cache").exists()


def test_fetch_challenge_as_the_last_failure(sandbox, monkeypatch):
    get, _ = fake_get([(None, "a"), (None, "b"), (None, "c"), (b"Just a moment", "")])
    monkeypatch.setattr(fs, "_get", get)
    assert fs.fetch("X", 0, SOURCE)["reason"] == "curl (curl/8.7.1): bot-challenge page"


def test_fetch_only_checks_html_for_challenges(sandbox, monkeypatch):
    get, _ = fake_get([(b"Access denied is a phrase in this ics", "")])
    monkeypatch.setattr(fs, "_get", get)
    assert fs.fetch("X", 0, SOURCE | {"format": "ics"})["status"] == "ok"


def test_fetch_binary_hashes_the_raw_bytes(sandbox, monkeypatch):
    raw = b"PK\x03\x04\xff\xfe"
    get, _ = fake_get([(raw, "")])
    monkeypatch.setattr(fs, "_get", get)
    r = fs.fetch("X", 1, SOURCE | {"format": "docx"})
    assert r["sha256"] == r["sha256_legacy"] == hashlib.sha256(raw.decode("latin-1").encode()).hexdigest()
    assert not (sandbox / ".cache/sources/X/1.txt").exists()


def test_get_reports_urllib_failures(monkeypatch):
    def boom(req, timeout):
        raise urllib.error.URLError("nope")

    monkeypatch.setattr(urllib.request, "urlopen", boom)  # _get lives in scripts/_http.py
    body, why = fs._get("https://example.gov.uk", "urllib", fs.UA)
    assert body is None and why.startswith("urllib (Mozilla/5.): ") and "nope" in why


@pytest.mark.parametrize(
    ("result", "expected"),
    [
        (subprocess.CompletedProcess([], 0, b"body", b""), (b"body", "")),
        (subprocess.CompletedProcess([], 0, b"", b""), (None, "curl (curl/8.7.1): exit 0")),
        (subprocess.CompletedProcess([], 22, b"", b""), (None, "curl (curl/8.7.1): exit 22")),
    ],
)
def test_get_with_curl(monkeypatch, result, expected):
    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        return result

    monkeypatch.setattr(fs.subprocess, "run", run)
    assert fs._get("https://example.gov.uk", "curl", "curl/8.7.1") == expected
    assert seen[0][0] == "curl" and seen[0][-1] == "https://example.gov.uk"


def test_get_with_curl_missing(monkeypatch):
    def run(cmd, **kw):
        raise FileNotFoundError("curl")

    monkeypatch.setattr(fs.subprocess, "run", run)
    assert fs._get("https://example.gov.uk", "curl", fs.UA) == (None, "curl: FileNotFoundError")


# -- main() decides what is due ---------------------------------------------------------------------


def _register_and_data(root: Path, wanted: str, sha: str):
    (root / "data/authorities").mkdir(parents=True)
    (root / "data/term_dates").mkdir(parents=True)
    src = {"url": "https://a.gov.uk/terms", "format": "html", "origin": "authority", "fetch": "ok"}
    reg = [
        {"id": "ENGLAND_A", "sources": [src]},
        {"id": "ENGLAND_B", "sources": [src | {"url": "https://b.gov.uk/terms"}]},
        {"id": "ENGLAND_C", "sources": [src | {"url": "https://c.gov.uk/terms"}]},
        {"id": "ENGLAND_D", "sources": [src | {"url": "https://d.gov.uk/terms"}]},
    ]
    (root / "data/authorities/england_x.json").write_text(json.dumps(reg))

    def year(ay, url, h):
        return {"academic_year": ay, "source": {"url": url, "sha256": h}}

    # A: up to date. B: lacks next year. C: source changed. D: no file.
    files = {
        "ENGLAND_A": [
            year("2026-27", "https://a.gov.uk/terms", sha),
            year(wanted, "https://a.gov.uk/terms", sha),
        ],
        "ENGLAND_B": [year("2026-27", "https://b.gov.uk/terms", sha)],
        "ENGLAND_C": [year(wanted, "https://c.gov.uk/terms", "old")],
    }
    for aid, years in files.items():
        (root / f"data/term_dates/{aid}.json").write_text(json.dumps({"authority": aid, "years": years}))


def _freeze_today(monkeypatch, day):
    class FrozenDate(date):
        @classmethod
        def today(cls):
            return day

    monkeypatch.setattr(fs, "date", FrozenDate)


@pytest.mark.parametrize(("today", "look_ahead"), [(date(2027, 3, 2), True), (date(2026, 12, 5), False)])
def test_main_marks_what_is_due(tmp_path, monkeypatch, capsys, today, look_ahead):
    _freeze_today(monkeypatch, today)
    monkeypatch.setattr(fs, "ROOT", tmp_path)
    monkeypatch.setattr(fs, "CACHE", tmp_path / ".cache")
    text = "Term dates"
    sha = hashlib.sha256(text.encode()).hexdigest()  # a legacy whole-text hash still matches
    wanted = fs.next_academic_year(today)
    _register_and_data(tmp_path, wanted, sha)
    monkeypatch.setattr(fs, "_get", lambda url, how, agent: (f"<p>{text}</p>".encode(), ""))
    monkeypatch.setattr("sys.argv", ["fetch_sources.py"])
    assert fs.main() == 0
    manifest = json.loads((tmp_path / ".cache/manifest.json").read_text())
    got = {a: (m["due"], m["reasons"]) for a, m in manifest["authorities"].items()}
    assert got == {
        "ENGLAND_A": (False, []),
        "ENGLAND_B": (True, [f"missing {wanted}"]) if look_ahead else (False, []),
        "ENGLAND_C": (True, ["source changed: https://c.gov.uk/terms"]),
        "ENGLAND_D": (True, ["no term dates yet"]),
    }
    assert manifest["next_academic_year"] == wanted


def test_fingerprint_ignores_boilerplate_but_not_dates():
    page = "Cookies Accept Menu Autumn term Wednesday 2 September 2026 to Friday 23 October 2026"
    assert fs.fingerprint(page) == fs.fingerprint(page.replace("Cookies Accept Menu", "Skip to content"))
    assert fs.fingerprint(page) != fs.fingerprint(page.replace("23 October", "22 October"))
    assert fs.fingerprint(page.upper()) == fs.fingerprint(page)


def test_years_without_a_fingerprint_are_unknown_not_changed(tmp_path, monkeypatch):
    _freeze_today(monkeypatch, date(2026, 12, 5))
    monkeypatch.setattr(fs, "ROOT", tmp_path)
    monkeypatch.setattr(fs, "CACHE", tmp_path / ".cache")
    (tmp_path / "data/authorities").mkdir(parents=True)
    (tmp_path / "data/term_dates").mkdir(parents=True)
    src = {"url": "https://e.gov.uk/terms", "format": "html", "origin": "authority", "fetch": "ok"}
    reg = [
        {"id": "ENGLAND_E", "sources": [src]},
        {"id": "ENGLAND_F", "sources": [src | {"url": "https://f.gov.uk/terms", "fetch": "blocked"}]},
    ]
    (tmp_path / "data/authorities/england_x.json").write_text(json.dumps(reg))
    for aid, url in (("ENGLAND_E", "https://e.gov.uk/terms"), ("ENGLAND_F", "https://f.gov.uk/terms")):
        doc = {"authority": aid, "years": [{"academic_year": "2026-27", "source": {"url": url}}]}
        (tmp_path / f"data/term_dates/{aid}.json").write_text(json.dumps(doc))
    monkeypatch.setattr(fs, "_get", lambda url, how, agent: (b"<p>Term dates</p>", ""))
    monkeypatch.setattr("sys.argv", ["fetch_sources.py"])
    fs.main()
    m = json.loads((tmp_path / ".cache/manifest.json").read_text())["authorities"]
    assert m["ENGLAND_E"]["due"] and m["ENGLAND_E"]["reasons"] == [
        "no fingerprint for 2026-27; source readable now"
    ]
    assert not m["ENGLAND_F"]["due"] and m["ENGLAND_F"]["unverifiable_years"] == ["2026-27"]


def test_main_only_and_force(tmp_path, monkeypatch):
    monkeypatch.setattr(fs, "ROOT", tmp_path)
    monkeypatch.setattr(fs, "CACHE", tmp_path / ".cache")
    wanted = fs.next_academic_year(date.today())
    _register_and_data(tmp_path, wanted, "x")
    monkeypatch.setattr(fs, "_get", lambda url, how, agent: (None, "offline"))
    monkeypatch.setattr("sys.argv", ["fetch_sources.py", "--only", "ENGLAND_A", "--force"])
    fs.main()
    manifest = json.loads((tmp_path / ".cache/manifest.json").read_text())
    assert list(manifest["authorities"]) == ["ENGLAND_A"]
    a = manifest["authorities"]["ENGLAND_A"]
    assert a["due"] and a["reasons"] == ["forced"] and a["sources"][0]["status"] == "failed"
    monkeypatch.setattr("sys.argv", ["fetch_sources.py", "--group", "nothing"])
    fs.main()
    assert json.loads((tmp_path / ".cache/manifest.json").read_text())["authorities"] == {}


# -- check_sources.probe ----------------------------------------------------------------------------


def test_probe_uses_the_same_clients_as_the_fetcher(monkeypatch):
    calls = []

    def get(url, how, agent):
        calls.append((how, agent))
        return (None, f"{how} failed") if len(calls) < 3 else (b"<title>Term dates</title>", "")

    monkeypatch.setattr(cs, "_get", get)
    assert cs.probe("https://example.gov.uk") is None
    assert calls == cs.download.__globals__["ATTEMPTS"][:3]


def test_probe_reports_the_last_failure_and_treats_challenges_as_dead(monkeypatch):
    monkeypatch.setattr(cs, "_get", lambda url, how, agent: (b"<title>Just a moment...</title>", ""))
    assert cs.probe("https://example.gov.uk").endswith("bot-challenge page")
    monkeypatch.setattr(cs, "_get", lambda url, how, agent: (None, f"{how}: 404"))
    assert cs.probe("https://example.gov.uk") == "curl: 404"
    # A challenge-looking body is fine for non-HTML sources.
    monkeypatch.setattr(cs, "_get", lambda url, how, agent: (b"Just a moment", ""))
    assert cs.probe("https://example.gov.uk/feed.ics", "ics") is None


def test_check_sources_fails_on_any_dead_primary(tmp_path, monkeypatch, capsys):
    (tmp_path / "data/authorities").mkdir(parents=True)
    src = {"url": "https://a.gov.uk/terms", "origin": "authority", "format": "html", "fetch": "ok"}
    reg = [
        {
            "id": "ENGLAND_A",
            "sources": [src, src | {"url": "https://a.gov.uk/pdf", "origin": "other_official"}],
        },
        {"id": "ENGLAND_B", "sources": [src | {"url": "https://b.gov.uk/terms", "fetch": "blocked"}]},
    ]
    (tmp_path / "data/authorities/x.json").write_text(json.dumps(reg))
    monkeypatch.setattr(cs, "ROOT", tmp_path)
    alive = {"https://a.gov.uk/pdf"}
    monkeypatch.setattr(cs, "probe", lambda url, fmt="html": None if url in alive else "HTTP 404")
    monkeypatch.setattr("sys.argv", ["check_sources.py"])
    assert cs.main() == 1  # A's primary is dead although its secondary still works
    out = capsys.readouterr().out
    assert "## Dead primary sources" in out and "https://a.gov.uk/terms" in out
    assert "b.gov.uk" not in out.split("## Dead primary sources")[1].split("##")[0]  # blocked: expected
    alive.add("https://a.gov.uk/terms")
    assert cs.main() == 0


# -- coverage_report ----------------------------------------------------------------------------------


def test_coverage_report_writes_markdown(tmp_path, monkeypatch, capsys):
    (tmp_path / "data").symlink_to(cr.ROOT / "data")  # real data, output kept out of docs/
    (tmp_path / "docs").mkdir()
    out = tmp_path / "docs/coverage.md"
    monkeypatch.setattr(cr, "ROOT", tmp_path)
    monkeypatch.setattr(cr, "OUT", out)
    cr.main()
    text = out.read_text()
    assert text.startswith("# Coverage\n")
    assert "| **UK** |" in text
    assert "## No common dates published (by design)" in text
    assert "209 |" in text or "**209**" in text
    assert "wrote" in capsys.readouterr().out


def test_polite_wait_spaces_requests_to_the_same_host():
    from _helpers import load_script

    http = load_script("_http")
    now = [100.0]
    slept = []

    def clock():
        return now[0]

    def sleep(seconds):
        slept.append(round(seconds, 3))
        now[0] += seconds

    http._next_allowed.clear()
    http.polite_wait("https://a.gov.uk/x", delay=1.0, clock=clock, sleep=sleep)  # first: no wait
    http.polite_wait("https://a.gov.uk/y", delay=1.0, clock=clock, sleep=sleep)  # same host: waits
    http.polite_wait("https://b.gov.uk/z", delay=1.0, clock=clock, sleep=sleep)  # other host: no wait
    assert slept == [1.0]
