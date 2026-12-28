import pytest
from docx import Document
from docx.opc.constants import RELATIONSHIP_TYPE

from job_hunter import online
from job_hunter.errors import HunterError
from job_hunter.page import Page

README = """# Shop on AWS

[![CI](https://github.com/zoe/shop/ci.svg)](https://github.com/zoe/shop)
![Terraform](https://img.shields.io/badge/Terraform)

A **small** [shop](https://example.org) with `Terraform`: 12 AWS resources.

```bash
terraform apply
```
<img src="a.png" alt="A picture">
"""


class Answer:
    def __init__(self, data=None, text="", status=200):
        self.data, self.content, self.status_code = data, text.encode(), status

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code != 200:
            raise online.requests.HTTPError("error")


@pytest.fixture
def internet(monkeypatch):
    """A user with four repositories, and a portfolio."""

    def repository(name, **more):
        return {"name": name, "fork": False, "archived": False} | more

    pages = {
        "https://api.github.com/users/zoe": Answer({"blog": "https://zoe.example.org"}),
        "https://api.github.com/users/zoe/repos?per_page=100&sort=pushed": Answer(
            [
                repository("shop"),
                repository("copied", fork=True),
                repository("empty"),
                repository("zoe.github.io", has_pages=True),
            ]
        ),
        "https://raw.githubusercontent.com/zoe/shop/HEAD/README.md": Answer(text=README),
    }
    asked, opened = [], []

    def get(url, **options):
        asked.append(url)
        return pages.get(url, Answer(status=404))

    def open_page(url):
        opened.append(url)
        return Page("open", "I speak English, level B2")

    monkeypatch.setattr(online.requests, "get", get)
    monkeypatch.setattr(online, "open_page", open_page)
    return pages, asked, opened


def test_reads_the_projects_and_the_portfolio(internet):
    _, asked, opened = internet
    cv = "zoe@mail.example.com | github.com/zoe | linkedin.com/in/zoe"
    sources = online.read_sources(cv)
    assert [source.name for source in sources] == ["zoe.example.org", "zoe.github.io", "shop"]
    assert sorted(opened) == ["https://zoe.example.org", "https://zoe.github.io"]
    assert not any("copied" in url for url in asked)
    assert [source.about_everything for source in sources] == [True, True, False]


def test_without_links_nothing_is_opened(internet):
    _, asked, opened = internet
    assert online.read_sources("Zoé, zoe@example.com, a CV without links") == []
    assert asked == [] and opened == []


def test_explains_when_github_does_not_answer(internet):
    pages, _, _ = internet
    pages["https://api.github.com/users/zoe"] = Answer(status=403)
    with pytest.raises(HunterError, match="GitHub"):
        online.read_sources("github.com/zoe")


def test_cleans_a_readme():
    title, text = online.clean_readme(README)
    assert title == "Shop on AWS"
    assert text == "# Shop on AWS\nA small shop with Terraform: 12 AWS resources."


def test_finds_the_links_behind_words(tmp_path):
    document = Document()
    document.part.relate_to("https://github.com/zoe", RELATIONSHIP_TYPE.HYPERLINK, True)
    file = tmp_path / "cv.docx"
    document.save(file)
    assert online.links_of(file) == ["https://github.com/zoe"]


def test_reads_the_projects_of_gitlab(internet):
    pages, _, _ = internet
    site = "https://gitlab.com/api/v4/users"
    project = {"path": "shop", "path_with_namespace": "zoe/shop", "default_branch": "trunk"}
    pages[f"{site}?username=zoe"] = Answer([{"id": 7}])
    pages[f"{site}/7/projects?per_page=100&order_by=last_activity_at"] = Answer(
        [project, project | {"path": "copied", "forked_from_project": {"id": 1}}]
    )
    pages["https://gitlab.com/zoe/shop/-/raw/trunk/README.md"] = Answer(text=README)
    (source,) = online.read_sources("https://gitlab.com/zoe/")
    assert (source.name, source.url) == ("shop", "https://gitlab.com/zoe/shop")
    assert "12 AWS resources" in source.text
