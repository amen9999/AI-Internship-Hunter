"""Where files are kept, and the settings of the .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

from job_hunter.errors import HunterError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
CV_FOLDER = PROJECT_ROOT / "cv"
# Other files about the user, such as the PDF of a LinkedIn profile
DOCUMENTS_FOLDER = CV_FOLDER / "documents"
DATA_FOLDER = PROJECT_ROOT / "data"

OUTLINE_FILE = DATA_FOLDER / "cv_outline.json"
DRAFTS_FOLDER = PROJECT_ROOT / "generated"

ANONYMIZED_CV_FILE = DATA_FOLDER / "anonymized_cv.txt"
PROFILE_FILE = DATA_FOLDER / "candidate_profile.json"
DATABASE_FILE = DATA_FOLDER / "offers.db"
DESIGN_FILE = DATA_FOLDER / "design.json"
SEARCH_FILE = DATA_FOLDER / "search.json"
EXTRA_FACTS_FILE = DATA_FOLDER / "extra_facts.json"
# Where the daily search stopped
AUTOPILOT_FILE = DATA_FOLDER / "autopilot.json"
# What the last daily run did
AUTOPILOT_LOG = DATA_FOLDER / "autopilot.log"
# Other words to remove from the CV, one per line
HIDDEN_WORDS_FILE = DATA_FOLDER / "hidden_words.txt"

DEFAULT_MODEL = "gemini-3.8-flash"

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


def model_name() -> str:
    return optional_setting("GEMINI_MODEL") or DEFAULT_MODEL


def letter_model() -> str:
    """The letter can use another model than the offers."""
    return optional_setting("GEMINI_LETTER_MODEL") or model_name()
