"""Facts that are true but not in the CV. The user writes them once, in the dashboard."""

from pydantic import BaseModel, ValidationError

from job_hunter import config


class ExtraFacts(BaseModel):
    # Each text has one fact per line
    goal: str = ""
    languages: str = ""
    certificates: str = ""
    # Added to the contact details, so they are never sent to Gemini
    links: str = ""
    # More facts about a job or project of the CV, by its title
    entries: dict[str, str] = {}


def split(text: str) -> list[str]:
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def load() -> ExtraFacts:
    try:
        text = config.EXTRA_FACTS_FILE.read_text(encoding="utf-8")
        return ExtraFacts.model_validate_json(text)
    except (FileNotFoundError, ValidationError):
        return ExtraFacts()


def save(facts: ExtraFacts) -> None:
    config.EXTRA_FACTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.EXTRA_FACTS_FILE.write_text(facts.model_dump_json(indent=2), encoding="utf-8")
