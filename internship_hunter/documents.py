"""Prepares a CV and a cover letter for one offer, and writes them as Word files.

Gemini works on the anonymized CV. The name and the contact details are added here,
on this computer.
"""

import re
from datetime import date
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.shared import Cm, Pt
from pydantic import BaseModel, ValidationError

from internship_hunter import config
from internship_hunter.cv_reader import find_cv, read_cv
from internship_hunter.errors import HunterError
from internship_hunter.letter import Letter, write_letter
from internship_hunter.matching import has_skill, matched_skills
from internship_hunter.outline import Lines, Outline, read_outline
from internship_hunter.pipeline import cv_id, saved_profile
from internship_hunter.privacy import anonymize
from internship_hunter.store import SavedOffer
from internship_hunter.tailored_cv import join_lines, reorder


class SavedOutline(BaseModel):
    cv_id: str
    outline: Outline


class Draft(BaseModel):
    cv_id: str
    letter: Letter
    # The letter after the student's changes
    text: str


def _read_original() -> tuple[list[str], str]:
    """The lines of the real CV, and the anonymized text with the same line numbers."""
    original = read_cv(find_cv(config.CV_FOLDER))
    anonymized = anonymize(original, config.required_setting("CANDIDATE_NAME")).text
    lines = original.split("\n")
    if len(lines) != len(anonymized.split("\n")):
        raise HunterError("The CV and its anonymized text don't have the same lines.")
    return lines, anonymized


def _outline(anonymized: str) -> Outline:
    """Gemini reads the structure only once for each CV."""
    try:
        saved = SavedOutline.model_validate_json(config.OUTLINE_FILE.read_text(encoding="utf-8"))
        if saved.cv_id == cv_id(anonymized):
            return saved.outline
    except (FileNotFoundError, ValidationError):
        pass
    saved = SavedOutline(cv_id=cv_id(anonymized), outline=read_outline(anonymized))
    _save(config.OUTLINE_FILE, saved.model_dump_json(indent=2))
    return saved.outline


def tailored_cv(saved: SavedOffer) -> bytes:
    lines, anonymized = _read_original()
    profile = saved_profile()
    if profile is None:
        raise HunterError("Your profile is missing. Click Find new offers first.")
    skills = matched_skills(profile.profile, saved.offer)
    return cv_to_word(reorder(_outline(anonymized), lines, skills), lines, skills)


def cv_to_word(outline: Outline, lines: list[str], skills: list[str]) -> bytes:
    document = _new_document()

    def add(group: Lines, style: str | None = None) -> None:
        text = join_lines(group, lines)
        if text:
            _add_with_skills(document.add_paragraph(style=style), text, skills)

    if outline.header:
        header = [line for line in lines[: outline.header.last + 1] if line.strip()]
        for position, line in enumerate(header):
            document.add_paragraph(line.strip(), style="Title" if position == 0 else None)
    for section in outline.sections:
        document.add_heading(join_lines(section.title, lines), level=1)
        for entry in section.entries:
            add(entry.title)
            for point in entry.points:
                add(point, "List Bullet")
    return _to_bytes(document)


def _add_with_skills(paragraph, text: str, skills: list[str]) -> None:
    """Write the text as it is, with the skills of the offer in bold."""
    for piece in re.split(r"(\s+)", text):
        paragraph.add_run(piece).bold = any(has_skill(skill, piece) for skill in skills) or None


def saved_draft(saved: SavedOffer) -> Draft | None:
    try:
        return Draft.model_validate_json(_draft_file(saved).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return None


def draft_letter(saved: SavedOffer) -> Draft:
    _, anonymized = _read_original()
    letter = write_letter(anonymized, saved.offer)
    draft = Draft(cv_id=cv_id(anonymized), letter=letter, text=letter.text())
    save_draft(saved, draft)
    return draft


def save_draft(saved: SavedOffer, draft: Draft) -> None:
    _save(_draft_file(saved), draft.model_dump_json(indent=2))


def letter_to_word(text: str, offer_title: str, today: date | None = None) -> bytes:
    name = config.required_setting("CANDIDATE_NAME")
    document = _new_document()
    for line in (name, f"{today or date.today():%d/%m/%Y}"):
        document.add_paragraph(line)
    document.add_paragraph().add_run(offer_title).bold = True
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        document.add_paragraph(paragraph.strip())
    document.add_paragraph(name)
    return _to_bytes(document)


def _new_document():
    document = Document()
    document.styles["Normal"].font.name = "Calibri"
    document.styles["Normal"].font.size = Pt(11)
    document.styles["Normal"].paragraph_format.space_after = Pt(4)
    document.styles["Title"].font.size = Pt(22)
    for section in document.sections:
        section.left_margin = section.right_margin = Cm(2)
        section.top_margin = section.bottom_margin = Cm(1.8)
    return document


def _to_bytes(document) -> bytes:
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _draft_file(saved: SavedOffer) -> Path:
    return config.DRAFTS_FOLDER / f"letter-{saved.id}.json"


def _save(file: Path, text: str) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
