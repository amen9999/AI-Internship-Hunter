"""The dashboard. Start it with: streamlit run dashboard.py"""

import re
from datetime import date

import streamlit as st

from job_hunter import ats, config, documents, pipeline, settings
from job_hunter.countries import COUNTRIES
from job_hunter.cv_reader import FILE_NAME, find_cv, read_cv
from job_hunter.errors import HunterError
from job_hunter.matching import matched_skills
from job_hunter.settings import KINDS, LEVELS, SearchSettings
from job_hunter.store import STATUSES, SavedOffer, Store

PAGE_SIZE = 25


def plain(text: str) -> str:
    """Offers come from the internet: show their text as it is, never as Markdown or HTML."""
    return re.sub(r"([\\`*_{}\[\]()#+\-.!~$:<>|&])", r"\\\1", " ".join(text.split()))


def show_cv() -> bool:
    """The CV section of the sidebar. Return True when the CV is ready to be sent."""
    st.header("Your CV")
    upload = st.file_uploader("Add or replace your CV", type=["pdf", "docx"])
    if upload and st.button("Save this CV"):
        config.CV_FOLDER.mkdir(exist_ok=True)
        for suffix in ("pdf", "docx"):
            (config.CV_FOLDER / f"{FILE_NAME}.{suffix}").unlink(missing_ok=True)
        suffix = upload.name.rsplit(".", 1)[-1].lower()
        (config.CV_FOLDER / f"{FILE_NAME}.{suffix}").write_bytes(upload.getvalue())
    try:
        result = pipeline.prepare_cv()
    except HunterError as error:
        st.warning(plain(str(error)))
        return False

    if not result.removed["names"]:
        st.warning("Your name was not found in the CV. Check CANDIDATE_NAME in .env.")
    with st.expander("See what Gemini will read"):
        st.text(result.text)
        words = st.text_area(
            "Other words to hide, one per line",
            pipeline.hidden_words(),
            placeholder="My University\nMy City",
            help="Such as your school or a company. Letters leave out the lines with them.",
        )
        if st.button("Hide these words"):
            pipeline.save_hidden_words(words)
            st.rerun()
    saved = pipeline.saved_profile()
    if saved and saved.cv_id == pipeline.cv_id(result.text):
        st.success(f"Profile ready: {len(saved.profile.technical_skills)} skills")
        return True
    return st.checkbox("I checked this text. It can be sent to Gemini.")


def show_settings() -> SearchSettings:
    """The search section of the sidebar. Every change is saved at once."""
    saved = settings.load()
    state = st.session_state
    if "roles" not in state:
        state.update(saved.model_dump() | {"roles": "\n".join(saved.roles)})

    st.header("Your search")
    st.radio("I'm looking for", list(KINDS), format_func=KINDS.get, key="kind", horizontal=True)
    st.text_area(
        "Job titles, one per line",
        key="roles",
        height=90,
        placeholder="Data Analyst\nBusiness Analyst",
        help="A title in the language of the country finds more offers there.",
    )
    st.multiselect("Countries", list(COUNTRIES), key="countries", placeholder="Choose countries")
    with st.expander("More options"):
        # Always shown, because Streamlit forgets the choice of a field that is hidden
        st.selectbox(
            "Level",
            list(LEVELS),
            format_func=LEVELS.get,
            key="level",
            disabled=state.kind != "job",
        )
        st.text_input("City", key="city", help="With one country only.")
        st.checkbox("Remote only", key="remote")
        st.date_input("I can start from", key="available_from", format="DD/MM/YYYY")
        st.text_input(
            "Other wishes",
            key="wishes",
            placeholder="A small company, 4 days a week",
            help="Gemini reads this when it scores the offers. Don't write personal details.",
        )
    wanted = SearchSettings(
        kind=state.kind,
        level=state.level,
        roles=state.roles.splitlines(),
        countries=state.countries,
        city=state.city,
        remote=state.remote,
        available_from=state.available_from,
        wishes=state.wishes,
    )
    if wanted != saved:
        settings.save(wanted)
    return wanted


def show_search(store: Store, wanted: SearchSettings, ready: bool) -> None:
    problem = wanted.missing()
    if problem:
        st.info(problem)
    else:
        number = wanted.requests()
        st.caption(f"One search makes {number} request{'s' if number > 1 else ''} to JSearch.")
    if not st.button("Find new offers", type="primary", disabled=not ready or bool(problem)):
        return
    with st.status("Working...", expanded=True) as status:
        try:
            profile = pipeline.update_profile(st.text)
            pipeline.search(wanted, store, st.text)
            pipeline.check_pages(store, st.text)
            pipeline.score(profile, wanted, store, st.text)
        except HunterError as error:
            st.error(plain(str(error)))
            status.update(label="Stopped", state="error")
        else:
            status.update(label="Done", state="complete")


