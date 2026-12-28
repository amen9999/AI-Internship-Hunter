import json
from datetime import date
from io import BytesIO

import pytest
from docx import Document
from pypdf import PdfReader

from job_hunter import config, documents, extra_facts, gemini, pipeline
from job_hunter.cv_writer import CvAnswer
from job_hunter.errors import HunterError
from job_hunter.hidden import HiddenWords, number_words
from job_hunter.letter import LetterAnswer, Verdicts
from job_hunter.offers import Offer
from job_hunter.outline import (
    EntryAnswer,
    Outline,
    OutlineAnswer,
    SectionAnswer,
    build_outline,
    separate_labels,
)
from job_hunter.privacy import anonymize
from job_hunter.profile import CandidateProfile, Skill
from job_hunter.store import SavedOffer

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


def test_hidden_words_come_back_only_on_this_computer(project, monkeypatch):
    cv = "Student|zoe@example.com|EXPERIENCE|Web intern, Example SA, 2026|- Docker for EXAMPLE SA"
    document = Document()
    for line in cv.split("|"):
        document.add_paragraph(line)
    document.save(project / "cv" / "original_cv.docx")
    config.HIDDEN_WORDS_FILE.parent.mkdir(exist_ok=True)
    config.HIDDEN_WORDS_FILE.write_text("example sa", encoding="utf-8")
    point = "Used Docker for [HIDDEN 2]"
    title = "Web intern, [HIDDEN 1]"
    prompts = []

    def ask(prompt, kind, model=None):
        prompts.append(prompt)
        if kind is OutlineAnswer:
            entries = [EntryAnswer(first_line=3, points=[4])]
            section = SectionAnswer(title_line=2, kind="experience", entries=entries)
            return OutlineAnswer(sections=[section])
        if kind is CvAnswer:
            lines = json.loads(prompt.split("LINES:\n")[1].split("\n\nNEW")[0])
            new = {"title": title, "point": point}
            return CvAnswer(
                language="en",
                same_language_as_cv=True,
                headline="Student",
                summary=[],
                lines=[{"id": line["id"], "text": new.get(line["kind"], "")} for line in lines],
                skill_groups=[],
            )
        if kind is LetterAnswer:
            text = "At [HIDDEN 1], I used Docker for [HIDDEN 2]."
            return LetterAnswer(
                language="en",
                same_language_as_cv=True,
                job_title="",
                main_task="",
                sentences=[{"fact": 0, "text": text}],
            )
        items = json.loads(prompt.split("SENTENCES:\n")[1])
        return Verdicts(verdicts=[{"number": i["number"], "unproven_parts": []} for i in items])

    monkeypatch.setattr(gemini, "ask", ask)
    skill = Skill(name="Docker", category="", evidence="")
    profile = CandidateProfile(technical_skills=[skill])
    monkeypatch.setattr(documents, "_profile", lambda: profile)
    offer = Offer(title="Intern", description="Docker")
    saved = SavedOffer(id=1, offer=offer, first_seen=date.today(), last_seen=date.today())

    written = documents.draft_cv(saved).cv
    texts = [block.text for block in written.blocks]
    assert "Web intern, Example SA" in texts
    assert "Used Docker for EXAMPLE SA" in texts
    letter = documents.draft_letter(saved, written)
    assert "At Example SA, I used Docker for EXAMPLE SA." in letter.text
    assert not letter.letter.left_out
    assert not any("example sa" in prompt.lower() for prompt in prompts)


def test_a_fact_keeps_its_job_when_the_hidden_words_change(project, monkeypatch):
    title = "Intern, Example SA"
    fact = extra_facts.FoundFact(kind="entry", text="12 reports for Other SA", entry=title)
    extra_facts.save(extra_facts.SavedFacts(facts=[fact], checked=date.today()))
    pipeline.save_hidden_words("Example SA")
    assert extra_facts.load().checked is None
    pipeline.save_hidden_words("")
    for words, sent in (([], title), (["Other SA", "Example SA"], "Intern, [HIDDEN 2]")):
        assert list(documents._anonymized_facts(HiddenWords(words)).entries) == [sent]


def test_a_line_that_cannot_be_compared_is_never_sent():
    text, words = number_words(["At Example", "Other"], "At [HIDDEN]\nNot the same [HIDDEN]")
    assert text == "At [HIDDEN 1]\nNot the same [HIDDEN]"
    assert words.show("[HIDDEN 1] [HIDDEN 9]") == "Example [HIDDEN 9]"
    assert words.hide("I like example, not examples") == "I like [HIDDEN 1], not examples"


def test_the_facts_of_a_file_go_through_the_privacy_step(project, monkeypatch):
    folder = config.DOCUMENTS_FOLDER
    folder.mkdir()
    document = Document()
    document.add_paragraph("Zoe Karoui speaks English, level B2")
    document.save(folder / "Zoe Karoui.docx")
    (folder / "broken.pdf").write_bytes(b"not a PDF")
    seen = []

    def find(entries, sources, cv):
        seen.extend(sources)
        return []

    monkeypatch.setattr(documents, "find_facts", find)
    monkeypatch.setattr(documents, "read_sources", lambda text: [])
    monkeypatch.setattr(documents, "_outline", lambda text: Outline(header=None, sections=[]))
    assert documents.update_facts(force=True)
    assert [source.text for source in seen] == ["[NAME] speaks English, level B2"]
