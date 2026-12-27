from datetime import UTC, date, datetime

import pytest

from job_hunter.offers import Offer
from job_hunter.store import Assessment, Store

DAY = date(2026, 12, 1)


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "data" / "offers.db")


def test_a_known_offer_is_updated_and_keeps_its_status(store):
    copy = Offer(title="cloud intern", location="Cork", country="IE")
    assert store.add([copy], DAY) == 1
    number = store.all()[0].id
    store.set_status(number, "applied")

    full = Offer(title="Cloud Intern", company="Example", location="Cork", country="IE")
    assert store.add([full, copy], date(2026, 12, 5)) == 0
    (saved,) = store.all()
    assert (saved.id, saved.status, saved.offer.company) == (number, "applied", "Example")
    assert (saved.first_seen, saved.last_seen) == (DAY, date(2026, 12, 5))


def test_different_offers_are_all_kept(store):
    offers = [
        Offer(title="Cloud Intern", company="Example", location="Cork"),
        Offer(title="Cloud Intern", company="Other", location="Cork"),
        Offer(title="Cloud Intern", company="Example", location="Dublin"),
        Offer(title="DevOps Intern", company="Example", location="Cork"),
    ]
    assert store.add(offers, DAY) == 4


def test_the_same_address_is_the_same_offer(store):
    url = "https://example.com/1"
    assert store.add([Offer(title="A", url=url), Offer(title="A | Example", url=url)], DAY) == 1


def test_an_offer_expires_after_its_deadline(store):
    offer = Offer(title="Cloud Intern")
    store.add([offer], DAY)
    assessment = Assessment(is_wanted=True, score=80, reason="Why", deadline=DAY)
    store.save_assessment(store.all()[0].id, assessment, "cv", offer)
    (saved,) = store.all()
    assert saved.assessment == assessment
    assert not saved.is_closed(DAY)
    assert saved.is_closed(date(2026, 12, 2))


def test_an_offer_is_closed_when_it_has_started_or_its_page_says_so(store):
    offer = Offer(title="Cloud Intern")
    store.add([offer], DAY)
    number = store.all()[0].id
    for start, closed in (("2026-11", True), ("2025", True), ("2026-12", False), ("2027", False)):
        assessment = Assessment(is_wanted=True, score=80, reason="Why", start=start)
        store.save_assessment(number, assessment, "cv", offer)
        assert store.all()[0].is_closed(DAY) is closed
    store.save_page(number, "closed", offer, DAY)
    assert store.all()[0].is_closed(DAY)


def test_the_same_text_on_two_sites_is_the_same_offer(store):
    letters = "abcdefghij"
    text = " ".join(f"mot{a}{b}suite" for a in letters for b in letters[:6])
    one = Offer(title="Stage DevOps", description=text, source="a.com", location="Paris")
    copy = Offer(title="Site logo", description=text + " autres", source="b.com")
    elsewhere = Offer(title="Stage Cloud", description=text, source="c.com", location="Lyon")
    assert store.add([one], DAY) == 1
    assert store.add([copy], DAY) == 0
    assert store.add([elsewhere], DAY) == 1


def test_remembers_a_pause(store):
    assert store.paused_until("JSearch") is None
    until = datetime(2027, 1, 1, tzinfo=UTC)
    store.pause("JSearch", until)
    assert store.paused_until("JSearch") == until


def test_refuses_an_unknown_status(store):
    with pytest.raises(ValueError):
        store.set_status(1, "deleted")


def test_reads_the_offers_of_older_versions():
    old = '{"is_internship": false, "score": 80, "reason": "Why"}'
    assert Assessment.model_validate_json(old).is_wanted is False
