"""
The "Edit by hand" panel of the dev UI: one box (or form) per section of
the question on screen, the undo/restore buttons, and the save flow (Save
as commit, Save & tell Planner, Save & start Planner). The store behind
the boxes is ui/editor_store.py; where a save goes and the commit itself
are agents/app_service.py's. Laid out by ui/app.py.
"""

import streamlit as st

from agents.app_service import (
    SaveError,
    commit_hand_edit,
    current_agent,
    save_blocked,
    save_needs_a_choice,
    save_targets,
)
from agents.human_edit import based_on_current, changed_sections, hand_edit_message
from agents.navigation_request import NavigationRequest
from ui import live_typing
from ui.editor_autocommit import editor_autocommit_html
from ui.editor_store import (
    _add_tag_sections,
    _after_edit,
    _auto_preview_on,
    _built_edit,
    _change_field,
    _editor_box_height,
    _editor_display_order,
    _editor_extra_key,
    _editor_field_key,
    _editor_is_stale,
    _editor_problem,
    _export_edit,
    _field_value,
    _preview_edit,
    _redraw_boxes,
    _restore_all_fields,
    _restore_field,
    _saved_value,
    _seed_editor,
    _undo_field,
    _validate_edit,
)
from ui.keyed_section_editor import render_keyed_section
from ui.prt_editor import render_prt_editor
from ui.tab_state import _bank_browser


def _capture_field(field) -> None:
    """on_change of one box (an index, or "extra"): copy what the person just typed into the store (see _seed_editor)."""
    editor = st.session_state.editor
    generation = editor["generation"]
    key = _editor_extra_key(generation) if field == "extra" else _editor_field_key(generation, field)
    if _change_field(editor, field, st.session_state[key]):
        if field != "extra" and editor["labels"][field] == "QUESTIONTEXT":
            _add_tag_sections(editor)
        _after_edit(editor)


def _save_edit(run: dict, editor: dict) -> None:
    """
    The Save button: find where the edit goes, then commit it there
    (_commit_edit) — straight away when there's one obvious place holding
    the version the person started from, or after asking
    (editor["pending_save"], drawn by _render_pending_save) when there's a
    choice to make or a newer version would be replaced.

    Where it can go, and when a save may happen at all (only while the
    pipeline waits for the user's reply), are agents/app_service.py's
    save_targets and save_blocked.
    """
    blocked = save_blocked(run["agents"])
    if blocked:
        editor["status"] = ("warning", blocked)
        return
    if _built_edit(editor) is None:
        return
    try:
        options, from_record = save_targets(
            editor["record"], editor["relative_path"], editor["base_xml"], show_wait=st.spinner,
        )
    except SaveError as exc:
        editor["status"] = ("error", str(exc))
        return
    if not save_needs_a_choice(options, editor["base_xml"]):
        _commit_edit(run, editor, options[0], from_record)
    else:
        editor["pending_save"] = {"options": options, "from_record": from_record}
        editor["status"] = None


def _save_target_label(editor: dict, target) -> str:
    where = f"branch {target.branch_name}" if target.branch_name else "a new branch off main (its PR opens with the save)"
    if not based_on_current(editor["base_xml"], target.current_xml):
        where += " — holds a different version than the one you started from"
    return where


def _render_pending_save(run: dict, editor: dict) -> None:
    """The choice a save is waiting on: which branch, and/or "replace the different version there?"."""
    pending = editor.get("pending_save")
    if not pending:
        return
    options = pending["options"]
    generation = editor["generation"]
    if len(options) > 1:
        st.warning(f"This question has {len(options)} open sessions — choose which one gets your edit.")
        choice = st.radio(
            "Save on", list(range(len(options))), key=f"editor_save_choice_{generation}",
            format_func=lambda index: _save_target_label(editor, options[index]),
        )
    else:
        choice = 0
    target = options[choice]
    if not based_on_current(editor["base_xml"], target.current_xml):
        where = f"branch {target.branch_name}" if target.branch_name else "main"
        st.warning(
            f"You started from a different version than the one now on {where} — an older version, "
            f"or one that changed since you opened it. Saving replaces that version with yours; "
            f"the replaced one stays in the history (Version dropdown)."
        )
    confirm_col, cancel_col = st.columns(2)
    if confirm_col.button("💾 Save here", type="primary", key=f"editor_save_confirm_{generation}"):
        _commit_edit(run, editor, target, pending["from_record"])
    if cancel_col.button("Cancel", key=f"editor_save_cancel_{generation}"):
        editor["pending_save"] = None
        editor.pop("tell_planner", None)
        editor.pop("start_planner", None)
        st.rerun(scope="fragment")


