from streamlit.testing.v1 import AppTest

from internship_hunter import pipeline


def open_dashboard():
    app = AppTest.from_file("../dashboard.py", default_timeout=30).run()
    assert not app.exception
    return app


def button(app, label):
    return next(b for b in app.button if b.label == label)


def test_nothing_is_sent_before_the_cv_is_checked(project, prompts):
    app = open_dashboard()
    assert button(app, "Find new offers").disabled
    assert "Docker" in app.text[0].value
    assert prompts == []

    app.checkbox[0].check().run()
    button(app, "Find new offers").click().run()
    assert not app.exception
    assert len(prompts) == 2


def test_shows_the_offers_and_saves_the_status(project, prompts):
    store = pipeline.open_store()
    profile = pipeline.update_profile(print)
    pipeline.search(["France"], store, print)
    pipeline.score(profile, store, print)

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
