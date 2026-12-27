"""Finds job offers on the internet.

JSearch gives complete offers. When its limit is reached, web searches are used instead:
Tavily if there is a key for it, or DuckDuckGo.
"""

import re
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import requests
from ddgs import DDGS
from ddgs.exceptions import DDGSException

from internship_hunter.config import TARGET_COUNTRIES, TARGET_ROLES, optional_setting
from internship_hunter.errors import HunterError
from internship_hunter.offers import Offer
from internship_hunter.store import Store
from internship_hunter.text import fold

JSEARCH_HOST = "jsearch.p.rapidapi.com"
JSEARCH_URL = f"https://{JSEARCH_HOST}/search-v2"
TAVILY_URL = "https://api.tavily.com/search"
MAX_DESCRIPTION = 8000

Log = Callable[[str], None]


class SearchFailed(Exception):
    """One search didn't work, but the next one may."""


class SourceUnavailable(Exception):
    """This source can't be used any more in this run."""

    def __init__(self, reason: str, pause: timedelta | None = None):
        super().__init__(reason)
        self.pause = pause


def search_jsearch(role: str, country_name: str) -> list[Offer]:
    country = TARGET_COUNTRIES[country_name]
    response = _jsearch_request(f"{role} {country.search_word}", country.code)
    if response.status_code == 429 and _header_number(response, "remaining"):
        # Requests are left, so they were only sent too fast
        time.sleep(2)
        response = _jsearch_request(f"{role} {country.search_word}", country.code)
        if response.status_code == 429:
            raise SearchFailed("too many requests")
    if response.status_code == 429:
        seconds = _header_number(response, "reset") or 24 * 3600
        pause = min(max(timedelta(seconds=seconds), timedelta(hours=1)), timedelta(days=31))
        raise SourceUnavailable("the request limit of your plan is reached", pause)
    if response.status_code in (401, 403):
        raise SourceUnavailable("the key is wrong, or not subscribed to JSearch on RapidAPI")
    jobs = (_json(response).get("data") or {}).get("jobs") or []
    return [_offer_from_jsearch(job) for job in jobs]


def _jsearch_request(query: str, country_code: str) -> requests.Response:
    try:
        return requests.get(
            JSEARCH_URL,
            headers={
                "X-RapidAPI-Key": optional_setting("JSEARCH_API_KEY"),
                "X-RapidAPI-Host": JSEARCH_HOST,
            },
            params={"query": query, "country": country_code, "num_pages": "1"},
            timeout=60,
        )
    except requests.RequestException as error:
        raise SearchFailed(type(error).__name__) from error


def _header_number(response: requests.Response, name: str) -> int:
    value = response.headers.get(f"x-ratelimit-requests-{name}", "")
    return int(value) if value.isdigit() else 0


def _json(response: requests.Response) -> dict:
    try:
        response.raise_for_status()
        body = response.json()
    except (requests.RequestException, ValueError) as error:
        raise SearchFailed(f"answer {response.status_code}") from error
    if not isinstance(body, dict):
        raise SearchFailed("unexpected answer")
    return body


def _offer_from_jsearch(job: dict) -> Offer:
    types = job.get("job_employment_types") or [job.get("job_employment_type")]
    return Offer(
        title=job.get("job_title") or "",
        company=job.get("employer_name") or "",
        location=job.get("job_location") or "",
        country=job.get("job_country") or "",
        description=job.get("job_description") or "",
        url=job.get("job_apply_link") or "",
        source=job.get("job_publisher") or "",
        employment_types=[str(name) for name in types if name],
    )


def search_tavily(role: str, country_name: str) -> list[Offer]:
    try:
        response = requests.post(
            TAVILY_URL,
            headers={"Authorization": f"Bearer {optional_setting('TAVILY_API_KEY')}"},
            json={
                "query": _web_query(role, country_name),
                "max_results": 10,
                "include_raw_content": "text",
            },
            timeout=60,
        )
    except requests.RequestException as error:
        raise SearchFailed(type(error).__name__) from error
    if response.status_code in (401, 403):
        raise SourceUnavailable("the key is wrong")
    if response.status_code in (429, 432, 433):
        raise SourceUnavailable("the request limit of your plan is reached")
    pages = _json(response).get("results") or []
    return _offers_from_pages(
        country_name,
        ((p.get("title"), p.get("url"), p.get("raw_content") or p.get("content")) for p in pages),
    )


