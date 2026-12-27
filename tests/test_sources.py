from datetime import UTC, datetime, timedelta

import pytest
import requests
from ddgs.exceptions import DDGSException

from job_hunter import sources
from job_hunter.errors import HunterError
from job_hunter.page import Page
from job_hunter.settings import SearchSettings
from job_hunter.store import Store

ROLES = ["Cloud Engineer", "DevOps Engineer"]
FRANCE = SearchSettings(kind="internship", roles=ROLES, countries=["France"])

JOB = {
    "job_title": "DevOps Intern",
    "employer_name": "Example",
    "job_location": None,
    "job_country": "FR",
    "job_description": "Docker",
    "job_apply_link": "https://example.com/1",
    "job_employment_type": "Internship",
}
PAGE = {"title": "Stage Cloud", "href": "https://www.example.com/stage-1", "body": "Docker"}


class Response:
    def __init__(self, status_code=200, body=None, headers=None):
        self.status_code = status_code
        self.body = body
        self.headers = headers or {}

    def json(self):
        return self.body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


@pytest.fixture
def store(tmp_path):
    return Store(tmp_path / "offers.db")


@pytest.fixture(autouse=True)
def internet(monkeypatch):
    """Fake sites. Each test sets the answers that it needs."""

    class Internet:
        jsearch = Response(body={"data": {"jobs": [JOB]}})
        tavily = Response(body={"results": []})
        duckduckgo = [PAGE]
        calls = []

    fake = Internet()
    fake.calls = []

    def get(url, headers, params, timeout):
        fake.calls.append(("JSearch", params["query"], params["country"]))
        fake.params = params
        return fake.jsearch

    def post(url, headers, json, timeout):
        fake.calls.append(("Tavily", json["query"]))
        return fake.tavily

    class FakeDDGS:
        def text(self, query, max_results):
            fake.calls.append(("DuckDuckGo", query))
            if isinstance(fake.duckduckgo, Exception):
                raise fake.duckduckgo
            return fake.duckduckgo

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(sources, "DDGS", FakeDDGS)
    monkeypatch.setattr(sources.time, "sleep", lambda seconds: None)
    monkeypatch.setenv("JSEARCH_API_KEY", "fake")
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    return fake


def names(fake):
    return [call[0] for call in fake.calls]


def test_searches_with_the_word_of_the_country(internet, store):
    found = sources.find_offers(FRANCE, store, print)
    assert internet.calls == [
        ("JSearch", "Cloud Engineer stage", "fr"),
        ("JSearch", "DevOps Engineer stage", "fr"),
    ]
    assert found[0].title == "DevOps Intern"
    assert found[0].location == ""
    assert found[0].employment_types == ["Internship"]


def test_searches_jobs_with_the_other_settings(internet, store):
    wanted = SearchSettings(roles=["Nurse"], countries=["Ireland"], city="Cork", remote=True)
    sources.find_offers(wanted, store, print)
    assert internet.calls == [("JSearch", "Nurse Cork", "ie")]
    assert internet.params["work_from_home"] == "true"

    internet.jsearch = Response(500)
    sources.find_offers(wanted, store, print)
    assert internet.calls[-1] == ("DuckDuckGo", "Nurse Cork Ireland job remote")


def test_uses_the_web_when_the_limit_is_reached_and_remembers_it(internet, store):
    internet.jsearch = Response(429, headers={"x-ratelimit-requests-reset": "864000"})
    found = sources.find_offers(FRANCE, store, print)
    assert names(internet) == ["JSearch", "DuckDuckGo", "DuckDuckGo"]
    assert found[0].title == "Stage Cloud"
    assert found[0].source == "example.com"
    assert found[0].country == "FR"
    left = store.paused_until("JSearch") - datetime.now(UTC)
    assert timedelta(days=9) < left <= timedelta(days=10)

    internet.calls.clear()
    sources.find_offers(FRANCE, store, print)
    assert names(internet) == ["DuckDuckGo", "DuckDuckGo"]


def test_asking_too_fast_is_not_a_reached_limit(internet, store):
    internet.jsearch = Response(429, headers={"x-ratelimit-requests-remaining": "50"})
    sources.find_offers(FRANCE, store, print)
    assert names(internet) == ["JSearch", "JSearch", "DuckDuckGo"] * 2
    assert store.paused_until("JSearch") is None


