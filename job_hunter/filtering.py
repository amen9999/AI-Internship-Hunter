"""Keeps the offers of the right kind: internships, or jobs of the wanted level.

The title decides first, because a description often names other people:
"you report to the engineering manager" doesn't make the offer a manager job.
All the texts are folded (lowercase, no accents) before they are compared.
"""

import re

from job_hunter.offers import Offer
from job_hunter.settings import SearchSettings
from job_hunter.text import fold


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
    r"estagi(?:os?|ari[oa]s?)",
    r"staz",
    r"stazyst(?:a|ka)",
    r"praktik(?:ant|plats)?",
    r"harjoittelija",
    r"harjoittelu",
    r"ausbildung",
    r"azubi",
    r"auszubildende[rn]?",
    r"duales studium",
    r"leerling",
    r"aprendi(?:z|zes|ces)",
    r"apprendist[aie]",
    r"متدرب",
    r"تدريب",
)
JUNIOR = _words(
    r"junior",
    r"jr",
    r"graduate",
    r"entry[ -]level",
    r"debutante?",
    r"berufseinsteiger(?:in)?",
    r"neolaureat[oai]",
    r"recem[ -]formad[oa]",
    r"recien graduad[oa]",
    r"mlodsz[ya]",
    r"starter",
)
SENIORITY = [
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
    r"leiter(?:in)?",
    r"leitende[rn]?",
    r"gerente",
    r"jefe",
    r"direttore",
    r"responsabile",
    r"diretora?",
    r"hoofd",
    r"starsz[ya]",
    r"kierownik",
]
SENIOR = _words(*SENIORITY)
NOT_FOR_STUDENTS = _words(r"cdi", r"permanent", *SENIORITY)

# Sentences that say the offer itself is an internship
INTERNSHIP_DESCRIPTION = re.compile(
    r"\b(?:this internship|internship (?:program|position|duration|offer)|summer internship"
    r"|stage de fin d.etudes|projet de fin d.etudes|convention de stage"
    r"|stage (?:de|d.une duree de) \d|duree du stage|offre de stage)\b"
)

YEAR = r"(?:years?|yrs|ans|annees|anos|anni|jaar|jahren?|lata?|ars?|vuoden|vuotta)"
EXPERIENCE = (
    r"(?:experience|experiencia|esperienza|ervaring|\w*erfahrung|doswiadczeni[ae]|erfaring"
    r"|\w*erfarenhet|\w*kokemus\w*)"
)
YEARS = re.compile(
    # "3-5 years of experience"
    rf"\b(\d{{1,2}}) ?\+?(?: ?(?:-|to|a|ou|or) ?\d{{1,2}})? ?\+? ?{YEAR}\b"
    rf"[^.\n]{{0,40}}?\b{EXPERIENCE}"
    # "experience: 3 years"
    rf"|\b{EXPERIENCE}[^.\n\d]{{0,30}}(\d{{1,2}}) ?\+? ?{YEAR}\b"
)
MAX_YEARS = {"internship": 1, "junior": 2, "middle": 5}


def required_years(folded_description: str) -> int:
    """The highest number of years of experience asked for, or 0."""
    return max((int(a or b) for a, b in YEARS.findall(folded_description)), default=0)


def fits(offer: Offer, settings: SearchSettings) -> bool:
    if settings.kind == "internship":
        return is_internship(offer)
    return is_job(offer, settings.roles, settings.level)


def is_internship(offer: Offer) -> bool:
    title = NOT_AN_INTERNSHIP.sub(" ", fold(offer.title))
    description = fold(offer.description)

    if re.search(r"(?<!\w)senior(?!\w)", title):
        return False
    if INTERNSHIP.search(title):
        return True
    if NOT_FOR_STUDENTS.search(title) or required_years(description) > MAX_YEARS["internship"]:
        return False
    return bool(_has_intern_type(offer) or INTERNSHIP_DESCRIPTION.search(description))


def is_job(offer: Offer, roles: list[str], level: str = "any") -> bool:
    title = NOT_AN_INTERNSHIP.sub(" ", fold(offer.title))
    # In "Stage Manager" or "Product Manager", the words of the wanted job say nothing about
    # the contract or the level
    for role in roles:
        title = title.replace(fold(role), " ")

    only_intern = _has_intern_type(offer) and len(offer.employment_types) == 1
    if INTERNSHIP.search(title) or only_intern:
        return False
    if level == "any":
        return True
    if level == "senior":
        return not JUNIOR.search(title)
    if SENIOR.search(title) or (level == "middle" and JUNIOR.search(title)):
        return False
    return required_years(fold(offer.description)) <= MAX_YEARS[level]


def _has_intern_type(offer: Offer) -> bool:
    return any(fold(name).startswith("intern") for name in offer.employment_types)