def _commit_edit(run: dict, editor: dict, target, from_record: bool) -> None:
    """
    Commit the edit on `target` (agents/app_service.py's commit_hand_edit,
    which also puts it on the transcript for the preview and the editor to
    follow) — the editor then reloads from this new record, which carries
    the branch, so the next save goes straight there.
    """
    blocked = save_blocked(run["agents"])
    if blocked:
        editor["status"] = ("warning", blocked)
        return
    built = _built_edit(editor)
    if built is None:
        return
    xml, new_fields_text = built
    record = editor["record"]
    try:
        session = commit_hand_edit(
            run["agents"], record, target, from_record, editor["relative_path"], xml,
            editor["base_fields_text"], new_fields_text, show_wait=st.spinner,
        )
    except SaveError as exc:
        editor["status"] = ("error", str(exc))
        return
    if not from_record and record.get("bank_name"):
        # The navigation row's open-session listing is cached per bank; a
        # branch just made (or pushed to) must show in its Version list.
        _bank_browser().forget_open_sessions(record["bank_name"])
    # "Save & tell Planner": the message goes to the Planner as if typed —
    # the same AgentRun.reply as the chat box (see _render_chat_fragment).
    # Only the section names are said; the Planner's own per-turn resync
    # (agents/planning_session.py) puts the full diff in front of it.
    tell = editor.pop("tell_planner", None)
    if tell is not None:
        message = hand_edit_message(*changed_sections(editor["base_fields_text"], new_fields_text), tell["note"])
        if not run["agents"].reply(message):
            tell = None  # no prompt open any more: not told, and the message below says the usual
    editor["pending_save"] = None
    st.session_state.human_edit_preview = None
    where = f"branch {session.branch_name}" + (f" (PR: {session.pr_url})" if session.pr_url else "")
    # "Save & start Planner" (no agent running yet): start the agents,
    # straight on to the Planner for this question. The save has just made
    # its session the question's one open session, so resolve_navigation
    # resumes it without asking.
    start = editor.pop("start_planner", False)
    bank_name = record.get("bank_name") or st.session_state.get("nav_bank")
    if start and bank_name:
        run["agents"].start(then=NavigationRequest(
            bank_name=bank_name, relative_path=editor["relative_path"], agent="planner",
        ))
    st.session_state.editor_saved_message = (
        f"Saved as a commit on {where}, and the Planner has been told." if tell is not None else
        f"Saved as a commit on {where}; the Planner is opening on it." if start and bank_name else
        f"Saved as a commit on {where}. If a Planner session is on this question, it is told at your "
        f"next message; the Author starts from this version at the next build round."
    )
    st.session_state.editor_reload_requested = True  # re-seed from the just-committed version
    # The whole page when the agents just started, so the chat panel
    # swaps its start buttons for the conversation.
    st.rerun(scope="app" if start and bank_name else "fragment")


