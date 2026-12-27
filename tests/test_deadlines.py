from datetime import date

import pytest

from internship_hunter.deadlines import verified_deadline, verified_start


@pytest.mark.parametrize(
    ("day", "quote"),
    [
        ("2027-01-31", "Apply before 31 January 2027"),
        ("2027-01-31", "date limite : 31/01/2027"),
        ("2027-02-05", "avant le 5 février"),
        ("2027-08-15", "jusqu'au 15 août 2027"),
        ("2027-03-01", "Deadline: 2027-03-01"),
    ],
)
def test_accepts_a_deadline_written_in_the_offer(day, quote):
    assert verified_deadline(day, quote.upper(), f"Cloud intern.\n{quote}\n") == date.fromisoformat(
        day
    )


@pytest.mark.parametrize(
    ("day", "quote", "text"),
    [
        ("2027-01-31", "Apply before 31 January", "No deadline here"),
        ("2027-01-31", "Apply before 30 January", "Apply before 30 January"),
        ("2027-02-28", "Apply before 28 January", "Apply before 28 January"),
        ("2027-01-31", "31 January 2026", "31 January 2026"),
        ("2027-01-31", "", "31 January 2027"),
        ("soon", "soon", "soon"),
    ],
)
def test_refuses_a_deadline_that_is_not_in_the_offer(day, quote, text):
    assert verified_deadline(day, quote, text) is None


@pytest.mark.parametrize(
    ("start", "quote", "result"),
    [
        ("2026-01", "de janvier à août 2026", "2026-01"),
        ("2027-02", "Start: 02/2027", "2027-02"),
        ("2027", "PFE 2027", "2027"),
        ("2027-03", "Summer 2027", "2027"),
        ("2027-03", "in March", None),
        ("2027-03", "", None),
        ("soon", "soon 2027", None),
    ],
)
def test_checks_the_start(start, quote, result):
    assert verified_start(start, quote, f"Stage. {quote}. Docker") == result


def test_refuses_a_start_that_is_not_in_the_offer():
    assert verified_start("2027-02", "February 2027", "Docker") is None
