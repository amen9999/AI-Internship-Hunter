import pytest

from job_hunter.filtering import is_internship, is_job, required_years
from job_hunter.offers import Offer
from job_hunter.text import fold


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
        ("Estágio em Marketing", ""),
        ("Praktikant Vertrieb", ""),
        ("Staż - analityk", ""),
        ("Ausbildung Kaufmann", ""),
        ("Harjoittelija, markkinointi", ""),
        ("Cloud Engineer", "Stage de fin d'études de 6 mois."),
        ("Praktikanten gesucht (m/w/d)", ""),
        ("Praktikum als Koordinator", ""),
        ("Stage - Assistant responsable marketing", ""),
    ],
)
def test_keeps_internships(title, description):
    assert is_internship(Offer(title=title, description=description))


@pytest.mark.parametrize(
    ("title", "description"),
    [
        ("DevOps Engineer", "5+ years of experience in an international company."),
        ("Cloud Engineer", "Manage our internal platform."),
        ("DevOps Engineer - Early Stage Startup", ""),
        ("Senior DevOps Engineer", "You will mentor our interns. This internship program..."),
        ("Junior DevOps Engineer", "No experience needed."),
        ("Graduate Nurse", ""),
        ("Lead Cloud Engineer", "Entry level salary."),
        ("DevOps Engineer", "At this stage we need help with Docker."),
        ("Example Cloud - DevOps - CDI Paris", "Stage de fin d'études accepté comme expérience."),
        ("International Cloud Engineer", ""),
        ("Betreuer für Praktikanten", ""),
        ("Stagiairs begeleider", ""),
        ("Internship Coordinator", ""),
        ("Chargé des stages et de l'alternance", ""),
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
        ("Mindestens 3 Jahre Berufserfahrung", 3),
        ("3 lata doświadczenia", 3),
        ("Minst 4 års arbetslivserfarenhet", 4),
        ("No experience needed", 0),
    ],
)
def test_reads_the_years_of_experience(text, years):
    assert required_years(fold(text)) == years


@pytest.mark.parametrize(
    ("title", "description", "levels"),
    [
        ("Data Analyst", "", "junior middle senior"),
        ("Junior Data Analyst", "", "junior"),
        ("Senior Data Analyst", "", "senior"),
        ("Młodszy Data Analyst", "", "junior"),
        ("Leiter Data Analyst", "", "senior"),
        ("Data Analyst", "4 years of experience.", "middle senior"),
        ("Data Analyst", "8 years of experience.", "senior"),
        # "Manager" is part of the wanted job here, so it isn't a level
        ("Product Manager", "", "junior middle senior"),
        ("Engineering Manager", "", "senior"),
        ("Stage Manager", "", "junior middle senior"),
        ("Data Analyst Intern", "", ""),
        ("Stage Data Analyst", "", ""),
    ],
)
def test_keeps_jobs_of_the_wanted_level(title, description, levels):
    roles = ["Data Analyst", "Product Manager", "Stage Manager"]
    offer = Offer(title=title, description=description)
    kept = [level for level in ("junior", "middle", "senior") if is_job(offer, roles, level)]
    assert kept == levels.split()
    assert is_job(offer, roles) == bool(levels)


def test_the_type_of_the_contract_tells_an_internship_from_a_job():
    assert not is_job(Offer(title="Data Analyst", employment_types=["INTERN"]), [])
    assert is_job(Offer(title="Data Analyst", employment_types=["FULLTIME", "INTERN"]), [])


# The usual titles in each language: an internship, a junior job, a job, a senior job
TITLES = {
    "English": ("Student placement, finance", "Entry-level nurse", "Accountant", "Head of Sales"),
    "French": ("Apprentie comptable", "Comptable débutant", "Infirmier", "Responsable paie"),
    "German": (
        "Pflichtpraktikum Marketing",
        "Berufseinsteiger Vertrieb",
        "Buchhalter (m/w/d)",
        "Teamleiter Vertrieb",
    ),
    "Dutch": ("Meewerkstage marketing", "Starter verkoop", "Boekhouder", "Hoofd verkoop"),
    "Spanish": ("Practicante de ventas", "Contable recién titulado", "Contable", "Jefe de ventas"),
    "Italian": (
        "Tirocinante marketing",
        "Contabile neolaureata",
        "Contabile",
        "Responsabile vendite",
    ),
    "Portuguese": (
        "Estagiária de vendas",
        "Contador recém-formado",
        "Contador",
        "Gerente de vendas",
    ),
    "Polish": ("Praktykant w dziale HR", "Młodsza księgowa", "Księgowa", "Główny księgowy"),
    "Danish": ("Studentermedhjælper til salg", "Nyuddannet revisor", "Revisor", "Teamleder salg"),
    "Norwegian": ("Lærling i salg", "Nyutdannet revisor", "Revisor", "Avdelingsleder salg"),
    "Swedish": ("Examensarbete ekonomi", "Nyexaminerad revisor", "Revisor", "Senior revisor"),
    "Finnish": (
        "Kesäharjoittelija, myynti",
        "Vastavalmistunut kirjanpitäjä",
        "Kirjanpitäjä",
        "Myyntipäällikkö",
    ),
    "Arabic": ("متدربة تسويق", "محاسب حديث التخرج", "محاسب", "مدير مبيعات"),
}


@pytest.mark.parametrize("language", TITLES)
def test_knows_the_usual_titles_of_each_language(language):
    internship, junior, job, senior = (Offer(title=title) for title in TITLES[language])
    assert is_internship(internship)
    assert not any(is_internship(offer) for offer in (junior, job, senior))
    assert [is_job(offer, [], "junior") for offer in (internship, junior, job, senior)] == [
        False,
        True,
        True,
        False,
    ]
    assert [is_job(offer, [], "senior") for offer in (junior, job, senior)] == [False, True, True]


def test_reads_the_years_in_arabic():
    assert required_years("خبرة لا تقل عن 5 سنوات") == 5