def _editor_needs_full_rerun(run: dict, records: list) -> bool:
    """
    The editor panel's lookout: whether the question in play has changed
    underneath the editor, which only the one kind of rerun that reaches it
    (a full-page one) can show. Asked by the page's watcher (_watch_session)
    whenever the log or the thread's state moves; until 2026-09-30 it was a
    fragment of its own, ticking every 2s (see ui/session_watch.py for why
    the page's timers became one).

    WHY THE EDITOR CAN'T NOTICE ON ITS OWN — CONFIRMED REAL, LIVE (Michele,
    2026-09-02): switching to a new question left the editable boxes showing
    the old one — not even the "newer version" notice appeared — until
    something in the panel happened to be clicked. _render_editor_fragment
    has no run_every on purpose (a text box redrawn on a timer reverts under
    the cursor — its own docstring), and a fragment without a timer only
    reruns on its own widgets or a full-page rerun; the chat and preview
    redraws are scoped to their own fragments and never reach it. So the
    noticing has to live in the watcher, and the only rerun it can send
    the editor from there is scope="app". A
    full-page rerun is the heavyweight option, which is exactly why this
    fires only on the rare events below, never on a cadence.

    FIRES ONLY WHEN A RERUN CAN'T LOSE ANYTHING TYPED: on a question SWITCH
    (_editor_is_stale — the boxes' content is for another question and gets
    reloaded, deliberately), or while the editor was never seeded at all (no
    boxes exist yet, so the panel fills in by itself once a question is in
    play, instead of sitting on "nothing to edit" until a click). NOT on a
    newer draft of the same question: a full-page redraw repaints each box
    from the store, so anything typed since the last on_change (a text box
    fires it on blur, not per keystroke) would be silently thrown away
    mid-edit — the exact loss the editor's no-timer design exists to
    prevent. That case keeps its existing behavior: the "press Reload"
    notice, on the panel's own next rerun.

    `editor_seen_draft` IS THE LOOP GUARD: _render_editor_fragment records
    which previewable record it last rendered against, and this only fires
    while that mark is behind — so a switched-to question the editor CAN'T
    seed (blank so far, or not editable here) costs one full-page rerun per
    new record instead of one every tick forever. It lives on the run dict
    rather than st.session_state so a new sitting starts with a clean mark
    instead of inheriting one that happens to match its first record.

    ALSO FIRES WHEN A BUILD ROUND STARTS OR ENDS (2026-09-30): the editor
    is read-only while the Author builds (AgentRun.build_running), and without this
    it would stay editable through a whole round, or greyed out after it,
    until a click. Nothing typed is lost: a round starts after the user
    has sent a message, and while it runs the boxes take no typing.
    `editor_seen_building` is its loop guard, set by the editor.
    """
    building = run["agents"].build_running(records)
    if run.get("editor_seen_building", False) != building:
        return True
    previewable = [r for r in records if "xml" in r]
    if not previewable:
        return False
    if run.get("editor_seen_draft") == len(previewable):
        return False
    editor = st.session_state.get("editor")
    return editor is None or _editor_is_stale(editor, previewable[-1])


# Pins the editor's "Send to preview" bar (a container keyed
# "editor_send_bar", which Streamlit gives the class st-key-editor_send_bar)
# to the bottom edge of the editor's scrolling box. position: sticky keeps
# it in the page flow — it sits at the end of the panel when scrolled to the
# bottom, and floats over the boxes above anywhere else. No background of
# its own (Michele, 2026-09-29): the first version painted the bar white,
# which in dark mode was a white box around the button; transparent, only
# the button itself shows, in the theme's own colours.
#
# THE STICKY GOES ON THE WRAPPER, NOT THE BAR (checked in a real browser,
# 2026-09-29, Streamlit 1.57): Streamlit wraps the keyed container in a
# div[data-testid="stLayoutWrapper"] exactly as tall as the bar, and a
# sticky element can only move within its parent — so sticky on the bar
# itself did nothing. The wrapper's parent is the whole panel.
_EDITOR_SEND_BAR_CSS = """
<style>
div[data-testid="stLayoutWrapper"]:has(> .st-key-editor_send_bar) {
  position: sticky;
  bottom: 0;
  z-index: 10;
  background: transparent;
  padding: 0.5rem 0;
}
</style>
"""


