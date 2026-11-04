"""
The live preview panel of the dev UI: the question in play, rendered
interactively (ui/interactive_preview.py), with its title, version and
identity badges, the variant and language pickers, and Moodle's
"Technical information" under it. Laid out by ui/app.py.
"""

import streamlit as st

from agents.question_model import question_identity
from agents.stack_api_client import StackApiClient, stack_api_reachable
from agents.preview_service import (
    STACK_API_LANGUAGE,
    deployed_seeds,
    prepared_preview_xml,
    question_languages,
    question_title,
)
from ui.interactive_preview import build_live_preview_host_html, preview_mailbox_html
from ui.session_watch import POKE_KEYS
from ui.technical_info import latex_for_markdown, technical_info


def _render_language_picker(xml: str):
    """
    For a multilingual question ([[lang]] blocks), which language the
    preview shows, and a control to switch. Returns the language code to
    render, or None for a question with fewer than two languages (nothing
    to choose — STACK shows what it shows).

    WHY THIS EXISTS (Michele's ask, 2026-09-24): STACK-API always renders
    [[lang]] blocks in its own server language, English, so the Italian
    half of every bilingual question could never be looked at in the
    preview. See agents/preview_service.py's with_preview_language() for
    how the switch works.

    The choice is remembered across questions (like the variant counter in
    _render_variant_picker): pick Italian once and every bilingual question
    opens in Italian. A question not written in the remembered language
    falls back to the API's own default, or its first language.
    """
    languages = question_languages(xml)
    if len(languages) < 2:
        return None
    remembered = st.session_state.get("preview_language")
    if remembered in languages:
        current = remembered
    elif STACK_API_LANGUAGE in languages:
        current = STACK_API_LANGUAGE
    else:
        current = languages[0]
    chosen = st.radio(
        "Language",
        languages,
        index=languages.index(current),
        horizontal=True,
        label_visibility="collapsed",  # EN / IT say it; the label cost a line (compact header, 2026-09-30)
        format_func=str.upper,
        help="This question is multilingual — show it the way a reader in this language would see it.",
    )
    if chosen != current:
        st.session_state.preview_language = chosen
    return chosen


