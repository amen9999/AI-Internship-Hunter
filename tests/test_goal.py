from datetime import date

import pytest

from job_hunter.goal import for_letter, goals
from job_hunter.settings import SearchSettings

FEBRUARY = date(2027, 2, 1)


@pytest.mark.parametrize(
    ("wishes", "about", "start", "french", "english"),
    [
        (
            "5, 6 or 7 months",
            "Recherche un PFE de 5 à 6 mois",
            FEBRUARY,
            "Recherche un stage de fin d'études (PFE) de 5 à 7 mois à partir de février 2027",
            "Looking for a final-year internship of 5 to 7 months from February 2027",
        ),
        (
            "6 mois",
            "",
            date(2027, 4, 1),
            "Recherche un stage de 6 mois à partir d'avril 2027",
            "Looking for an internship of 6 months from April 2027",
        ),
        (
            "4 days a week",
            "Alternance",
            FEBRUARY,
            "Recherche une alternance à partir de février 2027",
            "Looking for an apprenticeship from February 2027",
        ),
    ],
)
def test_writes_the_goal_of_the_search(wishes, about, start, french, english):
    wanted = SearchSettings(kind="internship", wishes=wishes, available_from=start)
    assert goals(wanted, about) == {"fr": french, "en": english}


def test_no_goal_without_a_length_or_a_date():
    assert goals(SearchSettings(wishes="4 days a week"), "PFE") == {}


def test_the_letter_says_it_in_the_first_person():
    assert for_letter("Recherche un stage", "fr") == "Je recherche un stage."
    assert for_letter("Looking for a job", "en") == "I am looking for a job."
