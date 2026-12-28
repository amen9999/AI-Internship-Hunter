"""The main screens of the dashboard: one question for each offer, then how to send it."""

import re
from pathlib import Path
from urllib.parse import quote

import streamlit as st

from job_hunter import autopilot, config, design, documents, extra_facts, review
from job_hunter.errors import HunterError
from job_hunter.extra_facts import FoundFact
from job_hunter.online import document_files
from job_hunter.store import SavedOffer, Store


def plain(text: str) -> str:
    """Offers come from the internet: show their text as it is, never as Markdown or HTML."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!~$:<>|&])", r"\\\1", " ".join(text.split()))


def forget(start: str) -> None:
    """Remove the old text of the fields when a new version is written."""
    for key in list(st.session_state):
        if str(key).startswith(start):
            del st.session_state[key]


def scroll_to_top(page: str) -> None:
    """Streamlit keeps the position after a click, so the next offer would open at its end."""
    if st.session_state.get("shown_page") == page:
        return
    st.session_state["shown_page"] = page
    st.html(
        # The name of the page makes the browser run it again
        f"<script>/* {re.sub(r'[^a-z0-9-]', '', page)} */"
        "document.querySelector('[data-testid=\"stMain\"]')?.scrollTo(0, 0);</script>",
        unsafe_allow_javascript=True,
    )


def show_question(waiting: list[SavedOffer], store: Store) -> None:
    """One offer at a time, with its CV and letter ready."""
    if not waiting:
        st.info(
            "No application waits for your answer. Click Find new offers: the app searches, then "
            f"writes the CV and the letter for the {autopilot.MAX_PREPARED} best offers."
        )
        return
    skipped = st.session_state.setdefault("skipped", [])
    if all(saved.id in skipped for saved in waiting):
        skipped.clear()
    saved = next(saved for saved in waiting if saved.id not in skipped)
    cv, letter = documents.saved_cv(saved), documents.saved_draft(saved)

    scroll_to_top(f"question-{saved.id}")
    show_summary(saved)
    refused = [block for block in cv.cv.blocks if block.refused]
    if refused or letter.letter.left_out:
        st.warning("Some new lines were not proven by your CV. Look at them with Correct.")
    left, right = st.columns(2)
    with left.container(border=True, height=360):
        show_cv_text(cv)
    with right.container(border=True, height=360):
        for paragraph in letter.text.split("\n\n"):
            st.markdown(plain(paragraph))

    left, right = st.columns(2)
    with left.container(border=True):
        show_ats(saved, cv)
    with right.container(border=True):
        show_review(saved)

    name = " · ".join(plain(part) for part in (saved.offer.title, saved.offer.company) if part)
    st.markdown(
        f"**Do you want to apply?** {name}  \n"
        "Yes means that you read both, and that all of it is true."
    )
    yes, no, later, correct = st.columns(4)
    yes.button(
        "Yes, apply",
        key=f"yes-{saved.id}",
        type="primary",
        width="stretch",
        on_click=_say_yes,
        args=(store, saved.id),
    )
    no.button(
        "No",
        key=f"no-{saved.id}",
        width="stretch",
        on_click=store.set_status,
        args=(saved.id, "ignored"),
    )
    later.button(
        "Later",
        key=f"later-{saved.id}",
        width="stretch",
        on_click=skipped.append,
        args=(saved.id,),
    )
    correct.button(
        "Correct",
        key=f"correct-{saved.id}",
        width="stretch",
        on_click=st.session_state.update,
        args=({"documents_for": saved.id},),
    )


def show_ats(saved: SavedOffer, cv: documents.CvDraft) -> None:
    """What the software of a recruiter finds in the new CV."""
    st.markdown("**ATS check of the new CV**")
    words = documents.offer_words(saved, documents.cv_text(cv.cv))
    same = [word.name for word in words if word.state == "same"]
    if words:
        st.write(f"{len(same)} of {len(words)} skills of the offer are in the CV.")
    if same:
        st.markdown(f"✅ {plain(', '.join(same))}")
    for word in words:
        if word.state == "other name":
            st.markdown(f"⚠️ {plain(word.name)}: the CV says {plain(word.in_cv)}")
    missing = [word.name for word in words if word.state == "missing"]
    if missing:
        st.markdown(f"❌ Missing: {plain(', '.join(missing))}")
    with st.spinner("Reading the file…"):
        problems = [check.text for check in documents.reading_problems(cv.cv)]
    for text in problems:
        st.markdown(f"⚠️ {plain(text)}")
    if not problems:
        st.markdown("✅ A program can read the file.")


VERDICTS = {"strong": "🟢 Strong", "good": "🟡 Good, with weak points", "weak": "🔴 Weak"}


def show_review(saved: SavedOffer) -> None:
    st.markdown("**Evaluation by Gemini**")
    found = review.saved_review(saved)
    current = found is not None and review.is_current(found, saved)
    if not current:
        st.write("You changed the text after the evaluation." if found else "Not evaluated yet.")
        if st.button("Evaluate", key=f"review-{saved.id}"):
            try:
                with st.spinner("Gemini is reading both..."):
                    review.write_review(saved)
            except HunterError as error:
                st.error(plain(str(error)))
            else:
                st.rerun()
    if not current:
        return
    opinion = found.review
    st.markdown(f"{VERDICTS[opinion.verdict]}: {plain(opinion.summary)}")
    first = [*opinion.cv_weak[:1], *opinion.letter_weak[:1]]
    st.markdown("\n".join(f"- ⚠️ {plain(text)}" for text in first))
    if opinion.to_check:
        lines = [f"- {plain(text)}" for text in opinion.to_check]
        st.markdown("*Check before you send*\n" + "\n".join(lines))
    with st.expander("All strong and weak points"):
        for title, strong, weak in (
            ("CV", opinion.cv_strong, opinion.cv_weak),
            ("Letter", opinion.letter_strong, opinion.letter_weak),
        ):
            lines = [f"- ✅ {plain(text)}" for text in strong]
            lines += [f"- ⚠️ {plain(text)}" for text in weak]
            st.markdown(f"*{title}*\n" + "\n".join(lines))
    st.caption(
        "This is the opinion of an AI. It can be wrong, and another run can say more or less."
    )


def _say_yes(store: Store, number: int) -> None:
    store.set_status(number, "interested")
    st.session_state.update({"view": "send", "sending": number})


def show_summary(saved: SavedOffer) -> None:
    offer, assessment = saved.offer, saved.assessment
    st.subheader(plain(offer.title))
    place = " · ".join(
        plain(part) for part in (offer.company, offer.location or offer.country) if part
    )
    st.caption(place)
    if assessment:
        dates = [f"**Score: {assessment.score}**"]
        if assessment.deadline:
            dates.append(f"apply before {assessment.deadline:%d %B %Y}")
        if assessment.start:
            dates.append(f"starts {assessment.start}")
        st.markdown(" · ".join(dates))
        st.write(plain(assessment.reason))
    if saved.page == "unknown":
        st.caption("The site blocked the check, so this offer may be closed.")
    show_link(saved, "Read the offer")


def show_link(saved: SavedOffer, label: str, main: bool = False) -> None:
    if saved.offer.url.lower().startswith(("https://", "http://")):
        st.link_button(label, saved.offer.url, type="primary" if main else "secondary")


def show_cv_text(draft: documents.CvDraft) -> None:
    lines = []
    for block in draft.cv.blocks:
        text = plain(block.text)
        if not text:
            continue
        if block.kind == "section":
            lines.append(f"\n**{text.upper()}**\n")
        elif block.kind == "skills":
            lines.append(f"- *{plain(block.label)}:* {text}" if block.label else f"- {text}")
        elif block.kind == "entry":
            lines.append(f"\n**{text}** {plain(block.dates)}\n")
        elif block.kind == "headline":
            lines.append(f"**{text}**\n")
        else:
            lines.append(f"- {text}" if block.kind == "point" else f"{text}\n")
    st.markdown("\n".join(lines))


def show_sending(waiting: list[SavedOffer], store: Store) -> None:
    """After a yes: the files, the page or the email, then "I sent it"."""
    if not waiting:
        st.info("Nothing to send. The offers with a yes come here.")
        return
    ids = [saved.id for saved in waiting]
    chosen = st.session_state.get("sending")
    titles = {saved.id: f"{saved.offer.title} {saved.offer.company}".strip() for saved in waiting}
    number = st.selectbox(
        "Application",
        ids,
        index=ids.index(chosen) if chosen in ids else 0,
        format_func=titles.get,
        key=f"sending-choice-{chosen}",
    )
    saved = next(saved for saved in waiting if saved.id == number)
    scroll_to_top(f"send-{saved.id}")
    cv, letter = documents.saved_cv(saved), documents.saved_draft(saved)
    st.subheader(plain(saved.offer.title))

    st.markdown("**1. Download your files**")
    if cv or letter:
        show_files(cv, letter)
    else:
        st.button(
            "Write the CV and the letter",
            on_click=st.session_state.update,
            args=({"documents_for": saved.id},),
        )
    st.markdown("**2. Send your application**")
    address = autopilot.application_email(saved.offer.description)
    if address:
        st.write(f"The offer gives this address: {plain(address)}. Check it in the offer.")
        french = bool(cv) and cv.cv.language == "fr"
        st.link_button("Write the email", _email(address, saved, french), type="primary")
        st.caption("It opens your own email program. Add the two files, then send it.")
    show_link(saved, "Open the application page", main=not address)
    with st.expander("Answers to copy into the form", expanded=not address):
        for label, answer in documents.usual_answers():
            st.caption(label)
            st.code(answer, language=None, wrap_lines=True)
        if letter:
            st.caption("Letter")
            name = config.required_setting("CANDIDATE_NAME")
            st.code(f"{letter.text}\n{name}", language=None, wrap_lines=True)

    st.markdown("**3. Tell the app**")
    sent, back = st.columns(2)
    sent.button(
        "I sent it",
        key=f"sent-{saved.id}",
        type="primary",
        on_click=store.set_status,
        args=(saved.id, "applied"),
    )
    back.button(
        "I changed my mind",
        key=f"back-{saved.id}",
        on_click=store.set_status,
        args=(saved.id, "ignored"),
    )


def _email(address: str, saved: SavedOffer, french: bool) -> str:
    name = config.required_setting("CANDIDATE_NAME")
    if french:
        subject = f"Candidature : {saved.offer.title} - {name}"
        body = (
            "Madame, Monsieur,\n\nVeuillez trouver ci-joint mon CV et ma lettre de motivation "
            f"pour l'offre « {saved.offer.title} ».\n\nCordialement,\n{name}"
        )
    else:
        subject = f"Application: {saved.offer.title} - {name}"
        body = (
            "Dear hiring team,\n\nPlease find attached my CV and cover letter for the "
            f"“{saved.offer.title}” position.\n\nKind regards,\n{name}"
        )
    return f"mailto:{quote(address, safe='@')}?subject={quote(subject)}&body={quote(body)}"


def show_files(cv: documents.CvDraft | None, letter: documents.Draft | None) -> None:
    name = config.required_setting("CANDIDATE_NAME")
    language = cv.cv.language if cv else "en"
    show_design()
    ready = {}
    if cv:
        ready[f"CV {name}"] = ("CV", documents.cv_files(cv.cv))
    if letter:
        title = f"{'Lettre' if language == 'fr' else 'Letter'} {name}"
        ready[title] = ("letter", documents.letter_files(letter.text, letter.letter.job_title))
    for file_name, (what, files) in ready.items():
        left, right = st.columns(2)
        if "pdf" in files:
            left.download_button(f"Download the {what} as PDF", files["pdf"], f"{file_name}.pdf")
        else:
            left.caption("Some characters only work in the Word file.")
        right.download_button(f"Download the {what} as Word", files["docx"], f"{file_name}.docx")


DESIGNS = {"simple": "Simple", "modern": "Modern", "classic": "Classic"}
COLORS = {"blue": "Blue", "green": "Green", "red": "Red", "black": "Black"}


def show_design() -> None:
    """The choice stays for the next applications."""
    saved = design.load()
    left, right = st.columns(2)
    style = left.selectbox(
        "Design",
        list(DESIGNS),
        list(DESIGNS).index(saved.style),
        format_func=DESIGNS.get,
        key="design-style",
    )
    color = right.selectbox(
        "Color",
        list(COLORS),
        list(COLORS).index(saved.color),
        format_func=COLORS.get,
        key="design-color",
    )
    chosen = design.Design(style=style, color=color)
    if chosen != saved:
        design.save(chosen)


KINDS = {
    "goal": "What you look for",
    "language": "Languages",
    "certificate": "Certificates",
    "link": "Links",
}


def show_facts() -> None:
    """The facts that the app found. The user only removes or corrects them."""
    saved = extra_facts.load()
    count = sum(fact.used for fact in saved.facts)
    with st.expander(
        f"Facts found in your pages and files ({count} used)",
        # It stays open when a file is chosen
        key="facts-open",
        on_change="rerun",
    ):
        st.caption(
            "The app reads the links of your CV once a day, and the next CV uses the ticked lines. "
            "Untick a line to leave it out, or correct it."
        )
        sure = [n for n, fact in enumerate(saved.facts) if not fact.question]
        unsure = [n for n, fact in enumerate(saved.facts) if fact.question]
        changed = _show_group(saved.facts, sure)
        if unsure:
            st.markdown("**Not sure: tick only what is true**")
            changed |= _show_group(saved.facts, unsure)
        if changed:
            facts = [changed.get(n, fact) for n, fact in enumerate(saved.facts)]
            extra_facts.save(saved.model_copy(update={"facts": facts}))
        note = st.text_area(
            "Anything missing? Write it in your own words, or paste a link",
            saved.note,
            key="facts-note",
            placeholder="I speak German a little. My website is example.org",
        )
        files = st.file_uploader(
            "Add files about you, such as your LinkedIn profile",
            type=["pdf", "docx"],
            accept_multiple_files=True,
            # Another key gives an empty field after the files are saved
            key=f"facts-files-{st.session_state.get('files-round', 0)}",
            help="The app can't read LinkedIn itself. On your profile, choose Save to PDF, and add "
            "the file here. Your personal details are removed before Gemini reads it.",
        )
        for file in document_files(config.DOCUMENTS_FOLDER):
            name, remove = st.columns([5, 1])
            name.write(plain(file.name))
            remove.button(
                "Remove", key=f"remove-{file.name}", on_click=_remove_file, args=(file.name,)
            )
        if st.button("Look again"):
            _save_files(files)
            extra_facts.save(extra_facts.load().model_copy(update={"note": note}))
            try:
                with st.spinner("Reading your pages and files..."):
                    documents.update_facts(force=True)
            except HunterError as error:
                st.error(plain(str(error)))
            else:
                forget("fact-")
                st.rerun()


def _save_files(files: list) -> None:
    if not files:
        return
    config.DOCUMENTS_FOLDER.mkdir(parents=True, exist_ok=True)
    for file in files:
        # Only the name, so that a file can't be saved in another folder
        (config.DOCUMENTS_FOLDER / Path(file.name).name).write_bytes(file.getvalue())
    st.session_state["files-round"] = st.session_state.get("files-round", 0) + 1


def _remove_file(name: str) -> None:
    """The facts of this file go away with it."""
    (config.DOCUMENTS_FOLDER / name).unlink(missing_ok=True)
    saved = extra_facts.load()
    facts = [fact for fact in saved.facts if fact.source != name]
    extra_facts.save(saved.model_copy(update={"facts": facts}))
    forget("fact-")


def _show_group(facts: list[FoundFact], numbers: list[int]) -> dict[int, FoundFact]:
    changed, title = {}, None
    for number in sorted(numbers, key=lambda n: (list(KINDS) + ["entry"]).index(facts[n].kind)):
        fact = facts[number]
        name = KINDS.get(fact.kind) or fact.entry
        if name != title:
            title = name
            st.markdown(f"**{plain(name)}**")
        tick, field = st.columns([1, 14])
        used = tick.checkbox(
            f"Use: {fact.text}", fact.used, key=f"fact-{number}", label_visibility="collapsed"
        )
        text = field.text_input(
            fact.text, fact.text, key=f"fact-text-{number}", label_visibility="collapsed"
        )
        proof = f"{fact.source}: “{fact.quote}”" if fact.quote else fact.source
        field.caption(plain(f"{fact.question} {proof}".strip()))
        if used != fact.used or text != fact.text:
            changed[number] = fact.model_copy(
                update={"used": used, "text": text, "decided": fact.decided or used != fact.used}
            )
    return changed
