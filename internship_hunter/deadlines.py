"""Checks the dates given by the AI against the text of the offer."""

import re
from datetime import date

from internship_hunter.text import fold

# How each month starts in English, French, Spanish, Italian, Dutch and German
MONTHS = [
    ("jan", "ene", "gen"),
    ("feb", "fev"),
    ("mar", "maart", "marz"),
    ("apr", "avr", "abr"),
    ("may", "mai", "mag", "mei"),
    ("jun", "juin", "giu"),
    ("jul", "juil", "lug"),
    ("aug", "aou", "ago"),
    ("sep", "set"),
    ("oct", "ott", "okt"),
    ("nov",),
    ("dec", "dic", "dez"),
]


def verified_deadline(day: str, quote: str, description: str) -> date | None:
    """Return the date only if the quote is really in the offer and contains this date."""
    try:
        deadline = date.fromisoformat(day.strip())
    except ValueError:
        return None
    quote = _found(quote, description)
    if not quote:
        return None

    numbers = [int(number) for number in re.findall(r"\d+", quote)]
    years = [number for number in numbers if 2000 <= number <= 2100]
    if years and deadline.year not in years:
        return None
    if deadline.day not in numbers:
        return None
    has_name = _names_month(deadline.month, quote)
    has_number = re.search(
        rf"\b0?{deadline.day}[/.\-]0?{deadline.month}\b|\b0?{deadline.month}[/.\-]0?{deadline.day}\b",
        quote,
    )
    return deadline if has_name or has_number else None


def verified_start(start: str, quote: str, description: str) -> str | None:
    """Same check for a start, written "2027-02" or only "2027"."""
    match = re.fullmatch(r"(20\d{2})(?:-(0[1-9]|1[0-2]))?", start.strip())
    quote = _found(quote, description)
    if not match or match[1] not in quote:
        return None
    month = int(match[2] or 0)
    has_number = re.search(rf"\b0?{month}[/.\-]{match[1]}|{match[1]}[/.\-]0?{month}\b", quote)
    return start.strip() if not month or _names_month(month, quote) or has_number else match[1]


def start_has_passed(start: str, today: date) -> bool:
    return start < today.isoformat()[: len(start)]


def _found(quote: str, description: str) -> str:
    """The quote without accents and capitals, or nothing if it is not in the offer."""
    quote = " ".join(fold(quote).split())
    return quote if quote in " ".join(fold(description).split()) else ""


def _names_month(month: int, quote: str) -> bool:
    words = re.findall(r"[^\W\d_]+", quote)
    return any(word.startswith(MONTHS[month - 1]) for word in words)


# Whole words, because "mar" also starts "marketing"
MONTH_WORDS = [
    "january janvier enero gennaio januari januar",
    "february fevrier febrero febbraio februari februar",
    "march mars marzo maart marz",
    "april avril abril aprile",
    "may mai mayo maggio mei",
    "june juin junio giugno juni",
    "july juillet julio luglio juli",
    "august aout agosto augustus",
    "september septembre septiembre settembre",
    "october octobre octubre ottobre oktober",
    "november novembre noviembre",
    "december decembre diciembre dicembre dezember",
]


def month_number(word: str) -> int | None:
    """The number of a month written in full, without accents."""
    for number, words in enumerate(MONTH_WORDS, start=1):
        if word in words.split():
            return number
    return None
