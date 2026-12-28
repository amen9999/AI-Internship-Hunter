"""Prepares a CV and a cover letter for one offer, and writes them as Word files.

Gemini works on the anonymized CV. The name and the contact details are added here,
on this computer.
"""

import hashlib
import re
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import BaseModel, ValidationError

from job_hunter import config, design, extra_facts, settings
from job_hunter import goal as goal_writer
from job_hunter.ats import Check, Word, important_words, reading_checks
from job_hunter.cv_design import letter_to_pdf, letter_to_word, to_pdf, to_word
from job_hunter.cv_reader import find_cv, read_cv
from job_hunter.cv_writer import WrittenCV, write_cv
from job_hunter.errors import HunterError
from job_hunter.extra_facts import MY_SEARCH
from job_hunter.fact_finder import FINDER_VERSION, Entry, find_facts
from job_hunter.facts import HIDDEN, choose_facts, find_availability
from job_hunter.hidden import HiddenWords, number_words
from job_hunter.letter import Letter, other_language, with_articles, write_letter
from job_hunter.matching import matched_skills
from job_hunter.online import Source, links_of, read_documents, read_sources
from job_hunter.outline import Outline, join_lines, read_outline
from job_hunter.pipeline import anonymize_cv, cv_id, saved_profile
from job_hunter.privacy import EMAIL, LINK, find_phone_numbers
from job_hunter.profile import CandidateProfile
from job_hunter.store import SavedOffer

# The contact details are at the top of a CV
HEADER_LINES = 12


class SavedOutline(BaseModel):
    cv_id: str
    outline: Outline


class Draft(BaseModel):
    cv_id: str
    letter: Letter
    # The letter after the candidate's changes
    text: str


def _read_original() -> tuple[list[str], str]:
    """The lines of the real CV, and the anonymized text with the same line numbers."""
    original = read_cv(find_cv(config.CV_FOLDER))
    anonymized = anonymize_cv(original).text
    lines = original.split("\n")
    if len(lines) != len(anonymized.split("\n")):
        raise HunterError("The CV and its anonymized text don't have the same lines.")
    return lines, anonymized


