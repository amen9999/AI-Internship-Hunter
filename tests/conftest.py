"""A whole project with an invented CV, and fake answers from the internet and Gemini."""

import json

import pytest
from docx import Document

from job_hunter import config, cv_writer, gemini, letter, pipeline, settings, sources
from job_hunter.cv_writer import CvAnswer
from job_hunter.letter import FactSentence, LetterAnswer, Verdict, Verdicts
from job_hunter.matching import Answer, Answers
from job_hunter.offers import Offer
from job_hunter.outline import EntryAnswer, OutlineAnswer, SectionAnswer
from job_hunter.page import Page
from job_hunter.profile import CandidateProfile, Skill
from job_hunter.review import Review
from job_hunter.settings import SearchSettings

# The search that is saved in the invented project
WANTED = SearchSettings(kind="internship", roles=["Cloud Engineer"], countries=["France"])


@pytest.fixture
def project(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "load_settings", lambda: None)
    monkeypatch.setattr(config, "CV_FOLDER", tmp_path / "cv")
    monkeypatch.setattr(config, "DOCUMENTS_FOLDER", tmp_path / "cv" / "documents")
    for name in (
        "ANONYMIZED_CV_FILE",
        "PROFILE_FILE",
        "DATABASE_FILE",
        "OUTLINE_FILE",
        "SEARCH_FILE",
        "DESIGN_FILE",
        "HIDDEN_WORDS_FILE",
        "EXTRA_FACTS_FILE",
        "AUTOPILOT_FILE",
        "AUTOPILOT_LOG",
    ):
        monkeypatch.setattr(config, name, tmp_path / "data" / getattr(config, name).name)
    monkeypatch.setattr(config, "DRAFTS_FOLDER", tmp_path / "generated")
    monkeypatch.setenv("CANDIDATE_NAME", "Zoé Karoui")
    monkeypatch.setenv("JSEARCH_API_KEY", "fake")
    settings.save(WANTED)
    (tmp_path / "cv").mkdir()
    document = Document()
    document.add_paragraph("ZOE KAROUI - Student")
    document.add_paragraph("+33 6 12 34 56 78")
    document.add_table(1, 1).cell(0, 0).text = "Docker"
    document.save(tmp_path / "cv" / "original_cv.docx")

    found = [
        Offer(title="DevOps Intern <script>", description="Docker", url="javascript:alert(1)"),
        Offer(title="DevOps Engineer", description="5+ years of experience. Docker"),
        Offer(
            title="Cloud internship",
            description="Docker, until 31/01/2020. " * 30,
            url="https://e.com",
        ),
        Offer(title="Stage Cloud", description="Docker", url="https://example.com/?a=1&b=2"),
    ]
    monkeypatch.setattr(sources, "search_jsearch", lambda role, country, wanted: found)
    monkeypatch.setattr(pipeline, "open_page", lambda url: Page("open", "Docker " * 200))
    return tmp_path


@pytest.fixture
def prompts(monkeypatch):
    """What was sent to Gemini. Offers get 90, 80, 70... in the order of the prompt."""
    sent = []

    def ask(prompt, answer_type, model=None):
        sent.append(prompt)
        if answer_type is CandidateProfile:
            skill = Skill(name="Docker", category="tool", evidence="table")
            return CandidateProfile(technical_skills=[skill])
        if answer_type is OutlineAnswer:
            entries = [EntryAnswer(first_line=2, points=[])]
            section = SectionAnswer(title_line=1, kind="projects", entries=entries)
            return OutlineAnswer(sections=[section])
        if answer_type is LetterAnswer:
            return LetterAnswer(
                language="en",
                same_language_as_cv=True,
                job_title="Intern",
                main_task="",
                sentences=[FactSentence(fact=0, text="I use Docker.")],
            )
        if answer_type is CvAnswer:
            return CvAnswer(
                language="en",
                same_language_as_cv=True,
                headline="Student",
                summary=[],
                lines=[],
                skill_groups=[],
            )
        if answer_type in (cv_writer.Rewritten, letter.Rewritten):
            empty = "lines" if answer_type is cv_writer.Rewritten else "sentences"
            return answer_type(**{empty: []})
        if answer_type is Review:
            return Review(
                verdict="good",
                summary="Docker fits.",
                cv_strong=["Docker is in the CV"],
                cv_weak=["No *results*"],
                letter_strong=["Short"],
                letter_weak=["No project"],
                to_check=["The start date"],
            )
        if answer_type is Verdicts:
            numbers = [item["number"] for item in json.loads(prompt.split("SENTENCES:\n")[1])]
            return Verdicts(verdicts=[Verdict(number=n, unproven_parts=[]) for n in numbers])
        pages = json.loads(prompt.split("PAGES:\n")[1])
        return Answers(
            offers=[
                Answer(
                    offer_id=page["offer_id"],
                    is_single_offer=True,
                    is_wanted=True,
                    score=90 - 10 * position,
                    reason="Good *fit*",
                    missing_skills=["Go"],
                    deadline="2020-01-31",
                    deadline_quote="31/01/2020",
                )
                for position, page in enumerate(pages)
            ]
        )

    monkeypatch.setattr(gemini, "ask", ask)
    return sent
