"""Finds and translates the dates of the jobs and degrees of a CV."""

import re

from job_hunter.deadlines import MONTHS, month_number
from job_hunter.text import fold

MONTH_NAMES = {
    "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
    "en": "January February March April May June July August September October November December",
}
MONTH_NAMES = {language: names.split() for language, names in MONTH_NAMES.items()}

# "June 2026 - August 2026", "06/2026" or "2024 - present" at the end of a title
_MONTH = rf"(?:(?:{'|'.join(name for names in MONTHS for name in names)})[a-z]*\.? |\d{{1,2}}/)?"
_YEAR = rf"{_MONTH}(?:19|20)\d{{2}}"
_NOW = r"present|now|today|en cours|aujourd.hui"
DATES_AT_END = re.compile(
    rf"[\s|,(–—-]+((?:{_MONTH[:-1]}\s*[-–—]\s*)?{_YEAR}(?:\s*(?:[-–—]|to|a)\s*(?:{_YEAR}|{_NOW}))?)\)?$"
)


def translate_dates(dates: str, language: str) -> str:
    """ "Juil. – Août 2026" becomes "July – August 2026"."""

    def replace(match: re.Match) -> str:
        number = month_number(fold(match[1]))
        return MONTH_NAMES[language][number - 1] if number else match[0]

    dates = re.sub(r"([^\W\d_]+)\.?", replace, dates)
    now = "Présent" if language == "fr" else "Present"
    for match in reversed(list(re.finditer(_NOW, fold(dates)))):
        dates = dates[: match.start()] + now + dates[match.end() :]
    return dates


def split_dates(title: str) -> tuple[str, str]:
    """ "Intern, Example June 2026" is "Intern, Example" and "June 2026"."""
    dates = DATES_AT_END.search(fold(title))
    if not dates:
        return title, ""
    return title[: dates.start()].rstrip(" ,|(–—-"), title[dates.start(1) : dates.end(1)]
