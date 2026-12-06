"""The bundled JSON is UTF-8 and must read the same under any locale."""

import os
import subprocess
import sys
from pathlib import Path

SRC = Path(__file__).parent.parent / "src"

SNIPPET = """
import uk_school_term_dates as utd
data = utd.load()
names = [h.name for h in data.bank_holidays.list(utd.BankHolidayDivision.ENGLAND_AND_WALES, 2027)]
assert "New Year\\u2019s Day" in names, names
cal = utd.calendar(utd.Authority.ENGLAND_SURREY)
assert cal.name == "Surrey County Council", cal.name
ni = utd.calendar("NORTHERN_IRELAND_EDUCATION_AUTHORITY")
assert ni.day("2027-03-17").closure.name == "St Patrick\\u2019s Day"
assert utd.Authority.WALES_ISLE_OF_ANGLESEY.display_name
print("ok")
"""


def test_reads_utf8_under_c_locale():
    env = {
        **os.environ,
        "LC_ALL": "C",
        "LANG": "C",
        "PYTHONUTF8": "0",
        "PYTHONCOERCECLOCALE": "0",
        "PYTHONIOENCODING": "ascii:backslashreplace",
        "PYTHONPATH": str(SRC),
    }
    out = subprocess.run([sys.executable, "-c", SNIPPET], env=env, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "ok"
