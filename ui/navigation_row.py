"""
The dev UI's navigation row: the Bank, Question and Version dropdowns
above the chat, the "Talking to / Switch" control under it, and the row
following the chat when the conversation moves to another bank or
question. The listings come from agents/app_service.py's BankBrowser;
requests reach the agents through AgentRun.
"""

import streamlit as st

from agents.app_service import current_agent, selection_note, version_note_label
from agents.navigation_request import NavigationRequest
from agents.question_banks import list_known_banks
from ui.navigation_sync import apply_move, chat_move
from ui.tab_state import _bank_browser


# --- The navigation row (2026-09-09) ---------------------------------------
#
# Michele's ask: "Today the only way to pick a bank and a question is to tell
# the Concierge in chat. That works, but it is slow when I already know what
# I want." Four controls above the chat — Bank, Question, Version, and a
# Concierge<->Planner switch — whose every change is EQUIVALENT to a chat
# message, only faster: it becomes a navigation request on the same input
# channel the chat box feeds (agents/navigation_request.py explains the
# whole mechanism and every decision behind it; this section is only the
# widgets). The pipeline itself never learns a dropdown exists.
#
# AND BACK (2026-09-30): the row also follows the chat — a bank or question
# the conversation moves to shows up in Bank/Question by itself (see
# ui/navigation_sync.py, _chat_moved_the_selection and _follow_chat_move).
#
# WHAT EACH CHANGE MEANS (settled with Michele, 2026-09-09):
# - Bank: silent. Reloads the question list, nothing is sent — a bank-only
#   pick that fired a billed survey nobody asked for would be the
#   confirmation-gate problem in reverse.
# - Question: preview only, sent to nobody (Michele, 2026-09-29, second
#   change that day — see PROJECT_LOG.md). Picking a question used to be a
#   navigation request, and a request with no open session made the
#   Concierge file an issue and open a branch and PR unasked (four issues
#   and three PRs in one bank came from just looking). Now the pick only
#   fills the preview panel; the agent learns what the user is looking at
#   from one line added to their NEXT chat message (_selection_note), and
#   work on the question starts only when the user asks for it: in chat,
#   or with the switch.
# - Version: preview only too, and the same note names the version.
# - The switch shows only the OTHER agent ("Switch to Planner" while
#   talking to the Concierge, and vice versa), next to who the user is
#   talking to now, read off the transcript — Michele's own shape for it:
#   "we only want to show the other option ... positioned on planner or
#   concierge depending on who we are having the conversation with."
# - Anything that would interrupt a live Planner session (since 2026-09-29
#   only the switch to the Concierge while the Planner is listening) asks
#   "Are you sure?" first — the ONE confirmation in this feature, and it
#   is the UI's, not an agent's: leaving a session is the thing here that
#   can't be undone with another click. The interrupted branch keeps every
#   commit and its PR, exactly like a paused session.
#
# SPEED (2026-09-29): every read behind the row used to download from the
# bank's remote first (~1.7s each, measured), and a pick paid at least one.
# Now the bank is downloaded ONCE, when it is chosen (and on the refresh
# button) — agents/app_service.py's BankBrowser — and every pick after
# that reads the local copy (~0.05s). The price: a commit pushed from
# elsewhere after that shows only after the refresh button.
#
# WHY THE CONTROLS ARE NOT DISABLED WHILE AN AGENT IS MID-CALL: they would
# have to live in a timered fragment to notice that state change, and a
# dropdown redrawn on a timer closes under the mouse (the same reason the
# sidebar sliders live outside the ticking fragments). So they stay live,
# and a change made while no prompt is open is refused with a notice
# rather than queued — a request queued blind would be consumed by
# whatever prompt came next, which might be the build-round pause.

_NAVIGATION_AGENT_LABELS = {"concierge": "Concierge", "planner": "Planner"}


