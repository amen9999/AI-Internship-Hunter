"""The command line: `python main.py` runs every step, or give the name of one step."""

import argparse

from internship_hunter import config, pipeline
from internship_hunter.errors import HunterError
from internship_hunter.store import SavedOffer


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
        run(options.step, options.countries)
    except HunterError as error:
        print(f"\nError: {error}")
        return 1
    return 0


def run(step: str, countries: list[str]) -> None:
    if step in ("all", "privacy"):
        show_privacy()
    if step == "privacy":
        return
    store = pipeline.open_store()
    if step == "search":
        pipeline.search(countries, store, print)
        return
    profile = pipeline.update_profile(print, force=step == "profile")
    if step == "profile":
        return
    if step == "all":
        pipeline.search(countries, store, print)
    pipeline.check_pages(store, print)
    pipeline.score(profile, store, print)
    print_best(pipeline.visible(store.all()))


def show_privacy() -> None:
    result = pipeline.prepare_cv()
    print("Removed from the CV:", ", ".join(f"{n} {name}" for name, n in result.removed.items()))
    if not result.removed["names"]:
        print("Warning: your name was not found. Check CANDIDATE_NAME in .env.")
    print(f"This is the text for Gemini: {config.ANONYMIZED_CV_FILE}")


def print_best(offers: list[SavedOffer]) -> None:
    print("\nBest matches:" if offers else "\nNo internships found.")
    for saved in offers[:5]:
        score = f"{saved.assessment.score}/100" if saved.assessment else "no score"
        place = ", ".join(filter(None, (saved.offer.company, saved.offer.location)))
        print(f"  {score}: {saved.offer.title}" + (f" ({place})" if place else ""))
    if offers:
        print("\nTo see them all: streamlit run dashboard.py")
