import pytest

from job_hunter.errors import HunterError
from job_hunter.privacy import anonymize

# An invented person
NAME = "Zoé Marie Karoui"


@pytest.mark.parametrize(
    "text",
    [
        "Zoé Marie Karoui",
        "ZOE KAROUI",
        "Zoé Karoui - Cloud Engineer",
        "Karoui, Zoé",
        "ZoeKaroui",
        "Z O É  K A R O U I",
        "zoe_karoui99",
    ],
)
def test_removes_every_way_of_writing_the_name(text):
    cleaned = anonymize(text, NAME).text.lower()
    for word in ("zoe", "zoé", "karoui", "k a r o u i"):
        assert word not in cleaned


@pytest.mark.parametrize(
    "phone",
    [
        "+216 22 345 678",
        "22 345 678",
        "22345678",
        "+33 6 12 34 56 78",
        "+33 (0)6 12 34 56 78",
        "06.12.34.56.78",
        "0033 612345678",
        "(+216) 22-345-678",
        "+1 (555) 010-2030",
        "+216 20 21 20 22",
    ],
)
def test_removes_phone_numbers(phone):
    result = anonymize(f"Student\n{phone}\nDocker", NAME)
    assert result.text == "Student\n[CONTACT LINE]\nDocker"
    assert result.removed["phone numbers"] == 1


@pytest.mark.parametrize(
    "text",
    [
        "2023 - 2026",
        "09/2024 – 06/2025",
        "01/07/2026 - 31/08/2026",
        "Python 3.13, Node.js, ASP.NET, Socket.io",
        "Managed 1200 servers, 99.95% uptime",
        "Mariem and Zoetis",
    ],
)
def test_keeps_the_rest_of_the_cv(text):
    assert anonymize(text, NAME).text == text


def test_removes_contact_and_personal_lines():
    text = (
        "zoe.karoui@mail.example.com\n"
        "linkedin.com/in/zoe-karoui | github.com/zk | zk.github.io | www.zk.tn | https://zk.dev/cv\n"
        "Adresse : 12 rue des Fleurs, Tunis\n"
        "Née le 3 mars 2003\n"
        "Docker"
    )
    result = anonymize(text, NAME)
    assert result.text == (
        "[CONTACT LINE]\n[LINK] | [LINK] | [LINK] | [LINK] | [LINK]\n"
        "[PERSONAL DETAIL]\n[PERSONAL DETAIL]\nDocker"
    )
    assert result.removed["links"] == 5


def test_removes_the_city_from_the_contact_line():
    text = "Cloud student\nTunis, Tunisia | +216 22 345 678 | z@example.com\nDocker"
    assert anonymize(text, NAME).text == "Cloud student\n[CONTACT LINE]\nDocker"


def test_needs_the_name():
    with pytest.raises(HunterError, match="CANDIDATE_NAME"):
        anonymize("text", " - ")


def test_removes_the_words_that_the_user_chose():
    text = "École de Tunis, Tunis\nTunisair\nDocker"
    result = anonymize(text, NAME, ["tunis", "Ecole  de Tunis", " "])
    assert result.text == "[HIDDEN], [HIDDEN]\nTunisair\nDocker"
    assert result.removed["words you chose"] == 2
