from job_hunter import autopilot, documents, gemini, pipeline, review, settings
from job_hunter.errors import HunterError
from job_hunter.review import Review


def test_the_evaluation_is_about_the_current_text(project, prompts):
    store = pipeline.open_store()
    autopilot.run(settings.load(), store, print)
    saved = autopilot.to_answer(store)[0]
    assert review.is_current(review.saved_review(saved), saved)
    sent = [prompt for prompt in prompts if "experienced recruiter" in prompt]
    assert len(sent) == 2
    assert not any("karoui" in prompt.lower() for prompt in sent)

    letter = documents.saved_draft(saved)
    documents.save_draft(saved, letter.model_copy(update={"text": "Zoé Karoui likes Docker"}))
    assert not review.is_current(review.saved_review(saved), saved)
    assert "Zoé" not in review.texts(saved)[1]


def test_an_offer_is_ready_without_the_evaluation(project, prompts, monkeypatch):
    ask = gemini.ask

    def fail(prompt, kind, model=None):
        if kind is Review:
            raise HunterError("busy")
        return ask(prompt, kind, model)

    monkeypatch.setattr(gemini, "ask", fail)
    store = pipeline.open_store()
    assert autopilot.run(settings.load(), store, print) == 2
    assert review.saved_review(autopilot.to_answer(store)[0]) is None


def test_the_advice_of_a_job_site_is_left_out():
    offer = "Job Description\nWe use Docker"
    assert review._offer_only(f"Recruiter tips: put Docker first\n{offer}") == offer
    assert review._offer_only(f"Paris\n{offer}") == f"Paris\n{offer}"


def test_a_strong_verdict_needs_most_of_the_skills(project, prompts, monkeypatch):
    store = pipeline.open_store()
    autopilot.run(settings.load(), store, print)
    saved = autopilot.to_answer(store)[0]
    points = ["cv_strong", "cv_weak", "letter_strong", "letter_weak", "to_check"]
    kind = Review(verdict="strong", summary="Good", **{name: [] for name in points})
    monkeypatch.setattr(gemini, "ask", lambda *args: kind)
    assert review.write_review(saved).review.verdict == "strong"

    words = [documents.Word(name, "missing") for name in ("Azure", "GCP", "Ansible")]
    monkeypatch.setattr(documents, "offer_words", lambda *args: words)
    changed = review.write_review(saved).review
    assert changed.verdict == "good"
    assert "Azure, GCP, Ansible" in changed.cv_weak[0]
