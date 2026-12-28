import json

import pytest
from docx import Document
from pypdf import PdfReader

from job_hunter import cv_writer, gemini
from job_hunter.cv_design import to_pdf, to_word
from job_hunter.cv_writer import (
    NOUN_FIRST,
    CvAnswer,
    Placement,
    SummarySentence,
    WrittenLine,
    write_cv,
)
from job_hunter.dates import translate_dates
from job_hunter.design import Design
from job_hunter.errors import HunterError
from job_hunter.extra_facts import ExtraFacts
from job_hunter.letter import Verdict, Verdicts
from job_hunter.offers import Offer
from job_hunter.outline import EntryAnswer, OutlineAnswer, SectionAnswer, build_outline

CV = """[NAME]
Étudiant en cloud
[CONTACT LINE]
PROFIL
Étudiant en dernière année. Je cherche un stage.
COMPÉTENCES
Conteneurs : Podman, Docker (Compose, Swarm)
Langages : Python
PROJETS
Jeu en Java
Plateforme GitOps
• Déploiement avec ArgoCD et Docker
EXPÉRIENCE
Stagiaire web, Example juil. – août 2026
• Création de pages pour [NAME]
• Mise en place de tests avec Python""".split("\n")
REAL = [line.replace("[NAME]", "Zoé").replace("[CONTACT LINE]", "z@example.com") for line in CV]
OFFER = Offer(title="DevOps Intern", description="Docker, ArgoCD and Python")
SKILLS = ["Docker", "ArgoCD", "Python"]
ENGLISH = {
    "Conteneurs": "Containers",
    "Langages": "Programming",
    "Jeu en Java": "Game in Java",
    "Plateforme GitOps": "GitOps platform",
    "Déploiement avec ArgoCD et Docker": "Deployed with ArgoCD and Docker",
    "Stagiaire web, Example": "Web intern, Example",
    # An invention
    "Mise en place de tests avec Python": "Set up 40 tests with Python in production",
    "Anglais : B2": "English: B2",
}


def outline():
    def section(title, kind, *entries):
        entries = [EntryAnswer(first_line=first, points=points) for first, points in entries]
        return SectionAnswer(title_line=title, kind=kind, entries=entries)

    sections = [
        section(3, "other", (4, [])),
        section(5, "skills", (6, []), (7, [])),
        section(8, "projects", (9, []), (10, [11])),
        section(12, "experience", (13, [14, 15])),
    ]
    return build_outline(OutlineAnswer(sections=sections), len(CV))


@pytest.fixture
def ask(monkeypatch):
    """Fake answers. `new` has the new text of each line."""
    sent = []

    def use(new, language, same, headline="", summary=()):
        def answer(prompt, kind, model=None):
            sent.append(prompt)
            if kind is Verdicts:
                items = json.loads(prompt.split("SENTENCES:\n")[1])
                return Verdicts(
                    verdicts=[Verdict(number=i["number"], unproven_parts=[]) for i in items]
                )
            if kind is cv_writer.Rewritten:
                return cv_writer.Rewritten(lines=[])
            lines = json.loads(prompt.split("LINES:\n")[1].split("\n\nNEW SKILLS")[0])
            group = next(line["id"] for line in lines if line["text"] == "Conteneurs")
            return CvAnswer(
                language=language,
                same_language_as_cv=same,
                headline=headline,
                summary=[SummarySentence(text=t, line_ids=[0, 1, 2]) for t in summary],
                lines=[
                    WrittenLine(id=line["id"], text=new.get(line["text"], line["text"]))
                    for line in lines
                ],
                skill_groups=[Placement(skill="argocd", group_id=group)],
            )

        monkeypatch.setattr(gemini, "ask", answer)
        return sent

    return use


def write(extra=None):
    return write_cv(outline(), REAL, CV, extra or ExtraFacts(), OFFER, SKILLS, [*SKILLS, "Podman"])


def shown(cv):
    return [(b.kind, f"{b.label}: {b.text}" if b.label else b.text) for b in cv.blocks]


