"""Finds job offers on the internet.

JSearch gives complete offers. When its limit is reached, web searches are used instead:
Tavily if there is a key for it, or DuckDuckGo.
"""

import re
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import requests
from ddgs import DDGS
from ddgs.exceptions import DDGSException

from job_hunter.config import optional_setting
from job_hunter.countries import COUNTRIES
from job_hunter.errors import HunterError
from job_hunter.matching import field_words, has_skill
from job_hunter.offers import Offer
from job_hunter.page import open_page
from job_hunter.settings import SearchSettings
from job_hunter.store import Store
from job_hunter.text import fold

JSEARCH_HOST = "jsearch.p.rapidapi.com"
JSEARCH_URL = f"https://{JSEARCH_HOST}/search-v2"
TAVILY_URL = "https://api.tavily.com/search"
MAX_DESCRIPTION = 8000
LISTS_PER_SEARCH = 2
OFFERS_PER_LIST = 5
MIN_LINK_TITLE, MAX_LINK_TITLE = 8, 150

Log = Callable[[str], None]


class SearchFailed(Exception):
    """One search didn't work, but the next one may."""


class SourceUnavailable(Exception):
    """This source can't be used any more in this run."""

    def __init__(self, reason: str, pause: timedelta | None = None):
        super().__init__(reason)
        self.pause = pause


def _query(role: str, country_name: str, settings: SearchSettings) -> str:
    word = COUNTRIES[country_name].internship if settings.kind == "internship" else ""
    return " ".join(filter(None, (role, word, settings.city)))


def search_jsearch(role: str, country_name: str, settings: SearchSettings) -> list[Offer]:
    # The language is left out, because JSearch then uses the language of the country
    params = {
        "query": _query(role, country_name, settings),
        "country": COUNTRIES[country_name].code,
        "num_pages": "1",
    }
    if settings.remote:
        params["work_from_home"] = "true"
    response = _jsearch_request(params)
    if response.status_code == 429 and _header_number(response, "remaining"):
        # Requests are left, so they were only sent too fast
        time.sleep(2)
        response = _jsearch_request(params)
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


def _jsearch_request(params: dict[str, str]) -> requests.Response:
    try:
        return requests.get(
            JSEARCH_URL,
            headers={
                "X-RapidAPI-Key": optional_setting("JSEARCH_API_KEY"),
                "X-RapidAPI-Host": JSEARCH_HOST,
            },
            params=params,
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


def search_tavily(role: str, country_name: str, settings: SearchSettings) -> list[Offer]:
    try:
        response = requests.post(
            TAVILY_URL,
            headers={"Authorization": f"Bearer {optional_setting('TAVILY_API_KEY')}"},
            json={
                "query": _web_query(role, country_name, settings),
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
        role,
        country_name,
        ((p.get("title"), p.get("url"), p.get("raw_content") or p.get("content")) for p in pages),
    )


def search_duckduckgo(role: str, country_name: str, settings: SearchSettings) -> list[Offer]:
    try:
        pages = DDGS().text(_web_query(role, country_name, settings), max_results=10)
    except DDGSException as error:
        if "No results" in str(error):
            return []
        raise SearchFailed(type(error).__name__) from error
    return _offers_from_pages(
        role, country_name, ((p.get("title"), p.get("href"), p.get("body")) for p in pages)
    )


def _web_query(role: str, country_name: str, settings: SearchSettings) -> str:
    words = [_query(role, country_name, settings), country_name]
    if settings.kind == "job":
        words.append("job")
    if settings.remote:
        words.append("remote")
    return " ".join(words)


def _offers_from_pages(role: str, country_name: str, pages) -> list[Offer]:
    """Web searches find pages, not offers. In a page that lists many jobs, follow the links."""
    country = COUNTRIES[country_name].code.upper()
    offers, lists = [], []
    for title, url, text in pages:
        if not title or not url or _is_profile(url):
            continue
        if is_list_page(title, url):
            lists.append(url)
        else:
            offers.append(_offer_from_page(title, url, text or "", country))
    return offers + _offers_from_lists(role, country, lists[:LISTS_PER_SEARCH])


def _offer_from_page(title: str, url: str, text: str, country: str) -> Offer:
    return Offer(
        title=title,
        country=country,
        description=text[:MAX_DESCRIPTION],
        url=url,
        source=_site(url),
    )


def _offers_from_lists(role: str, country: str, lists: list[str]) -> list[Offer]:
    """Open the offers of a list. A site that refuses is left alone."""
    if not lists:
        return []
    with ThreadPoolExecutor(max_workers=8) as pool:
        found: dict[str, str] = {}
        for url, page in zip(lists, pool.map(open_page, lists), strict=True):
            links = [
                (title, link)
                for title, link in page.links
                if _is_offer_link(link, title, url) and _has_field(role, title)
            ]
            found |= {link: title for title, link in links[:OFFERS_PER_LIST]}
        pages = pool.map(open_page, found)
        return [
            _offer_from_page(title, link, page.text, country)
            for (link, title), page in zip(found.items(), pages, strict=True)
            if page.state == "open"
        ]


def _is_offer_link(link: str, title: str, list_url: str) -> bool:
    return (
        _site(link) == _site(list_url)
        and link.split("#")[0] != list_url.split("#")[0]
        and MIN_LINK_TITLE <= len(title) <= MAX_LINK_TITLE
        and not is_list_page(title, link)
    )


def _has_field(role: str, title: str) -> bool:
    return any(has_skill(word, title) for word in field_words([role]))


def _site(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


def _is_profile(url: str) -> bool:
    address = urlsplit(url.lower())
    return address.netloc.endswith("linkedin.com") and address.path.startswith(("/in/", "/pub/"))


LIST_TITLE = re.compile(
    r"^\W*(?:top |plus de )?\d[\d., ]*\+? .*\b(?:jobs?|offres?|emplois?|stages?|internships?"
    r"|vacancies|ofertas?|offerte|vagas|vacatures|stellenangebote)\b"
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
    path = address.path + (f"?{address.query}" if address.query else "")
    return bool(LIST_TITLE.search(fold(title)) or LIST_URL.search(path))


def find_offers(settings: SearchSettings, store: Store, log: Log) -> list[Offer]:
    """Search every role in every country, with the best source that still works."""
    sources = _available_sources(store, log)
    offers, failures, searches = [], 0, 0
    for country_name in settings.countries:
        for role in settings.roles:
            searches += 1
            found = _search_once(sources, role, country_name, settings, store, log)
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


def _search_once(
    sources: list, role: str, country_name: str, settings: SearchSettings, store: Store, log: Log
) -> list[Offer] | None:
    """Return the offers of the first source that answers, or None if they all fail."""
    for name, search in list(sources):
        try:
            found = search(role, country_name, settings)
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
