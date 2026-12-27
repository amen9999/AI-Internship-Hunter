"""Chooses the lines of the CV that a cover letter for an offer should speak about."""

import re

from pydantic import BaseModel

from internship_hunter.deadlines import MONTHS
from internship_hunter.matching import has_skill
from internship_hunter.outline import Lines, Outline
from internship_hunter.tailored_cv import join_lines
from internship_hunter.text import fold

MAX_FACTS = 4
MAX_FACTS_PER_ENTRY = 2

_MONTH_NAMES = "|".join(name for names in MONTHS for name in names)
AVAILABILITY = re.compile(
    r"\b(?:disponib\w*|availab\w*|a partir d\w*|starting|des)\b[^\n]*?"
    rf"(?:\b(?:{_MONTH_NAMES})[a-z]*\.? 20\d{{2}}|\b\d{{1,2}}/20\d{{2}}|\b20\d{{2}}\b)"
)
# A line that was hidden by the privacy step
HIDDEN = re.compile(r"\[[A-Z ]+\]")


class Fact(BaseModel):
    text: str
    # The title of the job or project
    context: str = ""
    is_availability: bool = False

    def proof(self) -> str:
        return "\n".join(filter(None, (self.context, self.text)))


def choose_facts(outline: Outline, anonymized_cv: str, skills: list[str]) -> list[Fact]:
    lines = anonymized_cv.split("\n")
    found = []
    for section in outline.sections:
        if section.kind not in ("experience", "projects"):
            continue
        for number, entry in enumerate(section.entries):
            title = join_lines(entry.title, lines)
            for point in entry.points or [None]:
                text = join_lines(point, lines) if point else title
                shared = sum(has_skill(skill, text) for skill in skills)
                fact = Fact(text=text, context=title if point else "")
                found.append((shared, (section.title.first, number), fact))
    found.sort(key=lambda item: -item[0])

    chosen, counts = [], {}
    for _, entry, fact in found:
        if HIDDEN.search(fact.proof()) or counts.get(entry, 0) == MAX_FACTS_PER_ENTRY:
            continue
        counts[entry] = counts.get(entry, 0) + 1
        chosen.append((entry, fact))
    # The facts of one job or project stay together, the best one first
    order = list(dict.fromkeys(entry for entry, _ in chosen[:MAX_FACTS]))
    chosen = sorted(chosen[:MAX_FACTS], key=lambda item: order.index(item[0]))
    return [fact for _, fact in chosen] + _availability(outline, lines)


def _availability(outline: Outline, lines: list[str]) -> list[Fact]:
    """The line that says when the student is available, if the CV has one."""
    groups = []
    if outline.header:
        last = outline.header.last
        groups += [Lines(first=n, last=n) for n in range(outline.header.first, last + 1)]
    for section in outline.sections:
        if section.kind == "other":
            groups.append(section.title)
            for entry in section.entries:
                groups += [entry.title, *entry.points]
    for group in groups:
        text = join_lines(group, lines)
        if AVAILABILITY.search(fold(text)) and not HIDDEN.search(text):
            return [Fact(text=text, is_availability=True)]
    return []