def _render_preview_panel(records: list) -> None:
    """
    The right-hand panel: a fully interactive STACK preview (real inputs,
    live validation, Submit-to-grade — see ui/interactive_preview.py) of
    whatever question is currently worth looking at, or a placeholder
    when there isn't one. Kept as its own panel rather than inline in the
    chat (see this module's own docstring) — Michele's own call: the chat
    and the question itself are two different things to look at side by
    side, not one long scroll. A preview that fails to build shouldn't
    block the rest of the chat from working, so any failure here is
    surfaced as a warning rather than raised.

    WHAT COUNTS AS PREVIEWABLE — ANY RECORD CARRYING `xml`, NOT A NAMED
    EVENT LIST: three different points in the pipeline now put a question
    on screen — Concierge's preview_question tool (the user asking to see
    a question, with no session started at all), the opening of a Planner
    conversation (the version currently on the branch), and each build
    round reaching Planner review (draft_ready). Rather than allowlisting
    those three event names, this shows the latest record that carries
    XML at all — the same reasoning as _render_transcript's own deliberate
    non-allowlist below, and it means a fourth emit site elsewhere in the
    pipeline works here without this file changing.

    Blank XML is a real, meaningful state, not a bug: a brand-new question
    and a reserved-but-never-built one both genuinely have nothing to
    render. Those emit too (deliberately — see the emit sites for why), so
    that asking to see question X can never leave question Y sitting on
    screen looking like the answer.

    WHY A VISIBLE "#N" COUNTER: confirmed real (2026-07-14 live run) that
    two consecutive drafts can differ ONLY in fields with no visual effect
    on the rendered question (e.g. a PRT node's truescore/falsescore) —
    the question text and inputs can be byte-identical while the
    underlying grading logic genuinely changed underneath. The panel WAS
    updating correctly; it just looked unchanged. The counter makes a
    change unambiguous even when nothing else visibly moves, and each
    record's own message says what it is, so the label stays honest now
    that not everything here is a "draft."
    """
    # Two fixed slots (2026-09-29): everything above the question goes in
    # `header`, the question itself in `host`. Streamlit keeps an element
    # only while it stays at the same position; the header's contents vary
    # (the "unsaved edit" caption brings a button, a question may have no
    # language picker), and with everything in one column those shifts
    # made Streamlit replace the iframe — a reload, the flash the live
    # preview exists to avoid. In its own container the iframe's position
    # never moves.
    header = st.container()
    host = st.container()
    with header:
        # Compact (Michele, 2026-09-30): no heading (the panel's toggle
        # already names it): the question's own name as the title with its
        # controls beside it, then one small line of facts under it.
        previewable = [r for r in records if "xml" in r]
        if not previewable:
            st.caption(
                "Nothing to preview yet — ask the Concierge to show you a question, "
                "or this fills in once planning starts."
            )
            return
        latest = previewable[-1]
        preview_number = len(previewable)
        unsaved = st.session_state.get("human_edit_preview")
        if unsaved and unsaved["based_on"] == preview_number:
            # The editor's "Send to preview" put an unsaved edit here — shown
            # INSTEAD of the branch version, loudly labelled, and only while
            # it's still based on the version on screen: the moment a newer
            # draft lands, `based_on` stops matching and the panel goes back
            # to following the branch.
            # No line of its own (Michele, 2026-09-30: it pushed the whole
            # question down) — the violet badge in the facts row says it, and
            # "Back to branch" sits at the end of that row (see below).
            latest = {**latest, "xml": unsaved["xml"]}
            message = (
                f"Your unsaved edit, based on #{preview_number} — "
                f"not on the branch until you save it in the editor"
            )
        else:
            message = latest["message"]
        showing_unsaved_edit = latest is not previewable[-1]
        if not latest["xml"].strip():
            st.caption("Nothing to render — this question has no content yet.")
            return
        # The question's title with the variant button beside it (Michele,
        # 2026-09-30), and the language picker for a multilingual question.
        # "Save locally" moved to the editor's button grid the same day.
        multilingual = len(question_languages(latest["xml"])) >= 2
        # The variant dropdown needs room for "🎲 11/60" and its arrow: at
        # 1.3 of 5.6 it was cut to "🎲 .." beside the language picker.
        row = st.columns([2.2, 1.7, 1.1] if multilingual else [3, 1.7], vertical_alignment="center")
        title = question_title(latest["xml"])
        if title:
            row[0].markdown(f"#### {title}")
        with row[1]:
            seed = _render_variant_picker(latest["xml"])
        language = None
        if multilingual:
            with row[2]:
                language = _render_language_picker(latest["xml"])
        # One row of badges UNDER the title (Michele, 2026-09-30 — first tried
        # above it): which version (latest or not), the idnumber, the tags;
        # the record's long message ("Preview: <path> as of <date> on
        # <branch> (<commit message>)") is the "#N" tooltip, not three lines.
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            _render_version_badge(latest, preview_number, unsaved_edit=showing_unsaved_edit)
            _render_identity_badges(latest["xml"])
            st.caption(f"#{preview_number}", help=message, width="content")
            if showing_unsaved_edit and st.button(
                "Back to branch", type="tertiary", icon=":material/undo:", key="preview_back_to_branch",
                help="Show what's actually on the branch again — your edits stay in the editor.",
            ):
                st.session_state.human_edit_preview = None
                st.rerun(scope="fragment")
        # Asked here, not left to the page: in the browser a STACK-API that
        # isn't running looks like a question that failed to render, and the
        # page said so (Michele, 2026-10-07, with Docker off).
        stack_api = StackApiClient()
        if not stack_api_reachable(stack_api):
            st.warning(
                f"The STACK-API isn't answering at {stack_api.base_url}, so there is no preview. "
                f"Start Docker Desktop, then run `docker compose up -d` in the stack-api folder "
                f"(README step 4). The preview comes back by itself once it answers."
            )
            return
        try:
            xml = prepared_preview_xml(latest["xml"], seed=seed, language=language)
            page = build_live_preview_host_html()
        except Exception as exc:
            st.warning(f"Couldn't build a preview for this question: {exc}")
            return
        # st.iframe, not the deprecated st.components.v1.html this replaced —
        # which warned on every single call, i.e. roughly once a second, since
        # this whole panel lives inside a fragment that ticks at 1s (see
        # _render_active_session). Despite the deprecation message's own
        # wording, it IS a drop-in here: st.iframe auto-detects a raw HTML
        # string and embeds it in an iframe exactly as before. (st.html, the
        # other suggestion in Streamlit's docs, is NOT usable — it injects
        # inline with no iframe, so this page's Bootstrap and MathJax would
        # escape into the whole Streamlit app and typeset the chat.) Scrolling
        # needs no flag: an iframe scrolls its own overflow by default, which
        # is what scrolling=True was asking for.
    # The question goes in the mailbox; the page, identical every time,
    # stays — and swaps the question in with a crossfade when the mailbox
    # changes (see ui/interactive_preview.py's live-preview section).
    with host:
        st.html(preview_mailbox_html(xml))
        st.iframe(page, height=700)
        # After the iframe, so opening it never moves the question (see the
        # two-slot comment at the top of this function).
        _render_technical_info(xml)


