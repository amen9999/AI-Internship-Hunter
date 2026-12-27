"""Chooses the lines of the CV that a cover letter for an offer should speak about."""

import re

from pydantic import BaseModel

from internship_hunter.deadlines import month_number
from internship_hunter.matching import has_skill
from internship_hunter.outline import Lines, Outline
from internship_hunter.tailored_cv import join_lines
from internship_hunter.text import fold

MIN_FACTS = 2
MAX_FACTS = 4
MAX_FACTS_PER_ENTRY = 2

START = re.compile(r"\b(?:disponib\w*|availab\w*|a partir d\w*|starting|des)\b")
END = re.compile(r"\b(?:jusqu\w*|until)\b")
# A line that was hidden by the privacy step
HIDDEN = re.compile(r"\[[A-Z ]+\]")


class Fact(BaseModel):
    text: str
    # The title of the job or project
    context: str = ""

    def proof(self) -> str:
        return "\n".join(filter(None, (self.context, self.text)))


class Availability(BaseModel):
    """When the student is available, and the line of the CV that says it."""

    month: int | None
    year: int
    line: str


def choose_facts(outline: Outline, anonymized_cv: str, skills: list[str]) -> list[Fact]:
    lines = anonymized_cv.split("\n")
    found, studies = [], []
    for section in outline.sections:
        if section.kind == "education" and section.entries and not studies:
            text = join_lines(section.entries[0].title, lines)
            studies = [Fact(text=text)] if not HIDDEN.search(text) else []
        if section.kind not in ("experience", "projects"):
            continue
        for number, entry in enumerate(section.entries):
            title = join_lines(entry.title, lines)
            for point in entry.points or [None]:
                text = join_lines(point, lines) if point else title
                shared = sum(has_skill(skill, text) for skill in skills)
                fact = Fact(text=text, context=title if point else "")
                found.append((shared, section.kind, (section.title.first, number), fact))
    # A job comes before a school project that fits as well
    found.sort(key=lambda item: (-item[0], item[1] != "experience"))

    chosen, counts = [], {}
    for shared, _, entry, fact in found:
        # A line without any skill of the offer is only used when there is nothing better
        if not shared and len(chosen) >= MIN_FACTS:
            break
        if HIDDEN.search(fact.proof()) or counts.get(entry, 0) == MAX_FACTS_PER_ENTRY:
            continue
        counts[entry] = counts.get(entry, 0) + 1
        chosen.append((entry, fact))
    # The facts of one job or project stay together, the best one first
    order = list(dict.fromkeys(entry for entry, _ in chosen[:MAX_FACTS]))
    chosen = sorted(chosen[:MAX_FACTS], key=lambda item: order.index(item[0]))
    return studies + [fact for _, fact in chosen] if chosen else []


def find_availability(outline: Outline, anonymized_cv: str) -> Availability | None:
    lines = anonymized_cv.split("\n")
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
        for sentence in re.split(r"(?<=[.!?;])\s+", join_lines(group, lines)):
            found = _read_availability(sentence)
            if found:
                return found
    return None


def _read_availability(sentence: str) -> Availability | None:
    text = fold(sentence)
    start = START.search(text)
    if not start or END.search(text) or HIDDEN.search(sentence):
        return None
    after = text[start.end() :]
    year = re.search(r"\b20\d{2}\b", after)
    if not year:
        return None
    before_year = after[: year.start()]
    number = re.search(r"\b(0?[1-9]|1[0-2])/$", before_year)
    month = int(number[1]) if number else None
    for word in re.findall(r"[a-z]+", before_year):
        found = month_number(word)
        if found and not month:
            month = found
    return Availability(month=month, year=int(year.group()), line=sentence.strip())
