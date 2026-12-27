"""Removes the personal details from a CV before it is sent to Gemini."""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from job_hunter.errors import HunterError
from job_hunter.text import fold

EMAIL = re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")

LINK = re.compile(
    r"https?://\S+|www\.\S+"
    r"|(?<![\w.])(?:[\w-]+\.)*(?:linkedin|github|gitlab|bitbucket|medium|twitter|facebook)"
    r"\.(?:com|io|org)\S*"
    r"|(?<![\w.])[\w-]+(?:\.[\w-]+)*\.(?:com|org|dev|me|tn|fr|app)(?![\w.])(?:/\S*)?",
    re.IGNORECASE,
)

# Lines such as "Address: ..." or "Né le ...". The text is folded: no accents, lowercase
LABELLED_LINE = re.compile(
    r"^[^\w\n]*(?:(?:home |postal )?address|adresse(?: postale)?|date of birth|birth ?date"
    r"|date de naissance|nationality|nationalite)[ \t]*[:\-][^\n]*"
    r"|(?<!\w)(?:born on|nee? le)[ \t]+[^\n|]*",
    re.MULTILINE,
)

# The line with the email or the phone number often has the city too.
# A longer line is probably a whole paragraph, so it is kept
CONTACT_LINE = re.compile(r"^(?=[^\n]*\[(?:EMAIL|PHONE)\])[^\n]{1,200}$", re.MULTILINE)

SEPARATOR = r"[ \t\u00a0\u202f.()/\-\u2010-\u2015]"
NUMBER = re.compile(rf"(?<![\w+])(?:\+[ ]?)?\(?\d(?:{SEPARATOR}*\d){{7,}}(?!\w)")
DATES = re.compile(
    r"(?<!\d)(?:\d{1,2}[/.\-]\d{1,2}[/.\-](?:19|20)\d{2}"
    r"|(?:19|20)\d{2}[/.\-]\d{1,2}[/.\-]\d{1,2}"
    r"|\d{1,2}[/.\-](?:19|20)\d{2}|(?:19|20)\d{2}[/.\-]\d{1,2}(?!\d)|(?:19|20)\d{2})(?!\d)"
)


@dataclass
class AnonymizedCV:
    """The text has the same number of lines as the original, so they can be compared."""

    text: str
    removed: dict[str, int] = field(default_factory=dict)


def anonymize(text: str, candidate_name: str, hidden: Iterable[str] = ()) -> AnonymizedCV:
    """`hidden` has the other words that the user wants to remove, such as a school."""
    words = [word for word in re.findall(r"[^\W\d_]+", fold(candidate_name)) if len(word) > 1]
    if not words:
        raise HunterError("CANDIDATE_NAME must be your full name, as written on your CV.")

    removed = {}
    # Links and emails go first, because they often contain the name
    text, removed["emails"] = EMAIL.subn("[EMAIL]", text)
    text, removed["links"] = LINK.subn("[LINK]", text)
    text, removed["personal lines"] = _remove(text, LABELLED_LINE, "[PERSONAL DETAIL]")
    text, removed["phone numbers"] = _remove_phone_numbers(text)
    text, removed["names"] = _remove(text, _name_pattern(words), "[NAME]")
    phrases = [r"[^\S\n]+".join(map(re.escape, fold(phrase).split())) for phrase in hidden]
    phrases = sorted(filter(None, phrases), key=len, reverse=True)
    if phrases:
        pattern = re.compile(rf"(?<!\w)(?:{'|'.join(phrases)})(?!\w)")
        text, removed["words you chose"] = _remove(text, pattern, "[HIDDEN]")
    text, removed["contact lines"] = CONTACT_LINE.subn("[CONTACT LINE]", text)
    return AnonymizedCV(text, removed)


def _name_pattern(words: list[str]) -> re.Pattern:
    """Match any words of the name, alone, joined ("JaneDoe") or spaced out ("J A N E")."""
    spaced = "|".join(" ?".join(word) for word in sorted(words, key=len, reverse=True))
    return re.compile(rf"(?<![^\W\d_])(?:{spaced})(?:[ \t\u00a0.\-]*(?:{spaced}))*(?![^\W\d_])")


def _remove(text: str, pattern: re.Pattern, label: str) -> tuple[str, int]:
    """Search in the folded text, so case and accents don't matter, and cut the original."""
    pieces, position, count = [], 0, 0
    for match in pattern.finditer(fold(text)):
        pieces += [text[position : match.start()], label]
        position = match.end()
        count += 1
    return "".join(pieces) + text[position:], count


def find_phone_numbers(text: str) -> list[str]:
    return [match.group() for match in NUMBER.finditer(text) if _is_phone_number(match.group())]


def _is_phone_number(number: str) -> bool:
    # "2023 - 2026" has eight digits too, but it is only made of dates
    return number.startswith(("+", "00")) or bool(re.search(r"\d", DATES.sub("", number)))


def _remove_phone_numbers(text: str) -> tuple[str, int]:
    count = 0

    def replace(match: re.Match) -> str:
        nonlocal count
        number = match.group()
        if not _is_phone_number(number):
            return number
        count += 1
        return "[PHONE]"

    return NUMBER.sub(replace, text), count
