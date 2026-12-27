"""Finds job offers with the JSearch API."""

import requests
from pydantic import BaseModel

from internship_hunter.config import TARGET_COUNTRIES, TARGET_ROLES, required_setting
from internship_hunter.errors import HunterError
from internship_hunter.text import fold

API_HOST = "jsearch.p.rapidapi.com"
API_URL = f"https://{API_HOST}/search-v2"

KEY_PROBLEMS = {
    401: "the key is wrong",
    403: "the key is wrong, or it is not subscribed to JSearch on RapidAPI",
    429: "the request limit of your JSearch plan is reached",
}


class Offer(BaseModel):
    title: str
    company: str = ""
    location: str = ""
    country: str = ""
    description: str = ""
    url: str = ""
    source: str = ""
    employment_types: list[str] = []

    @classmethod
    def from_jsearch(cls, job: dict) -> "Offer":
        types = job.get("job_employment_types") or [job.get("job_employment_type")]
        return cls(
            title=job.get("job_title") or "",
            company=job.get("employer_name") or "",
            location=job.get("job_location") or "",
            country=job.get("job_country") or "",
            description=job.get("job_description") or "",
            url=job.get("job_apply_link") or "",
            source=job.get("job_publisher") or "",
            employment_types=[str(name) for name in types if name],
        )


def search(query: str, country_code: str, api_key: str) -> list[Offer]:
    """Run one search. A refused key stops everything, other problems skip this search."""
    try:
        response = requests.get(
            API_URL,
            headers={"X-RapidAPI-Key": api_key, "X-RapidAPI-Host": API_HOST},
            params={"query": query, "country": country_code, "num_pages": "1"},
            timeout=60,
        )
        if response.status_code in KEY_PROBLEMS:
            raise HunterError(
                f"JSearch refused the request ({response.status_code}): "
                f"{KEY_PROBLEMS[response.status_code]}."
            )
        response.raise_for_status()
        jobs = (response.json().get("data") or {}).get("jobs") or []
    except (requests.RequestException, ValueError, AttributeError) as error:
        raise SearchFailed(str(error)) from error
    return [Offer.from_jsearch(job) for job in jobs]


class SearchFailed(Exception):
    """One search didn't work, but the next one may."""


def find_offers(countries: list[str]) -> list[Offer]:
    """Search every role in every country, and remove the duplicates."""
    api_key = required_setting("JSEARCH_API_KEY")
    offers, failures, searches = [], 0, 0
    for name in countries:
        country = TARGET_COUNTRIES[name]
        for role in TARGET_ROLES:
            searches += 1
            try:
                found = search(f"{role} {country.search_word}", country.code, api_key)
            except SearchFailed as error:
                failures += 1
                print(f"  {name}, {role}: search failed ({error})")
                continue
            print(f"  {name}, {role}: {len(found)} offers")
            offers += found
    if failures == searches:
        raise HunterError("All the searches failed, so the saved offers were not changed.")
    return remove_duplicates(offers)


def remove_duplicates(offers: list[Offer]) -> list[Offer]:
    """Keep one copy of each offer. Some sites leave out the company or the location."""
    kept = []
    # The most complete copies go first, so they are the ones that stay
    for offer in sorted(offers, key=lambda o: bool(o.company) + bool(o.location), reverse=True):
        if not any(_same_offer(offer, other) for other in kept):
            kept.append(offer)
    return kept


def _same_offer(one: Offer, other: Offer) -> bool:
    def same(a: str, b: str) -> bool:
        return not a or not b or fold(a).strip() == fold(b).strip()

    return (
        fold(one.title).strip() == fold(other.title).strip()
        and same(one.company, other.company)
        and same(one.location, other.location)
        and same(one.country, other.country)
    )
