"""Prepares a CV and a cover letter for one offer, and writes them as Word files.

Gemini works on the anonymized CV. The name and the contact details are added here,
on this computer.
"""

import re
from datetime import date
from pathlib import Path

from pydantic import BaseModel, ValidationError

from job_hunter import config, extra_facts
from job_hunter.cv_design import letter_to_pdf, letter_to_word, to_pdf, to_word
from job_hunter.cv_reader import find_cv, read_cv
from job_hunter.cv_writer import WrittenCV, write_cv
from job_hunter.errors import HunterError
from job_hunter.facts import choose_facts, find_availability
from job_hunter.letter import Letter, write_letter
from job_hunter.matching import matched_skills
from job_hunter.outline import Outline, join_lines, read_outline
from job_hunter.pipeline import anonymize_cv, cv_id, saved_profile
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
    profile = _profile()
    known = [skill.name for skill in profile.technical_skills]
    asked = saved.assessment.asked_skills if saved.assessment else []
    skills = [*matched_skills(profile, saved.offer), *asked]
    outline = _outline(anonymized)
    cv = write_cv(
        outline,
        original,
        anonymized.split("\n"),
        _anonymized_facts(),
        saved.offer,
        skills,
        known,
        language,
    )
    draft = CvDraft(cv_id=cv_id(anonymized), cv=cv)
    save_cv(saved, draft)
    return draft


def _anonymized_facts() -> extra_facts.ExtraFacts:
    """The links stay on this computer. The rest is sent, so the personal details are hidden."""
    facts = extra_facts.load()

    def clean(text: str) -> str:
        return anonymize_cv(text).text if text else ""

    return facts.model_copy(
        update={
            "goal": clean(facts.goal),
            "languages": clean(facts.languages),
            "certificates": clean(facts.certificates),
            "entries": {title: clean(text) for title, text in facts.entries.items()},
        }
    )


def entry_titles() -> list[str]:
    """The jobs and projects of the CV, once its structure is known."""
    _, anonymized = _read_original()
    outline = _saved_outline(anonymized)
    lines = anonymized.split("\n")
    return [
        join_lines(entry.title, lines)
        for section in (outline.sections if outline else [])
        if section.kind in ("experience", "projects")
        for entry in section.entries
    ]


def cv_text(cv: WrittenCV) -> str:
    return "\n".join(f"{block.label} {block.text}" for block in cv.blocks)


def cv_files(cv: WrittenCV) -> dict[str, bytes]:
    """The PDF and the Word file. A PDF that can't show a character is left out."""
    name = config.required_setting("CANDIDATE_NAME")
    contact = _contact_with_links()
    files = {"docx": to_word(cv, name, contact)}
    try:
        files["pdf"] = to_pdf(cv, name, contact)
    except HunterError:
        pass
    return files


def _contact_with_links() -> list[str]:
    contact = contact_lines()
    links = extra_facts.split(extra_facts.load().links)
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
    _, anonymized = _read_original()
    skills = _shared_skills(saved)
    outline = _outline(anonymized)
    extra = _anonymized_facts()
    more = {title: extra_facts.split(text) for title, text in extra.entries.items()}
    facts = choose_facts(outline, anonymized, skills, more)
    if not facts:
        raise HunterError("No job or project was found in your CV.")
    availability = find_availability(outline, anonymized, extra_facts.split(extra.goal))
    if cv:
        names = {
            title_key(f"{block.source} {block.old_dates}"): f"{block.text} {block.dates}".strip()
            for block in cv.blocks
            if block.kind == "entry" and not block.refused
        }
        for fact in facts:
            # The studies have no context: their text is a title too
            fact.name = names.get(title_key(fact.context or fact.text), "")
    language = cv.language if cv else None
    letter = write_letter(facts, saved.offer, skills, availability, language)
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


def letter_files(text: str, job_title: str, today: date | None = None) -> dict[str, bytes]:
    """The PDF and the Word file. A PDF that can't show a character is left out."""
    name, contact = config.required_setting("CANDIDATE_NAME"), _contact_with_links()
    content = (text, job_title, name, contact, today or date.today())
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
