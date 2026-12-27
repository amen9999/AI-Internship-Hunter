"""Settings: what to search for, and where files are kept."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

from internship_hunter.errors import HunterError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CV_FOLDER = PROJECT_ROOT / "cv"
DATA_FOLDER = PROJECT_ROOT / "data"

OUTLINE_FILE = DATA_FOLDER / "cv_outline.json"
DRAFTS_FOLDER = PROJECT_ROOT / "generated"

ANONYMIZED_CV_FILE = DATA_FOLDER / "anonymized_cv.txt"
PROFILE_FILE = DATA_FOLDER / "candidate_profile.json"
DATABASE_FILE = DATA_FOLDER / "offers.db"

DEFAULT_MODEL = "gemini-3.8-flash"

TARGET_ROLES = ["Cloud Engineer", "DevOps Engineer"]


# An offer with one of these words in its title is read by Gemini before the others
ROLE_WORDS = [
    "cloud",
    "devops",
    "devsecops",
    "sre",
    "site reliability",
    "infrastructure",
    "platform",
]


@dataclass(frozen=True)
class Country:
    code: str
    # The word for "internship" that is added to the search in this country
    search_word: str


TARGET_COUNTRIES = {
    "Tunisia": Country("tn", "stage"),
    "France": Country("fr", "stage"),
    "Belgium": Country("be", "stage"),
    "Luxembourg": Country("lu", "stage"),
    "Netherlands": Country("nl", "stage"),
    "Ireland": Country("ie", "internship"),
    "Spain": Country("es", "prácticas"),
    "Italy": Country("it", "stage"),
    "United Kingdom": Country("gb", "internship"),
    "Canada": Country("ca", "internship"),
    "United States": Country("us", "internship"),
}

# Gemini reads the new offers in groups. The rest waits for the next run
OFFERS_PER_REQUEST = 20
REQUESTS_PER_RUN = 3


def load_settings() -> None:
    load_dotenv(PROJECT_ROOT / ".env")


def optional_setting(name: str) -> str:
    return os.getenv(name, "").strip()


def required_setting(name: str) -> str:
    value = optional_setting(name)
    if not value:
        raise HunterError(f"{name} is missing. Add it to the .env file (see .env.example).")
    return value


def letter_model() -> str:
    """The letter needs a careful model, even if a smaller one reads the offers."""
    return optional_setting("GEMINI_LETTER_MODEL") or DEFAULT_MODEL


def model_name() -> str:
    return optional_setting("GEMINI_MODEL") or DEFAULT_MODEL
