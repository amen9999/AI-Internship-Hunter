"""The command line: `python main.py` runs every step, or give the name of one step."""

import argparse
import socket
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

from job_hunter import autopilot, config, pipeline, settings
from job_hunter.countries import COUNTRIES
from job_hunter.errors import HunterError
from job_hunter.settings import SearchSettings
from job_hunter.store import SavedOffer, Store

# The usual port of Streamlit
PORT = 8501


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Find jobs or internships that fit your CV.",
        epilog="The other options change your saved search for this run only.",
    )
    parser.add_argument(
        "step",
        nargs="?",
        default="all",
        choices=["all", "privacy", "profile", "search", "match", "auto"],
        help="the step to run (default: all). 'privacy' sends nothing, and 'auto' also writes the "
        "CV and the letter for the best offers, then opens the dashboard",
    )
    parser.add_argument("--kind", choices=list(settings.KINDS))
    parser.add_argument("--level", choices=list(settings.LEVELS), help="only used for jobs")
    parser.add_argument("--roles", nargs="+", metavar="TITLE", help='such as "Data Analyst"')
    parser.add_argument(
        "--countries",
        nargs="+",
        metavar="COUNTRY",
        choices=list(COUNTRIES),
        help=f"where to search: {', '.join(COUNTRIES)}",
    )
    options = vars(parser.parse_args(arguments))
    step = options.pop("step")
    config.load_settings()

    try:
        changes = {name: value for name, value in options.items() if value}
        run(step, SearchSettings(**settings.load().model_dump() | changes))
    except HunterError as error:
        print(f"\nError: {error}")
        return 1
    return 0


def run(step: str, wanted: SearchSettings) -> None:
    if step in ("all", "privacy"):
        show_privacy()
    if step == "privacy":
        return
    if step in ("all", "search") and wanted.missing():
        # Before anything is sent to Gemini
        raise HunterError(f"{wanted.missing()} Use the dashboard, or --roles and --countries.")
    store = pipeline.open_store()
    if step == "auto":
        run_alone(wanted, store)
        return
    if step == "search":
        pipeline.search(wanted, store, print)
        return
    profile = pipeline.update_profile(print, force=step == "profile")
    if step == "profile":
        return
    if step == "all":
        pipeline.search(wanted, store, print)
    pipeline.check_pages(store, print)
    pipeline.score(profile, wanted, store, print)
    print_best(pipeline.visible(store.all()))


def run_alone(wanted: SearchSettings, store: Store) -> None:
    """The daily run. It has no window, so the dashboard shows what it did."""
    lines = [f"{datetime.now():%d/%m/%Y %H:%M}"]

    def log(line: str) -> None:
        print(line)
        lines.append(line)

    waiting = 0
    try:
        waiting = autopilot.run(wanted, store, log, every_day=True)
        log(f"{waiting} applications wait for your answer.")
    except HunterError as error:
        lines.append(f"Error: {error}")
        raise
    finally:
        config.AUTOPILOT_LOG.parent.mkdir(parents=True, exist_ok=True)
        config.AUTOPILOT_LOG.write_text("\n".join(lines), encoding="utf-8")
    if waiting:
        open_dashboard()


def open_dashboard() -> None:
    """Show the dashboard, or start it first."""
    try:
        with socket.create_connection(("localhost", PORT), timeout=2):
            webbrowser.open(f"http://localhost:{PORT}")
            return
    except OSError:
        pass
    file = config.PROJECT_ROOT / "dashboard.py"
    # The daily run uses pythonw, but Streamlit needs the normal Python
    python = Path(sys.executable)
    if python.name == "pythonw.exe":
        python = python.with_name("python.exe")
    command = [str(python), "-m", "streamlit", "run", str(file), "--server.port", str(PORT)]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(command, cwd=config.PROJECT_ROOT, check=False, creationflags=flags)


def show_privacy() -> None:
    result = pipeline.prepare_cv()
    print("Removed from the CV:", ", ".join(f"{n} {name}" for name, n in result.removed.items()))
    if not result.removed["names"]:
        print("Warning: your name was not found. Check CANDIDATE_NAME in .env.")
    print(f"This is the text for Gemini: {config.ANONYMIZED_CV_FILE}")


def print_best(offers: list[SavedOffer]) -> None:
    print("\nBest matches:" if offers else "\nNo offers found.")
    for saved in offers[:5]:
        score = f"{saved.assessment.score}/100" if saved.assessment else "no score"
        place = ", ".join(filter(None, (saved.offer.company, saved.offer.location)))
        print(f"  {score}: {saved.offer.title}" + (f" ({place})" if place else ""))
    if offers:
        print("\nTo see them all: streamlit run dashboard.py")
