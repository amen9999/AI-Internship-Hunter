"""The command line: `python main.py` runs every step, or give the name of one step."""

import argparse
import json
from pathlib import Path

from pydantic import BaseModel, TypeAdapter, ValidationError

from internship_hunter import config
from internship_hunter.cv_reader import find_cv, read_cv
from internship_hunter.errors import HunterError
from internship_hunter.filtering import is_internship
from internship_hunter.matching import Match, match_skills, score_with_ai
from internship_hunter.offers import Offer, find_offers
from internship_hunter.privacy import anonymize
from internship_hunter.profile import CandidateProfile, analyze_cv
from internship_hunter.report import build_report


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Find internships that fit your CV.")
    parser.add_argument(
        "step",
        nargs="?",
        default="all",
        choices=["all", "privacy", "profile", "search", "match"],
        help="the step to run (default: all). 'privacy' sends nothing",
    )
    parser.add_argument(
        "--countries",
        nargs="+",
        metavar="COUNTRY",
        choices=list(config.TARGET_COUNTRIES),
        default=list(config.TARGET_COUNTRIES),
        help=f"where to search (default: all): {', '.join(config.TARGET_COUNTRIES)}",
    )
    options = parser.parse_args(arguments)
    config.load_settings()

    try:
        if options.step == "privacy":
            check_privacy()
        if options.step in ("all", "profile"):
            build_profile()
        if options.step in ("all", "search"):
            search_offers(options.countries)
        if options.step in ("all", "match"):
            match_offers()
    except HunterError as error:
        print(f"\nError: {error}")
        return 1
    return 0


def check_privacy() -> str:
    """Remove the personal details and save the result, without sending anything."""
    print("Reading the CV...")
    text = read_cv(find_cv(config.CV_FOLDER))
    result = anonymize(text, config.required_setting("CANDIDATE_NAME"))
    _save(config.ANONYMIZED_CV_FILE, result.text)
    for label, count in result.removed.items():
        print(f"  {label} removed: {count}")
    if not result.removed["names"]:
        print("  Warning: your name was not found. Check CANDIDATE_NAME in .env.")
    print(f"  This is the text for Gemini: {config.ANONYMIZED_CV_FILE}")
    return result.text


def build_profile() -> None:
    text = check_privacy()
    print("Asking Gemini to read the anonymized CV...")
    profile = analyze_cv(text)
    _save(config.PROFILE_FILE, profile.model_dump_json(indent=2))
    print(f"  {len(profile.technical_skills)} skills found")


def search_offers(countries: list[str]) -> None:
    print("Searching for offers...")
    offers = find_offers(countries)
    internships = [offer for offer in offers if is_internship(offer)]
    _save_list(config.OFFERS_FILE, internships)
    print(f"  {len(offers)} different offers, {len(internships)} for students or beginners")


def match_offers() -> None:
    profile = _load(config.PROFILE_FILE, TypeAdapter(CandidateProfile), "profile")
    offers = _load(config.OFFERS_FILE, TypeAdapter(list[Offer]), "search")
    print("Comparing the offers with the profile...")
    matches = match_skills(profile, offers)
    try:
        matches = score_with_ai(profile, matches)
    except HunterError as error:
        print(f"  Warning: no AI scores this time, sorted by shared skills only. {error}")
    _save_list(config.RESULTS_FILE, matches)
    _save(config.REPORT_FILE, build_report(matches))
    print_best(matches)
    print(f"\nFull report: {config.REPORT_FILE}")


def print_best(matches: list[Match]) -> None:
    if not matches:
        print("\nNo internships found.")
        return
    print("\nBest matches:")
    for match in matches[:5]:
        score = "not scored" if match.ai_score is None else f"{match.ai_score}/100"
        offer = match.offer
        print(f"  {score}: {offer.title}, {offer.company} ({offer.location or offer.country})")


def _save(file: Path, text: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")


def _save_list(file: Path, items: list[BaseModel]) -> None:
    _save(file, json.dumps([item.model_dump() for item in items], indent=2, ensure_ascii=False))


def _load(file: Path, adapter: TypeAdapter, step: str):
    try:
        return adapter.validate_json(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise HunterError(f"{file.name} is missing. Run: python main.py {step}") from None
    except ValidationError:
        raise HunterError(f"{file.name} is not valid. Run: python main.py {step}") from None
