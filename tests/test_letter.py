import pytest

from job_hunter import gemini
from job_hunter.errors import HunterError
from job_hunter.facts import Availability, Fact, choose_facts, find_availability
from job_hunter.letter import (
    FactSentence,
    LetterAnswer,
    Rewritten,
    Verdict,
    Verdicts,
    _bad_style,
    join_facts,
    problem,
    unnamed,
    with_articles,
    write_letter,
)
from job_hunter.offers import Offer
from job_hunter.outline import EntryAnswer, OutlineAnswer, SectionAnswer, build_outline

KUBERNETES = "Deployed an app on Kubernetes with Helm and ArgoCD"
OFFER = Offer(
    title="DevOps Intern - Jobs.example",
    company="Example Cloud",
    description="DevOps Intern\nYou will build pipelines with GitLab and Rust.",
)
FACTS = [
    Fact(text=KUBERNETES, context="GitOps platform"),
    Fact(text="Docker images", context="Internship at Example Web, 2 months"),
    Fact(text="Engineering studies in Cybersécurité, Université de Tunis, since juin 2024"),
]


@pytest.mark.parametrize(
    ("text", "proof"),
    [
        ("I deployed an app on Kubernetes with Helm.", KUBERNETES),
        ("J'ai déployé une application sur Kubernetes.", KUBERNETES),
        ("During a 2 months internship at Example Web, I built Docker images.", FACTS[1].proof()),
    ],
)
def test_keeps_sentences_with_a_proof(text, proof):
    assert problem(text, proof) is None


def test_dates_can_be_translated_but_not_shortened():
    proof = "Stage chez Example, Juil. - Août 2025\nImages Docker"
    assert problem("I built Docker images at Example from July to August 2025.", proof) is None
    assert problem("I built Docker images at Example.", proof) is None
    assert problem("I built Docker images at Example in August 2025.", proof)


def test_the_best_job_is_always_used():
    cv = "PROJECTS\nPlatform\nDocker\nKubernetes\nEXPERIENCE\nCloud internship\nWrote scripts"
    sections = [
        SectionAnswer(
            title_line=0, kind="projects", entries=[EntryAnswer(first_line=1, points=[2, 3])]
        ),
        SectionAnswer(
            title_line=4, kind="experience", entries=[EntryAnswer(first_line=5, points=[6])]
        ),
    ]
    outline = build_outline(OutlineAnswer(sections=sections), 7)
    facts = choose_facts(outline, cv, ["Docker", "Kubernetes"])
    assert [fact.text for fact in facts] == ["Docker", "Kubernetes", "Wrote scripts"]


@pytest.mark.parametrize(
    "text",
    [
        # Two inventions that the first version of this app accepted
        "Fluent in German and holder of a master's degree from MIT.",
        "I worked for NASA with Datadog, Rust and Cassandra.",
        "I deployed 12 apps on Kubernetes.",
        "I led the deployment of an app on Kubernetes.",
        "I have three apps on Kubernetes.",
        "I use Kubernetes in production.",
        "I deployed an app with ansible.",
        "I have a background in Kubernetes.",
        "I speak perfect english.",
        "Je suis à l'aise en anglais.",
        "I deployed an app and cut costs in half.",
        "My name is [NAME].",
    ],
)
def test_refuses_sentences_without_a_proof(text):
    assert problem(text, KUBERNETES)


def fake_gemini(monkeypatch, first, second=None, unproven=None, same_language=False):
    """`first` and `second` are the sentences of both tries, by fact."""
    sent = []

    def sentences(texts):
        return [FactSentence(fact=fact, text=text) for fact, text in texts.items()]

    def ask(prompt, kind, model=None):
        sent.append((kind, prompt))
        if kind is LetterAnswer:
            return LetterAnswer(
                language="en",
                same_language_as_cv=same_language,
                job_title="DevOps Intern",
                main_task="build pipelines with GitLab and Rust.",
                sentences=sentences(first),
            )
        if kind is Rewritten:
            return Rewritten(sentences=sentences(second or {}))
        bad = unproven or {}
        return Verdicts(
            verdicts=[
                Verdict(number=n, unproven_parts=[bad[n]] if bad.get(n, "?") in prompt else [])
                for n in range(3)
            ]
        )

    monkeypatch.setattr(gemini, "ask", ask)
    return sent


