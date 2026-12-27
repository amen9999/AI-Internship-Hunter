"""Keeps the offers a student can apply to: internships and first jobs.

The title decides first, because a description often names other people:
"you report to the engineering manager" doesn't make the offer a manager job.
All the texts are folded (lowercase, no accents) before they are compared.
"""

import re

from internship_hunter.offers import Offer
from internship_hunter.text import fold


def _words(*words: str) -> re.Pattern:
    return re.compile(rf"(?<!\w)(?:{'|'.join(words)})(?!\w)")


# "stage" is French for internship, but not in these English expressions
NOT_AN_INTERNSHIP = re.compile(
    r"\b(?:early|late|later|growth|seed|multi|any|every|each|first|next)[ -]stages?\b"
)

INTERNSHIP = _words(
    r"interns?",
    r"internships?",
    r"trainees?",
    r"traineeships?",
    r"co-?ops?",
    r"placement (?:year|student)",
    r"stages?",
    r"stagiaires?",
    r"pfe",
    r"alternances?",
    r"alternante?s?",
    r"apprenti(?:e|s|es|ssage)?",
    r"apprentices?(?:hip)?",
    r"praktikum",
    r"praktikant(?:in)?",
    r"werkstudent(?:in)?",
    r"working student",
    r"practicas",
    r"becari[oa]s?",
    r"tirocini[oi]?",
    r"stagista",
    r"afstudeerstage",
    r"stagiair",
)
FIRST_JOB = _words(r"junior", r"jr", r"graduate", r"entry[ -]level", r"debutante?")
NOT_FOR_STUDENTS = _words(
    r"cdi",
    r"permanent",
    r"senior",
    r"sr",
    r"lead",
    r"principal",
    r"staff",
    r"head",
    r"director",
    r"directeur",
    r"manager",
    r"architecte?",
    r"expert",
    r"confirme",
    r"experimente",
)

# Sentences that say the offer itself is an internship
INTERNSHIP_DESCRIPTION = re.compile(
    r"\b(?:this internship|internship (?:program|position|duration|offer)|summer internship"
    r"|stage de fin d.etudes|projet de fin d.etudes|convention de stage"
    r"|stage (?:de|d.une duree de) \d|duree du stage|offre de stage)\b"
)

YEAR = r"(?:years?|yrs|ans|annees|anos|anni|jaar)"
EXPERIENCE = r"(?:experience|experiencia|esperienza|ervaring)"
YEARS = re.compile(
    # "3-5 years of experience"
    rf"\b(\d{{1,2}}) ?\+?(?: ?(?:-|to|a|ou|or) ?\d{{1,2}})? ?\+? ?{YEAR}\b"
    rf"[^.\n]{{0,40}}?\b{EXPERIENCE}"
    # "experience: 3 years"
    rf"|\b{EXPERIENCE}[^.\n\d]{{0,30}}(\d{{1,2}}) ?\+? ?{YEAR}\b"
)
MAX_YEARS = 1


def required_years(folded_description: str) -> int:
    """The highest number of years of experience asked for, or 0."""
    return max((int(a or b) for a, b in YEARS.findall(folded_description)), default=0)


def is_internship(offer: Offer) -> bool:
    title = NOT_AN_INTERNSHIP.sub(" ", fold(offer.title))
    description = fold(offer.description)

    if re.search(r"(?<!\w)senior(?!\w)", title):
        return False
    if INTERNSHIP.search(title):
        return True
    if NOT_FOR_STUDENTS.search(title) or required_years(description) > MAX_YEARS:
        return False
    return bool(
        FIRST_JOB.search(title)
        or any(fold(name).startswith("intern") for name in offer.employment_types)
        or INTERNSHIP_DESCRIPTION.search(description)
    )