@st.fragment
def _render_editor_fragment(run: dict) -> None:
    """
    The "Edit by hand" panel — one text box per section of the question
    currently on screen (the same sections the Author writes, PRT/QTEST as
    their compact spec), plus Preview / Validate / Save-as-commit / Reload.
    Michele's ask (2026-08-26): edit the question directly during the
    Planner conversation, see it in the preview, save it as a commit the
    agents work from next. The logic is agents/human_edit.py; this is only
    the widgets.

    A FRAGMENT WITH NO TIMER, DELIBERATELY: the chat and preview fragments
    tick on their own (1s/3s); a text box inside a ticking fragment is
    redrawn under the cursor while you type — the same reason the sidebar
    sliders live outside those fragments. So this one reruns only on its
    own button clicks — plus the full-page rerun its watcher fires when the
    session moves on to a DIFFERENT question (see
    _editor_needs_full_rerun), on which the boxes reload from the new
    question automatically (since 2026-09-02; before that, switching
    questions left the old one's fields sitting on screen with no notice at
    all). The price that remains, kept deliberately: a newer draft of the
    SAME question still isn't noticed until one of this panel's own reruns,
    which then says so (the "newer version" notice below) rather than
    reseeding over unsaved edits.
    Those neighbouring ticks still reach this panel's boxes in the browser
    — see _seed_editor for the blank-boxes bug that showed, and the
    store-plus-value= design that answers it.

    OPENED WITH A TOGGLE, BETWEEN CHAT AND PREVIEW (Michele's layout call):
    a third column that can be shown or hidden, so chat, editor and preview
    can all be on screen at once — see _render_active_session.
    """
    title_col, toggle_col = st.columns([1, 1], vertical_alignment="center")
    title_col.subheader("Edit by hand")
    # Next to the title, inside the panel (Michele, 2026-09-29).
    # Labelled "Real-time preview" since 2026-09-30 (Michele); the code and
    # comments still call it the automatic preview. On by default (Michele,
    # 2026-09-30); setdefault rather than value=True, because a keyed
    # widget whose state is also written elsewhere warns on value=.
    st.session_state.setdefault("editor_auto_preview", True)
    auto_preview = toggle_col.toggle(
        "Real-time preview", key="editor_auto_preview", on_change=_on_auto_preview_change,
        help="The preview follows your edits by itself, nothing saved: text boxes as you type (within "
             "a few seconds), the PRT, input and test forms when you leave a field. Off: use "
             "'Send to preview'.",
    )
    # While it is on, the box being typed in hands its text over every
    # couple of seconds, not only when you leave it (Michele, 2026-09-30:
    # "it does not update while I'm typing") — see ui/editor_autocommit.py.
    st.html(editor_autocommit_html(auto_preview), unsafe_allow_javascript=True)
    records = run["agents"].records()
    # Read-only while the Author builds (Michele, 2026-09-30) — see
    # AgentRun.build_running. Recorded before any early return: it is the
    # watcher's loop guard (see _editor_needs_full_rerun).
    read_only = run["agents"].build_running(records)
    run["editor_seen_building"] = read_only
    previewable = [r for r in records if "xml" in r]
    if not previewable:
        st.caption("Nothing to edit yet — this fills in once a question is in play.")
        return
    latest, draft_number = previewable[-1], len(previewable)
    # The watcher's loop guard — see _editor_needs_full_rerun. Set
    # before any early return below, so a question this panel can't seed
    # doesn't make the watcher fire again every tick.
    run["editor_seen_draft"] = draft_number

    editor = st.session_state.get("editor")
    if editor is not None and _editor_is_stale(editor, latest):
        # The session moved on to a DIFFERENT question — reload the boxes
        # from it automatically instead of showing the "press Reload" notice
        # (Michele, 2026-09-02, live: switching questions left the old one's
        # fields on screen). Only this local variable is dropped, NOT
        # st.session_state.editor: _seed_editor still needs the old store as
        # `previous` for the generation bump, or the new question's boxes
        # would reuse the old boxes' widget keys and keep showing question
        # A's text under question B's labels (a widget that already has
        # state ignores a changed value= — see _seed_editor).
        editor = None
    if editor is None or st.session_state.pop("editor_reload_requested", False):
        if not latest["xml"].strip():
            st.caption("This question has no content yet — nothing to edit until a first draft exists.")
            return
        try:
            _seed_editor(latest, draft_number)
        except ValueError as exc:
            st.warning(f"This question can't be edited here: {exc}")
            return
        editor = st.session_state.editor
    elif editor["draft_number"] != draft_number:
        st.info(
            f"A newer version (#{draft_number}) is on screen — you're editing #{editor['draft_number']}. "
            f"Your unsaved edits stay until you load it."
        )
        if st.button(f"↻ Load #{draft_number}", help="Throw away unsaved edits and load the boxes from the version on screen now."):
            st.session_state.editor_reload_requested = True
            st.rerun(scope="fragment")
    if read_only:
        st.info("The Author is building — the boxes are read-only until it finishes.")

    # value= from the store on every draw, on_change back into it — see
    # _seed_editor for why neither half is optional.
    # Each PRT gets Moodle's layout (_render_prt_section); each INPUT and
    # QTEST a form with its keys fixed (_render_keyed_section).
    # Every section folds away on its own (Michele, 2026-09-30), and the
    # question tests fold away TOGETHER, as one section with a tab per test.
    # Tabs because Streamlit can't put an expander inside an expander; tabs
    # inside one are allowed, and give each test its own subsection.
    qtest_indices = [i for i, label in enumerate(editor["labels"]) if label.startswith("QTEST ")]
    for index in _editor_display_order(editor["labels"]):
        label = editor["labels"][index]
        if label.startswith("PRT "):
            _render_prt_section(editor, index, read_only)
        elif label.startswith("INPUT "):
            with st.expander(label, expanded=False):
                _render_keyed_section(editor, index, read_only)
        elif label.startswith("QTEST "):
            if index == qtest_indices[0]:
                with st.expander(f"Question tests ({len(qtest_indices)})", expanded=False):
                    tabs = st.tabs([f"Test {editor['labels'][i].split(' ', 1)[1]}" for i in qtest_indices])
                    for tab, qtest_index in zip(tabs, qtest_indices):
                        with tab:
                            _render_keyed_section(editor, qtest_index, read_only)
        else:
            with st.expander(label, expanded=False):
                _render_text_section(editor, index, read_only)
    # No free "New sections" box any more (Michele, 2026-09-30: "I don't
    # understand this. Let's take it out"): a new INPUT or PRT appears by
    # itself when the question text gets its tag — see _add_tag_sections.

    # Two rows of two (Michele, 2026-09-30: "Save locally" joins these; four
    # in one row squashed each into a two-line button at the editor's width).
    validate_col, save_col = st.columns(2)
    export_col, restore_col = st.columns(2)
    if validate_col.button("✅ Validate", width="stretch", help="Run the STACK API check on this edit — the same check a build round runs."):
        # A spinner while the check runs — it takes seconds, and a button
        # that shows nothing meanwhile looks broken (Michele, 2026-09-30).
        # Drawn in the button's own column: at the panel's current spot it
        # landed out of sight, under the pinned bar (browser check).
        with validate_col, st.spinner("Validating…"):
            _validate_edit(editor)
    # Tertiary — quieter than its neighbours (Michele, 2026-09-30): while
    # talking to the Planner, "Save & tell Planner" in the pinned bar is the
    # usual way; this is for saving without telling any agent.
    if save_col.button(
        "💾 Save as commit", type="tertiary", width="stretch", disabled=read_only,
        help="Commit this edit as a human edit, without telling any agent: on the question's open session "
             "branch, or on a new branch (with its PR) if it has none. Only while the pipeline is waiting "
             "for your reply.",
    ):
        # A plain save tells no one and starts nothing, even after a
        # cancelled "Save & tell Planner" / "Save & start Planner".
        editor.pop("tell_planner", None)
        editor.pop("start_planner", None)
        _save_edit(run, editor)
    if export_col.button(
        "⬇ Save locally", width="stretch",
        help="Write this question — as edited here, saved or not — to a file you can import into Moodle, "
             "and say where to upload it.",
    ):
        _export_edit(editor)
    if restore_col.button(
        "⟲ All back to last save", width="stretch", disabled=read_only,
        help="Every box back to the latest saved version. ↶ Undo on a box takes it back for that box.",
    ):
        _restore_all_fields(editor)
        st.rerun(scope="fragment")
    _render_pending_save(run, editor)
    _render_editor_notice(editor)

    # Last in the panel and pinned to its bottom edge, so it is on screen
    # wherever the panel is scrolled (Michele, 2026-09-29: "show at the
    # bottom. Always visible") — see _EDITOR_SEND_BAR_CSS. Drawn inside this
    # fragment, after the editor is loaded, on purpose: its earlier place
    # above the panel was drawn before the editor existed on the first run,
    # came out disabled, and stayed that way, since typing reruns only this
    # panel — confirmed live the same day ("the button is unclickable").
    # "Save & tell Planner" (Michele, 2026-09-30): only while the user is
    # talking to the Planner — the Concierge doesn't work on a question's
    # content, so there's nothing for it to be told. Its optional note sits
    # just above the pinned bar, not in it: the bar floats over the boxes,
    # and a text box floating there would cover more of them.
    # Only once this page has started its agents: before that there is no
    # Planner to tell. (Found 2026-09-30 while measuring the page, when the
    # log was still shared by every session on the machine: another tab's
    # Planner message showed this AND "Save & start Planner" at once, one
    # column for two buttons, and the panel crashed, taking the chat and
    # the watcher below it along.)
    tell_shown = run["agents"].started and current_agent(records) == "planner" and not run["agents"].finished
    if tell_shown:
        note = st.text_input(
            "Note for Planner (optional)", key=f"editor_tell_note_{editor['generation']}", disabled=read_only,
            placeholder="Note for Planner, sent with your edit (optional)", label_visibility="collapsed",
        )

    st.html(_EDITOR_SEND_BAR_CSS)
    with st.container(key="editor_send_bar"):
        # Alarm, then ⬅ Save & tell Planner, then Send to preview ➜ — each
        # only when it has a job (Michele, 2026-09-30: no "Send to preview"
        # while the real-time preview already follows every edit).
        problem = _editor_problem(editor)
        show_send = not auto_preview
        # Before any agent runs, the left button starts the Planner on the
        # saved edit instead (Michele, 2026-09-30) — see _render_start_choice.
        start_shown = not run["agents"].started
        widths = ([1] if problem else []) + ([3] if tell_shown or start_shown else []) + ([3] if show_send else [])
        columns = iter(st.columns(widths, vertical_alignment="center")) if widths else iter(())
        if problem:
            with next(columns):
                _render_editor_alarm(*problem)
        if tell_shown:
            tell_col = next(columns)
            at_pause = bool(records) and records[-1]["event"] == "build_round_pause"
            if read_only or not run["agents"].awaiting:
                why_not = "Wait until it's your turn to reply — the Planner can only be told then."
            elif at_pause:
                why_not = "The build is paused on a settings change — answer that first."
            else:
                why_not = ""
            if tell_col.button(
                "⬅ Save & tell Planner", type="primary", width="stretch", disabled=bool(why_not),
                help=why_not or "Commit this edit, then tell the Planner which fields you changed (plus your note). "
                                "It gets the full change too, and won't start the Author unless you ask.",
            ):
                editor["tell_planner"] = {"note": note}
                _save_edit(run, editor)  # on success _commit_edit sends the message and reruns
                if not editor.get("pending_save"):
                    editor.pop("tell_planner", None)  # the save stopped short: nothing to tell
        if start_shown and next(columns).button(
            "⬅ Save & start Planner", type="primary", width="stretch",
            help="Commit this edit — on the question's open session, or on a new branch with its PR if it has "
                 "none — then open the Planner on it. The Planner's opening reply is a real, billed call.",
        ):
            editor["start_planner"] = True
            _save_edit(run, editor)  # on success _commit_edit starts the agents and reruns
            if not editor.get("pending_save"):
                editor.pop("start_planner", None)
        # Primary (the theme's accent colour) and pointing at the preview
        # panel, to its right (Michele, 2026-09-30: "more visible, with an
        # arrow to the right").
        if show_send and next(columns).button(
            "Send to preview  ➜", type="primary", width="stretch", on_click=_open_preview_for_send,
            help="Show this edit in the preview panel, without saving anything. Opens the panel if it's hidden.",
        ):
            _preview_edit(editor)
            # A click reruns only this panel; the preview COLUMN only appears
            # on a full-page run — so one of those, only when it was hidden.
            st.rerun(scope="app" if st.session_state.pop("send_opened_preview", False) else "fragment")


