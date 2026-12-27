from job_hunter import cli, config, gemini, pipeline
from job_hunter.errors import HunterError
from job_hunter.page import Page


def titles(offers):
    return {saved.offer.title for saved in offers}


def test_the_whole_program(project, prompts):
    assert cli.main(["--countries", "France"]) == 0
    offers = pipeline.open_store().all()
    assert titles(offers) == {"DevOps Intern <script>", "Cloud internship", "Stage Cloud"}
    assert all(saved.assessment for saved in offers)
    # The deadline of "Cloud internship" has passed
    assert titles(pipeline.visible(offers)) == {"DevOps Intern <script>", "Stage Cloud"}

    assert len(prompts) == 2
    assert "Docker" in prompts[0]
    for prompt in prompts:
        assert "karoui" not in prompt.lower()
        assert "12 34 56" not in prompt


def test_closed_offers_are_not_sent_to_gemini(project, prompts, monkeypatch):
    def open_page(url):
        return Page("closed" if "example.com" in url else "unknown")

    monkeypatch.setattr(pipeline, "open_page", open_page)
    cli.main(["--countries", "France"])
    assert "Stage Cloud" not in prompts[1]
    offers = pipeline.open_store().all()
    assert [saved.page for saved in offers if saved.offer.title == "Stage Cloud"] == ["closed"]
    assert titles(pipeline.visible(offers)) == {"DevOps Intern <script>"}


def test_a_short_description_is_replaced_with_the_page(project, prompts):
    cli.main(["--countries", "France"])
    lengths = {
        saved.offer.title: len(saved.offer.description) for saved in pipeline.open_store().all()
    }
    assert lengths["Stage Cloud"] == 1400


def test_a_second_run_asks_gemini_nothing(project, prompts):
    cli.main(["--countries", "France"])
    cli.main(["--countries", "France"])
    assert len(prompts) == 2


def test_offers_are_scored_again_when_the_cv_changes(project, prompts, monkeypatch):
    cli.main(["--countries", "France"])
    monkeypatch.setattr(pipeline, "read_cv", lambda file: "Zoé Karoui\nKubernetes")
    cli.main(["match"])
    assert len(prompts) == 4


def test_privacy_sends_nothing(project, prompts):
    assert cli.main(["privacy"]) == 0
    assert prompts == []
    text = config.ANONYMIZED_CV_FILE.read_text(encoding="utf-8")
    assert text == "[NAME] - Student\n[CONTACT LINE]\nDocker"


def test_offers_are_scored_later_when_gemini_fails(project, prompts, monkeypatch, capsys):
    cli.main(["profile"])
    cli.main(["search", "--countries", "France"])
    working = gemini.ask

    def fail(prompt, answer_type):
        raise HunterError("busy")

    monkeypatch.setattr(gemini, "ask", fail)
    assert cli.main(["match"]) == 0
    assert "Gemini stopped" in capsys.readouterr().out
    assert not any(saved.assessment for saved in pipeline.open_store().all())

    monkeypatch.setattr(gemini, "ask", working)
    cli.main(["match"])
    assert all(saved.assessment for saved in pipeline.open_store().all())


def test_explains_what_is_missing(project, monkeypatch, capsys):
    monkeypatch.delenv("CANDIDATE_NAME")
    assert cli.main([]) == 1
    assert "CANDIDATE_NAME is missing" in capsys.readouterr().out


def test_offers_are_scored_again_when_the_search_changes(project, prompts):
    cli.main([])
    cli.main(["match", "--countries", "Spain"])
    assert len(prompts) == 2
    cli.main(["match", "--roles", "Data Analyst"])
    assert len(prompts) == 3
    assert "- jobs: Data Analyst" in prompts[2]


def test_an_incomplete_search_sends_nothing(project, prompts, capsys):
    config.SEARCH_FILE.unlink()
    assert cli.main([]) == 1
    assert "Add at least one job title" in capsys.readouterr().out
    assert cli.main(["--roles", "Nurse", "--kind", "job"]) == 1
    assert "at least one country" in capsys.readouterr().out
    assert prompts == []
