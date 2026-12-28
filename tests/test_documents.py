from datetime import date
from io import BytesIO

import pytest
from docx import Document
from pypdf import PdfReader

from job_hunter import config, documents, extra_facts, gemini
from job_hunter.errors import HunterError
from job_hunter.outline import (
    EntryAnswer,
    OutlineAnswer,
    SectionAnswer,
    build_outline,
    separate_labels,
)
from job_hunter.privacy import anonymize

LINES = """Zoé
Karoui
zoe@example.com
EXPERIENCE
Web intern, 2026
• Wrote pages
• Built Docker images
with Terraform
Shop assistant, 2025
PROJECTS
Game in Java
Cloud platform
- Docker and AWS""".split("\n")
ANSWER = OutlineAnswer(
    sections=[
        SectionAnswer(
            title_line=3,
            kind="experience",
            entries=[
                EntryAnswer(first_line=4, points=[5, 6]),
                EntryAnswer(first_line=8, points=[]),
            ],
        ),
        SectionAnswer(
            title_line=9,
            kind="projects",
            entries=[
                EntryAnswer(first_line=10, points=[]),
                EntryAnswer(first_line=11, points=[12]),
            ],
        ),
    ]
)


def paragraphs(word):
    return [p.text for p in Document(BytesIO(word)).paragraphs]


def test_the_letter_has_the_contact_details(project):
    link = extra_facts.FoundFact(kind="link", text="zoe.example.org")
    extra_facts.save(extra_facts.SavedFacts(facts=[link]))
    day = date(2026, 12, 1)
    files = documents.letter_files("Hello\n\nKind regards,", "DevOps Intern", day)
    assert paragraphs(files["docx"]) == [
        "Zoé Karoui",
        "+33 6 12 34 56 78",
        "zoe.example.org",
        "01/12/2026",
        "DevOps Intern",
        "Hello",
        "Kind regards,",
        "Zoé Karoui",
    ]
    pdf = PdfReader(BytesIO(files["pdf"])).pages[0].extract_text().split("\n")
    assert pdf == paragraphs(files["docx"])


@pytest.mark.parametrize("lines", [(3, 3), (5, 4), (3, 99), (-1, 4)])
def test_refuses_line_numbers_that_make_no_sense(lines):
    title, first = lines
    section = SectionAnswer(
        title_line=title, kind="other", entries=[EntryAnswer(first_line=first, points=[])]
    )
    with pytest.raises(HunterError):
        build_outline(OutlineAnswer(sections=[section]), len(LINES))


def test_the_anonymized_cv_keeps_the_line_numbers():
    text = anonymize("\n".join(LINES), "Zoé Karoui").text
    assert text.split("\n") == ["[NAME]", "[NAME]", "[CONTACT LINE]", *LINES[3:]]


def test_gemini_reads_the_structure_only_once(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "OUTLINE_FILE", tmp_path / "outline.json")
    calls = []
    monkeypatch.setattr(gemini, "ask", lambda prompt, kind: calls.append(prompt) or ANSWER)
    text = "\n".join(LINES)
    assert documents._outline(text) == documents._outline(text)
    assert len(calls) == 1


def test_each_skill_line_stays_apart():
    lines = ["SKILLS", "Tools: Docker,", "Helm", "Languages: Python", "• Linux"]
    section = SectionAnswer(
        title_line=0, kind="skills", entries=[EntryAnswer(first_line=1, points=[])]
    )
    outline = separate_labels(build_outline(OutlineAnswer(sections=[section]), 5), lines)
    titles = [(e.title.first, e.title.last) for e in outline.sections[0].entries]
    assert titles == [(1, 2), (3, 3), (4, 4)]