def _open_preview_for_send() -> None:
    """
    on_click of "Send to preview": with the Live preview panel hidden, turn
    its toggle on (Michele, 2026-09-30) — sending to a hidden panel would
    look like the button did nothing. A callback, because it runs before
    any widget is drawn: the one moment a toggle's key may be written.
    """
    if not st.session_state.get("show_preview"):
        st.session_state.show_preview = True
        st.session_state.send_opened_preview = True


def _render_text_section(editor: dict, index: int, read_only: bool = False) -> None:
    """One section as a plain text box, with its ↶ Undo / ⟲ buttons — greyed out when `read_only`."""
    label = editor["labels"][index]
    st.text_area(
        label, value=editor["values"][index], key=_editor_field_key(editor["generation"], index),
        height=_editor_box_height(label), on_change=_capture_field, args=(index,), disabled=read_only,
        # The expander around it already shows the label. Collapsed, not
        # removed: it stays the box's aria-label, which the live colours
        # (ui/editor_highlight.py) pick their boxes by.
        label_visibility="collapsed",
    )
    _render_field_buttons(editor, index, read_only)


def _commit_prt_edit(index: int, body: str, redraw: bool) -> None:
    """
    A change made in the PRT editor (ui/prt_editor.py), written into the
    store as that PRT's spec text — through _change_field, like typing, so
    ↶ Undo, "Back to last save" and automatic preview treat it the same.
    `redraw` after a structural change (a node added or deleted), so every
    widget is drawn fresh from the new text.
    """
    editor = st.session_state.editor
    if _change_field(editor, index, body):
        if redraw:
            _redraw_boxes(editor)
        _after_edit(editor)