def _render_technical_info(xml: str) -> None:
    """
    Moodle's "Technical information" under a preview (Michele, 2026-09-30,
    after sending Moodle's preview page): for the variant on screen, the
    question note, the teacher's answers, and what they score — see
    ui/technical_info.py. Asked of the STACK-API only while open (the
    expander reports its state under its key), and cached per variant.

    The line that matters most is the warning when the teacher's own answer
    doesn't get full marks on this variant: a correct answer marked wrong is
    the costliest mistake a question can make.
    """
    with st.expander("🔧 Technical information", key="preview_techinfo", on_change="rerun"):
        if not st.session_state.get("preview_techinfo"):
            return
        info = technical_info(xml)
        if info.get("error"):
            st.error(f"This variant doesn't render: {info['error']}")
            return
        st.markdown(f"**Question variant:** seed `{info['seed']}`")
        if info["note"]:
            st.markdown("**Question note:** " + latex_for_markdown(info["note"]))
        for name, answer in info["answers"].items():
            st.markdown(f"**Teacher's answer** `{name}`: " + latex_for_markdown(answer or "_(none)_"))
        grade = info.get("grade")
        if info.get("grade_error") or not grade:
            st.warning(f"Grading the teacher's answers failed: {info.get('grade_error') or 'no reply'}")
            return
        if not grade.get("isgradable"):
            st.warning("The teacher's answers aren't gradable as given (an input may need a format they don't have).")
            return
        weights = grade.get("scoreweights") or {}
        total = float(weights.get("total") or 1)
        score = float(grade.get("score") or 0)
        per_prt = ", ".join(
            f"{name} {float(value):.2f}" for name, value in (grade.get("scores") or {}).items() if name != "total"
        )
        line = f"**Teacher's answers score:** {score * total:.2f} / {total:.2f}" + (f" ({per_prt})" if per_prt else "")
        if score < 1:
            st.error(line + " — the teacher's own answer does NOT get full marks on this variant.")
        else:
            st.markdown(line)
        if grade.get("responsesummary"):
            st.caption(f"Response summary: `{grade['responsesummary']}`")


def _render_version_badge(record: dict, preview_number: int, unsaved_edit: bool) -> None:
    """
    Which version the preview shows, as a coloured badge — green when it is
    the latest, orange when it is not (Michele, 2026-09-30: "make it clear
    if we are working on latest version or not"), numbered like Moodle's
    "Version 1 (latest)". A version picked from the navigation row says
    which it is (_preview_version's version_number / version_count); a
    record from an agent is the session's own newest draft.
    """
    if unsaved_edit:
        st.badge("Your unsaved edit", icon=":material/edit:", color="violet")
        return
    number, count = record.get("version_number"), record.get("version_count")
    if number and count:
        if number == count:
            st.badge(f"Version {number} (latest)", icon=":material/check_circle:", color="green")
        else:
            st.badge(f"Version {number} of {count} — not the latest", icon=":material/warning:", color="orange")
    elif record.get("branch_name"):
        st.badge(f"Session draft #{preview_number}", icon=":material/edit_note:", color="blue")
    else:
        st.badge(f"#{preview_number}", color="gray")


def _render_identity_badges(xml: str) -> None:
    """
    The question's idnumber (a badge, as Moodle shows it) and tags — both
    matter on a Moodle import but neither shows in the rendered question
    (see agents/question_model.py's question_identity). "no idnumber" rather
    than nothing, so a missing one is visible as missing.
    """
    idnumber, tags = question_identity(xml)
    if idnumber:
        st.badge(idnumber, color="blue")
    else:
        st.badge("no idnumber", color="gray")
    if tags:
        st.caption("🏷️ " + ", ".join(f"`{tag}`" for tag in tags), width="content")


