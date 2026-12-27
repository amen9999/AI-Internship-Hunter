"""Does everything alone, so that the user only answers yes or no.

It searches, checks and scores the offers, then writes the CV and the letter for the best ones.
It never applies: the user sends each application after a yes.
"""

import json
import re

from job_hunter import config, documents, pipeline, review
from job_hunter.errors import HunterError
from job_hunter.pipeline import Log
from job_hunter.privacy import EMAIL
from job_hunter.settings import SearchSettings
from job_hunter.store import SavedOffer, Store
from job_hunter.text import fold

# Only offers that really fit get documents, a few in each run, because Gemini has a daily limit
MIN_SCORE = 70
MAX_PREPARED = 3
# 6 requests a day stay under the 200 of a month of the free JSearch plan
REQUESTS_PER_DAY = 6

# The words just before the address, in the same sentence
APPLY_TO = re.compile(
    r"(?:envoye[rz]|envoi|adresse[rz]|transmet\w*|postule[rz]|candidat\w* (?:a|par|sur)|send|submit"
    r"|apply|applications? (?:to|by)|bewerb\w*|enviar?|inviare?)\b[^.!?\n]{0,100}$"
)
OTHER_CONTACT = re.compile(
    r"handicap|disab|accommodation|accompagnement|amenagement|unsubscribe|desabonn|desinscri"
    r"|no-?reply|privacy|dpo|rgpd|gdpr|support|abuse|press|complain|reclamation"
)


def run(settings: SearchSettings, store: Store, log: Log, every_day: bool = False) -> int:
    """Return how many offers wait for an answer. `every_day` searches only some countries."""
    problem = settings.missing()
    if problem:
        raise HunterError(problem)
    if every_day and not _is_approved():
        raise HunterError("Open the dashboard once and check the text of your CV first.")
    profile = pipeline.update_profile(log)
    search = _part_of_today(settings) if every_day else settings
    if every_day:
        log(f"Today's countries: {', '.join(search.countries)}.")
    pipeline.search(search, store, log)
    pipeline.check_pages(store, log)
    pipeline.score(profile, settings, store, log)
    prepare(store, log)
    return len(to_answer(store))


def _is_approved() -> bool:
    """The user approved the text of this CV when its profile was made."""
    saved = pipeline.saved_profile()
    return saved is not None and saved.cv_id == pipeline.cv_id(pipeline.prepare_cv().text)


def _part_of_today(settings: SearchSettings) -> SearchSettings:
    """The next countries of the list, so that all of them are searched in a few days."""
    try:
        position = int(json.loads(config.AUTOPILOT_FILE.read_text(encoding="utf-8"))["next"])
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        position = 0
    countries = settings.countries
    number = min(len(countries), max(1, REQUESTS_PER_DAY // len(settings.roles)))
    chosen = [countries[(position + n) % len(countries)] for n in range(number)]
    config.AUTOPILOT_FILE.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"next": (position + number) % len(countries)})
    config.AUTOPILOT_FILE.write_text(text, encoding="utf-8")
    return settings.model_copy(update={"countries": chosen})


def is_ready(saved: SavedOffer) -> bool:
    return bool(documents.saved_cv(saved) and documents.saved_draft(saved))


def best(store: Store) -> list[SavedOffer]:
    """The open offers without an answer that fit well, the best first."""
    return [
        saved
        for saved in pipeline.visible(store.all())
        if saved.status == "new" and saved.assessment and saved.assessment.score >= MIN_SCORE
    ]


def to_answer(store: Store) -> list[SavedOffer]:
    return [saved for saved in best(store) if is_ready(saved)]


def to_send(store: Store) -> list[SavedOffer]:
    """The offers with a yes that are not sent yet."""
    return [saved for saved in pipeline.visible(store.all()) if saved.status == "interested"]


def prepare(store: Store, log: Log, limit: int = MAX_PREPARED) -> int:
    """Write the CV and the letter of the best offers that don't have them."""
    offers = best(store)
    waiting = [saved for saved in offers if not is_ready(saved)]
    # The offers that already wait for an answer come first
    waiting = waiting[: max(0, limit - (len(offers) - len(waiting)))]
    if not waiting:
        return 0
    read_pages(log)
    done = 0
    for saved in waiting:
        log(f"Writing the CV and the letter for: {saved.offer.title}")
        try:
            write_both(saved)
            done += 1
            # The opinion helps to decide, but the documents are ready without it
            review.write_review(saved)
        except HunterError as error:
            log(f"Warning: {error}")
    log(f"{done} applications are ready for your answer.")
    return done


def read_pages(log: Log) -> None:
    """New facts are useful but not necessary, so a problem here never stops the rest."""
    log("Looking for facts in your GitHub and portfolio...")
    try:
        documents.update_facts()
    except HunterError as error:
        log(f"Warning: {error}")


def write_both(saved: SavedOffer, language: str | None = None) -> None:
    cv = documents.draft_cv(saved, language)
    documents.draft_letter(saved, cv.cv)


def application_email(description: str) -> str:
    """The address where the offer asks to send the application, if it gives one."""
    text = fold(description)
    for match in EMAIL.finditer(text):
        before = text[max(0, match.start() - 160) : match.start()]
        near = text[max(0, match.start() - 160) : match.end() + 80]
        if APPLY_TO.search(before) and not OTHER_CONTACT.search(near):
            return match.group().rstrip(".")
    return ""