def _render_prt_section(editor: dict, index: int, read_only: bool = False) -> None:
    """
    One PRT, laid out like Moodle's form (Michele, 2026-09-29: the spec
    text was "completely unusable for a human user"). A PRT whose text
    doesn't parse gets the plain box, so it can be repaired. No "Show as
    text" switch (Michele, 2026-09-30: not needed).
    """
    label = editor["labels"][index]
    generation = editor["generation"]
    with st.expander(label, expanded=False):
        drawn = render_prt_editor(
            label.split(" ", 1)[1],
            get_body=lambda: st.session_state.editor["values"][index],
            commit=lambda body, redraw: _commit_prt_edit(index, body, redraw),
            key_prefix=f"prt_{generation}_{index}", disabled=read_only,
        )
        if not drawn:
            st.warning("This PRT's text doesn't read as a PRT yet — fix it in the box below.")
            _render_text_section(editor, index, read_only)
        else:
            _render_field_buttons(editor, index, read_only)


def _render_keyed_section(editor: dict, index: int, read_only: bool = False) -> None:
    """
    One INPUT or QTEST section as a form: each KEY a fixed label, only its
    value editable (Michele, 2026-09-30) — see ui/keyed_section_editor.py.
    Drawn inside whatever holds it (an INPUT's expander, a test's tab — see
    _render_editor_fragment); the plain box whenever the text doesn't read
    as this kind of section. No "Show as text" switch (Michele, 2026-09-30).
    """
    label = editor["labels"][index]
    kind = label.split(" ", 1)[0]
    drawn = render_keyed_section(
        kind,
        get_body=lambda: st.session_state.editor["values"][index],
        commit=lambda body, redraw: _commit_prt_edit(index, body, redraw),  # not PRT-specific: any section's text
        key_prefix=f"keyed_{editor['generation']}_{index}",
        input_names=[other.split(" ", 1)[1] for other in editor["labels"] if other.startswith("INPUT ")],
        prt_names=[other.split(" ", 1)[1] for other in editor["labels"] if other.startswith("PRT ")],
        disabled=read_only,
    )
    if not drawn:
        st.warning(f"This {kind}'s text doesn't read as `KEY: value` lines yet — fix it in the box below.")
        _render_text_section(editor, index, read_only)
    else:
        _render_field_buttons(editor, index, read_only)


