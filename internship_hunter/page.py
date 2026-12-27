"""Opens the page of an offer to see if students can still apply."""

import ipaddress
import json
import re
from collections.abc import Iterator
from datetime import date
from typing import Literal, NamedTuple
from urllib.parse import urljoin, urlsplit

import requests
from lxml import etree, html

from internship_hunter.text import fold

MAX_SIZE = 3_000_000
MAX_REDIRECTS = 6
# A shorter page is not an offer: it is an error, or it needs a real browser
MIN_TEXT = 300
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; internship-hunter)"}

CLOSED = re.compile(
    r"n.accepte plus (?:de |les )?candidatures|(?:offre|annonce|poste) (?:est )?"
    r"(?:expiree?|pourvue?|cloturee?|archivee?|desactivee?)\b"
    r"|(?:offre|annonce|poste) n.est plus (?:disponible|en ligne|active|d.actualite|a pourvoir)"
    r"|no longer accepting applications"
    r"|(?:job|position|posting|vacancy|internship|role) (?:is |has )?(?:been )?"
    r"(?:no longer (?:available|active|open)|expired|closed|filled)\b"
)


class Page(NamedTuple):
    # "unknown" when the site refuses to answer a program
    state: Literal["open", "closed", "unknown"]
    text: str = ""


def open_page(url: str, today: date | None = None) -> Page:
    try:
        for _ in range(MAX_REDIRECTS):
            # Every address of a redirect is checked too
            if not _is_public_address(url):
                return Page("unknown")
            with requests.get(
                url, headers=HEADERS, timeout=15, stream=True, allow_redirects=False
            ) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                if response.status_code in (404, 410):
                    return Page("closed")
                content_type = response.headers.get("content-type", "")
                if response.status_code != 200 or "html" not in content_type:
                    return Page("unknown")
                return read_page(_parse(response, content_type), today or date.today())
    except (requests.RequestException, etree.LxmlError, ValueError, LookupError):
        pass
    return Page("unknown")


def _parse(response: requests.Response, content_type: str) -> html.HtmlElement:
    content = b""
    for piece in response.iter_content(65536):
        content += piece
        if len(content) > MAX_SIZE:
            break
    charset = re.search(r"charset=[\"']?([\w-]+)", content_type)
    parser = html.HTMLParser(encoding=charset[1] if charset else None)
    return html.document_fromstring(content, parser=parser)


def read_page(document: html.HtmlElement, today: date) -> Page:
    # Many sites describe the offer for search engines, with its last day
    last_days = list(_last_days(document))
    for element in document.xpath("//script | //style | //template | //noscript"):
        element.drop_tree()
    text = "\n".join(" ".join(piece.split()) for piece in document.itertext() if piece.strip())
    closed = CLOSED.search(" ".join(fold(text).split())) or (last_days and max(last_days) < today)
    if closed:
        return Page("closed", text)
    return Page("open", text) if len(text) >= MIN_TEXT else Page("unknown")


def _last_days(document: html.HtmlElement) -> Iterator[date]:
    for script in document.xpath('//script[@type="application/ld+json"]'):
        try:
            data = json.loads(script.text or "")
        except ValueError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                try:
                    yield date.fromisoformat(str(item.get("validThrough"))[:10])
                except ValueError:
                    continue


def _is_public_address(url: str) -> bool:
    """The addresses come from the internet, so they must not lead to this network."""
    address = urlsplit(url)
    host = address.hostname or ""
    if address.scheme not in ("http", "https") or "." not in host:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return not host.endswith((".local", ".localhost", ".internal"))
