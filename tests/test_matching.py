from datetime import date

import pytest

from job_hunter import gemini
from job_hunter.errors import HunterError
from job_hunter.matching import (
    Answer,
    Answers,
    assess,
    company_in_title,
    field_words,
    has_skill,
    relevance,
)
from job_hunter.offers import Offer
from job_hunter.profile import CandidateProfile, Skill, add_known_technologies
from job_hunter.settings import SearchSettings
from job_hunter.store import SavedOffer

DAY = date(2026, 12, 1)
ROLES = ["Cloud Engineer", "DevOps Engineer"]
WANTED = SearchSettings(kind="internship", roles=ROLES)
PROFILE = CandidateProfile(technical_skills=[Skill(name="Docker", category="", evidence="")])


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


def test_adds_the_technologies_that_gemini_missed():
    profile = add_known_technologies(PROFILE, "Docker, pipelines CI/CD, chef de projet")
    assert [skill.name for skill in profile.technical_skills] == ["Docker", "CI/CD"]


def test_the_right_job_title_comes_before_the_skills():
    title = relevance(PROFILE, Offer(title="DevOps & Cloud intern"), ROLES)
    skill = relevance(PROFILE, Offer(title="Web intern", description="Docker"), ROLES)
    nothing = relevance(PROFILE, Offer(title="Web intern"), ROLES)
    assert title > skill > nothing


def saved(number, **offer):
    return SavedOffer(id=number, offer=Offer(**offer), first_seen=DAY, last_seen=DAY)


def answer(monkeypatch, *answers):
    prompts = []
    base = {"is_single_offer": True, "is_wanted": True, "score": 50, "reason": "Why"}
    result = Answers(offers=[Answer(**{**base, "missing_skills": [], **a}) for a in answers])
    monkeypatch.setattr(gemini, "ask", lambda prompt, kind: prompts.append(prompt) or result)
    return prompts


def test_keeps_only_what_is_written_in_the_offer(monkeypatch):
    offer = saved(4, title="Cloud Intern", description="At Example SA. Apply before 31 January.")
    prompts = answer(
        monkeypatch,
        {
            "offer_id": 4,
            "score": 120,
            "deadline": "2027-01-31",
            "deadline_quote": "Apply before 31 January",
            "company": "Example SA",
            "location": "Paris",
        },
    )
    completed, assessment = assess(PROFILE, [offer], WANTED, DAY)[4]
    assert assessment.score == 100
    assert assessment.deadline == date(2027, 1, 31)
    assert completed.company == "Example SA"
    assert completed.location == ""
    assert completed.title == "Cloud Intern"
    assert "Today is 2026-12-01" in prompts[0]


def test_a_web_page_gets_the_real_job_title(monkeypatch):
    offer = saved(1, title="Site logo", description="Stage DevOps H/F. Début : mars 2027")
    start = {"start": "2027-03", "start_quote": "Début : mars 2027"}
    answer(monkeypatch, {"offer_id": 1, "title": "Stage DevOps H/F", **start})
    completed, assessment = assess(PROFILE, [offer], WANTED, DAY)[1]
    assert completed.title == "Stage DevOps H/F"
    assert assessment.start == "2027-03"


def test_a_page_that_is_not_what_is_wanted_is_rejected(monkeypatch):
    offers = [saved(1, title="A"), saved(2, title="B"), saved(3, title="C")]
    answer(
        monkeypatch,
        {"offer_id": 1, "is_single_offer": False},
        {"offer_id": 2, "is_wanted": False},
        {"offer_id": 9},
    )
    result = assess(PROFILE, offers, WANTED, DAY)
    # Offer 3 was forgotten and offer 9 doesn't exist
    assert {number: a.is_wanted for number, (_, a) in result.items()} == {1: False, 2: False}


def test_an_empty_answer_is_an_error(monkeypatch):
    answer(monkeypatch)
    with pytest.raises(HunterError):
        assess(PROFILE, [saved(1, title="A")], WANTED, DAY)


@pytest.mark.parametrize(
    ("role", "words"),
    [
        ("Cloud Engineer", {"cloud"}),
        ("Ingénieur de données", {"donnees"}),
        ("C++ Developer", {"c++"}),
        ("Manager", {"manager"}),
    ],
)
def test_finds_the_field_of_a_job_title(role, words):
    assert field_words([role]) == words


def test_gemini_knows_the_search(monkeypatch):
    prompts = answer(monkeypatch, {"offer_id": 1})
    offers = [saved(1, title="Nurse")]
    assess(PROFILE, offers, SearchSettings(roles=["Nurse"], level="senior", wishes="At night"), DAY)
    assess(PROFILE, offers, WANTED, DAY)
    assert "- jobs: Nurse\n- kind: a job" in prompts[0]
    assert "- level: Senior" in prompts[0]
    assert "- other wishes: At night" in prompts[0]
    assert "is_wanted: true for an internship" in prompts[1]
    assert "level:" not in prompts[1]


def test_finds_the_company_in_the_title_of_the_page():
    def company(title, page="SQLI recrute"):
        return company_in_title(Offer(title=title, description=page))

    assert company("DevOps Internship at SQLI") == "SQLI"
    assert company("Stage DevOps chez SQLI | Jobs") == "SQLI"
    assert company("DevOps Internship at SQLI", "Another page") == ""
    assert company("Work at home") == ""