def _question_labels(bank_name: str) -> dict:
    """
    {question path: what the Question dropdown shows for it} — the path,
    then the idnumber and the tags (Michele, 2026-09-30: see them while
    choosing, not only in the preview's small print). Typing in the
    dropdown filters on the whole label, so an idnumber or a tag finds a
    question too. "no idnumber" rather than nothing, as in the preview
    (_render_identity_badges). Read once per bank (BankBrowser.identities);
    if the read fails the dropdown just shows plain paths.
    """
    identities = _bank_browser().identities(bank_name)
    return {path: _question_choice_label(path, *identity) for path, identity in identities.items()}


def _question_choice_label(path: str, idnumber: str, tags: list) -> str:
    """One option of the Question dropdown: 'path · idnumber · 🏷️ tag, tag'."""
    parts = [path, idnumber or "no idnumber"]
    if tags:
        parts.append("🏷️ " + ", ".join(tags))
    return " · ".join(parts)


def _version_choice_label(versions: list, index: int) -> str:
    """
    One version as the Version dropdown shows it: numbered as Moodle numbers
    them (v1 = the oldest), and saying plainly whether it is the latest —
    Michele, 2026-09-30: the dropdown and the preview must make it clear
    whether you are on the latest version. `versions` is newest first
    (list_question_versions), so index 0 is the latest.

    Short on purpose (Michele, 2026-09-30: the Version box took too much of
    the row): number, "★ latest", date. The branch and commit message are
    still in the preview's "#N" tooltip and in what the agent is told
    (agents/app_service.py's version_note_label).
    """
    number = len(versions) - index
    latest = " ★ latest" if index == 0 else ""
    return f"v{number}{latest} · {versions[index].date[:10]}"


def _preview_version(run: dict, bank_name: str, relative_path: str, versions: list, index: int) -> None:
    """
    Put one committed version of the question where the preview panel
    looks (BankBrowser.preview_version) — or say why it can't be, above the
    row, instead of a crash.
    """
    try:
        _bank_browser().preview_version(run["agents"], bank_name, relative_path, versions, index)
    except ValueError as exc:
        st.session_state.navigation_notice = ("warning", str(exc))


def _send_navigation(run: dict, request: NavigationRequest) -> None:
    """
    Hand a request to the pipeline exactly as a typed reply is handed
    over (AgentRun.send_navigation) — only when a prompt is actually
    open; see the section comment above for why a blind queue is wrong.
    """
    if not run["agents"].send_navigation(request):
        st.session_state.navigation_notice = (
            "warning", "An agent is still working — wait for its reply, then select again.",
        )
        return
    st.session_state.nav_told = st.session_state.get("nav_previewed")
    st.session_state.nav_committed_question = request.relative_path or None
    st.session_state.navigation_notice = None


def _propose_navigation(run: dict, request: NavigationRequest) -> None:
    """Send now, or — when a live Planner session would be interrupted — hold it for the "Are you sure?" below."""
    if run["agents"].current_agent() == "planner":
        st.session_state.pending_navigation = request
    else:
        _send_navigation(run, request)


def _on_bank_change() -> None:
    # Silent by design (see the section comment): only the dependent
    # controls reset. Writing another widget's key is fine inside a
    # callback — it runs before the next script run instantiates them.
    st.session_state.nav_question = None
    st.session_state.nav_version = 0
    st.session_state.pending_navigation = None


def _on_question_change(run: dict) -> None:
    """
    Preview only — nothing is sent to any agent, nothing is written
    anywhere (Michele, 2026-09-29: "I don't want to create new branches/PRs
    unless the user specifies it"). What the user is looking at reaches the
    agent with their next chat message; see _selection_note.
    """
    bank_name = st.session_state.get("nav_bank")
    relative_path = st.session_state.get("nav_question")
    st.session_state.nav_version = 0
    if not bank_name or not relative_path:
        return
    versions = _bank_browser().versions(bank_name, relative_path)
    if versions:
        _preview_version(run, bank_name, relative_path, versions, 0)
        st.session_state.nav_previewed = (bank_name, relative_path, version_note_label(versions, 0))
        _open_preview_panel()


