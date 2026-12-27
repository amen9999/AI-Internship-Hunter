"""Checks a deadline given by the AI against the text of the offer."""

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
    quote = " ".join(fold(quote).split())
    if not quote or quote not in " ".join(fold(description).split()):
        return None

    numbers = [int(number) for number in re.findall(r"\d+", quote)]
    years = [number for number in numbers if 2000 <= number <= 2100]
    if years and deadline.year not in years:
        return None
    if deadline.day not in numbers:
        return None
    names = MONTHS[deadline.month - 1]
    has_name = any(word.startswith(names) for word in re.findall(r"[^\W\d_]+", quote))
    has_number = re.search(
        rf"\b0?{deadline.day}[/.\-]0?{deadline.month}\b|\b0?{deadline.month}[/.\-]0?{deadline.day}\b",
        quote,
    )
    return deadline if has_name or has_number else None