def _render_editor_notice(editor: dict) -> None:
    """
    The editor's latest ordinary message ("your edit is in the preview",
    "saved", where an export went) — one small line at the bottom. Problems
    don't show here: they are the red alarm beside "Send to preview" (see
    _render_editor_alarm).
    """
    status = editor.get("status")
    if status and not _editor_problem(editor):
        kind, message = status
        st.caption(("✅ " if kind == "success" else "ℹ️ ") + message)


# The alarm is a small red button. Streamlit gives a keyed container the
# class st-key-<key>; the rule colours the popover's own button inside it.
_EDITOR_ALARM_CSS = """
<style>
.st-key-editor_alarm button {
  background-color: #d93025;
  border-color: #d93025;
  color: #ffffff;
}
</style>
"""


def _render_editor_alarm(kind: str, message: str) -> None:
    """
    The editor's error or warning as a small red 🚨 button that opens the
    full message (Michele, 2026-09-30: "the error log occupies too much
    space ... a small red alarm button that appears only if errors are
    there"). It sits in the pinned bar beside "Send to preview", so it is
    on screen wherever the panel is scrolled — the reason the message used
    to be drawn twice, at both ends.
    """
    st.html(_EDITOR_ALARM_CSS)
    with st.container(key="editor_alarm"):
        with st.popover("🚨", help="Something needs fixing — click to read it."):
            (st.error if kind == "error" else st.warning)(message)