def _on_version_change(run: dict) -> None:
    bank_name = st.session_state.get("nav_bank")
    relative_path = st.session_state.get("nav_question")
    if not bank_name or not relative_path:
        return
    versions = _bank_browser().versions(bank_name, relative_path)
    index = st.session_state.get("nav_version") or 0
    if 0 <= index < len(versions):
        _preview_version(run, bank_name, relative_path, versions, index)
        st.session_state.nav_previewed = (bank_name, relative_path, version_note_label(versions, index))
        _open_preview_panel()


def _open_preview_panel() -> None:
    """
    Turn the "Live preview" panel toggle on — called when a question or a
    version is picked from the navigation row. Picking one ONLY previews it
    (see _on_question_change), and the preview starts hidden (Michele,
    2026-09-29: only the chat is on at first), so without this a pick would
    look like it did nothing. Safe to write the toggle's key here: these are
    on_change callbacks, which run before any widget is drawn.
    """
    st.session_state.show_preview = True


def _selection_note() -> str:
    """
    The line added in front of the user's next chat message when what they
    are previewing changed since the agent last heard about it — "" when
    nothing changed. Its wording is agents/app_service.py's selection_note:
    a fact, not a request, so no agent takes a look as an instruction to
    start work on the question.
    """
    previewed = st.session_state.get("nav_previewed")
    if not previewed or previewed == st.session_state.get("nav_told"):
        return ""
    bank_name, relative_path, version = previewed
    return selection_note(bank_name, relative_path, version)


def _on_switch(run: dict, agent: str) -> None:
    bank_name = st.session_state.get("nav_bank") or ""
    relative_path = st.session_state.get("nav_question") or ""
    _propose_navigation(run, NavigationRequest(bank_name=bank_name, relative_path=relative_path, agent=agent))


def _render_navigation_row(run: dict) -> None:
    """
    The Bank, Question and Version controls (and ↻). Outside every
    fragment (like the editor toggle): it redraws on full-page reruns only
    — its own widgets' changes. The "Talking to" label and its switch live
    under the chat box since 2026-09-30 (_render_agent_switch).
    """
    if st.session_state.get("nav_restore_question", "unset") != "unset":
        # "No" on the interrupt prompt: the dropdown goes back to the
        # question the session is actually on. A widget's key can only be
        # written before the widget is drawn, hence here, at the top.
        st.session_state.nav_question = st.session_state.pop("nav_restore_question")
    # The other direction: a bank or question the chat moved to (2026-09-30).
    _follow_chat_move(run)

    try:
        bank_names = _bank_browser().bank_names()
    except RuntimeError as exc:
        st.warning(f"No question bank is configured, so the navigation controls are off: {exc}")
        return

    # Bank, Question, ↻, Version only — the agent switch moved below the chat
    # box (see _render_agent_switch). Version is narrow since its labels are
    # short (see _version_choice_label).
    bank_col, question_col, refresh_col, version_col = st.columns([2, 3.5, 0.5, 1.6])
    with bank_col:
        st.selectbox(
            "Bank", bank_names, index=None, placeholder="Choose a bank", key="nav_bank",
            on_change=_on_bank_change, help="Which question bank the Question list shows. Picking one sends nothing by itself.",
        )
    bank_name = st.session_state.get("nav_bank")
    questions, labels = [], {}
    if bank_name:
        try:
            questions = _bank_browser().questions(bank_name)
            labels = _question_labels(bank_name)
        except (RuntimeError, ValueError) as exc:
            st.warning(f"Couldn't list the questions of '{bank_name}': {exc}")
    with question_col:
        # The option stays the path (what every handler and the agent note use); only its label shows more.
        st.selectbox(
            "Question", questions, index=None, format_func=lambda path: labels.get(path, path),
            placeholder="Choose a question" if bank_name else "Choose a bank first",
            key="nav_question", on_change=_on_question_change, args=(run,), disabled=not bank_name,
            help="Picking one only shows it in the preview; the agent hears which one with your next message. To work on it, ask in chat or use 'Switch to Planner'.",
        )
    with refresh_col:
        st.write("")
        if st.button("↻", help="Download this bank again from its remote: needed to see commits pushed from elsewhere since you chose it.", disabled=not bank_name):
            _bank_browser().forget()
            st.rerun()
    relative_path = st.session_state.get("nav_question")
    versions = []
    if bank_name and relative_path:
        try:
            versions = _bank_browser().versions(bank_name, relative_path)
        except (RuntimeError, ValueError) as exc:
            st.warning(f"Couldn't read the history of '{relative_path}': {exc}")
    with version_col:
        if versions:
            if not 0 <= (st.session_state.get("nav_version") or 0) < len(versions):
                st.session_state.nav_version = 0  # a stale index from another question's list
            st.selectbox(
                "Version", list(range(len(versions))), format_func=lambda i: _version_choice_label(versions, i),
                key="nav_version", on_change=_on_version_change, args=(run,),
                help="Any earlier commit of this question, shown in the preview panel only. The open session's commits come first, then main's.",
            )
        else:
            # No key on purpose: a keyed selectbox whose session value isn't
            # among its (empty) options is an error, not a blank.
            st.selectbox("Version", [], disabled=True, placeholder="Pick a question first")
    notice = st.session_state.get("navigation_notice")
    if notice:
        level, text = notice
        (st.warning if level == "warning" else st.info)(text)


