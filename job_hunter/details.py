"""Finds what a new line of the CV lost, compared with the line that it comes from."""

import re

from job_hunter.letter import COMMON_WORDS, _names_and_numbers, _with_digits
from job_hunter.matching import has_skill
from job_hunter.technologies import TECHNOLOGIES
from job_hunter.text import fold

# A line with less than this part of the words has lost too much
MIN_KEPT = 0.6
SMALL_WORDS = COMMON_WORDS["fr"] | COMMON_WORDS["en"] | {"afin", "ainsi", "que", "via", "their"}
# Short names that change in a translation, such as "BDD" for "database"
TRANSLATED = set(
    "bdd ia pfe si rh ai hr it cv rgpd gdpr ong ngo tva vat tal nlp ue eu onu un".split()
)
# Words that a recruiter would miss, in French and in English
IMPORTANT = {
    "real time": r"temps reel|real[- ]time",
    "the security": r"securi|secur",
    "the automation": r"automati|automat",
    "computer science": r"informatique|comput|\bit\b|software|information tech",
    "daily": r"quotidien|journalier|daily|every day",
    "private": r"\bprive|\bprivat",
    "several": r"\bplusieurs|\bdivers|\bseveral|\bmultiple|\bvarious|\bmany|\bdifferent",
}
LIST = r",?\s+(?:et|and|ou|or|&)\s+|,\s(?!afin|pour|permettant|en\s|to\s|dont|which|allowing)"
# Other words that can link two parts in the new line
LINKS = LIST + r"|\s(?:\+|ainsi que|as well as|avec|with|puis|then)\s|\s?[/;]\s?"


def lost_details(new: str, old: str) -> list[str]:
    """The tools, numbers and short names, such as "EC2", that the new line doesn't have."""
    lost = [name for name in TECHNOLOGIES if has_skill(name, old) and not has_skill(name, new)]
    new, old = (re.sub(r"(\d),(\d)", r"\1.\2", text) for text in (new, old))
    kept = f" {fold(new)} {_with_digits(fold(new))} "
    for word in _names_and_numbers(old):
        technical = any(c.isdigit() for c in word) or any(c.isupper() for c in word[1:])
        if not technical or fold(word) in TRANSLATED:
            continue
        # "2e" is "2nd", and also "Q2"
        number = re.fullmatch(r"(\d+(?:\.\d+)?)(?:er?|eme|st|nd|rd|th)?", fold(word))
        if number:
            there = re.search(rf"(?<!\d){re.escape(number[1])}(?!\d)", kept)
        else:
            there = re.search(rf"(?<!\w){re.escape(fold(word))}s?(?!\w)", kept)
        if not there and not any(has_skill(word, name) for name in lost):
            lost.append(word)
    for name, words in IMPORTANT.items():
        if re.search(words, fold(old)) and not re.search(words, fold(new)):
            lost.append(name)
    return list(dict.fromkeys(lost))


def part_kept(new: str, old: str) -> float:
    """How long the new line is, without the small words. 1 is as long as the old one."""
    return min(1.0, _words(new) / max(1, _words(old)))


def what_is_lost(new: str, old: str) -> str:
    """The reason to write the line again, or an empty text."""
    lost = lost_details(new, old)
    if lost:
        return f"It lost {', '.join(lost)}. Keep every detail of the original."
    if len(re.findall(LINKS, new, re.I)) < len(re.findall(LIST, old, re.I)):
        return "It lost a part of a list. Keep every detail of the original."
    if part_kept(new, old) < MIN_KEPT:
        return "It is much shorter than the original. Keep every detail of it."
    return ""


def _words(text: str) -> int:
    # "Mise en place" is one word in English: "Set up"
    text = re.sub(r"\bmise? (?:en (?:place|(?:œ|oe)uvre)|a jour)\b", "mise", fold(text))
    text = text.replace("site web", "site").replace("etat des lieux", "etat")
    return sum(word not in SMALL_WORDS for word in re.findall(r"[^\W_]{2,}|\d", text))