def test_translates_the_cv_and_leaves_out_an_invention(ask):
    summary = ["Final-year student with a GitOps", "Student in cloud"]
    sent = ask(ENGLISH, "en", False, "Cloud student", summary)
    extra = ExtraFacts(languages="Anglais : B2")
    cv = write(extra)
    assert shown(cv) == [
        ("headline", "Cloud student"),
        ("section", "Profile"),
        # The first sentence names GitOps, which is not in the lines it gave as a proof
        (
            "summary",
            "Experience and projects: Web intern, Example (Python); GitOps platform (Docker, "
            "ArgoCD). Student in cloud.",
        ),
        ("section", "Skills"),
        # Docker comes first, and ArgoCD was only in a project
        ("skills", "Containers: Docker (Compose, Swarm), ArgoCD, Podman"),
        ("skills", "Programming: Python"),
        # Both are proven by the title of a project
        ("skills", "Other tools: GitOps, Java"),
        ("section", "Experience"),
        ("entry", "Web intern, Example"),
        ("point", ""),
        ("point", "Création de pages pour Zoé"),
        ("section", "Projects"),
        ("entry", "GitOps platform"),
        ("point", "Deployed with ArgoCD and Docker"),
        ("entry", "Game in Java"),
        ("section", "Languages"),
        ("text", "English: B2"),
    ]
    refused = [block for block in cv.blocks if block.kind == "point" and block.refused]
    assert [block.source for block in refused] == ["Mise en place de tests avec Python"]
    assert refused[0].refused == "It was not written."
    assert next(b for b in cv.blocks if b.kind == "entry").dates == "July – August 2026"
    assert not any("Zoé" in prompt or "example.com" in prompt for prompt in sent)


def test_keeps_the_original_when_a_new_line_is_not_proven(ask):
    new = {
        "Déploiement avec ArgoCD et Docker": "Déploiement GitOps avec ArgoCD et Docker",
        "Mise en place de tests avec Python": "Mise en place de 40 tests avec Python",
        "Jeu en Java": "Jeu en ligne en Java",
    }
    ask(new, "fr", True, "Étudiant expert en cloud")
    extra = ExtraFacts(entries={"Plateforme GitOps": "Ajout de 3 environnements"})
    texts = [block.text for block in write(extra).blocks]
    assert "Déploiement GitOps avec ArgoCD et Docker" in texts
    assert "Ajout de 3 environnements" in texts
    assert "Mise en place de tests avec Python" in texts
    # Titles never change in the same language
    assert "Jeu en Java" in texts
    assert "Étudiant en cloud" in texts
    assert "PROFIL" in texts
    assert "Étudiant en dernière année. Je cherche un stage." in texts


def test_a_line_that_is_not_translated_is_refused(ask):
    ask({}, "en", False, "Cloud student")
    block = next(b for b in write().blocks if b.source.startswith("Mise en place"))
    assert block.text == ""
    assert block.refused


def test_the_files_have_the_same_text(ask, tmp_path):
    ask(ENGLISH, "en", False, "Cloud student")
    cv = write()
    (tmp_path / "cv.pdf").write_bytes(to_pdf(cv, "Zoé Karoui", ["z@example.com"]))
    (tmp_path / "cv.docx").write_bytes(to_word(cv, "Zoé Karoui", ["z@example.com"]))
    pages = PdfReader(tmp_path / "cv.pdf").pages
    assert len(pages) == 1
    pdf = pages[0].extract_text()
    word = "\n".join(p.text for p in Document(tmp_path / "cv.docx").paragraphs)
    for text in ("Zoé Karoui", "z@example.com", "EXPERIENCE", "Containers: Docker", "July"):
        assert text in pdf
        assert text in word


def test_explains_a_character_that_the_pdf_cannot_show(ask):
    ask(ENGLISH, "en", False, "Cloud student")
    cv = write()
    with pytest.raises(HunterError, match="Use the Word file"):
        to_pdf(cv, "Zoé 王", [])
    assert to_word(cv, "Zoé 王", [])


@pytest.mark.parametrize(
    ("dates", "language", "result"),
    [
        ("Juil. – Août 2026", "en", "July – August 2026"),
        ("June 2025 - present", "fr", "juin 2025 - Présent"),
        ("2024 – Présent", "en", "2024 – Present"),
        ("06/2026", "en", "06/2026"),
    ],
)
def test_translates_dates(dates, language, result):
    assert translate_dates(dates, language) == result


def test_a_summary_never_has_raw_lines_of_the_cv(ask):
    pasted = "Stagiaire web, Example juil. – août 2026\nMise en place de tests avec Python"
    sent = ask({}, "fr", True, summary=[pasted])
    (summary,) = [block for block in write().blocks if block.kind == "summary"]
    assert summary.text == "Étudiant en dernière année. Je cherche un stage."
    assert any("It is a copy of lines" in prompt for prompt in sent)