def _render_agent_switch(run: dict) -> None:
    """
    "Talking to <agent>" and its Switch button, right below the box where
    the user types to the agents (Michele, 2026-09-30: back where it was,
    not in the Bank/Question row), plus the "Are you sure?" prompt when a
    switch would interrupt a Planner session.

    Drawn in the chat column but OUTSIDE the chat's fragment: a button
    inside it is rebuilt every time the chat redraws, and the label only
    needs to change on a handoff — the page's watcher (_watch_session, via
    _conversation_handed_off) sends the full-page rerun that redraws it then.

    Not drawn before the agents start: the chat panel's start buttons
    (_render_start_choice) are the choice then.
    """
    if not run["agents"].started:
        return
    records = run["agents"].records()
    current = current_agent(records)
    other = "planner" if current == "concierge" else "concierge"
    relative_path = st.session_state.get("nav_question")
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f"Talking to **{_NAVIGATION_AGENT_LABELS[current]}**", width="content")
        needs_question = other == "planner" and not relative_path
        st.button(
            f"Switch to {_NAVIGATION_AGENT_LABELS[other]}", key="nav_switch",
            on_click=_on_switch, args=(run, other), disabled=needs_question,
            help="Pick a question first — a Planner session is about one." if needs_question
            else "Move this conversation to the other agent.",
        )

    pending = st.session_state.get("pending_navigation")
    if pending is not None:
        previewable = [r for r in records if "xml" in r and r.get("branch_name")]
        on_question = previewable[-1].get("relative_path") if previewable else "this question"
        st.warning(
            f"Are you sure you want to interrupt the current session on **{on_question}**? "
            f"Everything committed so far stays on its branch with its PR open, so it can be resumed "
            f"later. Next: {pending.describe_target()}."
        )
        yes_col, no_col, _ = st.columns([1, 1, 4])
        if yes_col.button("Yes, interrupt it", key="nav_confirm_yes"):
            st.session_state.pending_navigation = None
            _send_navigation(run, pending)
            st.rerun()
        if no_col.button("No, stay", key="nav_confirm_no"):
            st.session_state.pending_navigation = None
            st.session_state.nav_restore_question = st.session_state.get("nav_committed_question")
            st.rerun()


def _planner_request_for_selection() -> NavigationRequest:
    """The question picked in the navigation row, as a request to work on it with the Planner — None when none is picked."""
    bank_name, relative_path = st.session_state.get("nav_bank"), st.session_state.get("nav_question")
    if not (bank_name and relative_path):
        return None
    return NavigationRequest(bank_name=bank_name, relative_path=relative_path, agent="planner")


