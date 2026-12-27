from streamlit.testing.v1 import AppTest

from job_hunter import config, extra_facts, gemini, pipeline, settings
from job_hunter.cv_writer import CvAnswer, SummarySentence
from job_hunter.settings import SearchSettings


def open_dashboard():
    app = AppTest.from_file("../dashboard.py", default_timeout=30).run()
    assert not app.exception
    return app


def button(app, label):
    return next(b for b in app.button if b.label == label)


def letter(app):
    return next(area for area in app.text_area if area.label.startswith("Your letter"))


def test_nothing_is_sent_before_the_cv_is_checked(project, prompts):
    app = open_dashboard()
    assert button(app, "Find new offers").disabled
    assert "Docker" in app.text[0].value
    assert prompts == []

    next(c for c in app.checkbox if "I checked" in c.label).check().run()
    button(app, "Find new offers").click().run()
    assert not app.exception
    assert len(prompts) == 2


def test_shows_the_offers_and_saves_the_status(project, prompts):
    store = pipeline.open_store()
    profile = pipeline.update_profile(print)
    pipeline.search(settings.load(), store, print)
    pipeline.score(profile, settings.load(), store, print)

    app = open_dashboard()
    shown = " ".join(block.value for block in app.markdown)
    assert r"DevOps Intern \<script\>" in shown
    assert r"Good \*fit\*" in shown
    assert "Stage Cloud" in shown
    assert "Cloud internship" not in shown

    choice = next(s for s in app.selectbox if s.key and s.key.startswith("status-"))
    choice.select("applied").run()
    assert not app.exception
    number = int(choice.key.removeprefix("status-"))
    assert {saved.id: saved.status for saved in store.all()}[number] == "applied"
    assert choice.key not in [s.key for s in app.selectbox]


def test_explains_what_to_do_without_a_cv(project):
    (project / "cv" / "original_cv.docx").unlink()
    app = open_dashboard()
    assert "No CV found" in app.warning[0].value
    assert "No offers yet" in app.info[0].value


def test_writes_a_cv_and_a_letter_together(project, prompts):
    store = pipeline.open_store()
    profile = pipeline.update_profile(print)
    pipeline.search(settings.load(), store, print)

    app = open_dashboard()
    next(b for b in app.button if b.key and b.key.startswith("documents-")).click().run()
    shown = " ".join(block.value for block in app.markdown)
    assert "**In your CV:** Docker" in shown
    assert "Your email or phone number was not found" in shown

    button(app, "Write my CV and letter").click().run()
    assert not app.exception
    assert not app.error
    assert "I use Docker." in letter(app).value
    shown = " ".join(block.value for block in app.markdown)
    assert "Your CV: Docker" in shown
    assert "1 of 1 in the new one" in shown
    for prompt in prompts:
        assert "karoui" not in prompt.lower()

    downloads = len(app.get("download_button"))
    letter(app).set_value("I am a cloud student.").run()
    next(c for c in app.checkbox if "read every line" in c.label).check().run()
    assert not app.exception
    assert len(app.get("download_button")) == downloads + 4

    button(app, "← Back to the offers").click().run()
    assert not app.exception
    drafts = {file.name[:2]: file.read_text("utf-8") for file in (project / "generated").iterdir()}
    assert "I am a cloud student." in drafts["le"]
    assert "Docker" in drafts["cv"]
    assert all(profile.cv_id in draft for draft in drafts.values())


def test_saves_the_extra_facts(project, prompts):
    store = pipeline.open_store()
    pipeline.update_profile(print)
    pipeline.search(settings.load(), store, print)
    app = open_dashboard()
    next(b for b in app.button if b.key and b.key.startswith("documents-")).click().run()
    next(area for area in app.text_area if area.label == "Languages").set_value("English: B2")
    next(area for area in app.text_area if area.label == "Links").set_value("zoe.example.org")
    button(app, "Save my facts").click().run()
    assert not app.exception
    button(app, "Write my CV and letter").click().run()
    assert not app.exception
    sent = "".join(prompts)
    assert "English: B2" in sent
    assert "zoe.example.org" not in sent


def test_saves_the_search_and_waits_until_it_is_complete(project, prompts):
    config.SEARCH_FILE.unlink()
    app = open_dashboard()
    next(c for c in app.checkbox if "I checked" in c.label).check().run()
    assert "job title" in app.sidebar.info[0].value
    assert button(app, "Find new offers").disabled

    app.text_area(key="roles").set_value("Data Analyst\n\nStage  Manager\n").run()
    app.multiselect(key="countries").set_value(["Germany", "Spain"]).run()
    app.selectbox(key="level").select("junior").run()
    assert not app.exception
    assert not button(app, "Find new offers").disabled
    assert any("makes 4 requests" in caption.value for caption in app.caption)
    expected = SearchSettings(
        level="junior", roles=["Data Analyst", "Stage Manager"], countries=["Germany", "Spain"]
    )
    assert settings.load() == expected

    # The choices are still there when the page is opened again, also after hiding the level
    app.radio(key="kind").set_value("internship").run()
    app = open_dashboard()
    assert app.text_area(key="roles").value == "Data Analyst\nStage Manager"
    assert settings.load() == expected.model_copy(update={"kind": "internship"})
    app.radio(key="kind").set_value("job").run()
    assert settings.load() == expected


def test_explains_a_broken_settings_file(project):
    config.SEARCH_FILE.write_text('{"countries": ["Atlantis"]}', encoding="utf-8")
    assert r"unknown country\: Atlantis" in open_dashboard().error[0].value


def test_keeps_the_level_when_the_kind_changes(project):
    app = open_dashboard()
    app.radio(key="kind").set_value("job").run()
    app.selectbox(key="level").select("junior").run()
    app.radio(key="kind").set_value("internship").run()
    assert app.selectbox(key="level").disabled
    app.radio(key="kind").set_value("job").run()
    assert app.selectbox(key="level").value == "junior"
    assert settings.load().level == "junior"


def test_hides_more_words(project, prompts):
    app = open_dashboard()
    area = next(area for area in app.text_area if area.label.startswith("Other words"))
    area.set_value("Student").run()
    button(app, "Hide these words").click().run()
    assert not app.exception
    assert app.text[0].value.startswith("[NAME] - [HIDDEN]")
    pipeline.update_profile(print)
    assert "Student" not in prompts[0].split("CV CONTENT:")[1]


def test_saves_the_corrections_of_the_cv(project, prompts, monkeypatch):
    store = pipeline.open_store()
    pipeline.update_profile(print)
    pipeline.search(settings.load(), store, print)
    extra_facts.save(extra_facts.ExtraFacts(goal="Cloud internship"))
    ask = gemini.ask

    def with_summary(prompt, kind, model=None):
        answer = ask(prompt, kind, model)
        if kind is CvAnswer:
            sentence = SummarySentence(text="Student with Docker", line_ids=[0, 1])
            answer = answer.model_copy(update={"summary": [sentence]})
        return answer

    monkeypatch.setattr(gemini, "ask", with_summary)
    app = open_dashboard()
    next(b for b in app.button if b.key and b.key.startswith("documents-")).click().run()
    button(app, "Write my CV and letter").click().run()
    area = next(area for area in app.text_area if area.label == "New summary")
    assert area.value == "Student with Docker. Projects: Docker."
    area.set_value("Student with Docker and a cat").run()
    assert not app.exception
    draft = next(file for file in (project / "generated").iterdir() if file.name.startswith("cv"))
    assert "and a cat" in draft.read_text("utf-8")
