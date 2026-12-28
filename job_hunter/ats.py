"""Checks a CV the way an applicant tracking system (ATS) reads it: as plain text.

Everything happens on this computer. There is no score, because each ATS works differently.
"""

import re
from difflib import get_close_matches
from pathlib import Path
from typing import Literal, NamedTuple

from docx import Document
from docx.oxml.ns import qn
from pypdf import PdfReader

from job_hunter.matching import field_words, has_skill, skill_places
from job_hunter.offers import Offer
from job_hunter.pdf_layout import read_columns, section_kind
from job_hunter.privacy import EMAIL, find_phone_numbers
from job_hunter.technologies import TECHNOLOGIES
from job_hunter.text import fold

# A page with less text is probably a picture
MIN_PAGE_TEXT = 200
SECTION_NAMES = {"experience": "experience", "education": "education", "skills": "skills"}


class Word(NamedTuple):
    # As the offer writes it
    name: str
    state: Literal["same", "other name", "missing"]
    # As the CV writes it
    in_cv: str = ""


class Check(NamedTuple):
    ok: bool
    text: str


def important_words(offer: Offer, asked: list[str], skills: list[str], cv: str) -> list[Word]:
    """The skills that the offer asks for, and how the CV writes them.

    `asked` was read by Gemini. Without it, every known skill in the text is used, but a web page
    also has menus and other offers.
    """
    page = f"{offer.title}\n{offer.description}"
    found: dict[str, Word] = {}
    in_title = [skill for skill in ("DevOps", *TECHNOLOGIES) if has_skill(skill, offer.title)]
    for skill in [*in_title, *asked] if asked else [*skills, *TECHNOLOGIES]:
        places = skill_places(skill, page)
        if not places:
            continue
        names = list(dict.fromkeys(page[start:end] for start, end in places))
        # Two skills can be the same place of the offer, such as "K8s" and "Kubernetes"
        if any(fold(name) in found for name in names) or _general(skill) in found:
            continue
        in_cv = [cv[start:end] for start, end in skill_places(skill, cv)]
        if not in_cv and _has_same_words(skill, cv):
            in_cv = names[:1]
        same = next((name for name in names if fold(name) in map(fold, in_cv)), None)
        if same:
            word = Word(same, "same", same)
        elif in_cv:
            word = Word(names[0], "other name", in_cv[0])
        else:
            word = Word(names[0], "missing")
        found |= {fold(name): word for name in names}
    words = list(dict.fromkeys(found.values()))
    # "GitLab" says nothing more when "GitLab CI" is missing too
    missing = [word.name for word in words if word.state == "missing"]
    return [
        word
        for word in words
        if word.state != "missing"
        # but "Azure DevOps" is another product than "Azure"
        or not any(
            fold(name) in (f"{fold(word.name)} ci", f"{fold(word.name)} ci/cd") for name in missing
        )
    ]


# Words that add nothing to the name of a skill, in English and French
GENERAL_WORDS = set(
    "principles practices tools knowledge basics concepts environment environments skills using "
    "principes pratiques outils connaissances notions bases environnement environnements "
    "of in the and with de des du d l la le les en et avec".split()
)


def _general(skill: str) -> str:
    """ "devops" for "DevOps principles"."""
    return " ".join(word for word in fold(skill).split() if word not in GENERAL_WORDS)


def _has_same_words(skill: str, cv: str) -> bool:
    """ "DevOps principles" is in a CV that says "DevOps". So is "Terrafrom", a typing mistake."""
    words = [word for word in re.findall(r"[^\W_][\w+#/.-]*", fold(skill))]
    words = [word for word in words if word not in GENERAL_WORDS]
    known = [fold(name) for name in TECHNOLOGIES]
    words = [
        next(iter(get_close_matches(word, known, 1, 0.88)), word) if len(word) > 6 else word
        for word in words
    ]
    return bool(words) and all(has_skill(word, cv) for word in words)


def missing_title_words(offer: Offer, roles: list[str], cv: str) -> list[str]:
    """The words of the wanted job that are in the title of the offer, but not in the CV."""
    return [
        word
        for word in sorted(field_words(roles))
        if skill_places(word, offer.title) and not skill_places(word, cv)
    ]


def reading_checks(file: Path, text: str, name: str) -> list[Check]:
    """What a program can and can't read in the CV file."""
    checks = _pdf_checks(file) if file.suffix.lower() == ".pdf" else _word_checks(file)
    folded = fold(text)
    words = [word for word in re.findall(r"[^\W\d_]+", fold(name)) if len(word) > 1]
    has_name = bool(words) and all(re.search(rf"\b{word}\b", folded) for word in words)
    has_contact = bool(EMAIL.search(text)) and bool(find_phone_numbers(text))
    kinds = {section_kind(line) for line in text.split("\n")}
    unknown = [title for kind, title in SECTION_NAMES.items() if kind not in kinds]
    letters = re.findall(r"\w+", text)
    single = sum(len(word) == 1 for word in letters)
    strange = re.findall(r"\(cid:\d+\)|[\ufffd\ue000-\uefff\uf100-\uf8ff]", text)
    return [
        *checks,
        Check(has_name, "Your full name can be read.")
        if has_name
        else Check(False, "Your full name was not found. Check that it is normal text."),
        Check(True, "Your email and phone number can be read.")
        if has_contact
        else Check(False, "Your email or phone number was not found. Write both as normal text."),
        Check(False, f"No clear section title for: {', '.join(unknown)}. Use usual titles.")
        if unknown
        else Check(True, "The titles of the main sections are clear."),
        Check(False, "Some words have spaces between their letters, so they can't be found.")
        if single > 0.3 * len(letters)
        else Check(True, "The words are complete."),
        Check(False, "Some characters can't be read, often icons or a special font.")
        if strange
        else Check(True, "All the characters can be read."),
    ]


def _pdf_checks(file: Path) -> list[Check]:
    pages = [page.extract_text() or "" for page in PdfReader(file).pages]
    short = [str(n) for n, page in enumerate(pages, start=1) if len(page) < MIN_PAGE_TEXT]
    _, columns = read_columns(file)
    return [
        Check(False, f"Little text on page {', '.join(short)}. A picture can't be read.")
        if short
        else Check(True, "Every page contains real text."),
        Check(False, f"The page has {columns} columns. Some ATS mix their lines.")
        if columns > 1
        else Check(True, "The text has one column."),
    ]


def _word_checks(file: Path) -> list[Check]:
    document = Document(str(file))
    body = document.element.body
    boxes = next(body.iter(qn("w:txbxContent")), None) is not None
    tables = next(body.iter(qn("w:tbl")), None) is not None
    headers = "\n".join(
        paragraph.text
        for section in document.sections
        for part in (section.header, section.footer)
        for paragraph in part.paragraphs
    )
    checks = [
        Check(False, "Some text is in text boxes. Some ATS don't read them.")
        if boxes
        else Check(True, "There is no text box."),
        Check(False, "The CV uses tables. Some ATS mix their cells.")
        if tables
        else Check(True, "There is no table."),
    ]
    if EMAIL.search(headers) or find_phone_numbers(headers):
        text = "Your contact details are in the page header or footer. Some ATS skip it."
        checks.append(Check(False, text))
    return checks
