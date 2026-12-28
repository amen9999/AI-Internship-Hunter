import json

import pytest

from job_hunter import extra_facts, gemini
from job_hunter.extra_facts import ExtraFacts, FoundFact, SavedFacts
from job_hunter.fact_finder import (
    Entry,
    EntryFact,
    FactAnswer,
    FinderAnswer,
    GoalAnswer,
    PageAnswer,
    PageFact,
    Quote,
    _is_new,
    belongs,
    find_facts,
)
from job_hunter.letter import Verdict, Verdicts
from job_hunter.online import Source
from job_hunter.spoken import translate_language

JOB = Entry(
    kind="experience",
    title="Stagiaire DevOps, Exemple Web Juil. – Août 2026",
    text="Stagiaire DevOps, Exemple Web\nPlateforme avec Kubernetes et ArgoCD",
)
CLOUD = Entry(
    kind="experience",
    title="Stagiaire Cloud, Nuage SA Juil. – Août 2025",
    text="Stagiaire Cloud, Nuage SA\nServeurs AWS avec Terraform et CloudWatch",
)
PROJECT = Entry(
    kind="projects",
    title="Plateforme d'Observabilité Centralisée",
    text="Plateforme d'Observabilité Centralisée\nGrafana, Prometheus",
)
PIPELINE = Entry(
    kind="projects",
    title="Livraison automatique",
    text="Livraison automatique\nJenkins, SonarQube, Trivy, Docker Compose, Nexus",
)
ENTRIES = [JOB, CLOUD, PROJECT, PIPELINE]
SOURCES = [
    Source(
        name="profile",
        about_everything=True,
        text="I look for an internship. Start: from February 2027.",
    ),
    Source(
        name="zoe.example.org",
        about_everything=True,
        text="Zoe\nEnglish\nLevel B2\nExemple Web\nBacked up 2 databases\nOther\nA\nB\nC\nD\nE\n"
        "Sold 40 cakes",
    ),
    Source(name="gitops", title="GitOps", text="Internship at Exemple Web. 5 applications."),
    Source(name="infra", title="Infra", text="AWS, Terraform, CloudWatch: 31 resources."),
    Source(name="monitor", title="Centralized Observability Platform", text="Fires 6 alerts."),
    Source(
        name="delivery",
        title="Shop",
        text="Team project. Jenkins, SonarQube, Trivy, Docker Compose, Nexus. Runs 32 tests.",
    ),
]
CV = "Stagiaire DevOps dans une équipe, avec Kubernetes et Docker pour les tests"


@pytest.fixture
def answer(monkeypatch):
    def use(refused=(), **parts):
        result = FinderAnswer(**{"languages": [], "certificates": [], "facts": []} | parts)

        def ask(prompt, kind, model=None):
            if kind is FinderAnswer:
                # Its pages are only the profile and the portfolio
                facts = [f for f in result.facts if f.source_id < 2]
                return result.model_copy(update={"facts": facts})
            if kind is PageAnswer:
                facts = [
                    PageFact(text=f.text, quote=f.quote)
                    for f in result.facts
                    if f"{ENTRIES[f.entry_id].text}\n" in prompt
                    and prompt.endswith(SOURCES[f.source_id].text)
                ]
                return PageAnswer(facts=facts)
            items = json.loads(prompt.split("SENTENCES:\n")[1])
            return Verdicts(
                verdicts=[
                    Verdict(
                        number=item["number"],
                        unproven_parts=["no"] if item["sentence"] in refused else [],
                    )
                    for item in items
                ]
            )

        monkeypatch.setattr(gemini, "ask", ask)
        return find_facts(ENTRIES, SOURCES, CV)

    return use


def fact(entry, source, quote, text):
    return EntryFact(
        entry_id=ENTRIES.index(entry),
        source_id=[s.name for s in SOURCES].index(source),
        quote=quote,
        text=text,
    )


def test_finds_the_languages_and_the_goal(answer):
    goal = GoalAnswer(
        text="Stage à partir de février 2027",
        quotes=[Quote(source_id=0, quote="I look for an internship. Start: from February 2027.")],
    )
    languages = [
        FactAnswer(text="Anglais : B2", source_id=1, quote="English\nLevel B2"),
        # The page doesn't say it
        FactAnswer(text="Allemand : C1", source_id=1, quote="German C1"),
        FactAnswer(text="Anglais : C1", source_id=1, quote="English\nLevel B2"),
    ]
    found = answer(goal=goal, languages=languages)
    assert [(f.kind, f.text, f.used) for f in found] == [
        ("goal", "Stage à partir de février 2027", True),
        ("language", "Anglais : B2", True),
    ]


