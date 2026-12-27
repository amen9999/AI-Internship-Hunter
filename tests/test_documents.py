from io import BytesIO

import pytest
from docx import Document

from internship_hunter import config, documents, gemini
from internship_hunter.errors import HunterError
from internship_hunter.outline import EntryAnswer, OutlineAnswer, SectionAnswer, build_outline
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
        "Web intern, 2026",
        "Built Docker images with Terraform",
        "Wrote pages",
        # A job stays in its place, even when it doesn't match
        "Shop assistant, 2025",
        "PROJECTS",
        "Cloud platform",
        "Docker and AWS",
        "Game in Java",
    ]
    bold = [r.text for p in Document(BytesIO(word)).paragraphs for r in p.runs if r.bold]
    assert bold == ["Docker", "Terraform", "Docker", "AWS"]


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
