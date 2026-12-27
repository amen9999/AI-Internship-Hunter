"""Prepares a CV and a cover letter for one offer, and writes them as Word files.

Gemini works on the anonymized CV. The name and the contact details are added here,
on this computer.
"""

import re
from datetime import date
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.shared import Cm, Pt
from pydantic import BaseModel, ValidationError

from internship_hunter import config
from internship_hunter.cv_reader import find_cv, read_cv
from internship_hunter.deadlines import MONTHS
from internship_hunter.errors import HunterError
from internship_hunter.facts import choose_facts, find_availability
from internship_hunter.letter import Letter, write_letter
from internship_hunter.matching import matched_skills, skill_places
from internship_hunter.outline import Outline, read_outline
from internship_hunter.pipeline import cv_id, saved_profile
from internship_hunter.privacy import anonymize
from internship_hunter.store import SavedOffer
from internship_hunter.tailored_cv import join_lines, reorder
from internship_hunter.text import fold

# The contact details are at the top of a CV
HEADER_LINES = 12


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
    skills = _shared_skills(saved)
    return cv_to_word(reorder(_outline(anonymized), lines, skills), lines, skills)


def _shared_skills(saved: SavedOffer) -> list[str]:
    profile = saved_profile()
    if profile is None:
        raise HunterError("Your profile is missing. Click Find new offers first.")
    return matched_skills(profile.profile, saved.offer)


def cv_to_word(outline: Outline, lines: list[str], skills: list[str]) -> bytes:
    document = _new_document(size=10, margin=1.5)
    if outline.header:
        header = [line for line in lines[: outline.header.last + 1] if line.strip()]
        for position, line in enumerate(header):
            document.add_paragraph(line.strip(), style="Title" if position == 0 else None)
    for section in outline.sections:
        document.add_heading(join_lines(section.title, lines), level=1)
        for entry in section.entries:
            _add_entry_title(document, join_lines(entry.title, lines), bool(entry.points), skills)
            for point in entry.points:
                paragraph = document.add_paragraph(style="List Bullet")
                _add_with_label(paragraph, join_lines(point, lines), skills)
    return _to_bytes(document)


# "June 2026 - August 2026", "06/2026" or "2024 - present" at the end of a title
_MONTH = rf"(?:(?:{'|'.join(name for names in MONTHS for name in names)})[a-z]*\.? |\d{{1,2}}/)?"
_YEAR = rf"{_MONTH}(?:19|20)\d{{2}}"
_NOW = r"present|now|today|en cours|aujourd.hui"
DATES_AT_END = re.compile(
    rf"[\s|,(–—-]+((?:{_MONTH[:-1]}\s*[-–—]\s*)?{_YEAR}(?:\s*(?:[-–—]|to|a)\s*(?:{_YEAR}|{_NOW}))?)\)?$"
)


def _add_entry_title(document, title: str, has_points: bool, skills: list[str]) -> None:
    """A job or project: its title in bold, and its dates on the right."""
    if not title:
        return
    paragraph = document.add_paragraph()
    dates = DATES_AT_END.search(fold(title))
    if not has_points and not dates:
        _add_with_label(paragraph, title, skills)
        return
    paragraph.paragraph_format.keep_with_next = has_points
    paragraph.add_run(title[: dates.start()] if dates else title).bold = True
    if dates:
        section = document.sections[0]
        width = section.page_width - section.left_margin - section.right_margin
        paragraph.paragraph_format.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT)
        paragraph.add_run("\t" + title[dates.start(1) : dates.end(1)])


def _add_with_label(paragraph, text: str, skills: list[str]) -> None:
    """Write the text as it is, with a label such as "Tools:" and the offer's skills in bold."""
    label = re.match(r"[^:.]{2,40}:", text)
    places = [label.span()] if label else []
    places += [place for skill in skills for place in skill_places(skill, text)]
    position = 0
    for start, end in sorted(places, key=lambda place: (place[0], -place[1])):
        start = max(start, position)
        if start < end:
            paragraph.add_run(text[position:start])
            paragraph.add_run(text[start:end]).bold = True
            position = end
    paragraph.add_run(text[position:])


def saved_draft(saved: SavedOffer) -> Draft | None:
    try:
        return Draft.model_validate_json(_draft_file(saved).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValidationError):
        return None


def draft_letter(saved: SavedOffer) -> Draft:
    _, anonymized = _read_original()
    skills = _shared_skills(saved)
    outline = _outline(anonymized)
    facts = choose_facts(outline, anonymized, skills)
    if not facts:
        raise HunterError("No job or project was found in your CV.")
    letter = write_letter(facts, saved.offer, skills, find_availability(outline, anonymized))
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


def letter_to_word(text: str, job_title: str, today: date | None = None) -> bytes:
    name = config.required_setting("CANDIDATE_NAME")
    document = _new_document(size=11, margin=2.2)
    document.add_paragraph().add_run(name).bold = True
    for line in contact_lines():
        document.add_paragraph(line)
    document.add_paragraph(f"{today or date.today():%d/%m/%Y}")
    document.add_paragraph().add_run(job_title).bold = True
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        document.add_paragraph(paragraph.strip()).paragraph_format.space_after = Pt(9)
    document.add_paragraph(name)
    return _to_bytes(document)


def _new_document(size: float, margin: float):
    document = Document()
    styles = document.styles
    styles["Normal"].font.name = "Calibri"
    styles["Normal"].font.size = Pt(size)
    for name in ("Normal", "List Bullet"):
        styles[name].paragraph_format.space_after = Pt(1.5)
        styles[name].paragraph_format.line_spacing = 1.0
    styles["Title"].font.size = Pt(20)
    styles["Title"].paragraph_format.space_after = Pt(4)
    styles["Heading 1"].font.size = Pt(12)
    styles["Heading 1"].paragraph_format.space_before = Pt(7)
    styles["Heading 1"].paragraph_format.space_after = Pt(2)
    for section in document.sections:
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        section.left_margin = section.right_margin = Cm(margin)
        section.top_margin = section.bottom_margin = Cm(margin)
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