FEBRUARY = Availability(month=2, year=2027, line="Available from February 2027")
GOOD = {
    0: "For my GitOps platform, I deployed an app on Kubernetes.",
    1: "I built Docker images during an internship at Example Web.",
    2: "I study Cybersecurity at the University of Tunis, since June 2024.",
}


def test_a_whole_letter(monkeypatch):
    sent = fake_gemini(monkeypatch, GOOD)
    letter = write_letter(FACTS, OFFER, ["Docker", "GitLab", "Linux"], FEBRUARY)
    assert letter.text.split("\n\n") == [
        "Dear hiring team,",
        "I am writing to apply for the “DevOps Intern” position at Example Cloud.",
        f"{GOOD[0]} {GOOD[1]} {GOOD[2]}",
        "My CV also includes these skills from your offer: GitLab and Linux.",
        "In this offer, I am especially interested in this task: "
        "“build pipelines with GitLab and Rust”. I am available from February 2027.",
        "I would be glad to discuss my application with you. Thank you for your time.",
        "Kind regards,",
    ]
    assert letter.left_out == []
    assert [kind for kind, _ in sent] == [LetterAnswer, Verdicts]


def test_a_refused_sentence_is_written_again(monkeypatch):
    first = {**GOOD, 0: "I deployed an app for a bank.", 1: "I built 50 Docker images."}
    sent = fake_gemini(monkeypatch, first, GOOD, unproven={0: "for a bank"})
    letter = write_letter(FACTS, OFFER, [])
    assert GOOD[0] in letter.text and GOOD[1] in letter.text
    assert letter.left_out == []
    retry = next(prompt for kind, prompt in sent if kind is Rewritten)
    assert "Not proven: for a bank." in retry
    assert "Not in the proof: 50." in retry
    assert GOOD[2] not in retry


def test_a_sentence_in_the_wrong_language_is_refused(monkeypatch):
    french = {**GOOD, 1: "J'ai créé des images Docker pendant un stage."}
    sent = fake_gemini(monkeypatch, french, GOOD)
    letter = write_letter(FACTS, OFFER, [])
    assert GOOD[1] in letter.text
    retry = next(prompt for kind, prompt in sent if kind is Rewritten)
    assert "not in the language" in retry
    assert "in this language: en" in retry


def test_the_cv_line_replaces_a_sentence_refused_twice(monkeypatch):
    bad = {**GOOD, 0: "I master Rust."}
    fake_gemini(monkeypatch, bad, bad, same_language=True)
    letter = write_letter(FACTS, OFFER, [])
    assert f"GitOps platform: {KUBERNETES}." in letter.text
    assert [(s.text, s.proof) for s in letter.left_out] == [("I master Rust.", FACTS[0].proof())]


def test_no_letter_without_enough_facts(monkeypatch):
    fake_gemini(monkeypatch, {0: GOOD[0]}, {})
    with pytest.raises(HunterError, match="enough sentences"):
        write_letter(FACTS, OFFER, [])


def test_chooses_the_lines_that_fit_the_offer():
    cv = """[NAME]
Looking for an internship, available from February 2027
[CONTACT LINE]
PROJECTS
Game
Java
Platform
Docker
Kubernetes and Docker
Docker and Linux
EXPERIENCE
Shop assistant
Web intern
Linux"""
    entry, section = EntryAnswer, SectionAnswer
    outline = build_outline(
        OutlineAnswer(
            sections=[
                section(
                    title_line=3,
                    kind="projects",
                    entries=[
                        entry(first_line=4, points=[5]),
                        entry(first_line=6, points=[7, 8, 9]),
                    ],
                ),
                section(
                    title_line=10,
                    kind="experience",
                    entries=[
                        entry(first_line=11, points=[]),
                        entry(first_line=12, points=[13]),
                    ],
                ),
            ]
        ),
        14,
    )
    facts = choose_facts(outline, cv, ["Docker", "Kubernetes", "Linux"])
    assert [(fact.context, fact.text) for fact in facts] == [
        ("Platform", "Kubernetes and Docker"),
        ("Platform", "Docker and Linux"),
        ("Web intern", "Linux"),
    ]
    availability = find_availability(outline, cv)
    assert (availability.month, availability.year) == (2, 2027)


