"""The dashboard. Start it with: streamlit run dashboard.py"""

import re

import streamlit as st

from internship_hunter import config, documents, pipeline
from internship_hunter.cv_reader import FILE_NAME, find_cv
from internship_hunter.errors import HunterError
from internship_hunter.matching import matched_skills
from internship_hunter.store import STATUSES, SavedOffer, Store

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
    saved = pipeline.saved_profile()
    if saved and saved.cv_id == pipeline.cv_id(result.text):
        st.success(f"Profile ready: {len(saved.profile.technical_skills)} skills")
        return True
    return st.checkbox("I checked this text. It can be sent to Gemini.")


def show_search(store: Store, ready: bool) -> None:
    st.header("Search")
    every_country = list(config.TARGET_COUNTRIES)
    chosen = st.multiselect("Countries", every_country, placeholder="All countries")
    countries = chosen or every_country
    if not st.button("Find new offers", type="primary", disabled=not ready):
        return
    with st.status("Working...", expanded=True) as status:
        try:
            profile = pipeline.update_profile(st.text)
            pipeline.search(countries, store, st.text)
            pipeline.check_pages(store, st.text)
            pipeline.score(profile, store, st.text)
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


def show_offer(saved: SavedOffer, store: Store, profile) -> None:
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
                    st.markdown(f"**Starts:** {assessment.start}")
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
        "CV and letter",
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


def show_documents(saved: SavedOffer) -> None:
    """The page that prepares the CV and the letter for one offer."""
    st.button("← Back to the offers", on_click=st.session_state.pop, args=("documents_for",))
    st.header(plain(saved.offer.title))
    st.warning("These are drafts. Read and correct every line: the checks are not perfect.")
    cv, letter = st.tabs(["CV", "Cover letter"])
    with cv:
        show_cv_draft(saved)
    with letter:
        show_letter_draft(saved)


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
        with st.expander(f"{len(draft.letter.left_out)} sentences left out", expanded=True):
            for sentence in draft.letter.left_out:
                st.markdown(f"{plain(sentence.text)}  \n*{plain(sentence.reason)}*")
    with st.expander("Where each fact comes from"):
        for sentence in (s for p in draft.letter.paragraphs for s in p if s.quotes):
            source = "Your CV" if sentence.kind == "cv" else "The offer"
            st.markdown(
                f"{plain(sentence.text)}  \n*{source}: {plain(' / '.join(sentence.quotes))}*"
            )
    if st.checkbox("I read every line, and everything is true.", key=f"read-{saved.id}"):
        word = documents.letter_to_word(text, draft.letter.job_title)
        st.download_button("Download the letter", word, f"letter-{saved.id}.docx")


def main() -> None:
    st.set_page_config(page_title="AI Internship Hunter", page_icon="🎯", layout="wide")
    config.load_settings()
    store = pipeline.open_store()

    st.title("AI Internship Hunter")
    with st.sidebar:
        show_search(store, show_cv())

    offers = store.all()
    if not offers:
        st.info("No offers yet. Add your CV, then click Find new offers.")
        return
    opened = next((o for o in offers if o.id == st.session_state.get("documents_for")), None)
    if opened:
        show_documents(opened)
        return
    chosen = choose_offers(offers)
    limit = st.session_state.setdefault("limit", PAGE_SIZE)
    st.caption(f"{len(chosen)} offers. Check each offer before you apply.")
    saved = pipeline.saved_profile()
    for offer in chosen[:limit]:
        show_offer(offer, store, saved.profile if saved else None)
    if len(chosen) > limit and st.button("Show more"):
        st.session_state["limit"] = limit + PAGE_SIZE
        st.rerun()


main()