def test_the_program_writes_the_sentence_about_the_jobs(ask):
    ask({}, "fr", True, summary=["Étudiant en dernière année", "Je cherche un stage"])
    (summary,) = [block for block in write().blocks if block.kind == "summary"]
    assert summary.text == (
        "Étudiant en dernière année. Expérience et projets\u00a0: Stagiaire web, Example "
        "(Python)\u00a0; Plateforme GitOps (Docker, ArgoCD). Je cherche un stage."
    )


def test_a_noun_is_only_a_matter_of_style(ask):
    line = "Mise en place de tests avec Python"
    sent = ask({**ENGLISH, line: "Implementation of tests with Python"}, "en", False)
    texts = [block.text for block in write().blocks]
    assert any("Start with a verb" in prompt for prompt in sent)
    # The second answer was empty, so the first one stays
    assert "Implementation of tests with Python" in texts


def test_the_program_writes_the_goal_of_the_search(ask):
    ask({}, "fr", True, summary=["Étudiant en dernière année", "Je cherche un stage de 9 mois"])
    extra = ExtraFacts(
        goals={"fr": "Recherche un stage de 5 à 7 mois", "en": "Looking for"},
        entries={"Plateforme GitOps": "Alertes pour une application Flask"},
    )
    blocks = write(extra).blocks
    (summary,) = [block for block in blocks if block.kind == "summary"]
    assert summary.text.endswith("(Docker, ArgoCD). Recherche un stage de 5 à 7 mois.")
    assert "9 mois" not in summary.text
    # The candidate watched this application, and didn't necessarily write it
    assert not any("Flask" in block.text for block in blocks if block.kind == "skills")


def test_the_native_language_stays_in_a_translated_cv(ask):
    ask(ENGLISH, "en", False)
    extra = ExtraFacts(languages="Arabe : langue maternelle\nFrançais : B2")
    texts = [block.text for block in write(extra).blocks]
    assert "Arabic: native" in texts
    assert "French: B2" in texts


def test_two_nouns_are_a_matter_of_style_too():
    assert NOUN_FIRST.match("Creation and management of Helm charts")


@pytest.mark.parametrize("style", ["simple", "modern", "classic"])
def test_every_design_shows_european_letters(ask, tmp_path, style):
    ask(ENGLISH, "en", False, "Cloud student")
    cv, name = write(), "Zoé Żółć Ștefan Αθήνα Київ"
    look = Design(style=style, color="green")
    (tmp_path / "cv.pdf").write_bytes(to_pdf(cv, name, [], look))
    pages = PdfReader(tmp_path / "cv.pdf").pages
    text = pages[0].extract_text()
    assert name in text and "EXPERIENCE" in text and "Containers: Docker" in text
    assert len(pages) == 1
    assert to_word(cv, name, [], look)


def test_a_new_line_keeps_the_hidden_word(ask):
    titles = {"Stagiaire web, [HIDDEN 1]": "Web intern"}
    sent = ask(ENGLISH | titles, "en", False)
    lines = [line.replace("web, Example", "web, [HIDDEN 1]") for line in CV]
    cv = write_cv(outline(), REAL, lines, ExtraFacts(), OFFER, SKILLS, SKILLS)
    assert any("It must keep [HIDDEN 1]" in prompt for prompt in sent)
    # The title of the CV is better than a title without its company
    assert any(block.text == "Stagiaire web, Example" for block in cv.blocks)


def test_a_line_that_lost_its_details_stays_as_it_was(ask):
    line = "Déploiement avec ArgoCD et Docker"
    ask({line: "Déploiement"}, "fr", True)
    assert line in [block.text for block in write().blocks]


LINE = "Déploiement avec ArgoCD et Docker"
FULL = "Deployed with ArgoCD and Docker"