def _render_field_buttons(editor: dict, field, read_only: bool = False) -> None:
    """↶ Undo and ⟲ Back to last save under one box — each greyed out when it has nothing to do, or `read_only`."""
    generation = editor["generation"]
    undo_col, restore_col, _ = st.columns([1, 2, 1])
    if undo_col.button(
        "↶ Undo", key=f"editor_undo_{generation}_{field}", disabled=read_only or not editor["history"].get(field),
        help="Back to what this box held before its latest change (a change counts when you leave the box).",
    ):
        _undo_field(editor, field)
        st.rerun(scope="fragment")
    if restore_col.button(
        "⟲ Back to last save", key=f"editor_restore_{generation}_{field}",
        disabled=read_only or _field_value(editor, field) == _saved_value(editor, field),
        help="This box back to the latest saved version. ↶ Undo takes it back.",
    ):
        _restore_field(editor, field)
        st.rerun(scope="fragment")


def _capture_live() -> None:
    """
    live typing (ui/live_typing.py): on_change of the hidden field the page's script
    fills with the text being typed in a box. Keeps it as that box's
    preview-only override when it is current, and refreshes the preview.
    """
    editor = st.session_state.get("editor")
    if editor is None or not _auto_preview_on():
        return
    parsed = live_typing.parse_live_message(st.session_state.get(live_typing.CHANNEL_KEY, ""))
    live = editor.setdefault("live", {})
    if live_typing.accept_live_message(live, editor["generation"], len(editor["values"]), parsed) is not None:
        _preview_edit(editor, automatic=True, live=True)


@st.fragment
def _render_live_channel() -> None:
    """
    live typing (ui/live_typing.py): the hidden one-line field and the script that
    fills it. A fragment OF ITS OWN, on purpose: its hand-overs rerun only
    this, never the editor — so the box being typed in is never redrawn.
    """
    st.html(live_typing.CHANNEL_CSS)
    st.html(live_typing.live_typing_html(), unsafe_allow_javascript=True)
    # Its own key doubles as the CSS class (st-key-<key>) that hides it and
    # that the script finds it by.
    st.text_input("live typing channel", key=live_typing.CHANNEL_KEY, on_change=_capture_live,
                  label_visibility="collapsed")


def _on_auto_preview_change() -> None:
    """Turning "Automatic preview" on shows the current edit straight away, rather than at the next change."""
    editor = st.session_state.get("editor")
    if editor is not None and _auto_preview_on():
        _preview_edit(editor, automatic=True)
