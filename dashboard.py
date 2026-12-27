"""The dashboard. Start it with: streamlit run dashboard.py"""

import hashlib
import re
from datetime import date

import streamlit as st

from job_hunter import ats, config, documents, extra_facts, pipeline, settings
from job_hunter.countries import COUNTRIES
from job_hunter.cv_reader import FILE_NAME, find_cv, read_cv
from job_hunter.cv_writer import Block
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
    # The fields start with the same values during the whole visit. They are given as defaults and
    # not through the session state, because an early click would then empty some of them
    first = st.session_state.setdefault("first_search", saved)

    st.header("Your search")
    kinds, levels = list(KINDS), list(LEVELS)
    kind = st.radio(
        "I'm looking for", kinds, kinds.index(first.kind), format_func=KINDS.get, key="kind"
    )
    roles = st.text_area(
        "Job titles, one per line",
        "\n".join(first.roles),
        key="roles",
        height=90,
        placeholder="Data Analyst\nBusiness Analyst",
        help="A title in the language of the country finds more offers there.",
    )
    countries = st.multiselect(
        "Countries",
        list(COUNTRIES),
        first.countries,
        key="countries",
        placeholder="Choose countries",
    )
    with st.expander("More options"):
        level = st.selectbox(
            "Level",
            levels,
            levels.index(first.level),
            format_func=LEVELS.get,
            key="level",
            # Not hidden, because Streamlit forgets the choice of a hidden field
            disabled=kind != "job",
        )
        city = st.text_input("City", first.city, key="city", help="With one country only.")
        remote = st.checkbox("Remote only", first.remote, key="remote")
        available_from = st.date_input(
            "I can start from", first.available_from, key="available_from", format="DD/MM/YYYY"
        )
        wishes = st.text_input(
            "Other wishes",
            first.wishes,
            key="wishes",
            placeholder="A small company, 4 days a week",
            help="Gemini reads this when it scores the offers. Don't write personal details.",
        )
    wanted = SearchSettings(
        kind=kind,
        level=level,
        roles=roles.splitlines(),
        countries=countries,
        city=city,
        remote=remote,
        available_from=available_from,
        wishes=wishes,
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


def show_documents(saved: SavedOffer, wanted: SearchSettings) -> None:
    """The page that prepares the CV and the letter for one offer."""
    st.button("← Back to the offers", on_click=st.session_state.pop, args=("documents_for",))
    st.header(plain(saved.offer.title))
    application, check = st.tabs(["CV and letter", "ATS check"])
    with application:
        show_application(saved)
    with check:
        show_ats_check(saved, wanted)


def offer_words(saved: SavedOffer, cv: str) -> list[ats.Word]:
    profile = pipeline.saved_profile()
    skills = [skill.name for skill in profile.profile.technical_skills] if profile else []
    asked = []
    if saved.assessment:
        skills += saved.assessment.missing_skills
        asked = saved.assessment.asked_skills
    return ats.important_words(saved.offer, asked, skills, cv)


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
    st.subheader("The words of the offer")
    words = offer_words(saved, text)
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


def show_extra_facts() -> None:
    """True facts that the CV doesn't have. They are saved once, for every offer."""
    facts = extra_facts.load()
    with st.expander("My extra facts", expanded=facts == extra_facts.ExtraFacts()):
        st.caption(
            "Write only what is true and not in your CV yet, one fact per line. "
            "Every new CV uses them. They stay on this computer, except that Gemini reads them "
            "without your personal details. The links are never sent."
        )
        with st.form("extra-facts", border=False):
            goal = st.text_input(
                "What I'm looking for",
                facts.goal,
                placeholder="Final-year internship of 5 to 7 months, from February 2027",
            )
            languages = st.text_area(
                "Languages", facts.languages, placeholder="French: fluent\nEnglish: B2"
            )
            certificates = st.text_area("Certificates", facts.certificates)
            links = st.text_area("Links", facts.links, placeholder="example.github.io")
            entries = dict(facts.entries)
            try:
                titles = documents.entry_titles()
            except HunterError:
                titles = []
            for title in titles:
                entries[title] = st.text_area(
                    f"More about: {plain(title)}",
                    facts.entries.get(title, ""),
                    placeholder="Created 31 AWS resources with Terraform",
                )
            if not titles:
                st.caption("After the first CV, you can add facts to each job and project here.")
            if st.form_submit_button("Save my facts"):
                extra_facts.save(
                    extra_facts.ExtraFacts(
                        goal=goal,
                        languages=languages,
                        certificates=certificates,
                        links=links,
                        entries={title: text for title, text in entries.items() if text.strip()},
                    )
                )
                st.rerun()


CV_LANGUAGES = {None: "Of the offer", "fr": "French", "en": "English"}


def show_application(saved: SavedOffer) -> None:
    """Write the CV and the letter together, then show both before the download."""
    try:
        original = find_cv(config.CV_FOLDER)
        original_text = read_cv(original)
    except HunterError as error:
        st.warning(plain(str(error)))
        return
    st.write(
        "Gemini writes a CV and a cover letter for this offer, in its language. The CV gets a new "
        "headline and summary, clearer points, and the tools that your list of skills forgets. "
        "It can only use your CV and your extra facts."
    )
    show_extra_facts()
    language = st.radio(
        "Language", list(CV_LANGUAGES), format_func=CV_LANGUAGES.get, horizontal=True
    )
    cv, letter = documents.saved_cv(saved), documents.saved_draft(saved)
    label = "Write both again" if cv or letter else "Write my CV and letter"
    if st.button(label, type="primary"):
        try:
            with st.spinner("Gemini is writing and checking your CV..."):
                cv = documents.draft_cv(saved, language)
            forget(f"cv-{saved.id}-")
            with st.spinner("Gemini is writing and checking your letter..."):
                letter = documents.draft_letter(saved, cv.cv)
            forget(f"letter-{saved.id}")
        except HunterError as error:
            st.error(plain(str(error)))
    if cv or letter:
        st.warning("These are drafts. Read and correct every line: the checks are not perfect.")
    if cv:
        st.subheader("Your CV")
        cv = show_written_cv(saved, cv, original_text)
    if letter:
        st.subheader("Your letter")
        letter = show_letter(saved, letter)
    if cv or letter:
        show_downloads(saved, cv, letter)
    st.divider()
    st.download_button("Download my own CV", original.read_bytes(), original.name)


def forget(start: str) -> None:
    """Remove the old text of the fields when a new version is written."""
    for key in list(st.session_state):
        if str(key).startswith(start):
            del st.session_state[key]


def show_downloads(
    saved: SavedOffer, cv: documents.CvDraft | None, letter: documents.Draft | None
) -> None:
    # The tick is for this exact text, so it goes away after a change
    text = f"{cv.cv.model_dump_json() if cv else ''}{letter.text if letter else ''}"
    key = f"read-{saved.id}-{hashlib.sha256(text.encode()).hexdigest()[:12]}"
    if not st.checkbox("I read every line, and everything is true.", key=key):
        return
    name = config.required_setting("CANDIDATE_NAME")
    language = cv.cv.language if cv else "en"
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


def show_written_cv(
    saved: SavedOffer, draft: documents.CvDraft, original_text: str
) -> documents.CvDraft:
    """Every new line under the original. The lines that didn't change are in a list below."""
    blocks = draft.cv.blocks
    refused = sum(bool(block.refused) for block in blocks)
    st.write("Each new line is under your own words. Correct it here, or empty it to leave it out.")
    if refused:
        st.warning(f"⚠️ {refused} new lines were not proven by your CV. Look at them first.")
    edited, same = [], []
    for number, block in enumerate(blocks):
        if not is_changed(block):
            edited.append(block)
            same.append(f"{block.label}: {block.text}" if block.label else block.text)
            continue
        if block.refused:
            st.markdown(f"⚠️ *{plain(block.refused)}*")
        name = f"{block.label}: " if block.label else ""
        text = st.text_area(
            f"Your CV: {plain(block.source)}" if block.source else f"New {NEW_LINES[block.kind]}",
            f"{name}{block.text}",
            key=f"cv-{saved.id}-{number}",
            height="content",
        )
        label, separator, rest = text.partition(": ") if name else ("", "", text)
        update = {"label": label, "text": rest} if separator or not name else {"text": text}
        edited.append(block.model_copy(update=update))
    with st.expander(f"{len(same)} lines that didn't change"):
        for text in same:
            st.markdown(plain(text))
    cv = draft.cv.model_copy(update={"blocks": edited})
    if cv != draft.cv:
        draft = draft.model_copy(update={"cv": cv})
        documents.save_cv(saved, draft)
    show_progress(saved, original_text, documents.cv_text(cv))
    return draft


NEW_LINES = {
    "headline": "headline",
    "summary": "summary",
    "skills": "tools from your jobs and projects",
}


def is_changed(block: Block) -> bool:
    if block.kind == "section":
        return False
    words = f"{block.label}: {block.text}" if block.label else block.text
    # A space before the colon and the last dot are not a change
    return bool(block.refused) or tidy(words) != tidy(block.source)


def tidy(text: str) -> str:
    return " ".join(text.replace(":", " : ").split()).rstrip(" .")


def show_progress(saved: SavedOffer, before: str, after: str) -> None:
    """How many skills of the offer an ATS finds in the original CV and in the new one."""
    old, new = offer_words(saved, before), offer_words(saved, after)
    if not old:
        return
    count = [sum(word.state == "same" for word in words) for words in (old, new)]
    st.write(
        f"**Skills of the offer written in the same way:** {count[0]} of {len(old)} in your CV, "
        f"{count[1]} of {len(new)} in the new one."
    )
    missing = [word.name for word in new if word.state == "missing"]
    if missing:
        st.caption(
            f"Still missing, because your CV doesn't prove them: {plain(', '.join(missing))}"
        )


def show_letter(saved: SavedOffer, draft: documents.Draft) -> documents.Draft:
    text = st.text_area(
        "Your letter. You can correct it here", draft.text, height=380, key=f"letter-{saved.id}"
    )
    if text != draft.text:
        draft = draft.model_copy(update={"text": text})
        documents.save_draft(saved, draft)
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
    return draft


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