def choose_offers(offers: list[SavedOffer]) -> list[SavedOffer]:
    left, middle, right = st.columns([3, 1, 1])
    views = ["To read", *list(STATUSES.values())[1:], "Closed"]
    view = left.segmented_control("Show", views, default="To read") or "To read"
    countries = sorted({o.offer.country for o in offers if o.offer.country})
    country = middle.selectbox("Country", ["All", *countries])
    minimum = right.slider("Minimum score", 0, 100, 0, step=5)

    if view == "Closed":
        chosen = [o for o in offers if o.is_closed() and not o.is_rejected()]
    elif view == "To read":
        chosen = [o for o in pipeline.visible(offers) if o.status == "new"]
    else:
        # An offer that was chosen by hand stays in its list, whatever the AI says
        status = next(key for key, label in STATUSES.items() if label == view)
        chosen = [o for o in offers if o.status == status]
    chosen.sort(key=lambda o: o.assessment.score if o.assessment else -1, reverse=True)
    return [
        o
        for o in chosen
        if country in ("All", o.offer.country)
        and (minimum == 0 or (o.assessment and o.assessment.score >= minimum))
    ]


def starts_too_early(start: str, available_from: date | None) -> bool:
    return bool(available_from) and start < available_from.isoformat()[: len(start)]


def show_offer(saved: SavedOffer, store: Store, profile, available_from: date | None) -> None:
    offer, assessment = saved.offer, saved.assessment
    with st.container(border=True):
        left, right = st.columns([1, 7])
        left.metric("Score", assessment.score if assessment else "–")
        with right:
            st.markdown(f"**{plain(offer.title)}**")
            place = (offer.company, offer.location or offer.country, offer.source)
            st.caption(" · ".join(plain(part) for part in place if part))
            if assessment:
                st.write(plain(assessment.reason))
                if assessment.deadline:
                    st.markdown(f"**Apply before:** {assessment.deadline:%d %B %Y}")
                if assessment.start:
                    early = starts_too_early(assessment.start, available_from)
                    note = " (before you can start)" if early else ""
                    st.markdown(f"**Starts:** {assessment.start}{note}")
            if saved.page == "unknown":
                st.caption("The site blocked the check, so this offer may be closed.")
            skills = matched_skills(profile, offer) if profile else []
            if skills:
                st.markdown(f"**In your CV:** {plain(', '.join(skills))}")
            if assessment and assessment.missing_skills:
                st.markdown(f"**Missing:** {plain(', '.join(assessment.missing_skills))}")
            show_actions(saved, store)


def show_actions(saved: SavedOffer, store: Store) -> None:
    key = f"status-{saved.id}"

    def save_status() -> None:
        store.set_status(saved.id, st.session_state[key])

    link, prepare, status = st.columns([1, 1, 1])
    if saved.offer.url.lower().startswith(("https://", "http://")):
        link.link_button("Open the offer", saved.offer.url)
    prepare.button(
        "Prepare my application",
        key=f"documents-{saved.id}",
        on_click=st.session_state.update,
        args=({"documents_for": saved.id},),
    )
    status.selectbox(
        "Status",
        list(STATUSES),
        index=list(STATUSES).index(saved.status),
        format_func=STATUSES.get,
        key=key,
        on_change=save_status,
        label_visibility="collapsed",
    )


def show_documents(saved: SavedOffer, wanted: SearchSettings) -> None:
    """The page that prepares the CV and the letter for one offer."""
    st.button("← Back to the offers", on_click=st.session_state.pop, args=("documents_for",))
    st.header(plain(saved.offer.title))
    check, cv, letter = st.tabs(["ATS check", "CV", "Cover letter"])
    with check:
        show_ats_check(saved, wanted)
    with cv:
        show_cv_draft(saved)
    with letter:
        show_letter_draft(saved)


