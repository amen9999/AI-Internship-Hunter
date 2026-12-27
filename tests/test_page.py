from datetime import date

import pytest
import requests
from lxml import html

from job_hunter.page import open_page, read_page

DAY = date(2026, 12, 1)
LONG_TEXT = "Stage à Paris. " * 30


def state(body):
    return read_page(html.fromstring(f"<html><body>{body}</body></html>"), DAY).state


@pytest.mark.parametrize(
    "body",
    [
        "<p>Cette offre n\u2019accepte plus de candidatures</p>",
        "<p>No longer accepting applications</p>",
        "<p>This job has <b>expired</b>.</p>",
        "<p>L'offre n'est plus disponible</p>",
        "<p>The position has been filled</p>",
        "<p>Diese Stelle ist nicht mehr verfügbar.</p>",
        "<p>Oferta cerrada</p>",
        '<script type="application/ld+json">'
        '{"@type": "JobPosting", "validThrough": "2026-11-30T23:59"}</script><p>Stage</p>',
    ],
)
def test_finds_closed_offers(body):
    assert state(body) == "closed"


@pytest.mark.parametrize(
    "body",
    [
        "<p>Stage DevOps</p><script>var text = 'This job has expired'</script>",
        '<script type="application/ld+json">[{"@type": "JobPosting", '
        '"validThrough": "2027-01-31"}]</script><p>Stage</p>',
        '<script type="application/ld+json">not json</script><p>Stage</p>',
        "<p>We closed a funding round. Poste ouvert aux étudiants.</p>",
    ],
)
def test_keeps_open_offers(body):
    assert state(body + f"<p>{LONG_TEXT}</p>") == "open"


def test_a_page_without_an_offer_proves_nothing():
    assert state("<h1>System Maintenance</h1><p>Please try again later.</p>") == "unknown"


class Response:
    headers = {"content-type": "text/html; charset=utf-8"}

    def __init__(self, status_code, location=None):
        self.status_code = status_code
        self.is_redirect = location is not None
        if location:
            self.headers = {"location": location}

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def iter_content(self, size):
        yield f"<p>{LONG_TEXT}</p>".encode()


@pytest.mark.parametrize(
    ("status", "expected"), [(200, "open"), (404, "closed"), (410, "closed"), (403, "unknown")]
)
def test_reads_the_answer_of_the_site(monkeypatch, status, expected):
    monkeypatch.setattr(requests, "get", lambda url, **options: Response(status))
    page = open_page("https://example.com/1", DAY)
    assert page.state == expected
    assert page.text == (LONG_TEXT.strip() if expected == "open" else "")


def test_follows_redirects_but_not_to_a_private_address(monkeypatch):
    opened = []

    def get(url, **options):
        opened.append(url)
        next_page = {"https://a.com/1": "/2", "https://b.com/1": "http://127.0.0.1/"}.get(url)
        return Response(302 if next_page else 200, next_page)

    monkeypatch.setattr(requests, "get", get)
    assert open_page("https://a.com/1", DAY).state == "open"
    assert open_page("https://b.com/1", DAY).state == "unknown"
    assert opened == ["https://a.com/1", "https://a.com/2", "https://b.com/1"]


@pytest.mark.parametrize(
    "url",
    ["", "file:///etc/passwd", "http://localhost/", "http://192.168.1.1/", "http://box.local/"],
)
def test_never_opens_a_private_address(monkeypatch, url):
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("opened"))
    assert open_page(url).state == "unknown"


def test_reads_the_links():
    body = '<a href="/jobs/1"> Stage  <b>DevOps</b></a><a>No address</a>'
    page = read_page(html.fromstring(f"<p>{body}{LONG_TEXT}</p>"), DAY, "https://example.com/list")
    assert page.links == (("Stage DevOps", "https://example.com/jobs/1"),)