@pytest.mark.parametrize(
    ("line", "result"),
    [
        ("Étudiant en cloud. Stage de 6 mois à partir de février 2027.", (2, 2027)),
        ("Disponible de mars à août 2027", (3, 2027)),
        ("Disponibilité : 02/2027", (2, 2027)),
        ("Available in 2027", (None, 2027)),
        ("Disponible jusqu'en août 2027", None),
        ("Projet marketing, 2025", None),
    ],
)
def test_reads_the_availability(line, result):
    section = SectionAnswer(title_line=1, kind="skills", entries=[])
    outline = build_outline(OutlineAnswer(sections=[section]), 2)
    found = find_availability(outline, f"{line}\nSKILLS")
    assert (found and (found.month, found.year)) == result


def test_a_translated_title_can_have_capitals_that_are_not_names():
    proof = "Stagiaire Cloud & DevOps, Exemple\nLicence en Informatique"
    title = "Cloud & DevOps Intern, Exemple - Bachelor in Computer Science"
    assert problem(title, proof)
    assert problem(title, proof, translated=True) is None
    # Technologies, numbers and levels are still checked
    for invention in ("Terraform Intern", "Intern for 6 months", "Master in Computer Science"):
        assert problem(invention, proof, translated=True)


def test_managed_is_proven_by_gestion():
    assert problem("Created and managed Helm charts", "Création et gestion de charts Helm") is None
    assert problem("Managed Helm charts", "Installation de charts Helm")


def test_an_internship_proves_experience_and_a_final_year():
    proof = "Stagiaire DevOps, Exemple\nRecherche un stage de fin d'études à partir de février 2027"
    assert problem("Expérience de DevOps lors d'un stage chez Exemple", proof) is None
    assert problem("Looking for a final-year internship starting in February 2027", proof) is None
    assert problem("Two years of experience in DevOps", proof)


def test_another_project_needs_its_name():
    facts = [
        Fact(text="AWS avec Terraform", context="Stagiaire Cloud, Dream Web Juil. – Août 2026"),
        Fact(text="Prometheus et Grafana", context="Pipeline Automatisé avec Monitoring"),
        Fact(text="Docker Compose", context="Pipeline Automatisé avec Monitoring"),
    ]
    texts = {
        0: "Pendant mon stage chez Dream Web, j'ai déployé AWS avec Terraform.",
        1: "J'ai mis en place Prometheus et Grafana.",
        2: "J'ai utilisé Docker Compose.",
    }
    assert list(unnamed(texts, facts)) == [1]
    texts[1] = "Dans le projet Pipeline Automatisé, j'ai mis en place Prometheus."
    assert not unnamed(texts, facts)


def test_two_facts_of_one_job_make_one_sentence():
    facts = [
        Fact(text="Terraform", context="Intern, Example"),
        Fact(text="CloudWatch", context="Intern, Example"),
        Fact(text="Docker", context="Shop"),
        Fact(text="Degree"),
        Fact(text="Course"),
    ]
    texts = [fact.text for fact in join_facts(facts)]
    assert texts == ["Terraform\nCloudWatch", "Docker", "Degree", "Course"]


def test_a_noun_instead_of_the_verb_is_bad_style():
    assert _bad_style("J'ai assuré la mise en œuvre d'une plateforme")
    assert _bad_style("En stage, j'ai réalisé l'automatisation des tests")
    assert not _bad_style("J'ai réalisé une application")


def test_a_number_can_be_a_word_in_the_proof():
    assert not problem("Mise en place de 3 alarmes", "Three alarms")
    assert problem("Mise en place de 4 alarmes", "Three alarms")


def test_de_loses_its_vowel_before_a_tool():
    assert with_articles("Mise en place de Alertmanager") == "Mise en place d'Alertmanager"
    assert with_articles("Mise en place de Grafana") == "Mise en place de Grafana"
