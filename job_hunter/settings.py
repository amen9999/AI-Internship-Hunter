"""What to search for. The answers are saved in data/search.json, which Git ignores."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ValidationError, field_validator

from job_hunter import config
from job_hunter.countries import COUNTRIES
from job_hunter.errors import HunterError

KINDS = {"job": "Job", "internship": "Internship or apprenticeship"}
LEVELS = {
    "any": "Any level",
    "junior": "Junior (up to 2 years)",
    "middle": "Middle (2 to 5 years)",
    "senior": "Senior (5 years or more)",
}


# Change it when the offers must be read again in a new way
SCORE_VERSION = "3"


class SearchSettings(BaseModel):
    kind: Literal["job", "internship"] = "job"
    # Only used for jobs
    level: Literal["any", "junior", "middle", "senior"] = "any"
    roles: list[str] = []
    countries: list[str] = []
    city: str = ""
    remote: bool = False
    available_from: date | None = None
    # Anything else that matters, in the user's own words. Gemini reads it with the offers
    wishes: str = ""

    @field_validator("roles")
    @classmethod
    def _clean_roles(cls, roles: list[str]) -> list[str]:
        return list(dict.fromkeys(filter(None, (" ".join(role.split()) for role in roles))))

    @field_validator("countries")
    @classmethod
    def _known_countries(cls, countries: list[str]) -> list[str]:
        unknown = [name for name in countries if name not in COUNTRIES]
        if unknown:
            raise ValueError(f"unknown country: {', '.join(unknown)}")
        return list(dict.fromkeys(countries))

    @field_validator("city", "wishes")
    @classmethod
    def _one_line(cls, text: str) -> str:
        return " ".join(text.split())

    def missing(self) -> str | None:
        """What must be changed before a search, or None."""
        if not self.roles:
            return "Add at least one job title."
        if not self.countries:
            return "Choose at least one country."
        if self.city and len(self.countries) > 1:
            return "Choose only one country when you give a city."
        return None

    def requests(self) -> int:
        """How many searches one run makes."""
        return len(self.roles) * len(self.countries)

    def for_scoring(self) -> str:
        """What the score depends on. When it changes, the offers are scored again."""
        used = {"kind", "roles", "wishes"} | ({"level"} if self.kind == "job" else set())
        return SCORE_VERSION + self.model_dump_json(include=used)


def load() -> SearchSettings:
    try:
        text = config.SEARCH_FILE.read_text(encoding="utf-8")
        return SearchSettings.model_validate_json(text)
    except FileNotFoundError:
        return SearchSettings()
    except ValidationError as error:
        reason = error.errors()[0]["msg"].removeprefix("Value error, ")
        raise HunterError(
            f"{config.SEARCH_FILE.name} is not valid: {reason}. "
            "Correct it, or delete it and fill in your search again."
        ) from error


def save(settings: SearchSettings) -> None:
    config.SEARCH_FILE.parent.mkdir(parents=True, exist_ok=True)
    config.SEARCH_FILE.write_text(settings.model_dump_json(indent=2), encoding="utf-8")
