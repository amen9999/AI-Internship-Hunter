"""A job offer, and how to recognise two copies of the same one."""

from pydantic import BaseModel

from internship_hunter.text import fold


class Offer(BaseModel):
    title: str
    company: str = ""
    location: str = ""
    country: str = ""
    description: str = ""
    url: str = ""
    source: str = ""
    employment_types: list[str] = []


def same_offer(one: Offer, other: Offer) -> bool:
    """Some sites leave out the company or the location, so an empty value matches any other."""

    def same(a: str, b: str) -> bool:
        return not a or not b or fold(a).strip() == fold(b).strip()

    if one.url and one.url == other.url:
        return True
    return (
        fold(one.title).strip() == fold(other.title).strip()
        and same(one.company, other.company)
        and same(one.location, other.location)
        and same(one.country, other.country)
    )


def completeness(offer: Offer) -> tuple[bool, bool, int]:
    """Used to choose between two copies of an offer: the highest one says more."""
    return bool(offer.company), bool(offer.location), len(offer.description)