def _conversation_handed_off(run: dict, records: list) -> bool:
    """
    Whether the conversation moved between the Concierge and the Planner
    since the page last drew the navigation row — its "Talking to" label
    (and Switch button) then needs the one full-page rerun that redraws it,
    since the row lives outside every fragment (see _render_navigation_row).
    Once per handoff, never on a cadence. Records the new agent as seen.

    NOT PART OF THE CHAT (2026-09-29): this check used to live inside
    _render_chat_fragment, but the chat panel can be hidden (Michele's three
    panel toggles), and a hidden chat is never drawn — so the label would
    have gone stale for as long as it stayed hidden. It lives in the page's
    one watcher (_watch_session), mounted whichever panels are on screen.
    """
    talking_to = current_agent(records)
    if run.get("seen_agent") == talking_to:
        return False
    run["seen_agent"] = talking_to
    return True


def _chat_moved_the_selection(run: dict, records: list) -> bool:
    """
    Whether the chat has taken the user to a bank or question the Bank and
    Question dropdowns don't show yet (ui/navigation_sync.py: Michele,
    2026-09-30, the dropdowns must follow the chat too). When so, the move
    is left in run["nav_chat_move"] for _render_navigation_row to apply —
    a widget's value can only be written before the widget is drawn, so
    it takes the one full-page rerun the watcher then sends.

    Each record is followed once (run["nav_followed"] is how far): see
    chat_move for why re-reading older records would undo the user's picks.
    """
    new_records = records[run.get("nav_followed", 0):]
    run["nav_followed"] = len(records)
    if not new_records:
        return False
    try:
        banks = list_known_banks()
    except RuntimeError:
        return False  # no bank configured: the row is off anyway
    move = chat_move(new_records, banks)
    if move is None:
        return False
    # Only somewhere NEW: the Planner's every draft of the question it is on
    # (or the Concierge's every survey of the bank it is in) is not a move.
    # Without this, a question the user picked meanwhile just to look at it
    # would be snapped back at the Planner's next draft.
    last_bank, last_question = run.get("nav_chat_last", (None, None))
    went_somewhere_new = move.bank_name != last_bank or (
        move.relative_path is not None and move.relative_path != last_question
    )
    run["nav_chat_last"] = (
        move.bank_name,
        move.relative_path if move.relative_path is not None
        else (last_question if move.bank_name == last_bank else None),
    )
    if not went_somewhere_new:
        return False
    if apply_move(move, st.session_state.get("nav_bank"), st.session_state.get("nav_question")) is None:
        return False
    run["nav_chat_move"] = move
    return True


def _follow_chat_move(run: dict) -> None:
    """
    Put the move the chat made (see _chat_moved_the_selection) into the
    Bank/Question dropdowns — called at the top of _render_navigation_row,
    before they are drawn. The question is shown only if the Question list
    has it: a brand-new question that exists only on its session's branch
    isn't in the list (it reads main), and a selectbox whose value is not
    among its options is an error, so it stays empty then.

    What the agent was last told about the user's own pick is cleared: the
    chat is now on the question the dropdowns show, so the next message
    must not carry an "[Interface note: the user is looking at ...]" line
    about the question they were looking at before.
    """
    move = run.pop("nav_chat_move", None)
    if move is None:
        return
    target = apply_move(move, st.session_state.get("nav_bank"), st.session_state.get("nav_question"))
    if target is None:
        return
    bank_name, relative_path = target
    if relative_path is not None:
        try:
            if relative_path not in _bank_browser().questions(bank_name):
                relative_path = None
        except (RuntimeError, ValueError):
            relative_path = None
    st.session_state.nav_bank = bank_name
    st.session_state.nav_question = relative_path
    st.session_state.nav_version = 0
    st.session_state.nav_committed_question = relative_path
    st.session_state.pop("nav_previewed", None)
    st.session_state.nav_told = None
    st.session_state.pending_navigation = None
