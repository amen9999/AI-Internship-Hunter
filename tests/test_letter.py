import pytest

from internship_hunter import gemini
from internship_hunter.letter import (
    LetterAnswer,
    Sentence,
    Verdict,
    Verdicts,
    _entry_texts,
    check_letter,
    problem,
)
from internship_hunter.offers import Offer
from internship_hunter.outline import EntryAnswer, OutlineAnswer, SectionAnswer, build_outline

CV = """[NAME]
Engineering student, 4th year
Deployed an app on Kubernetes with Helm and ArgoCD
Languages: French, English (B2)
Internship at Example Web, 2 months: Docker images"""
OFFER = Offer(
    title="DevOps Intern AWS",
    company="Example Cloud",
    description="You will build pipelines with GitLab and Rust.\nOur team runs 40 services.",
)
OUTLINE = build_outline(
    OutlineAnswer(
        sections=[
            SectionAnswer(
                title_line=1,
                kind="projects",
                entries=[
                    EntryAnswer(first_line=2, points=[]),
                    EntryAnswer(first_line=4, points=[]),
                ],
            )
        ]
    ),
    5,
)
KUBERNETES = "Deployed an app on Kubernetes with Helm and ArgoCD"


def check(kind, text, *quotes):
    sentence = Sentence(text=text, kind=kind, quotes=[quote for quote in quotes if quote])
    return problem(sentence, CV, _entry_texts(CV, OUTLINE), OFFER)


@pytest.mark.parametrize(
    ("kind", "text", "quote"),
    [
        ("cv", "I deployed an app on Kubernetes with Helm.", KUBERNETES),
        ("cv", "J'ai déployé une application sur Kubernetes.", KUBERNETES),
        ("cv", "During a 2 months internship, I built Docker images.", CV.split("\n")[4]),
        ("offer", "Your team runs 40 services.", "Our team runs 40 services"),
        ("cv", "I deployed an app on Kubernetes, useful at Example Cloud.", KUBERNETES),
        ("wish", "I apply for the DevOps Intern AWS position.", ""),
        ("wish", "Dear Example Cloud team,", ""),
        ("wish", "I would be glad to join you for this internship.", ""),
        ("wish", "Merci pour votre attention.", ""),
    ],
)
def test_keeps_sentences_with_a_proof(kind, text, quote):
    assert check(kind, text, quote) is None


@pytest.mark.parametrize(
    ("kind", "text", "quote"),
    [
        # Two inventions that the first version of this app accepted
        ("cv", "Fluent in German and holder of a master's degree from MIT.", KUBERNETES),
        ("cv", "I worked for NASA with Datadog, Rust and Cassandra.", KUBERNETES),
        ("cv", "I deployed an app on Kubernetes.", "Deployed ten apps on Kubernetes"),
        ("cv", "I deployed 12 apps on Kubernetes.", KUBERNETES),
        ("cv", "I led the deployment of an app on Kubernetes.", KUBERNETES),
        ("cv", "I have three apps on Kubernetes.", KUBERNETES),
        ("cv", "I speak fluent English.", "Languages: French, English (B2)"),
        ("cv", "I use Kubernetes in production.", KUBERNETES),
        ("cv", "I like computers.", ""),
        ("cv", "I deployed an app with ansible.", KUBERNETES),
        ("cv", "I speak perfect english.", KUBERNETES),
        ("cv", "I deployed an app and cut costs in half.", KUBERNETES),
        ("wish", "Je suis à l'aise en anglais.", ""),
        ("offer", "I know GitLab and Rust.", "build pipelines with GitLab and Rust"),
        ("offer", "Your team runs 50 services.", "Our team runs 40 services"),
        ("cv", "I deployed an app on AWS.", KUBERNETES),
        ("wish", "I know AWS and DevOps very well.", ""),
        ("wish", "I know Rust very well.", ""),
        ("wish", "I am an expert.", ""),
        ("wish", "My name is [NAME].", ""),
    ],
)
def test_refuses_sentences_without_a_proof(kind, text, quote):
    assert check(kind, text, quote)


def test_two_proofs_must_come_from_the_same_entry():
    title, point = "Internship at Example Web", "2 months: Docker images"
    text = "I built Docker images during my internship at Example Web."
    assert check("cv", text, title, point) is None
    assert check("cv", text, title, KUBERNETES)


def test_the_second_check_refuses_what_the_rules_miss(monkeypatch):
    good = Sentence(text="I deployed an app with Helm.", kind="cv", quotes=[KUBERNETES])
    rule = Sentence(text="I know Rust.", kind="cv", quotes=[KUBERNETES])
    bank = Sentence(text="I deployed an app for a bank.", kind="cv", quotes=[KUBERNETES])
    forgotten = Sentence(text="Thank you.", kind="wish")
    prompts = []

    def ask(prompt, kind):
        prompts.append(prompt)
        return Verdicts(
            verdicts=[
                Verdict(number=0, unproven_parts=[]),
                Verdict(number=1, unproven_parts=[]),
                Verdict(number=2, unproven_parts=["for a bank"]),
            ]
        )

    monkeypatch.setattr(gemini, "ask", ask)
    answer = LetterAnswer(
        language="en", job_title="Senior Boss", paragraphs=[[good, rule], [bank, forgotten]]
    )
    letter = check_letter(answer, CV, OUTLINE, OFFER)
    assert "Rust" not in prompts[0]
    assert letter.text().split("\n\n") == [
        "Dear hiring team,",
        "I am writing to apply for the “DevOps Intern AWS” position at Example Cloud.",
        "I deployed an app with Helm.",
        "Kind regards,",
    ]
    assert [sentence.reason for sentence in letter.left_out] == [
        "Not in the proof: Rust.",
        "Not proven: for a bank.",
        "Not proven: it was not checked.",
    ]
