"""True facts that are not in the CV. The app finds them, and the user keeps or removes them."""

from datetime import date
from difflib import SequenceMatcher
from typing import Literal

from pydantic import BaseModel, ValidationError

from job_hunter import config
from job_hunter.text import fold

YOU = "You"
MY_SEARCH = "My search"


class ExtraFacts(BaseModel):
    """What the CV and the letter can use."""

    # Each text has one fact per line
    goal: str = ""
    languages: str = ""
    certificates: str = ""
    # Added to the contact details, so they are never sent to Gemini
    links: str = ""
    # More facts about a job or project of the CV, by its title
    entries: dict[str, str] = {}
    # The goal by language, when it comes from the search settings
    goals: dict[str, str] = {}


class FoundFact(BaseModel):
    kind: Literal["goal", "language", "certificate", "entry", "link"]
    text: str
    # The text before the user corrected it
    found: str = ""
    # The title of the job or project
    entry: str = ""
    # Where it was found, and the words that prove it
    source: str = YOU
    url: str = ""
    quote: str = ""
    # Why the user must decide
    question: str = ""
    used: bool = True
    # The user ticked or unticked it
    decided: bool = False

    def is_corrected(self) -> bool:
        return bool(self.found) and self.text != self.found


class SavedFacts(BaseModel):
    facts: list[FoundFact] = []
    # What the user wrote in their own words
    note: str = ""
    # To know when the pages changed, and to look only once a day
    read_id: str = ""
    checked: date | None = None


def split(text: str) -> list[str]:
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def load() -> SavedFacts:
    try:
        text = config.EXTRA_FACTS_FILE.read_text(encoding="utf-8")
        saved = SavedFacts.model_validate_json(text)
        if saved.model_fields_set:
            return saved
        return _from_old_form(ExtraFacts.model_validate_json(text))
    except (FileNotFoundError, ValidationError):
        return SavedFacts()


def save(saved: SavedFacts) -> None:
    config.EXTRA_FACTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.EXTRA_FACTS_FILE.write_text(saved.model_dump_json(indent=2), encoding="utf-8")


def used() -> ExtraFacts:
    facts = [fact for fact in load().facts if fact.used and fact.text.strip()]

    def lines(kind: str) -> str:
        return "\n".join(fact.text for fact in facts if fact.kind == kind)

    entries: dict[str, str] = {}
    for fact in facts:
        if fact.kind == "entry":
            entries[fact.entry] = f"{entries.get(fact.entry, '')}\n{fact.text}".strip()
    return ExtraFacts(
        goal=lines("goal"),
        languages=lines("language"),
        certificates=lines("certificate"),
        links=lines("link"),
        entries=entries,
    )


def merge(old: list[FoundFact], new: list[FoundFact], read: set[str]) -> list[FoundFact]:
    """Keep every choice and correction of the user. `read` has the names of the new pages."""
    # A page that was not read this time can be back tomorrow
    result = [
        fact
        for fact in old
        if (fact.source == YOU or fact.source not in read or fact.decided or fact.is_corrected())
        and not any(_same(fact, other) for other in new if fact.source != YOU)
    ]
    for fact in new:
        before = next((other for other in old if _same(fact, other)), None)
        if before is None:
            result.append(fact)
        elif before.source != YOU:
            text = before.text if before.is_corrected() else fact.text
            # A line that the user decided on keeps this choice
            used = before.used if before.decided else fact.used
            result.append(
                fact.model_copy(update={"text": text, "used": used, "decided": before.decided})
            )
    return result


def _same(one: FoundFact, other: FoundFact) -> bool:
    if (one.kind, one.entry) != (other.kind, other.entry):
        return False
    if one.kind == "goal" or (one.quote and fold(one.quote) == fold(other.quote)):
        return True
    if one.kind == "language":
        # "French: B2" and "French: fluent" are the same language
        return fold(one.text).split(":")[0].strip() == fold(other.text).split(":")[0].strip()
    return SequenceMatcher(None, fold(one.text), fold(other.text)).ratio() > 0.8


def _from_old_form(old: ExtraFacts) -> SavedFacts:
    """An older version had a form, and what the user wrote there stays."""
    facts = [
        FoundFact(kind=kind, text=line)
        for kind, text in (
            ("goal", old.goal),
            ("language", old.languages),
            ("certificate", old.certificates),
            ("link", old.links),
        )
        for line in split(text)
    ]
    facts += [
        FoundFact(kind="entry", text=line, entry=title)
        for title, text in old.entries.items()
        for line in split(text)
    ]
    return SavedFacts(facts=facts)
