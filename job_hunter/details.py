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
TRANSLATED = {"bdd", "ia", "pfe", "si", "rh", "ai", "hr", "it", "cv"}


def lost_details(new: str, old: str) -> list[str]:
    """The tools, numbers and short names, such as "EC2", that the new line doesn't have."""
    lost = [name for name in TECHNOLOGIES if has_skill(name, old) and not has_skill(name, new)]
    kept = f" {fold(new)} {_with_digits(fold(new))} "
    for word in _names_and_numbers(old):
        technical = any(c.isdigit() for c in word) or any(c.isupper() for c in word[1:])
        if not technical or fold(word) in TRANSLATED:
            continue
        there = re.search(rf"(?<!\w){re.escape(fold(word))}s?(?!\w)", kept)
        if not there and not any(has_skill(word, name) for name in lost):
            lost.append(word)
    return list(dict.fromkeys(lost))


def part_kept(new: str, old: str) -> float:
    """How long the new line is, without the small words. 1 is as long as the old one."""
    return min(1.0, _words(new) / max(1, _words(old)))


def what_is_lost(new: str, old: str) -> str:
    """The reason to write the line again, or an empty text."""
    lost = lost_details(new, old)
    if lost:
        return f"It lost {', '.join(lost)}. Keep every detail of the original."
    if part_kept(new, old) < MIN_KEPT:
        return "It is much shorter than the original. Keep every detail of it."
    return ""


def _words(text: str) -> int:
    # "Mise en place" is one word in English: "Set up"
    text = re.sub(r"\bmise? en (?:place|(?:œ|oe)uvre)\b", "mise", fold(text))
    return sum(word not in SMALL_WORDS for word in re.findall(r"[^\W_]{2,}", text))
