"""Writes what the candidate looks for from the search settings, in both languages.

A portfolio can be older than the search, so Gemini doesn't write this sentence.
"""

import re

from job_hunter.dates import MONTH_NAMES
from job_hunter.settings import SearchSettings
from job_hunter.text import fold

# "6 months", "5 to 7 months" or "5, 6 or 7 mois"
_LENGTH = re.compile(
    r"\b(\d{1,2}(?:\s*(?:[,/–-]|to|or|and|a|ou|et)+\s*\d{1,2})*)[\s-]*(?:months?|mois)\b"
)
_FINAL_YEAR = re.compile(r"\bpfe\b|fin d.etudes|final[- ]year (?:internship|project)")
_APPRENTICE = re.compile(r"\balternance\b|\bapprenti\w*")
_NAMES = {
    "internship": {"fr": "un stage", "en": "an internship"},
    "final year": {
        "fr": "un stage de fin d'études (PFE)",
        "en": "a final-year internship",
    },
    "apprenticeship": {"fr": "une alternance", "en": "an apprenticeship"},
    "job": {"fr": "un poste", "en": "a job"},
}


def goals(wanted: SearchSettings, about: str) -> dict[str, str]:
    """`about` is what the candidate wrote. It can say what kind of internship it is.

    Empty when the search says neither how long nor from when.
    """
    length = _LENGTH.search(fold(wanted.wishes))
    months = [int(number) for number in re.findall(r"\d+", length[1])] if length else []
    start = wanted.available_from
    if not (months or start):
        return {}
    text, kind = fold(f"{wanted.wishes}\n{about}"), wanted.kind
    if kind == "internship" and _FINAL_YEAR.search(text):
        kind = "final year"
    elif kind == "internship" and _APPRENTICE.search(text):
        kind = "apprenticeship"
    french, english = [_NAMES[kind]["fr"]], [_NAMES[kind]["en"]]
    if months:
        first, last = min(months), max(months)
        unit = "month" if last == 1 else "months"
        french.append(f"de {first} à {last} mois" if first < last else f"de {last} mois")
        english.append(f"of {first} to {last} {unit}" if first < last else f"of {last} {unit}")
    if start:
        name = MONTH_NAMES["fr"][start.month - 1]
        of = "d'" if name[0] in "ao" else "de "
        french.append(f"à partir {of}{name} {start.year}")
        english.append(f"from {MONTH_NAMES['en'][start.month - 1]} {start.year}")
    return {
        "fr": f"Recherche {' '.join(french)}",
        "en": f"Looking for {' '.join(english)}",
    }


def for_letter(goal: str, language: str) -> str:
    start = "Je " if language == "fr" else "I am "
    return f"{start}{goal[0].lower()}{goal[1:]}."
