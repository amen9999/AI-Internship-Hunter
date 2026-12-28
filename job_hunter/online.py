"""Reads what the user already wrote elsewhere.

These are the GitHub and GitLab projects and the websites in the CV links, and the files that the
user adds, such as the PDF of a LinkedIn profile. LinkedIn itself refuses programs.
"""

import re
from pathlib import Path
from urllib.parse import urlsplit

import requests
from docx import Document
from pydantic import BaseModel
from pypdf import PdfReader

from job_hunter.cv_reader import read_cv
from job_hunter.errors import HunterError
from job_hunter.page import HEADERS, open_page
from job_hunter.privacy import EMAIL, LINK

MAX_REPOSITORIES = 12
MAX_TEXT = 9000
MAX_PORTFOLIOS = 5
MAX_DOCUMENT = 15000
GITHUB_USER = re.compile(r"(?<![\w.-])github\.com/([a-z\d](?:[a-z\d-]{0,38}))(?![\w-])", re.I)
GITLAB_USER = re.compile(r"(?<![\w.-])gitlab\.com/([a-z\d_][\w.-]*\w)", re.I)
# These sites refuse programs, or are not about the user
NOT_A_PORTFOLIO = re.compile(
    r"(?:^|\.)(?:github|gitlab|linkedin|twitter|x|facebook|instagram|google|shields|youtube"
    r"|medium|credly)\.(?:com|io|org)$"
)


class Source(BaseModel):
    """A page that the user wrote."""

    name: str
    url: str = ""
    # The first heading of a repository
    title: str = ""
    text: str
    # A portfolio or a profile speaks about several jobs and projects
    about_everything: bool = False


def links_of(cv: Path) -> list[str]:
    """The links behind the words of the CV, such as "GitHub"."""
    try:
        if cv.suffix.lower() == ".pdf":
            actions = [
                note.get_object().get("/A")
                for page in PdfReader(cv).pages
                for note in page.get("/Annots") or []
            ]
            return [str(a.get_object()["/URI"]) for a in actions if a and "/URI" in a.get_object()]
        relations = Document(str(cv)).part.rels.values()
        return [link.target_ref for link in relations if link.is_external]
    except Exception:
        # The text of the CV can still have the links
        return []


def read_sources(text: str) -> list[Source]:
    """`text` has the CV with its links. Only pages of the user are opened."""
    github = GITHUB_USER.search(text)
    user = github[1] if github else ""
    addresses = _websites(text)
    sources = []
    if user:
        profile = _json(f"https://api.github.com/users/{user}")
        repositories = _json(f"https://api.github.com/users/{user}/repos?per_page=100&sort=pushed")
        addresses += _websites(profile.get("blog") or "")
        site = f"{user}.github.io".lower()
        own = [r for r in repositories if not r.get("fork") and not r.get("archived")]
        for repository in own:
            name = repository["name"]
            if name.lower() == site and repository.get("has_pages"):
                addresses.append(f"https://{site}")
        own = [r for r in own if r["name"].lower() != site]
        for repository in own[:MAX_REPOSITORIES]:
            name = repository["name"]
            source = _readme(
                f"https://raw.githubusercontent.com/{user}/{name}/HEAD/README.md",
                name,
                f"https://github.com/{user}/{name}",
            )
            if source:
                # The README of the profile
                source.about_everything = name.lower() == user.lower()
                sources.append(source)
    gitlab = GITLAB_USER.search(text)
    if gitlab:
        sources += _gitlab_projects(gitlab[1])
    pages = []
    by_site: dict[str | None, str] = {}
    for address in addresses:
        by_site.setdefault(urlsplit(address).hostname, address)
    for address in by_site.values():
        page = open_page(address)
        if page.text and len(pages) < MAX_PORTFOLIOS:
            name = urlsplit(address).netloc.removeprefix("www.")
            pages.append(
                Source(name=name, url=address, text=page.text[:MAX_TEXT], about_everything=True)
            )
    return pages + sources


def _websites(text: str) -> list[str]:
    found = []
    for match in LINK.finditer(EMAIL.sub(" ", text)):
        address = match.group().rstrip(".,;)")
        address = address if address.startswith("http") else f"https://{address}"
        try:
            host = urlsplit(address).hostname or ""
        except ValueError:
            continue
        if host and not NOT_A_PORTFOLIO.search(host):
            found.append(address)
    return found


def _gitlab_projects(user: str) -> list[Source]:
    site = "https://gitlab.com/api/v4"
    found = _json(f"{site}/users?username={user}", "GitLab")
    if not found:
        return []
    projects = _json(
        f"{site}/users/{found[0]['id']}/projects?per_page=100&order_by=last_activity_at", "GitLab"
    )
    own = [p for p in projects if not p.get("forked_from_project") and not p.get("archived")]
    sources = []
    for project in own[:MAX_REPOSITORIES]:
        url = f"https://gitlab.com/{project['path_with_namespace']}"
        readme = f"{url}/-/raw/{project.get('default_branch') or 'main'}/README.md"
        source = _readme(readme, project["path"], url, "GitLab")
        if source:
            source.about_everything = project["path"].lower() == user.lower()
            sources.append(source)
    return sources


def read_documents(folder: Path) -> list[Source]:
    """The files that the user added. One that can't be read is left out."""
    sources = []
    for file in document_files(folder):
        try:
            text = read_cv(file)
        except HunterError:
            continue
        sources.append(Source(name=file.name, text=text[:MAX_DOCUMENT], about_everything=True))
    return sources


def document_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(file for file in folder.iterdir() if file.suffix.lower() in (".pdf", ".docx"))


def _json(url: str, site: str = "GitHub"):
    try:
        response = requests.get(url, headers=HEADERS, timeout=15)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as error:
        raise HunterError(f"{site} didn't answer. Try again later.") from error


def _readme(file: str, name: str, url: str, site: str = "GitHub") -> Source | None:
    try:
        response = requests.get(file, headers=HEADERS, timeout=15)
    except requests.RequestException as error:
        raise HunterError(f"{site} didn't answer. Try again later.") from error
    if response.status_code != 200:
        return None
    title, text = clean_readme(response.content.decode("utf-8", "replace"))
    if not text:
        return None
    return Source(name=name, url=url, title=title, text=text[:MAX_TEXT])


def clean_readme(text: str) -> tuple[str, str]:
    """The first heading, and the text without the code, images and HTML tags."""
    text = re.sub(r"^(```|~~~).*?^\1[^\n]*$", "", text, flags=re.MULTILINE | re.DOTALL)
    text = re.sub(r"<!--.*?-->|<[^>\n]+>", "", text, flags=re.DOTALL)
    # An image can be inside a link
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*_`]{2,3}|`", "", text)
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if re.search(r"\w", line)]
    title = next((line.lstrip("# ") for line in lines if line.startswith("#")), "")
    return title, "\n".join(lines)