def search_duckduckgo(role: str, country_name: str) -> list[Offer]:
    try:
        pages = DDGS().text(_web_query(role, country_name), max_results=10)
    except DDGSException as error:
        if "No results" in str(error):
            return []
        raise SearchFailed(type(error).__name__) from error
    return _offers_from_pages(
        country_name, ((p.get("title"), p.get("href"), p.get("body")) for p in pages)
    )


def _web_query(role: str, country_name: str) -> str:
    return f"{role} {TARGET_COUNTRIES[country_name].search_word} {country_name}"


def _offers_from_pages(country_name: str, pages) -> list[Offer]:
    """Web searches find pages, not offers: remove the lists of jobs and the profiles of people."""
    return [
        Offer(
            title=title,
            country=TARGET_COUNTRIES[country_name].code.upper(),
            description=(text or "")[:MAX_DESCRIPTION],
            url=url,
            source=urlsplit(url).netloc.removeprefix("www."),
        )
        for title, url, text in pages
        if title and url and not is_list_page(title, url)
    ]


LIST_TITLE = re.compile(
    r"^\W*(?:top |plus de )?\d[\d., ]*\+? .*\b(?:jobs?|offres?|emplois?|stages?|internships?"
    r"|vacancies|ofertas?|offerte)\b"
    r"|\b(?:jobs|internships|stages|emplois|vacancies|empleos) (?:in|a|en|au|aux) "
    r"|\boffres (?:d.emploi|de stage)s?\b.*\b(?:a|en|au) "
    r"|\bjobs, employment\b|\bnow hiring\b|\bjob search\b"
)
LIST_URL = re.compile(
    r"/q-[^/]*(?:jobs|emplois?|stages?)[^/]*$|/jobs?/?\?|/(?:jobs?|emplois?|offres?|stages?)/?$"
    r"|/search\b|/recherche\b|[?&](?:q|query|keywords?|k)=|_srch_|srch_|/jobs/[a-z-]+-jobs"
)


def is_list_page(title: str, url: str) -> bool:
    address = urlsplit(url.lower())
    if address.netloc.endswith("linkedin.com") and address.path.startswith(("/in/", "/pub/")):
        # Not a list, but the profile of a person
        return True
    path = address.path + (f"?{address.query}" if address.query else "")
    return bool(LIST_TITLE.search(fold(title)) or LIST_URL.search(path))


def find_offers(countries: list[str], store: Store, log: Log) -> list[Offer]:
    """Search every role in every country, with the best source that still works."""
    sources = _available_sources(store, log)
    offers, failures, searches = [], 0, 0
    for country_name in countries:
        for role in TARGET_ROLES:
            searches += 1
            found = _search_once(sources, role, country_name, store, log)
            if found is None:
                failures += 1
            else:
                offers += found
    if failures == searches:
        raise HunterError("All the searches failed. Check your internet connection and your keys.")
    return offers


def _available_sources(store: Store, log: Log) -> list[tuple[str, Callable]]:
    sources = []
    if optional_setting("JSEARCH_API_KEY"):
        paused_until = store.paused_until("JSearch")
        if paused_until and paused_until > datetime.now(UTC):
            log(f"JSearch reached its limit. It is used again after {paused_until:%d %B %Y}.")
        else:
            sources.append(("JSearch", search_jsearch))
    if optional_setting("TAVILY_API_KEY"):
        sources.append(("Tavily", search_tavily))
    return [*sources, ("DuckDuckGo", search_duckduckgo)]


def _search_once(sources: list, role: str, country_name: str, store: Store, log: Log):
    """Return the offers of the first source that answers, or None if they all fail."""
    for name, search in list(sources):
        try:
            found = search(role, country_name)
        except SourceUnavailable as error:
            log(f"{name} stopped: {error}. The other search sites are used instead.")
            sources.remove((name, search))
            if error.pause:
                store.pause(name, datetime.now(UTC) + error.pause)
        except SearchFailed as error:
            log(f"{country_name}, {role}: {name} failed ({error})")
        else:
            log(f"{country_name}, {role}: {len(found)} offers from {name}")
            return found
    return None
