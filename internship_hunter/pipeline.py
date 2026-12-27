"""The steps of the program, shared by the command line and the dashboard."""

import hashlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from pydantic import BaseModel, ValidationError

from internship_hunter import config
from internship_hunter.cv_reader import find_cv, read_cv
from internship_hunter.errors import HunterError
from internship_hunter.filtering import is_internship
from internship_hunter.matching import assess, relevance
from internship_hunter.page import open_page
from internship_hunter.privacy import AnonymizedCV, anonymize
from internship_hunter.profile import CandidateProfile, analyze_cv
from internship_hunter.sources import MAX_DESCRIPTION, find_offers
from internship_hunter.store import SavedOffer, Store

Log = Callable[[str], None]

DAYS_BETWEEN_CHECKS = 3
# Shorter descriptions are replaced with the text of the page
SHORT_DESCRIPTION = 600


class SavedProfile(BaseModel):
    cv_id: str
    profile: CandidateProfile


def open_store() -> Store:
    return Store(config.DATABASE_FILE)


def prepare_cv() -> AnonymizedCV:
    """Remove the personal details and save the text, without sending anything."""
    text = read_cv(find_cv(config.CV_FOLDER))
    result = anonymize(text, config.required_setting("CANDIDATE_NAME"))
    _save(config.ANONYMIZED_CV_FILE, result.text)
    return result


# Change it when the profile is made in a new way, so that old profiles are made again
PROFILE_VERSION = "2"


def cv_id(anonymized: str) -> str:
    return hashlib.sha256((PROFILE_VERSION + anonymized).encode()).hexdigest()[:16]


def saved_profile() -> SavedProfile | None:
    try:
        return SavedProfile.model_validate_json(config.PROFILE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return None


def update_profile(log: Log, force: bool = False) -> SavedProfile:
    """Ask Gemini to read the CV, but only if the CV has changed."""
    text = prepare_cv().text
    saved = saved_profile()
    if saved and saved.cv_id == cv_id(text) and not force:
        log("The CV has not changed, so the saved profile is used.")
        return saved
    log("Gemini is reading the anonymized CV...")
    saved = SavedProfile(cv_id=cv_id(text), profile=analyze_cv(text))
    _save(config.PROFILE_FILE, saved.model_dump_json(indent=2))
    log(f"{len(saved.profile.technical_skills)} skills found.")
    return saved


def search(countries: list[str], store: Store, log: Log) -> int:
    """Find offers and save the internships. Return how many are new."""
    offers = find_offers(countries, store, log)
    internships = [offer for offer in offers if is_internship(offer)]
    added = store.add(internships)
    log(f"{len(offers)} offers found, {len(internships)} for students or beginners, {added} new.")
    return added


def check_pages(store: Store, log: Log) -> None:
    """Open the page of the offers, to find those that are closed."""
    limit = date.today() - timedelta(days=DAYS_BETWEEN_CHECKS)
    waiting = [
        offer
        for offer in store.all()
        if offer.status in ("new", "interested")
        and not offer.is_rejected()
        and not offer.is_closed()
        and (offer.checked is None or offer.checked <= limit)
    ]
    if not waiting:
        return
    log(f"Checking that {len(waiting)} offers are still open...")
    with ThreadPoolExecutor(max_workers=8) as pool:
        pages = list(pool.map(lambda saved: open_page(saved.offer.url), waiting))
    for saved, page in zip(waiting, pages, strict=True):
        offer = saved.offer
        if page.state == "open" and len(offer.description) < SHORT_DESCRIPTION < len(page.text):
            offer = offer.model_copy(update={"description": page.text[:MAX_DESCRIPTION]})
        store.save_page(saved.id, page.state, offer)
    states = [page.state for page in pages]
    log(f"{states.count('closed')} closed, {states.count('unknown')} could not be checked.")


def score(saved: SavedProfile, store: Store, log: Log) -> None:
    """Let Gemini read the offers that have no score for this CV yet."""
    waiting = [
        offer
        for offer in store.all()
        if offer.cv_id != saved.cv_id
        and offer.status in ("new", "interested")
        and not offer.is_closed()
    ]
    waiting.sort(key=lambda offer: relevance(saved.profile, offer.offer), reverse=True)
    if not waiting:
        log("Every offer already has a score.")
        return

    size, scored = config.OFFERS_PER_REQUEST, 0
    for start in range(0, min(len(waiting), size * config.REQUESTS_PER_RUN), size):
        group = waiting[start : start + size]
        log(f"Gemini is reading offers {start + 1} to {start + len(group)} of {len(waiting)}...")
        try:
            results = assess(saved.profile, group)
        except HunterError as error:
            log(f"Warning: Gemini stopped, so some offers have no score yet. {error}")
            break
        for number, (offer, assessment) in results.items():
            store.save_assessment(number, assessment, saved.cv_id, offer)
        scored += len(results)
    left = len(waiting) - scored
    log(f"{scored} offers scored." + (f" {left} wait for the next run." if left else ""))


def visible(offers: list[SavedOffer]) -> list[SavedOffer]:
    """The offers worth reading, best score first."""
    kept = [
        o for o in offers if not o.is_rejected() and not o.is_closed() and o.status != "ignored"
    ]
    return sorted(kept, key=lambda o: o.assessment.score if o.assessment else -1, reverse=True)


def _save(file, text: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