@pytest.fixture
def translate(ask, monkeypatch):
    """The first text of the line, the second one, and the translation that changes nothing."""

    def use(first, second="", literal="", refused=(), line=LINE, limit=False):
        ask(ENGLISH | {line: first}, "en", False)
        before = gemini.ask

        def answer(prompt, kind, model=None):
            if kind is cv_writer.Rewritten:
                last = "Translate each line" in prompt
                if limit == "all" or (last and limit):
                    raise HunterError("429")
                items = json.loads(prompt.split("LINES:\n" if last else "REFUSED:\n")[1])
                ids = [i["id"] for i in items if line in (i.get("text") or i["original"])]
                text = literal if last else second
                return cv_writer.Rewritten(lines=[WrittenLine(id=n, text=text) for n in ids])
            if kind is Verdicts:
                items = json.loads(prompt.split("SENTENCES:\n")[1])
                parts = {i["number"]: i["sentence"] in refused for i in items}
                return Verdicts(
                    verdicts=[
                        Verdict(number=n, unproven_parts=["Docker"] if no else [])
                        for n, no in parts.items()
                    ]
                )
            return before(prompt, kind, model)

        monkeypatch.setattr(gemini, "ask", answer)
        return next(block for block in write().blocks if line in block.source)

    return use


def test_a_short_translation_is_written_again(translate):
    block = translate("Deployed with ArgoCD", second=FULL)
    assert (block.text, block.refused) == (FULL, "")


def test_the_last_request_only_translates(translate):
    block = translate("Deployed with ArgoCD", second="Deployed", literal=FULL)
    assert (block.text, block.refused) == (FULL, "")


def test_a_full_line_that_gemini_refuses_has_a_warning(translate):
    block = translate(FULL, second="Deployed", literal=FULL, refused=[FULL])
    assert block.text == FULL
    assert "Compare it with your own line" in block.refused


def test_an_invention_is_never_used_to_make_a_line_longer(translate):
    invented = f"{FULL} for 40 clients"
    block = translate("Deployed with ArgoCD", second=invented, literal=invented)
    assert block.text == "Deployed with ArgoCD"
    assert "It lost Docker" in block.refused


def test_gemini_only_reads_about_hidden_words_when_there_are_some(ask):
    sent = ask(ENGLISH, "en", False)
    write()
    assert sent and not any("[HIDDEN" in prompt for prompt in sent)


def test_a_refused_title_gets_the_last_translation(translate):
    line = "Stagiaire web, Example"
    block = translate("Lead web engineer", literal="Web intern, Example", line=line)
    assert (block.text, block.refused) == ("Web intern, Example", "")


def test_a_title_that_looks_translated_gets_the_last_translation(translate):
    block = translate("Conteneurs", literal="Containers", line="Conteneurs")
    assert "Containers" in (block.label, block.text)


def test_a_title_that_stays_in_french_has_a_warning(translate, monkeypatch):
    line = "Plateforme sécurisée"
    for name in ("CV", "REAL"):
        lines = [line if old == "Plateforme GitOps" else old for old in globals()[name]]
        monkeypatch.setitem(globals(), name, lines)
    block = translate(line, literal=line, line=line)
    assert (block.text, block.refused) == (line, "It may not be translated.")


@pytest.mark.parametrize("label", ["Conteneurs", "OS & Outils", "Réseaux", "Bases de données"])
def test_a_french_label_has_a_warning(translate, monkeypatch, label):
    for name in ("CV", "REAL"):
        lines = [old.replace("Langages :", f"{label} :") for old in globals()[name]]
        monkeypatch.setitem(globals(), name, lines)
    block = translate(label, literal=label, line=label)
    assert block.refused == "It may not be translated."


@pytest.mark.parametrize("label", ["IaC & Config", "Cloud", "CI/CD", "Monitoring", "Suite web"])
def test_a_label_of_both_languages_costs_no_request(ask, monkeypatch, label):
    for name in ("CV", "REAL"):
        lines = [old.replace("Langages :", f"{label} :") for old in globals()[name]]
        monkeypatch.setitem(globals(), name, lines)
    proven = ENGLISH | {"Mise en place de tests avec Python": "Set up tests with Python"}
    sent = ask(proven, "en", False)
    write()
    assert not any("Translate each line" in prompt for prompt in sent)


def test_the_limit_of_gemini_does_not_lose_the_cv(translate):
    block = translate("Conteneurs", line="Conteneurs", limit=True)
    assert block.refused == "It may not be translated."
    block = translate("Deployed with ArgoCD", second="Deployed", limit=True)
    assert (block.text, bool(block.refused)) == ("Deployed with ArgoCD", True)
    block = translate("Deployed with ArgoCD", limit="all")
    assert (block.text, bool(block.refused)) == ("Deployed with ArgoCD", True)
