import pytest
import requests

from internship_hunter import offers
from internship_hunter.errors import HunterError

JOB = {
    "job_id": "1",
    "job_title": "DevOps Intern",
    "employer_name": "Example",
    "job_location": None,
    "job_country": "FR",
    "job_description": "Docker",
    "job_apply_link": "https://example.com/1",
    "job_employment_type": "Internship",
}


class Response:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self.body = body

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("JSEARCH_API_KEY", "fake")


def test_searches_in_the_words_of_the_country_and_removes_duplicates(monkeypatch):
    queries = []

    def get(url, headers, params, timeout):
        queries.append((params["query"], params["country"]))
        return Response(body={"data": {"jobs": [JOB, {**JOB, "job_id": "2"}]}})

    monkeypatch.setattr(requests, "get", get)
    found = offers.find_offers(["France"])
    assert queries == [("Cloud Engineer stage", "fr"), ("DevOps Engineer stage", "fr")]
    assert len(found) == 1
    assert found[0].title == "DevOps Intern"
    assert found[0].location == ""
    assert found[0].employment_types == ["Internship"]


@pytest.mark.parametrize("status", [401, 403, 429])
def test_stops_when_the_key_is_refused(monkeypatch, status):
    calls = []
    monkeypatch.setattr(requests, "get", lambda *a, **k: calls.append(1) or Response(status))
    with pytest.raises(HunterError, match=str(status)):
        offers.find_offers(["France", "Tunisia"])
    assert len(calls) == 1


def test_one_failed_search_does_not_stop_the_others(monkeypatch):
    responses = iter([Response(500), Response(body={"data": {"jobs": [JOB]}})])
    monkeypatch.setattr(requests, "get", lambda *a, **k: next(responses))
    assert len(offers.find_offers(["France"])) == 1


def test_all_failed_searches_are_an_error(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *a, **k: Response(500))
    with pytest.raises(HunterError, match="All the searches failed"):
        offers.find_offers(["France"])


def test_a_copy_without_a_company_is_a_duplicate():
    full = offers.Offer(title="Cloud Intern", company="Example", location="Cork", country="IE")
    copy = offers.Offer(title="cloud intern", location="Cork", country="IE")
    other_company = offers.Offer(title="Cloud Intern", company="Other", location="Cork")
    other_city = offers.Offer(title="Cloud Intern", company="Example", location="Dublin")
    found = offers.remove_duplicates([copy, full, other_company, other_city])
    assert found == [full, other_company, other_city]