def show_ats_check(saved: SavedOffer, wanted: SearchSettings) -> None:
    """Compare the words of the CV and the offer, as the software of a recruiter would do."""
    st.write(
        "Many companies store CVs in an ATS, a program that reads their text and searches words. "
        "Each one is different, so this check gives advice, not a score."
    )
    try:
        file = find_cv(config.CV_FOLDER)
        text = read_cv(file)
        name = config.required_setting("CANDIDATE_NAME")
    except HunterError as error:
        st.warning(plain(str(error)))
        return
    profile = pipeline.saved_profile()
    skills = [skill.name for skill in profile.profile.technical_skills] if profile else []
    if saved.assessment:
        skills += saved.assessment.missing_skills

    st.subheader("The words of the offer")
    words = ats.important_words(saved.offer, skills, text)
    same = [word.name for word in words if word.state == "same"]
    missing = [word.name for word in words if word.state == "missing"]
    if not words:
        st.write("No known skill was found in the text of this offer.")
    if same:
        st.markdown(f"✅ **In your CV:** {plain(', '.join(same))}")
    for word in words:
        if word.state == "other name":
            st.markdown(
                f"⚠️ **{plain(word.name)}:** your CV says {plain(word.in_cv)}. "
                "Use the word of the offer too."
            )
    if missing:
        st.markdown(f"❌ **Not in your CV:** {plain(', '.join(missing))}")
        st.caption("Add a word only if you really have this skill, and can speak about it.")
    title_words = ats.missing_title_words(saved.offer, wanted.roles, text)
    if title_words:
        st.markdown(f"⚠️ **In the job title, not in your CV:** {plain(', '.join(title_words))}")

    st.subheader("How your CV file is read")
    for result in ats.reading_checks(file, text, name):
        st.markdown(f"{'✅' if result.ok else '⚠️'} {plain(result.text)}")
    with st.expander("See the text that a program reads"):
        st.text(text)


def show_cv_draft(saved: SavedOffer) -> None:
    try:
        original = find_cv(config.CV_FOLDER)
    except HunterError as error:
        st.warning(plain(str(error)))
        return
    st.write("**Your own CV** already has your design. It is often the best one to send.")
    st.download_button("Download my own CV", original.read_bytes(), original.name)
    st.write(
        "**A version for this offer** has the same words and language as your CV, in a simple Word "
        "layout. The points that match the offer come first, and its skills are in bold."
    )
    key = f"cv-{saved.id}"
    if st.button("Prepare a version for this offer"):
        try:
            with st.spinner("Working..."):
                st.session_state[key] = documents.tailored_cv(saved)
        except HunterError as error:
            st.error(plain(str(error)))
    if key in st.session_state:
        st.download_button("Download this version", st.session_state[key], f"cv-{saved.id}.docx")


def show_letter_draft(saved: SavedOffer) -> None:
    st.warning("This is a draft. Read and correct every line: the checks are not perfect.")
    draft = documents.saved_draft(saved)
    if st.button("Write it again" if draft else "Write a letter"):
        try:
            with st.spinner("Gemini is writing..."):
                draft = documents.draft_letter(saved)
            st.session_state.pop(f"letter-{saved.id}", None)
        except HunterError as error:
            st.error(plain(str(error)))
    if draft is None:
        return

    text = st.text_area("Your letter", draft.text, height=380, key=f"letter-{saved.id}")
    if text != draft.text:
        documents.save_draft(saved, draft.model_copy(update={"text": text}))
    if draft.letter.left_out:
        with st.expander(f"{len(draft.letter.left_out)} sentences were not proven", expanded=True):
            for sentence in draft.letter.left_out:
                st.markdown(
                    f"{plain(sentence.text)}  \n*{plain(sentence.reason)}*  \n"
                    f"Your CV: {plain(sentence.proof)}"
                )
    with st.expander("Where each fact comes from"):
        for sentence in draft.letter.sentences:
            st.markdown(f"{plain(sentence.text)}  \n*Your CV: {plain(sentence.proof)}*")
    if st.checkbox("I read every line, and everything is true.", key=f"read-{saved.id}"):
        word = documents.letter_to_word(text, draft.letter.job_title)
        st.download_button("Download the letter", word, f"letter-{saved.id}.docx")


def main() -> None:
    st.set_page_config(page_title="AI Job Hunter", page_icon="🎯", layout="wide")
    config.load_settings()
    store = pipeline.open_store()

    st.title("AI Job Hunter")
    with st.sidebar:
        ready = show_cv()
        try:
            wanted = show_settings()
        except HunterError as error:
            st.error(plain(str(error)))
            st.stop()
        show_search(store, wanted, ready)

    offers = store.all()
    if not offers:
        st.info("No offers yet. Add your CV and your search, then click Find new offers.")
        return
    opened = next((o for o in offers if o.id == st.session_state.get("documents_for")), None)
    if opened:
        show_documents(opened, wanted)
        return
    chosen = choose_offers(offers)
    limit = st.session_state.setdefault("limit", PAGE_SIZE)
    st.caption(f"{len(chosen)} offers. Check each offer before you apply.")
    saved = pipeline.saved_profile()
    for offer in chosen[:limit]:
        show_offer(offer, store, saved.profile if saved else None, wanted.available_from)
    if len(chosen) > limit and st.button("Show more"):
        st.session_state["limit"] = limit + PAGE_SIZE
        st.rerun()


main()
