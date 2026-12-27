"""Runs the whole program with an invented CV, and fake answers from Gemini and JSearch."""

import json

import pytest
from docx import Document

from internship_hunter import cli, config, gemini, offers
from internship_hunter.errors import HunterError
from internship_hunter.matching import Assessment, Assessments
from internship_hunter.offers import Offer
from internship_hunter.profile import CandidateProfile, Skill


@pytest.fixture
def project(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "load_settings", lambda: None)
    monkeypatch.setattr(config, "CV_FOLDER", tmp_path / "cv")
    for name in ("ANONYMIZED_CV", "PROFILE", "OFFERS", "RESULTS", "REPORT"):
        file = getattr(config, f"{name}_FILE")
        monkeypatch.setattr(config, f"{name}_FILE", tmp_path / "data" / file.name)
    monkeypatch.setenv("CANDIDATE_NAME", "Zoé Karoui")
    monkeypatch.setenv("JSEARCH_API_KEY", "fake")
    (tmp_path / "cv").mkdir()
    document = Document()
    document.add_paragraph("ZOE KAROUI - Student | +33 6 12 34 56 78")
    document.add_table(1, 1).cell(0, 0).text = "Docker"
    document.save(tmp_path / "cv" / "original_cv.docx")

    found = [
        Offer(title="DevOps Intern <script>", description="Docker", url="javascript:alert(1)"),
        Offer(title="DevOps Engineer", description="5+ years of experience. Docker"),
        Offer(title="Cloud internship", description="Docker", url="https://example.com/?a=1&b=2"),
    ]
    monkeypatch.setattr(offers, "search", lambda query, country, key: found)
    return tmp_path


@pytest.fixture
def prompts(monkeypatch):
    sent = []

    def ask(prompt, answer_type):
        sent.append(prompt)
        if answer_type is CandidateProfile:
            skill = Skill(name="Docker", category="tool", evidence="table")
            return CandidateProfile(technical_skills=[skill])
        return Assessments(
            assessments=[
                Assessment(offer_id=i, is_internship=True, score=s, reason="Why", missing_skills=[])
                for i, s in ((0, 60), (1, 80))
            ]
        )

    monkeypatch.setattr(gemini, "ask", ask)
    return sent


def test_the_whole_program(project, prompts):
    assert cli.main(["--countries", "France"]) == 0

    results = json.loads(config.RESULTS_FILE.read_text(encoding="utf-8"))
    assert [(r["offer"]["title"], r["ai_score"]) for r in results] == [
        ("Cloud internship", 80),
        ("DevOps Intern <script>", 60),
    ]
    assert "Docker" in prompts[0]
    for prompt in prompts:
        assert "karoui" not in prompt.lower()
        assert "12 34 56" not in prompt

    report = config.REPORT_FILE.read_text(encoding="utf-8")
    assert "https://example.com/?a=1&amp;b=2" in report
    assert "<script>" not in report
    assert "javascript:" not in report


def test_privacy_sends_nothing(project, prompts):
    assert cli.main(["privacy"]) == 0
    assert prompts == []
    assert "[NAME] - Student | [PHONE]" in config.ANONYMIZED_CV_FILE.read_text(encoding="utf-8")


def test_sorts_by_skills_when_gemini_fails(project, prompts, monkeypatch, capsys):
    cli.main(["profile"])
    cli.main(["search", "--countries", "France"])

    def fail(prompt, answer_type):
        raise HunterError("busy")

    monkeypatch.setattr(gemini, "ask", fail)
    assert cli.main(["match"]) == 0
    assert "no AI scores" in capsys.readouterr().out
    results = json.loads(config.RESULTS_FILE.read_text(encoding="utf-8"))
    assert [r["ai_score"] for r in results] == [None, None]


def test_explains_what_is_missing(project, monkeypatch, capsys):
    assert cli.main(["match"]) == 1
    assert "python main.py profile" in capsys.readouterr().out
    monkeypatch.delenv("CANDIDATE_NAME")
    assert cli.main(["profile"]) == 1
    assert "CANDIDATE_NAME is missing" in capsys.readouterr().out
