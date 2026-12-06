"""State-school term dates for every UK education authority, plus UK bank holidays.

>>> import uk_school_term_dates as utd
>>> cal = utd.calendar("ENGLAND_SURREY")      # utd.Authority.search("surrey") finds ids
>>> cal.is_open("2027-05-03")                 # Early May bank holiday
False
"""

from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _version

from .authorities import (
    ENGLAND,
    NORTHERN_IRELAND,
    REGIONS,
    SCOTLAND,
    UK,
    WALES,
    Authority,
    Country,
    DatesSetBy,
    Region,
    SoleSchool,
)
from .bank_holidays import BankHoliday, BankHolidayDivision, BankHolidays
from .calendar import (
    Break,
    BreakKind,
    Calendar,
    Closure,
    ClosureKind,
    CorroboratingSchool,
    Corroboration,
    Day,
    Evidence,
    Reason,
    Source,
    Term,
    Year,
    YearStatus,
)
from .dataset import Dataset, calendar, load
from .errors import DateNotCovered, NoTermDates, NoTermDatesReason, TermDatesError, UnsupportedBundle
from .licence import DATA_ATTRIBUTION, DATA_LICENCE
from .phases import Phase

try:
    __version__ = _version("uk-school-term-dates")
except PackageNotFoundError:  # running from a source checkout without installing
    __version__ = "0+unknown"

__all__ = [
    "DATA_ATTRIBUTION",
    "DATA_LICENCE",
    "ENGLAND",
    "NORTHERN_IRELAND",
    "REGIONS",
    "SCOTLAND",
    "UK",
    "WALES",
    "Authority",
    "BankHoliday",
    "BankHolidayDivision",
    "BankHolidays",
    "Break",
    "BreakKind",
    "Calendar",
    "Closure",
    "ClosureKind",
    "CorroboratingSchool",
    "Corroboration",
    "Country",
    "Dataset",
    "DateNotCovered",
    "DatesSetBy",
    "Day",
    "Evidence",
    "NoTermDates",
    "NoTermDatesReason",
    "Phase",
    "Reason",
    "Region",
    "SoleSchool",
    "Source",
    "Term",
    "TermDatesError",
    "UnsupportedBundle",
    "Year",
    "YearStatus",
    "__version__",
    "calendar",
    "load",
]