@pytest.mark.parametrize(
    ("entry", "source", "quote", "text", "used"),
    [
        # The README names the company
        (JOB, "gitops", "5 applications", "Déploiement de 5 applications", True),
        # Another company of the CV
        (CLOUD, "gitops", "5 applications", "Déploiement de 5 applications", None),
        # Only the tools are the same, so the user decides
        (CLOUD, "infra", "31 resources", "Création de 31 ressources", False),
        # The same name in another language
        (PROJECT, "monitor", "Fires 6 alerts", "Envoi de 6 alertes", True),
        (JOB, "monitor", "Fires 6 alerts", "Envoi de 6 alertes", None),
        # The work of a team is not a claim of the user
        (PIPELINE, "delivery", "Runs 32 tests", "Exécution de 32 tests", False),
        # The company is just above, or too far away
        (JOB, "zoe.example.org", "Backed up 2 databases", "Sauvegarde de 2 bases", True),
        (JOB, "zoe.example.org", "Sold 40 cakes", "Vente de 40 gâteaux", None),
        # An invented number, and something that the CV already says
        (JOB, "gitops", "5 applications", "Déploiement de 9 applications", None),
        (JOB, "gitops", "Internship at Exemple Web", "Stage avec des outils", None),
    ],
)
def test_a_fact_must_be_about_the_right_job(answer, entry, source, quote, text, used):
    found = answer(facts=[fact(entry, source, quote, text)])
    assert [(f.entry, f.used) for f in found] == ([] if used is None else [(entry.title, used)])


def test_the_second_check_can_refuse_a_fact(answer):
    text = "Déploiement de 5 applications"
    assert answer(refused=[text], facts=[fact(JOB, "gitops", "5 applications", text)]) == []


def test_a_line_that_repeats_the_cv_is_left_out():
    known = "Observability\nCentralisé les logs avec Loki afin de simplifier le diagnostic"
    assert not _is_new("Centralisation des logs avec Grafana Alloy et Loki", known)
    assert _is_new("Envoi des alertes par email avec Alertmanager", known)


def test_a_possible_deployment_is_not_a_fact(answer):
    page = SOURCES[4]
    page.text += " It can deploy to 3 servers."
    try:
        quote = "It can deploy to 3 servers."
        assert not answer(facts=[fact(PROJECT, "monitor", quote, "Déploiement vers 3 serveurs")])
    finally:
        page.text = "Fires 6 alerts."


@pytest.mark.parametrize(
    ("text", "language", "result"),
    [
        ("Arabic: Native", "fr", "Arabe : langue maternelle"),
        ("French: Level B2", "fr", "Français : niveau B2"),
        ("Anglais : B2", "fr", "Anglais : B2"),
        ("Arabe : langue maternelle", "en", "Arabic: native"),
    ],
)
def test_languages_are_in_the_language_of_the_cv(text, language, result):
    assert translate_language(text, language) == result


def test_a_fact_without_a_name_or_number_can_be_new():
    text = "Sauvegardes quotidiennes de la base avec restauration vérifiée"
    assert _is_new(text, "Stage\nPlateforme avec Kubernetes")
    assert not _is_new(text, "Stage\nSauvegardes quotidiennes de la base et restauration")


def test_only_two_facts_for_each_job_are_ticked(answer):
    texts = ["Déploiement de 5 applications", "Suivi de 5 applications", "Test de 5 applications"]
    found = answer(facts=[fact(JOB, "gitops", "5 applications", text) for text in texts])
    assert [f.used for f in found] == [True, True, False]


def test_keeps_the_choices_when_the_pages_change():
    old = [
        FoundFact(kind="language", text="Anglais : C1", found="Anglais : B2", source="site"),
        FoundFact(
            kind="entry", entry="A", text="5 tests", found="5 tests", source="site"
        ).model_copy(update={"used": False, "decided": True}),
        FoundFact(kind="certificate", text="Mine"),
        FoundFact(kind="goal", text="Old", found="Old", source="site"),
    ]
    new = [
        FoundFact(kind="language", text="Anglais : B2", found="Anglais : B2", source="site"),
        FoundFact(kind="entry", entry="A", text="5 tests.", found="5 tests.", source="site"),
        FoundFact(kind="goal", text="New", found="New", source="site"),
    ]
    merged = extra_facts.merge(old, new, {"site"})
    assert [(f.text, f.used) for f in merged] == [
        ("Mine", True),
        ("Anglais : C1", True),
        ("5 tests.", False),
        ("New", True),
    ]


def test_a_page_that_was_not_read_keeps_its_facts():
    old = [
        FoundFact(kind="certificate", text="One", found="One", source="offline"),
        FoundFact(kind="certificate", text="Two", found="Two", source="site"),
    ]
    assert [f.text for f in extra_facts.merge(old, [], {"site"})] == ["One"]


def test_reads_what_was_written_in_the_old_form(project):
    old = ExtraFacts(goal="A job", languages="English: B2\nFrench: C1", entries={"A": "3 tests"})
    extra_facts.config.EXTRA_FACTS_FILE.parent.mkdir(exist_ok=True)
    extra_facts.config.EXTRA_FACTS_FILE.write_text(old.model_dump_json(), encoding="utf-8")
    assert len(extra_facts.load().facts) == 4
    assert extra_facts.used() == old
    extra_facts.save(SavedFacts())
    assert extra_facts.used() == ExtraFacts()


def test_two_hidden_companies_are_not_the_same():
    entry = Entry(kind="experience", title="Intern, [HIDDEN 2]", text="Intern, [HIDDEN 2]")
    for number, result in ((1, ""), (2, "sure")):
        page = Source(name="game", text=f"A game made at [HIDDEN {number}]")
        assert belongs(entry, [entry], "", page, [page]) == result
