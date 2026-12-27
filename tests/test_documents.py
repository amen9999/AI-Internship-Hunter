from datetime import date
from io import BytesIO

import pytest
from docx import Document

from internship_hunter import config, documents, gemini
from internship_hunter.errors import HunterError
from internship_hunter.outline import (
    EntryAnswer,
    OutlineAnswer,
    SectionAnswer,
    build_outline,
    separate_labels,
)
from internship_hunter.privacy import anonymize
from internship_hunter.tailored_cv import reorder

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


def test_the_cv_has_the_same_words_in_a_better_order():
    outline = build_outline(ANSWER, len(LINES))
    skills = ["Docker", "Terraform", "AWS"]
    word = documents.cv_to_word(reorder(outline, LINES, skills), LINES, skills)
    assert paragraphs(word) == [
        "Zoé",
        "Karoui",
        "zoe@example.com",
        "EXPERIENCE",
        "Web intern\t2026",
        "Built Docker images with Terraform",
        "Wrote pages",
        # A job stays in its place, even when it doesn't match
        "Shop assistant\t2025",
        "PROJECTS",
        "Cloud platform",
        "Docker and AWS",
        "Game in Java",
    ]
    bold = [r.text for p in Document(BytesIO(word)).paragraphs for r in p.runs if r.bold]
    assert bold == [
        "Web intern",
        "Docker",
        "Terraform",
        "Shop assistant",
        "Cloud platform",
        "Docker",
        "AWS",
    ]


@pytest.mark.parametrize(
    ("title", "result"),
    [
        (
            "Stage DevOps - Example juin 2026 – août 2026",
            "Stage DevOps - Example\tjuin 2026 – août 2026",
        ),
        ("Intern | 06/2026 - 08/2026", "Intern\t06/2026 - 08/2026"),
        ("Engineering degree (2023 - present)", "Engineering degree\t2023 - present"),
        ("Stage juillet - août 2026", "Stage\tjuillet - août 2026"),
        ("Hackathon 2026 winner", "Hackathon 2026 winner"),
    ],
)
def test_puts_the_dates_on_the_right(title, result):
    document = Document()
    documents._add_entry_title(document, title, True, [])
    assert document.paragraphs[0].text == result


def test_bold_covers_the_whole_name_and_the_label():
    document = Document()
    text = "Outils : GitHub Actions, Docker et Kubernetes."
    documents._add_with_label(
        document.add_paragraph(), text, ["GitHub Actions", "GitHub", "Docker"]
    )
    paragraph = document.paragraphs[0]
    assert paragraph.text == text
    assert [r.text for r in paragraph.runs if r.bold] == ["Outils :", "GitHub Actions", "Docker"]


def test_the_letter_has_the_contact_details(project):
    word = documents.letter_to_word("Hello\n\nKind regards,", "DevOps Intern", date(2026, 12, 1))
    assert paragraphs(word) == [
        "Zoé Karoui",
        "+33 6 12 34 56 78",
        "01/12/2026",
        "DevOps Intern",
        "Hello",
        "Kind regards,",
        "Zoé Karoui",
    ]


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