def _render_variant_picker(xml: str) -> int:
    """
    Which random variant of the question the preview shows, and a control to
    move to the next one. Returns the seed to render.

    WHY THIS EXISTS: the preview could only ever show ONE variant — see
    agents/preview_service.py's with_preview_seed() for the full mechanism.
    A randomized question that always renders identically hides the single
    most important thing about it, and it's exactly what the preview is for:
    checking the randomization produces sensible questions across variants,
    not just the one you happened to see.

    Deliberately NOT reset when a new draft arrives: holding the variant
    steady is what lets you compare two drafts of one question fairly,
    changing one thing at a time. One counter serves whichever question is
    on screen rather than one per question — a variant number means the
    same thing ("the Nth one") everywhere, so carrying it across costs
    nothing and there's no per-question state to keep in step with a panel
    that already follows whatever's in play.

    Questions that deploy their own seeds cycle through those real ones (a
    question exported from a live Moodle can carry several); everything else
    — 9 of the 10 in the bank — cycles 1, 2, 3… since any seed is as
    deployed as any other when there are none.
    """
    own_seeds = deployed_seeds(xml)
    index = st.session_state.preview_variant_index
    seed = own_seeds[index % len(own_seeds)] if own_seeds else index + 1

    # A list of the deployed variants to jump to, like Moodle's "Question
    # variant" (Michele, 2026-09-30); short labels, because it sits beside
    # the title ("Variant 1 of 60" wrapped into three lines there).
    if own_seeds:
        count = len(own_seeds)
        # The dropdown follows the shared counter: written before the widget
        # is drawn (the only moment a widget's key may be set), so switching
        # to a question with fewer variants can't leave it out of range.
        st.session_state.preview_variant_choice = index % count
        st.selectbox(
            "Variant", list(range(count)), key="preview_variant_choice",
            format_func=lambda i: f"🎲 {i + 1}/{count}", label_visibility="collapsed",
            on_change=_on_variant_choice,
            help=f"Variant {index % count + 1} of {count} deployed — seed {seed}. Pick any to show it.",
        )
        return seed
    if st.button(f"🎲 {seed}", help=f"Seed {seed}. This question deploys no seeds of its own, so any seed is fair game. Click for another."):
        st.session_state.preview_variant_index = index + 1
        st.rerun(scope="fragment")
    return seed


def _on_variant_choice() -> None:
    st.session_state.preview_variant_index = st.session_state.preview_variant_choice


@st.fragment
def _render_preview_fragment(run: dict) -> None:
    """
    The preview half of an in-progress session, its own fragment apart
    from the chat — see _render_chat_fragment's docstring for why these
    two were split apart (2026-07-23).

    NO TIMER SINCE 2026-09-30: the page's watcher (_watch_session) redraws
    it when a new question record reaches the log or the unsaved edit on
    preview changes — within about a second, and never otherwise (see
    ui/session_watch.py). So the editor's real-time preview now follows
    within ~1s rather than on the 3s tick described below, and the
    crossfade still makes each swap smooth. The history, kept because the
    reasoning still holds:

    It ticked every 3s rather than 1s: a new draft worth previewing only ever shows up
    once every several turns, so there's no correctness reason to chase
    the chat's 1s cadence here. Slower without being so slow it feels
    broken. It is also the cadence of the editor's "Automatic preview"
    (Michele, 2026-09-29: "refresh the live preview every 3 seconds or so,
    but make the transition smooth"): a 1s tick used for it briefly was
    dropped once the swap became a crossfade — see
    ui/interactive_preview.py's live-preview section. (The old worry that
    every tick remounts the iframe doesn't hold: measured 2026-09-29 on
    Streamlit 1.57 in a real browser, an iframe whose HTML hasn't changed
    keeps its page across ticks, and the live preview's page never
    changes.)
    """
    # The watcher's way in (ui/session_watch.py): a hidden button whose click reruns this fragment.
    st.button("refresh preview", key=POKE_KEYS["preview"])
    records = run["agents"].records()
    with st.container(height=750):
        _render_preview_panel(records)
