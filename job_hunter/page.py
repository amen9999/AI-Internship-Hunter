"""Opens the page of an offer to see if it is still open."""

import ipaddress
import json
import re
from collections.abc import Iterator
from datetime import date
from typing import Literal, NamedTuple
from urllib.parse import urljoin, urlsplit

import requests
from lxml import etree, html

from job_hunter.text import fold

MAX_SIZE = 3_000_000
MAX_REDIRECTS = 6
# A shorter page is not an offer: it is an error, or it needs a real browser
MIN_TEXT = 300
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; job-hunter)"}

CLOSED = re.compile(
    r"n.accepte plus (?:de |les )?candidatures|(?:offre|annonce|poste) (?:est )?"
    r"(?:expiree?|pourvue?|cloturee?|archivee?|desactivee?)\b"
    r"|(?:offre|annonce|poste) n.est plus (?:disponible|en ligne|active|d.actualite|a pourvoir)"
    r"|no longer accepting applications"
    r"|(?:stelle|anzeige|stellenangebot) ist nicht mehr (?:verfugbar|aktiv|online)"
    r"|(?:oferta|vacante|puesto) (?:ya no esta disponible|cerrada|caducada|expirada)"
    r"|(?:offerta|annuncio) (?:non e piu disponibile|scadut[ao])"
    r"|vacature is (?:gesloten|verlopen|niet meer (?:beschikbaar|actief))|vaga encerrada"
    r"|(?:job|position|posting|vacancy|internship|role) (?:is |has )?(?:been )?"
    r"(?:no longer (?:available|active|open)|expired|closed|filled)\b"
)


class Page(NamedTuple):
    # "unknown" when the site refuses to answer a program
    state: Literal["open", "closed", "unknown"]
    text: str = ""
    # The text and address of each link
    links: tuple[tuple[str, str], ...] = ()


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
                return read_page(_parse(response, content_type), today or date.today(), url)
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


def read_page(document: html.HtmlElement, today: date, url: str = "") -> Page:
    # Many sites describe the offer for search engines, with its last day
    last_days = list(_last_days(document))
    for element in document.xpath("//script | //style | //template | //noscript"):
        element.drop_tree()
    links = tuple(
        (" ".join(link.text_content().split()), urljoin(url, link.get("href").strip()))
        for link in document.xpath("//a[@href]")
    )
    text = "\n".join(" ".join(piece.split()) for piece in document.itertext() if piece.strip())
    closed = CLOSED.search(" ".join(fold(text).split())) or (last_days and max(last_days) < today)
    if closed:
        return Page("closed", text, links)
    return Page("open", text, links) if len(text) >= MIN_TEXT else Page("unknown")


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
