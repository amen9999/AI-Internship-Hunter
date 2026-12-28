import pytest

from job_hunter import autopilot, cli, config, documents, gemini, pipeline, settings
from job_hunter.errors import HunterError
from job_hunter.letter import LetterAnswer
from job_hunter.settings import SearchSettings


def test_prepares_only_the_best_offers_and_never_twice(project, prompts, monkeypatch):
    monkeypatch.setattr(autopilot, "MIN_SCORE", 75)
    store = pipeline.open_store()
    assert autopilot.run(settings.load(), store, print) == 1
    (saved,) = autopilot.to_answer(store)
    assert saved.assessment.score >= 75
    before = len(prompts)
    assert autopilot.run(settings.load(), store, print) == 1
    assert len(prompts) == before


def test_waiting_answers_count_in_the_limit(project, prompts):
    store = pipeline.open_store()
    pipeline.search(settings.load(), store, print)
    pipeline.score(pipeline.update_profile(print), settings.load(), store, print)
    assert autopilot.prepare(store, print, limit=1) == 1
    assert autopilot.prepare(store, print, limit=1) == 0
    assert autopilot.prepare(store, print, limit=2) == 1


def test_a_problem_with_one_offer_does_not_stop_the_others(project, prompts, monkeypatch):
    ask, letters = gemini.ask, []

    def fail_once(prompt, kind, model=None):
        if kind is LetterAnswer:
            letters.append(prompt)
            if len(letters) == 1:
                raise HunterError("busy")
        return ask(prompt, kind, model)

    monkeypatch.setattr(gemini, "ask", fail_once)
    assert autopilot.run(settings.load(), pipeline.open_store(), print) == 1


def test_a_problem_with_the_pages_does_not_stop_the_documents(project, prompts, monkeypatch):
    def fail():
        raise HunterError("GitHub didn't answer")

    monkeypatch.setattr(documents, "update_facts", fail)
    assert autopilot.run(settings.load(), pipeline.open_store(), print) == 2


def test_the_daily_run_waits_until_the_user_checked_the_cv(project, prompts, capsys, monkeypatch):
    opened = []
    monkeypatch.setattr(cli, "open_dashboard", lambda: opened.append(True))
    assert cli.main(["auto"]) == 1
    assert "check the text of your CV" in capsys.readouterr().out
    assert prompts == [] and opened == []
    pipeline.update_profile(print)
    assert cli.main(["auto"]) == 0
    assert opened == [True]
    assert "2 applications wait" in config.AUTOPILOT_LOG.read_text(encoding="utf-8")


def test_the_daily_run_searches_all_the_countries_in_a_few_days(project):
    wanted = SearchSettings(
        roles=["A", "B"], countries=["France", "Germany", "Spain", "Italy", "Belgium"]
    )
    days = [autopilot._part_of_today(wanted).countries for _ in range(2)]
    assert days == [["France", "Germany", "Spain"], ["Italy", "Belgium", "France"]]
    config.AUTOPILOT_FILE.write_text("broken")
    assert autopilot._part_of_today(wanted).countries[0] == "France"


@pytest.mark.parametrize(
    ("text", "address"),
    [
        ("Envoyez votre CV à jobs@example.com.", "jobs@example.com"),
        ("To apply, write to hr@example.org", "hr@example.org"),
        ("Apply online. Questions about your data: privacy@example.org", ""),
        ("Our office: info@example.org", ""),
        ("No address", ""),
        ("Pour votre candidature, contactez notre référent Mission Handicap : h@example.org", ""),
        ("Contact us: info@example.org to unsubscribe", ""),
        ("Envoyez votre CV. Nos bureaux : info@example.org", ""),
    ],
)
def test_finds_the_address_for_applications(text, address):
    assert autopilot.application_email(text) == address
