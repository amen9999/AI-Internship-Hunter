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


# "stage" is French for internship, but not in the first expressions. The others are the people
# who take care of the interns
NOT_AN_INTERNSHIP = re.compile(
    r"\b(?:early|late|later|growth|seed|multi|any|every|each|first|next)[ -]stages?\b"
    r"|\b(?:interns?|internships?|trainees?|apprentices?(?:hip)?) "
    r"(?:coordinator|supervisor|program(?:me)? manager)\b"
    r"|\b(?:responsable|gestionnaire|coordinat\w+|chargee?) (?:de |des |les )*"
    r"(?:stages|stagiaires|alternances?|alternants|apprentis)\b(?: et (?:de |l.|des )*\w+)?"
    r"|\b\w*(?:betreu|ausbilder|koordinat|leiter)\w* (?:\w+ )?(?:praktikant|auszubildende)\w*"
    r"|\bstagiairs? ?begeleid\w*"
)

# By language, so that a missing word is easy to see
INTERNSHIP = _words(
    # English
    r"interns?",
    r"internships?",
    r"trainees?",
    r"traineeships?",
    r"co-?ops?",
    r"placement (?:year|student)",
    r"(?:industrial|student) placement",
    r"working student",
    r"apprentices?(?:hip)?",
    # French
    r"stages?",
    r"stagiaires?",
    r"pfe",
    r"alternances?",
    r"alternante?s?",
    r"apprenti(?:e|s|es|ssage)?",
    # German
    r"\w*praktikum(?:s\w*)?",
    r"\w*praktika",
    r"\w*praktikant(?:in|innen|en)?",
    r"praxissemester",
    r"werkstudent(?:in|innen|en)?",
    r"werkstudierende[rn]?",
    r"(?:abschluss|bachelor|master)arbeit",
    r"ausbildung",
    r"ausbildungsplatz",
    r"azubi",
    r"auszubildende[rn]?",
    r"duales studium",
    # Dutch
    r"(?:afstudeer|meewerk|meeloop|onderzoeks|hbo|wo|mbo)-?stage",
    r"stageplaats",
    r"stageplek",
    r"stagiairs?",
    r"afstudeer(?:der|opdracht)",
    r"leerling",
    r"werkstudenten",
    # Spanish
    r"practicas",
    r"practicantes?",
    r"becari[oa]s?",
    r"pasant(?:e|es|ia|ias)",
    r"aprendi(?:z|zes|ces)",
    # Italian
    r"tirocini[oi]?",
    r"tirocinant[ei]",
    r"stagist[aei]",
    r"apprendist[aie]",
    r"apprendistato",
    # Portuguese
    r"estagi(?:os?|ari[oa]s?)",
    r"jovem aprendiz",
    # Polish
    r"staz(?:u|e)?",
    r"stazyst(?:a|ka|ow)",
    r"praktyk(?:a|i|ant|antka)",
    # Danish, Norwegian and Swedish
    r"praktik(?:ant|anter|plats|plads)?",
    r"praksisplass",
    r"studentermedhj(?:ae|\u00e6)lper",
    r"elev(?:plads)?",
    r"laerling",
    r"l\u00e6rling",
    r"larling",
    r"examensarbete",
    r"exjobb",
    # Finnish
    r"\w*harjoittelij(?:a|at|aa|oita)",
    r"\w*harjoittelu(?:paikka)?",
    r"oppisopimus",
    # Arabic
    r"(?:ال)?متدرب(?:ة|ين)?",
    r"(?:ال)?تدريب",
)
JUNIOR = _words(
    r"junior(?:a|e|es)?",
    r"jr",
    r"graduate",
    r"entry[ -]level",
    r"debutante?",
    r"jeune diplomee?",
    r"berufseinsteiger(?:in)?",
    r"absolvent(?:in|en)?",
    r"neolaureat[oai]",
    r"recem[ -]formad[oa]",
    r"recien (?:graduad|titulad|egresad)[oa]",
    r"mlodsz[ya]",
    r"starter",
    r"nyutdannet",
    r"nyuddannet",
    r"nyexaminerad",
    r"vastavalmistunut",
    r"حديث التخرج",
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
    r"responsa(?:ble|bile)",
    r"diretora?",
    r"hoofd",
    r"starsz[ya]",
    r"kierownik",
    r"kierowniczka",
    r"glowny",
    r"abteilungsleiter(?:in)?",
    r"teamleiter(?:in)?",
    r"projektleiter(?:in)?",
    r"(?:team|projekt|prosjekt|afdelings|avdelings)leder",
    r"sjef",
    r"\w*paallikko",
    r"johtaja",
    r"مدير",
    r"خبير",
]
SENIOR = _words(*SENIORITY)
NOT_FOR_STUDENTS = _words(r"cdi", r"permanent", *SENIORITY)

# Sentences that say the offer itself is an internship
INTERNSHIP_DESCRIPTION = re.compile(
    r"\b(?:this internship|internship (?:program|position|duration|offer)|summer internship"
    r"|stage de fin d.etudes|projet de fin d.etudes|convention de stage"
    r"|stage (?:de|d.une duree de) \d|duree du stage|offre de stage)\b"
)

YEAR = r"(?:years?|yrs|ans|annees|anos|anni|jaar|jahren?|lata?|ars?|vuoden|vuotta|سنوات|سنة|سنين)"
EXPERIENCE = (
    r"(?:experience|experiencia|esperienza|ervaring|\w*erfahrung|doswiadczeni[ae]|erfaring"
    r"|\w*erfarenhet|\w*kokemus\w*|خبرة)"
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