def _saved_outline(anonymized: str) -> Outline | None:
    try:
        saved = SavedOutline.model_validate_json(config.OUTLINE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return None
    return saved.outline if saved.cv_id == cv_id(anonymized) else None


def _outline(anonymized: str) -> Outline:
    """Gemini reads the structure only once for each CV."""
    outline = _saved_outline(anonymized)
    if outline:
        return outline
    saved = SavedOutline(cv_id=cv_id(anonymized), outline=read_outline(anonymized))
    _save(config.OUTLINE_FILE, saved.model_dump_json(indent=2))
    return saved.outline


class CvDraft(BaseModel):
    cv_id: str
    cv: WrittenCV


def saved_cv(saved: SavedOffer) -> CvDraft | None:
    try:
        return CvDraft.model_validate_json(_cv_file(saved).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return None


def save_cv(saved: SavedOffer, draft: CvDraft) -> None:
    _save(_cv_file(saved), draft.model_dump_json(indent=2))


def draft_cv(saved: SavedOffer, language: str | None = None) -> CvDraft:
    original, anonymized = _read_original()
    numbered, hidden = number_words(original, anonymized)
    profile = _profile()
    known = [skill.name for skill in profile.technical_skills]
    asked = saved.assessment.asked_skills if saved.assessment else []
    skills = [*matched_skills(profile, saved.offer), *asked]
    outline = _outline(anonymized)
    cv = write_cv(
        outline,
        original,
        numbered.split("\n"),
        _anonymized_facts(hidden),
        saved.offer,
        skills,
        known,
        language,
    )
    for block in cv.blocks:
        block.text, block.label = hidden.show(block.text), hidden.show(block.label)
        block.refused = hidden.show(block.refused)
    draft = CvDraft(cv_id=cv_id(anonymized), cv=cv)
    save_cv(saved, draft)
    return draft


def update_facts(force: bool = False, today: date | None = None) -> bool:
    """Look for facts in the pages of the user, once a day. Return True if they were read again."""
    saved, today = _with_new_goal(extra_facts.load()), today or date.today()
    if saved.checked == today and not force:
        return False
    original, anonymized = _read_original()
    numbered, words = number_words(original, anonymized)
    links = links_of(find_cv(config.CV_FOLDER))
    sources = read_sources("\n".join([*original, *links, saved.note]))
    sources += read_documents(config.DOCUMENTS_FOLDER)
    websites = [s for s in sources if s.about_everything and s.url and s.name.count(".")]
    if saved.note:
        sources.insert(0, Source(name=extra_facts.YOU, text=saved.note))
    hidden = [
        source.model_copy(
            update={
                "title": _hide(source.title, words),
                "text": _hide(source.text, words),
            }
        )
        for source in sources
    ]
    about = [source.text for source in hidden if source.about_everything]
    goals = goal_writer.goals(settings.load(), "\n".join([anonymized, saved.note, *about]))
    entries = _entries(anonymized, numbered)
    everything = (
        f"{FINDER_VERSION}{anonymized}{bool(goals)}{[source.model_dump() for source in hidden]}"
    )
    read_id = hashlib.sha256(everything.encode()).hexdigest()[:16]
    if read_id == saved.read_id and not force:
        extra_facts.save(saved.model_copy(update={"checked": today}))
        return False
    found = find_facts(entries, hidden, numbered)
    for fact in found:
        fact.text, fact.found = words.show(fact.text), words.show(fact.found)
        fact.quote = words.show(fact.quote)
    if goals:
        goal = goals["en" if other_language(anonymized, "fr") else "fr"]
        found = [fact for fact in found if fact.kind != "goal"]
        found.insert(0, extra_facts.FoundFact(kind="goal", text=goal, found=goal, source=MY_SEARCH))
    found += [
        extra_facts.FoundFact(kind="link", text=site.name, source=site.name, url=site.url)
        for site in websites
    ]
    facts = extra_facts.merge(saved.facts, found, {source.name for source in sources})
    extra_facts.save(
        saved.model_copy(update={"facts": facts, "read_id": read_id, "checked": today})
    )
    return True


def _is_from_search(fact: extra_facts.FoundFact) -> bool:
    return fact.kind == "goal" and fact.source == MY_SEARCH and not fact.is_corrected()


def _with_new_goal(saved: extra_facts.SavedFacts) -> extra_facts.SavedFacts:
    """The search can change after the pages were read today."""
    goal = next((fact for fact in saved.facts if _is_from_search(fact)), None)
    if goal:
        goals = goal_writer.goals(settings.load(), goal.text)
        text = goals.get("en" if other_language(goal.text, "fr") else "fr", "")
        if text and text != goal.text:
            goal.text = goal.found = text
            extra_facts.save(saved)
    return saved


def _hide(text: str, words: HiddenWords) -> str:
    return anonymize_cv(words.hide(text)).text if text else ""


def show_hidden(text: str) -> str:
    """The title of a job with its hidden words, for the screen."""
    return number_words(*_read_original())[1].show(text) if "[HIDDEN" in text else text


def _entries(anonymized: str, numbered: str) -> list[Entry]:
    lines = numbered.split("\n")
    return [
        Entry(
            kind=section.kind,
            title=join_lines(entry.title, lines),
            text="\n".join(join_lines(part, lines) for part in (entry.title, *entry.points)),
        )
        for section in _outline(anonymized).sections
        if section.kind in ("experience", "projects")
        for entry in section.entries
    ]


def _anonymized_facts(words: HiddenWords) -> extra_facts.ExtraFacts:
    """The links stay on this computer. The rest is sent, so the personal details are hidden."""
    facts = extra_facts.used()

    goal = next((fact for fact in extra_facts.load().facts if _is_from_search(fact)), None)
    goals = goal_writer.goals(settings.load(), goal.text) if goal and goal.used else {}
    return facts.model_copy(
        update={
            "goals": goals,
            "goal": _hide(facts.goal, words),
            "languages": _hide(facts.languages, words),
            "certificates": _hide(facts.certificates, words),
            "entries": {title: _hide(text, words) for title, text in facts.entries.items()},
        }
    )


def cv_text(cv: WrittenCV) -> str:
    return "\n".join(f"{block.label} {block.text}" for block in cv.blocks)


def cv_files(cv: WrittenCV) -> dict[str, bytes]:
    """The PDF and the Word file. A PDF that can't show a character is left out."""
    name = config.required_setting("CANDIDATE_NAME")
    contact = _contact_with_links()
    look = design.load()
    files = {"docx": to_word(cv, name, contact, look)}
    try:
        files["pdf"] = to_pdf(cv, name, contact, look)
    except HunterError:
        pass
    return files


def offer_words(saved: SavedOffer, cv: str) -> list[Word]:
    profile = saved_profile()
    skills = [skill.name for skill in profile.profile.technical_skills] if profile else []
    asked = []
    if saved.assessment:
        skills += saved.assessment.missing_skills
        asked = saved.assessment.asked_skills
    return important_words(saved.offer, asked, skills, cv)


def reading_problems(cv: WrittenCV) -> list[Check]:
    """What makes the new file hard to read for a program."""
    files, name = cv_files(cv), config.required_setting("CANDIDATE_NAME")
    kind = "pdf" if "pdf" in files else "docx"
    with TemporaryDirectory() as folder:
        file = Path(folder) / f"cv.{kind}"
        file.write_bytes(files[kind])
        return [check for check in reading_checks(file, read_cv(file), name) if not check.ok]


def _contact_with_links() -> list[str]:
    contact = contact_lines()
    links = extra_facts.split(extra_facts.used().links)
    new = [link for link in links if link.lower() not in "\n".join(contact).lower()]
    return contact + ([" | ".join(new)] if new else [])


def _profile() -> CandidateProfile:
    profile = saved_profile()
    if profile is None:
        raise HunterError("Your profile is missing. Click Find new offers first.")
    return profile.profile


def _shared_skills(saved: SavedOffer) -> list[str]:
    return matched_skills(_profile(), saved.offer)


def saved_draft(saved: SavedOffer) -> Draft | None:
    try:
        return Draft.model_validate_json(_draft_file(saved).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return None


def draft_letter(saved: SavedOffer, cv: WrittenCV | None = None) -> Draft:
    """With the new CV, the letter has its language and the same titles."""
    original, anonymized = _read_original()
    numbered, hidden = number_words(original, anonymized)
    skills = _shared_skills(saved)
    outline = _outline(anonymized)
    extra = _anonymized_facts(hidden)
    more = {title: extra_facts.split(text) for title, text in extra.entries.items()}
    facts = choose_facts(outline, numbered, skills, more)
    if not facts:
        raise HunterError("No job or project was found in your CV.")
    availability = find_availability(outline, numbered, extra_facts.split(extra.goal))
    if cv:
        names = {
            title_key(f"{block.source} {block.old_dates}"): f"{block.text} {block.dates}".strip()
            for block in cv.blocks
            if block.kind == "entry" and not block.refused
        }
        for fact in facts:
            # The studies have no context: their text is a title too
            name = names.get(title_key(hidden.show(fact.context or fact.text)), "")
            name = _hide(name, hidden)
            fact.name = "" if HIDDEN.search(name) else name
    language = cv.language if cv else None
    letter = write_letter(facts, saved.offer, skills, availability, language, extra.goals)
    letter.text = with_articles(hidden.show(letter.text))
    for sentence in [*letter.sentences, *letter.left_out]:
        sentence.text, sentence.proof = hidden.show(sentence.text), hidden.show(sentence.proof)
    draft = Draft(cv_id=cv_id(anonymized), letter=letter, text=letter.text)
    save_draft(saved, draft)
    return draft


def save_draft(saved: SavedOffer, draft: Draft) -> None:
    _save(_draft_file(saved), draft.model_dump_json(indent=2))


def contact_lines() -> list[str]:
    """The lines of the real CV with the email, the phone number or a link."""
    lines, anonymized = _read_original()
    marks = ("[CONTACT LINE]", "[EMAIL]", "[PHONE]", "[LINK]")
    pairs = zip(lines[:HEADER_LINES], anonymized.split("\n"), strict=False)
    return [line.strip() for line, hidden in pairs if any(mark in hidden for mark in marks)]


def usual_answers() -> list[tuple[str, str]]:
    """What the forms ask every time, ready to copy."""
    contact = "\n".join(_contact_with_links())
    email, facts = EMAIL.search(contact), extra_facts.used()
    wanted = settings.load()
    answers = [
        ("Name", config.required_setting("CANDIDATE_NAME")),
        ("Email", email.group() if email else ""),
        ("Phone", next(iter(find_phone_numbers(contact)), "")),
        ("Links", "\n".join(match.group() for match in LINK.finditer(EMAIL.sub(" ", contact)))),
        ("Languages", facts.languages),
        ("Start", f"{wanted.available_from:%d/%m/%Y}" if wanted.available_from else ""),
    ]
    return [(label, answer) for label, answer in answers if answer]


def letter_files(text: str, job_title: str, today: date | None = None) -> dict[str, bytes]:
    """The PDF and the Word file. A PDF that can't show a character is left out."""
    name, contact = config.required_setting("CANDIDATE_NAME"), _contact_with_links()
    content = (text, job_title, name, contact, today or date.today(), design.load())
    files = {"docx": letter_to_word(*content)}
    try:
        files["pdf"] = letter_to_pdf(*content)
    except HunterError:
        pass
    return files


def _cv_file(saved: SavedOffer) -> Path:
    return config.DRAFTS_FOLDER / f"cv-{saved.id}.json"


def title_key(title: str) -> str:
    return " ".join(re.findall(r"\w+", title.lower()))


def _draft_file(saved: SavedOffer) -> Path:
    return config.DRAFTS_FOLDER / f"letter-{saved.id}.json"


def _save(file: Path, text: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
