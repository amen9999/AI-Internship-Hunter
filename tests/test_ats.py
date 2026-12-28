from docx import Document
from pdf import make_pdf

from job_hunter import ats
from job_hunter.cv_reader import read_cv
from job_hunter.offers import Offer

NAME = "Zoé Karoui"
GOOD = [
    "Zoe Karoui",
    "zoe@example.com, +33 6 12 34 56 78",
    "EXPERIENCE",
    "Web intern at Example, where I built Docker images and wrote many pages of documentation",
    "EDUCATION",
    "Engineering degree in computer science at the University of Example, with many projects",
    "SKILLS",
    "Docker and Python",
]


def problems(file):
    return [check.text for check in ats.reading_checks(file, read_cv(file), NAME) if not check.ok]


def test_compares_the_words_of_the_offer_and_the_cv():
    offer = Offer(title="DevOps Engineer", description="docker, K8s, Ansible and good humour.")
    words = ats.important_words(
        offer, [], ["Docker", "Kubernetes", "Python", "Ansible"], "Docker, Kubernetes, Python"
    )
    assert words == [
        ("docker", "same", "docker"),
        ("K8s", "other name", "Kubernetes"),
        ("Ansible", "missing", ""),
    ]


def test_an_offer_with_both_names_accepts_each_one():
    offer = Offer(title="A", description="Kubernetes (K8s)")
    (word,) = ats.important_words(offer, [], ["Kubernetes"], "K8s")
    assert word.state == "same"


def test_finds_the_missing_words_of_the_title():
    offer = Offer(title="Cloud and DevOps Engineer")
    roles = ["Cloud Engineer", "DevOps Engineer", "Data Engineer"]
    assert ats.missing_title_words(offer, roles, "Cloud student") == ["devops"]


def test_a_simple_cv_has_no_problem(tmp_path):
    lines = [(40, 60 + 15 * number, line) for number, line in enumerate(GOOD)]
    assert problems(make_pdf(tmp_path / "cv.pdf", lines)) == []


def test_explains_what_a_program_cannot_read(tmp_path):
    lines = [(40, 60, "Z o e K"), (40, 90, "a b c d e f")]
    found = " ".join(problems(make_pdf(tmp_path / "cv.pdf", lines)))
    for part in ("Little text on page 1", "full name", "phone", "experience, education", "spaces"):
        assert part in found


def test_finds_what_is_risky_in_a_word_file(tmp_path):
    document = Document()
    for line in GOOD:
        document.add_paragraph(line)
    file = tmp_path / "cv.docx"
    document.save(file)
    assert problems(file) == []

    document.add_table(1, 1).cell(0, 0).text = "Helm"
    document.sections[0].header.paragraphs[0].text = "zoe@example.com"
    document.save(file)
    found = " ".join(problems(file))
    assert "tables" in found
    assert "header" in found


def test_uses_only_what_the_offer_asks_for():
    offer = Offer(title="A", description="GitLab CI, conteneurs. Other offers: Java developer")
    words = ats.important_words(
        offer, ["GitLab", "GitLab CI", "conteneurs"], ["Java"], "Conteneurs"
    )
    assert [(word.name, word.state) for word in words] == [
        ("GitLab CI", "missing"),
        ("conteneurs", "same"),
    ]


def test_general_words_and_typing_mistakes_do_not_make_a_skill_missing():
    offer = Offer(
        title="DevOps",
        description="DevOps principles, automation tools, Terrafrom and Kubernetes",
    )
    asked = ["DevOps principles", "automation tools", "Terrafrom", "Kubernetes"]
    words = ats.important_words(offer, asked, [], "DevOps, automation and Terraform")
    assert [word.name for word in words if word.state == "missing"] == ["Kubernetes"]
    assert "DevOps principles" not in [word.name for word in words]


def test_azure_is_not_hidden_by_azure_devops():
    offer = Offer(title="Cloud", description="Azure, Azure DevOps, GitLab and GitLab CI")
    asked = ["Azure", "Azure DevOps", "GitLab", "GitLab CI"]
    words = ats.important_words(offer, asked, [], "Docker")
    assert [word.name for word in words] == ["Azure", "Azure DevOps", "GitLab CI"]
