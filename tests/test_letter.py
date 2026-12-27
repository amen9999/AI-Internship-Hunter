import pytest

from internship_hunter.letter import LetterAnswer, Sentence, check_letter, problem
from internship_hunter.offers import Offer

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
KUBERNETES = "Deployed an app on Kubernetes with Helm and ArgoCD"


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
    assert problem(Sentence(text=text, kind=kind, quote=quote), CV, OFFER) is None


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
    assert problem(Sentence(text=text, kind=kind, quote=quote), CV, OFFER)


def test_shows_what_was_left_out():
    good = Sentence(text="I deployed an app with Helm.", kind="cv", quote=KUBERNETES)
    bad = Sentence(text="I know Rust.", kind="cv", quote=KUBERNETES)
    letter = check_letter(LetterAnswer(paragraphs=[[good, bad], [bad]]), CV, OFFER)
    assert letter.text() == "I deployed an app with Helm."
    assert [(s.text, s.reason) for s in letter.left_out] == [
        ("I know Rust.", "Not in the proof: Rust.")
    ] * 2