def test_a_refused_key_is_reported(internet, store):
    internet.jsearch = Response(403)
    messages = []
    sources.find_offers(FRANCE, store, messages.append)
    assert "JSearch stopped: the key is wrong" in messages[0]
    assert store.paused_until("JSearch") is None


def test_tavily_comes_before_duckduckgo(internet, store, monkeypatch):
    monkeypatch.setenv("JSEARCH_API_KEY", "")
    monkeypatch.setenv("TAVILY_API_KEY", "fake")
    page = {"title": "Stage", "url": "https://example.com/a", "content": "x", "raw_content": "full"}
    internet.tavily = Response(body={"results": [page]})
    assert sources.find_offers(FRANCE, store, print)[0].description == "full"
    assert names(internet) == ["Tavily", "Tavily"]

    internet.calls.clear()
    internet.tavily = Response(432)
    sources.find_offers(FRANCE, store, print)
    assert names(internet) == ["Tavily", "DuckDuckGo", "DuckDuckGo"]


def test_no_results_is_not_a_failure(internet, store):
    internet.jsearch = Response(500)
    internet.duckduckgo = DDGSException("No results found.")
    assert sources.find_offers(FRANCE, store, print) == []


def test_all_failed_searches_are_an_error(internet, store):
    internet.jsearch = Response(500)
    internet.duckduckgo = DDGSException("blocked")
    with pytest.raises(HunterError, match="All the searches failed"):
        sources.find_offers(FRANCE, store, print)


@pytest.mark.parametrize(
    ("title", "url"),
    [
        ("1 200+ DevOps jobs in France", "https://example.com/a"),
        ("Offres d'emploi DevOps à Paris", "https://example.com/a"),
        ("DevOps internships in Dublin", "https://example.com/a"),
        ("Stage DevOps", "https://fr.indeed.com/q-stage-devops-emplois.html"),
        ("Stage DevOps", "https://example.com/jobs?q=devops"),
        ("DevOps", "https://www.glassdoor.com/Job/devops-jobs-SRCH_KO0,6.htm"),
    ],
)
def test_recognises_pages_that_list_many_jobs(title, url):
    assert sources.is_list_page(title, url)


@pytest.mark.parametrize(
    ("title", "url"),
    [
        ("Stage DevOps (6 mois) - Example", "https://example.com/jobs/stage-devops-123"),
        ("Offre de stage : Cloud Engineer", "https://example.com/offres/45"),
        ("Offre d'emploi Tunisie : Stage Cloud à Tunis", "https://example.com/offre/cloud-1"),
        ("PFE 2027 - DevOps", "https://www.linkedin.com/jobs/view/123"),
    ],
)
def test_keeps_pages_about_one_offer(title, url):
    assert not sources.is_list_page(title, url)


def test_follows_the_links_of_a_list(internet, store, monkeypatch):
    listing = "https://example.com/jobs?q=devops"
    links = (
        ("DevOps internship at Example", "https://example.com/jobs/1"),
        ("DevOps internship, closed", "https://example.com/jobs/2"),
        ("Marketing internship", "https://example.com/jobs/3"),
        ("DevOps internship elsewhere", "https://other.example.org/jobs/4"),
        ("DevOps jobs in Paris", "https://example.com/jobs/paris"),
    )
    pages = {
        listing: Page("open", "A list", links),
        "https://example.com/jobs/1": Page("open", "You will use Docker."),
        "https://example.com/jobs/2": Page("closed"),
    }
    opened = []
    monkeypatch.setattr(sources, "open_page", lambda url: opened.append(url) or pages[url])
    internet.jsearch = Response(500)
    internet.duckduckgo = [
        {"title": "Stage DevOps", "href": listing, "body": ""},
        {"title": "Jane - DevOps", "href": "https://fr.linkedin.com/in/jane-example", "body": ""},
    ]
    wanted = FRANCE.model_copy(update={"roles": ["DevOps Engineer"]})
    (offer,) = sources.find_offers(wanted, store, print)
    assert (offer.title, offer.url) == links[0]
    assert (offer.description, offer.source) == ("You will use Docker.", "example.com")
    assert sorted(opened) == sorted(pages)
