import pytest

from internship_hunter.filtering import is_internship, required_years
from internship_hunter.offers import Offer
from internship_hunter.text import fold


@pytest.mark.parametrize(
    ("title", "description"),
    [
        ("DevOps Intern", "Join a leading company. Docker and Kubernetes."),
        ("DevOps internship", "You report to the engineering manager."),
        ("Stage PFE DevOps", "Vous travaillez avec un architecte cloud confirmé."),
        ("Stage - Architecte Cloud H/F", ""),
        ("STAGIAIRE Ingénieur Cloud", "Expérience : 5 ans d'expérience dans l'équipe"),
        ("Alternant(e) DevOps", ""),
        ("Beca en prácticas DevOps", ""),
        ("Cloud Co-Ops, Summer 2027", ""),
        ("Praktikant (m/w/d) DevOps", ""),
        ("Junior Cloud Engineer", "0-1 year of experience."),
        ("Graduate DevOps Engineer", ""),
        ("Cloud Engineer", "Stage de fin d'études de 6 mois."),
    ],
)
def test_keeps_offers_for_students(title, description):
    assert is_internship(Offer(title=title, description=description))


@pytest.mark.parametrize(
    ("title", "description"),
    [
        ("DevOps Engineer", "5+ years of experience in an international company."),
        ("Cloud Engineer", "Manage our internal platform."),
        ("DevOps Engineer - Early Stage Startup", ""),
        ("Senior DevOps Engineer", "You will mentor our interns. This internship program..."),
        ("Junior DevOps Engineer", "At least 3 years of experience."),
        ("Lead Cloud Engineer", "Entry level salary."),
        ("DevOps Engineer", "At this stage we need help with Docker."),
        ("Example Cloud - DevOps - CDI Paris", "Stage de fin d'études accepté comme expérience."),
        ("International Cloud Engineer", ""),
    ],
)
def test_drops_other_offers(title, description):
    assert not is_internship(Offer(title=title, description=description))


def test_uses_the_employment_type():
    assert is_internship(Offer(title="DevOps Engineer", employment_types=["INTERN"]))
    assert not is_internship(Offer(title="Head of Cloud", employment_types=["INTERN"]))


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("5+ years of experience", 5),
        ("3-5 years' experience", 3),
        ("Expérience de 4 ans minimum", 4),
        ("2 à 3 ans d'expérience", 2),
        ("Contract of 2 years", 0),
        ("No experience needed", 0),
    ],
)
def test_reads_the_years_of_experience(text, years):
    assert required_years(fold(text)) == years
