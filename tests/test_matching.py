import pytest

from internship_hunter import gemini
from internship_hunter.errors import HunterError
from internship_hunter.matching import (
    Assessment,
    Assessments,
    has_skill,
    match_skills,
    score_with_ai,
)
from internship_hunter.offers import Offer
from internship_hunter.profile import CandidateProfile, Skill


@pytest.mark.parametrize(
    ("skill", "text"),
    [
        ("Docker", "We use docker."),
        ("Kubernetes", "Experience with K8s"),
        ("AWS (EC2, S3)", "AWS, Azure"),
        ("C++", "C/C++ developer"),
        ("CI/CD", "ci/cd pipelines"),
        ("Go", "Python or Go"),
        ("Go", "Golang services"),
        (".NET", "a .NET app"),
    ],
)
def test_finds_skills(skill, text):
    assert has_skill(skill, text)


@pytest.mark.parametrize(
    ("skill", "text"),
    [
        ("Java", "JavaScript"),
        ("Git", "digital, GitHub"),
        ("Go", "ready to go further, Go-to-market"),
        ("C", "C++ and C#"),
        ("R", "our team"),
        ("JS", "Node.js"),
    ],
)
def test_does_not_find_skills_inside_other_words(skill, text):
    assert not has_skill(skill, text)


@pytest.fixture
def matches():
    skills = [Skill(name=name, category="", evidence="") for name in ("Docker", "Terraform")]
    offers = [
        Offer(title="A", description="Excel"),
        Offer(title="B", description="Docker"),
        Offer(title="C", description="Docker, Terraform"),
    ]
    return match_skills(CandidateProfile(technical_skills=skills), offers)


def test_the_right_job_title_comes_before_the_skills():
    skills = [Skill(name="Docker", category="", evidence="")]
    offers = [Offer(title="Web intern", description="Docker"), Offer(title="DevOps & Cloud intern")]
    result = match_skills(CandidateProfile(technical_skills=skills), offers)
    assert [match.offer.title for match in result] == ["DevOps & Cloud intern", "Web intern"]


def answer(monkeypatch, *assessments):
    result = Assessments(
        assessments=[
            Assessment(
                offer_id=i, is_internship=intern, score=score, reason="Why", missing_skills=[]
            )
            for i, intern, score in assessments
        ]
    )
    monkeypatch.setattr(gemini, "ask", lambda prompt, answer_type: result)


def test_offers_that_share_more_skills_come_first(matches):
    assert [match.offer.title for match in matches] == ["C", "B", "A"]


def test_sorts_by_ai_score_and_removes_other_jobs(monkeypatch, matches):
    answer(monkeypatch, (0, True, 40), (1, True, 120), (2, False, 90), (7, True, 99))
    result = score_with_ai(CandidateProfile(), matches)
    assert [(match.offer.title, match.ai_score) for match in result] == [("B", 100), ("C", 40)]


def test_keeps_offers_that_gemini_forgot(monkeypatch, matches):
    answer(monkeypatch, (2, True, 10))
    result = score_with_ai(CandidateProfile(), matches)
    assert [(match.offer.title, match.ai_score) for match in result] == [
        ("A", 10),
        ("C", None),
        ("B", None),
    ]


def test_an_empty_answer_is_an_error(monkeypatch, matches):
    answer(monkeypatch)
    with pytest.raises(HunterError):
        score_with_ai(CandidateProfile(), matches)
