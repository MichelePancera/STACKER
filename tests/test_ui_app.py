"""Regression guards for the dev UI (ui/app.py and the page modules it lays
out), one per live-confirmed defect.

Testing style note, for every test in this file: importing ui.app would
execute Streamlit page code, so — same convention as this suite's prompt
presence tests — each test asserts its CONTRACT on the page's source
itself: the load-bearing construct exists, in the place it must be. Since
the split of 2026-10-02 (cleanup review F1) "the page's source" is every
module in PAGE_FILES, and _function_source finds a function in whichever
file defines it. What the page does with the agents is tested for real in
tests/test_app_service.py (cleanup review D4).

The defects on guard:
- 2026-09-01: `streamlit run ui/app.py` launched away from the repo root
  died at import time with ModuleNotFoundError: No module named 'agents' —
  Streamlit puts the SCRIPT'S folder (ui/) on sys.path, not the repo root,
  so the agents imports only worked when the launch directory happened to
  be the root. The fix is an explicit sys.path bootstrap at the top.
- 2026-09-02: switching to a new question left the "Edit by hand" boxes
  showing the OLD question's fields, with no notice, until something was
  clicked — the editor fragment has no refresh timer of its own (typing
  protection) and nothing else ever reran it. The fix is a separate
  timered watcher fragment plus an automatic reload on a question switch
  (since 2026-09-30, a check inside the page's one watcher).
- 2026-09-29: that watcher, drawn BEFORE the editor, restarted the page on
  every full-page run before the editor could seed — an endless fade loop
  that also swallowed chat messages. The fix is drawing it after the editor.
- 2026-09-30: five timered fragments redrew the page ~4 times a second even
  while idle — the UI felt sluggish. The fix is one watcher that redraws
  only what changed (ui/session_watch.py).
"""
import os
import re

_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_PATH = os.path.join(_REPO, "ui", "app.py")
SERVICE_PATH = os.path.join(_REPO, "agents", "app_service.py")

# The page: ui/app.py lays it out, these draw its parts (cleanup review F1).
PAGE_FILES = [
    os.path.join(_REPO, "ui", f"{name}.py")
    for name in ("app", "tab_state", "navigation_row", "chat_panel", "editor_panel", "editor_store",
                 "preview_panel", "settings_sidebar")
]

# Between two files in ui_source(): a top-level `def`, so a function at the
# end of one file can't run on into the next file's docstring and imports.
_FILE_BOUNDARY = "\ndef _end_of_file():\n    pass\n"


def ui_source() -> str:
    """The whole page's source, every module in PAGE_FILES, app.py first."""
    return _FILE_BOUNDARY.join(open(path, encoding="utf-8").read() for path in PAGE_FILES)


def store_source() -> str:
    """agents/editor_store.py: the "Edit by hand" store, out of ui/ since 2026-10-07 (web app phase 0)."""
    return open(os.path.join(_REPO, "agents", "editor_store.py"), encoding="utf-8").read()


def page_file_source(name: str) -> str:
    """One page module's source, e.g. page_file_source("navigation_row")."""
    return open(os.path.join(_REPO, "ui", f"{name}.py"), encoding="utf-8").read()


def _function_source(source: str, name: str) -> str:
    """One top-level function's source: its `def` line up to the file's next
    top-level `def` or decorator — so an assertion about function A can't be
    accidentally satisfied by similar-looking code in function B."""
    match = re.search(rf"^def {name}\(.*?(?=^@|^def |\Z)", source, re.M | re.S)
    assert match, f"the page no longer defines {name}()"
    return match.group(0)


def test_app_bootstraps_the_repo_root_onto_sys_path_before_importing_agents():
    source = open(APP_PATH, encoding="utf-8").read()
    bootstrap = source.find("sys.path.insert(0, _REPO_ROOT)")
    # A real import STATEMENT starts its line — .find("from agents") would
    # also match the bootstrap's own explanatory comment, which quotes the
    # import it exists to protect (how this test failed on first run).
    first_agents_import = re.search(r"^from agents", source, re.M)
    assert bootstrap != -1, "ui/app.py lost its sys.path bootstrap - launching outside the repo root will crash"
    assert first_agents_import is not None
    assert bootstrap < first_agents_import.start(), "the bootstrap must run before the first agents import"


def test_the_page_has_exactly_one_timer_and_it_is_the_watcher():
    """2026-09-30, measured (Michele: "the UI is not running smooth"): five
    fragments ticked on their own timers, so the browser redrew the page ~4
    times a second even while idle (see ui/session_watch.py). One timer is
    left — the watcher, which redraws only what changed. A new run_every
    anywhere in the page brings the churn back."""
    source = ui_source()
    timers = re.findall(r'@st\.fragment\(run_every="[^"]+"\)\s*\ndef (\w+)\(', source)
    assert timers == ["_watch_session"], f"timered fragments: {timers} - only the watcher may tick"
    assert source.count("@st.fragment(run_every=") == 1, "a second timered fragment crept in"
    # The editor must stay timer-less: a text box redrawn on a timer reverts
    # under the cursor while typing (2026-09-02, the constraint the watcher
    # exists to work around).
    assert re.search(r"@st\.fragment\s*\ndef _render_editor_fragment\(", source)
    # The chat and the preview are plain fragments, each with the hidden
    # button the watcher clicks to redraw it.
    for name, panel in (("_render_chat_fragment", "chat"), ("_render_preview_fragment", "preview")):
        assert re.search(rf"@st\.fragment\s*\ndef {name}\(", source), f"{name} is no longer a plain fragment"
        assert f'key=POKE_KEYS["{panel}"]' in _function_source(source, name), f"{name} lost its poke button"


def test_the_watcher_is_mounted_last_and_only_when_something_can_change():
    """Mounted after the editor (2026-09-29, live: a watcher drawn BEFORE the
    editor restarted the page before the editor could seed — an endless fade
    loop that also swallowed chat messages), and only once an agent has
    started or the editor is open: before that nothing can change without a
    full-page rerun, so nothing should tick (2026-09-30)."""
    source = ui_source()
    layout = _function_source(source, "_render_active_session")
    watcher_at = layout.find("_watch_session(run, show_editor)")
    assert watcher_at != -1, "the watcher isn't mounted"
    assert watcher_at > layout.find("_render_editor_fragment(run)"), "drawn before the editor - endless fade loop"
    assert watcher_at > layout.rfind("_render_preview_fragment(run)"), "drawn last, so a full-page run draws the page first"
    assert watcher_at > layout.find("if show_chat:") and 'if run["agents"].started or show_editor:' in layout, (
        "the watcher must not depend on the chat being shown, and must not tick before anything can change"
    )
    assert "st.html(POKE_CSS)" in layout, "the poke buttons would show on the page"


def test_the_watcher_acts_once_per_change_and_never_loops():
    """The watcher stores the stamp BEFORE any rerun, and returns at once
    while it hasn't moved — so a full-page run it sends finds nothing to do,
    and no condition can become a loop. Its one full-page rerun is only for
    what lives outside the chat and preview; those two are poked instead."""
    source = ui_source()
    watcher = _function_source(source, "_watch_session")
    guard = watcher.find("if stamp == before:")
    stored = watcher.find('run["watch_stamp"] = stamp')
    rerun = watcher.find('st.rerun(scope="app")')
    assert -1 < guard < stored < rerun, "the stamp must be checked, then stored, before any rerun"
    assert watcher.count("st.rerun") == 1
    assert "show_editor and _editor_needs_full_rerun(run, records)" in watcher, (
        "the editor's checks must only run while it is on screen - a hidden editor never "
        "updates its marks, so they would fire on every new log line"
    )
    assert "poke_html(panels" in watcher


def test_the_editor_check_only_fires_when_a_rerun_cannot_lose_typed_text():
    """The full-page rerun repaints every editor box from the store, throwing
    away anything typed since the last on_change (a text box fires it on
    blur, not per keystroke). So the editor asks for one ONLY on a question
    switch, a never-seeded editor, or a build starting/ending — never merely
    because a newer draft of the same question arrived — and only while its
    marks are behind (editor_seen_draft / editor_seen_building)."""
    source = ui_source()
    check = _function_source(source, "_editor_needs_full_rerun")
    assert "st.rerun" not in check, "the check decides; only the watcher reruns"
    assert re.search(r'if run\.get\("editor_seen_building", False\) != building:\s*\n\s*return True', check), (
        "the build-state check lost its loop guard"
    )
    assert re.search(r'if run\.get\("editor_seen_draft"\) == len\(previewable\):\s*\n\s*return False', check), (
        "the check lost its loop guard - an unseedable question would fire on every change"
    )
    assert "return editor is None or _editor_is_stale(editor, previewable[-1])" in check, (
        "no longer guarded by exactly 'unseeded or different question' - firing on a "
        "same-question newer draft loses mid-typing text"
    )


def test_the_editor_reloads_from_a_switched_question_on_its_own():
    """The other half of the 2026-09-02 fix: once the watcher gets the editor
    fragment to rerun, a stale editor (different question) must join the
    reseed path automatically instead of showing the press-Reload notice, and
    the fragment must record which record it rendered against (the watcher's
    loop guard) before any early return."""
    source = ui_source()
    editor_source = _function_source(source, "_render_editor_fragment")
    assert 'run["editor_seen_draft"] = draft_number' in editor_source, (
        "the editor no longer records what it last rendered against - the "
        "watcher's loop guard is broken"
    )
    assert re.search(
        r"if editor is not None and _editor_is_stale\(editor, latest\):", editor_source
    ), "the editor no longer auto-reloads when the question in play changes"
    # Question identity is relative_path, same as everywhere else in the file.
    stale_check = _function_source(store_source(), "editor_is_stale")
    assert 'editor["relative_path"] != latest.get("relative_path")' in stale_check


# --- the navigation row (2026-09-09) ------------------------------------------
#
# Bank / Question / Version dropdowns and the Concierge<->Planner switch,
# above the chat — see the section comment in ui/app.py and
# agents/navigation_request.py. Same source-contract style as the tests
# above: the load-bearing constructs, in the functions they must be in.

def test_the_navigation_row_exists_and_is_mounted_above_the_chat():
    source = ui_source()
    layout = _function_source(source, "_render_active_session")
    assert "_render_navigation_row(run)" in layout, "the navigation row is no longer rendered"


def test_banks_and_questions_come_from_the_shared_helpers_never_a_hardcoded_path():
    """CLAUDE.md's rule: resolve a bank by name via agents/question_banks.py, never a path baked in.
    Since cleanup review D4 every listing is agents/app_service.py's BankBrowser (resolved by name there,
    tests/test_app_service.py); the page only asks it."""
    source = ui_source()
    row = _function_source(source, "_render_navigation_row")
    assert "_bank_browser().bank_names()" in row and "_bank_browser().questions(bank_name)" in row
    assert "_bank_browser().versions(bank_name, relative_path)" in row
    navigation_section = page_file_source("navigation_row")
    assert "question-banks" not in navigation_section
    assert "C:/" not in navigation_section and "C:" + chr(92) not in navigation_section
    service = open(SERVICE_PATH, encoding="utf-8").read()
    browser = service[service.index("class BankBrowser"):]
    assert browser.count("bank = resolve_bank(bank_name)") >= 5 and "layout=bank.layout" in browser


def test_a_selection_is_refused_not_queued_while_no_prompt_is_open():
    """A request queued blind is consumed by whatever prompt comes next — which might be the build-round pause.
    The refusal itself is AgentRun.send_navigation's (tests/test_app_service.py); the page says so instead of queueing."""
    source = ui_source()
    send = _function_source(source, "_send_navigation")
    assert 'if not run["agents"].send_navigation(request):' in send
    assert send.index("send_navigation(request)") < send.index("navigation_notice = (")
    assert "input_queue" not in source, "the page must not reach into the run's channel"


def test_only_a_live_planner_session_gets_the_are_you_sure_prompt():
    source = ui_source()
    propose = _function_source(source, "_propose_navigation")
    assert 'if run["agents"].current_agent() == "planner":' in propose
    assert "st.session_state.pending_navigation = request" in propose
    assert "_send_navigation(run, request)" in propose
    row = _function_source(source, "_render_agent_switch")  # moved with the switch, 2026-09-30
    assert "Are you sure you want to interrupt the current session" in row
    assert "Yes, interrupt it" in row and "No, stay" in row


def test_a_bank_pick_alone_sends_nothing():
    source = ui_source()
    on_bank = _function_source(source, "_on_bank_change")
    assert "_send_navigation" not in on_bank and "_propose_navigation" not in on_bank

def test_a_question_or_version_pick_only_previews_and_sends_nothing():
    """
    Michele, 2026-09-29: "I don't want to create new branches/PRs unless the
    user specifies it." A pick used to be a navigation request, and with no
    open session the Concierge filed an issue and opened a branch and PR for
    it — four issues and three PRs in one bank, from just looking. Now a
    pick fills the preview and records what is shown, nothing else.
    """
    source = ui_source()
    for handler in ("_on_question_change", "_on_version_change"):
        body = _function_source(source, handler)
        assert "_send_navigation" not in body and "_propose_navigation" not in body, f"{handler} must not message an agent"
        assert "input_queue" not in body
        assert "_preview_version(run, bank_name, relative_path," in body
        assert "st.session_state.nav_previewed = " in body


def test_the_selection_reaches_the_agent_with_the_next_chat_message():
    """The other half: what the user previews is prepended to their next line, once, and never at the build-round pause (whose text is discarded).
    Since 2026-10-02 the pause is a Continue button with its own branch, drawn
    before the reply box's, so the note can't be sent (and lost) there."""
    source = ui_source()
    note = _function_source(source, "_selection_note")
    assert 'previewed == st.session_state.get("nav_told")' in note, "the note must be sent only when the selection changed"
    assert "return selection_note(bank_name, relative_path, version)" in note  # its wording: tests/test_app_service.py
    chat = _function_source(source, "_render_chat_fragment")
    assert "note = _selection_note()" in chat
    assert chat.index('records[-1]["event"] == "build_round_pause"') < chat.index('st.chat_input("Your reply")')
    assert "agents.reply(user_message, note=note)" in chat  # logged apart, sent together: tests/test_app_service.py
    assert 'st.session_state.nav_told = st.session_state.get("nav_previewed")' in chat
    # A switch carries the selection itself, so the next line mustn't repeat it.
    assert 'st.session_state.nav_told = st.session_state.get("nav_previewed")' in _function_source(source, "_send_navigation")


def test_the_row_downloads_a_bank_once_and_then_reads_locally():
    """
    2026-09-29, measured on a real bank: each git fetch ~1.7s, and every
    pick paid at least one. The download-once rule is BankBrowser's
    (tests/test_app_service.py); the page must keep ONE browser for the tab,
    show its downloads with a spinner, and clear it only on the refresh button.
    """
    source = ui_source()
    browser = _function_source(source, "_bank_browser")
    assert 'if "bank_browser" not in st.session_state:' in browser
    assert "BankBrowser(show_wait=st.spinner)" in browser
    assert source.count("_bank_browser().forget()") == 1, "only the refresh button may throw the listings away"
    assert "_bank_browser().forget()" in _function_source(source, "_render_navigation_row")
    assert "_bank_browser().forget_open_sessions(" in _function_source(source, "_commit_edit")


def test_the_question_dropdown_shows_idnumber_and_tags():
    """
    Michele, 2026-09-30: see them while choosing, not only above the
    preview. The option itself stays the path — every handler and the
    agent's note key on it — only the label (format_func) shows more.
    """
    source = ui_source()
    namespace = {}
    exec(_function_source(source, "_question_choice_label"), namespace)
    label = namespace["_question_choice_label"]
    assert label("U4/q.xml", "TS.AL.U4.10", ["U4", "matrici"]) == "U4/q.xml · TS.AL.U4.10 · 🏷️ U4, matrici"
    assert label("U4/q.xml", "", []) == "U4/q.xml · no idnumber"
    labels = _function_source(source, "_question_labels")
    assert "_bank_browser().identities(bank_name)" in labels and "_question_choice_label(path, *identity)" in labels
    row = _function_source(source, "_render_navigation_row")
    assert "format_func=lambda path: labels.get(path, path)" in row
    assert '"Question", questions,' in row


def test_the_talking_to_label_follows_the_conversation():
    """The row redraws only on full reruns, so the watcher must send one when the agent changes.
    Since 2026-09-29 the check lives outside the chat: the chat panel can be hidden, and a hidden
    chat is never drawn, so the label would go stale. (Mounting: see
    test_the_watcher_is_mounted_last_and_only_when_something_can_change.)"""
    source = ui_source()
    check = _function_source(source, "_conversation_handed_off")
    assert 'if run.get("seen_agent") == talking_to:' in check and 'run["seen_agent"] = talking_to' in check
    assert "handed_off = _conversation_handed_off(run, records)" in _function_source(source, "_watch_session")
    assert "seen_agent" not in _function_source(source, "_render_chat_fragment"), "the check moved back into the hideable chat"
    assert "talking_to = current_agent(records)" in _function_source(source, "_conversation_handed_off")


def test_the_ui_intro_mentions_the_controls_and_the_terminals_does_not():
    source = ui_source()
    assert "describe_concierge_intro(interface_controls=True)" in _function_source(source, "_render_transcript")


# --- the editor for any previewed question, undo/restore, auto-preview (2026-09-29) ---


def test_save_finds_or_makes_a_branch_when_the_previewed_record_has_none():
    """Michele, live: a question picked from the dropdowns could be edited
    but never saved ("doesn't say which branch it's on"). A branchless
    record now resolves its bank and asks agents/human_edit.py where to
    save, instead of refusing: agents/app_service.py's save_targets and
    commit_hand_edit (tests/test_app_service.py). The page uses both."""
    source = ui_source()
    save = _function_source(source, "_save_edit")
    assert "save_targets(" in save and 'editor["record"]' in save
    assert "doesn't say which branch it's on" not in source, "the old refusal is back"
    assert "commit_hand_edit(" in _function_source(source, "_commit_edit")


def test_a_save_that_would_replace_a_different_version_asks_first():
    source = ui_source()
    save = _function_source(source, "_save_edit")
    assert 'if not save_needs_a_choice(options, editor["base_xml"]):' in save and 'editor["pending_save"]' in save
    assert "based_on_current(" in _function_source(source, "_render_pending_save")


def test_every_box_has_undo_and_restore_and_restores_are_undoable():
    source = ui_source()
    panel = _function_source(source, "_render_editor_fragment")
    # Every section is drawn by one of two helpers (a text box, or a PRT in
    # Moodle's layout — 2026-09-29), and each gives it the two buttons.
    assert "_render_text_section(editor, index, read_only)" in panel
    assert "_render_prt_section(editor, index, read_only)" in panel
    assert "_render_field_buttons(editor, index, read_only)" in _function_source(source, "_render_text_section")
    assert "_render_field_buttons(editor, index, read_only)" in _function_source(source, "_render_prt_section")
    # (The "New sections" box and its buttons went on 2026-09-30 — see
    # test_no_free_new_sections_box_and_tags_add_sections_instead.)
    # A change made in the PRT editor goes through _change_field like typing, so ↶ Undo covers it.
    assert "_change_field(" in _function_source(source, "_commit_prt_edit")
    # A restore goes through _change_field, which records history — so ↶ Undo can take it back.
    store = store_source()
    assert "change_field(" in _function_source(store, "restore_field")
    assert "change_field(" in _function_source(store, "restore_all_fields")
    assert '"saved_values": list(values)' in _function_source(store, "new_editor")


def test_the_preview_button_is_pinned_to_the_bottom_of_the_editor_and_drawn_after_it_loads():
    """Michele, 2026-09-29: "show at the bottom. Always visible". Two live
    lessons of the same day behind the details: (1) drawn ABOVE the panel,
    outside its fragment, the button was drawn before the editor loaded,
    came out disabled and stayed so ("the button is unclickable") — it must
    live in the panel, after the load, and never be disabled on "no editor";
    (2) Streamlit wraps a keyed container in a wrapper exactly its height,
    so the sticky CSS must target that wrapper or it pins nothing."""
    source = ui_source()
    panel = _function_source(source, "_render_editor_fragment")
    bar_at = panel.find('with st.container(key="editor_send_bar"):')
    assert bar_at != -1, "the Send to preview bar left the editor panel"
    assert '"Send to preview  ➜", type="primary", width="stretch"' in panel[bar_at:]
    assert bar_at > panel.rfind("st.text_area("), "the bar must come after the boxes (the bottom of the panel)"
    assert "Send to preview" not in _function_source(source, "_render_active_session")
    css = re.search(r'_EDITOR_SEND_BAR_CSS = """(.*?)"""', source, re.S).group(1)
    assert 'div[data-testid="stLayoutWrapper"]:has(> .st-key-editor_send_bar)' in css
    assert "position: sticky" in css and "bottom: 0" in css


def test_automatic_preview_sits_by_the_editor_title_and_follows_through_the_watcher():
    """Michele, 2026-09-29: the toggle goes next to the "Edit by hand" title,
    inside the panel, and the automatic preview refreshes "every 3 seconds or
    so" with a smooth swap — so the 1s preview fragment it briefly had (and
    the full-page rerun that switched to it) are gone. Since 2026-09-30 the
    preview has no timer at all: the watcher redraws it when the edit on
    preview changes (its stamp includes it)."""
    source = ui_source()
    panel = _function_source(source, "_render_editor_fragment")
    assert 'key="editor_auto_preview"' in panel
    assert panel.find('key="editor_auto_preview"') < panel.find("_editor_display_order("), "the toggle must sit by the title, above the boxes"
    assert "_render_preview_fragment_fast" not in source
    assert "auto_preview_flipped" not in source
    assert 'st.session_state.get("human_edit_preview")' in _function_source(source, "_watch_session")
    assert "_after_edit(editor)" in _function_source(source, "_capture_field")


def test_the_preview_iframe_never_changes_and_sits_in_its_own_slot():
    """Michele, 2026-09-29: no flash from the previous question to the new
    one. Streamlit replaces an iframe whose HTML changes (the flash) and one
    whose position shifts. So the panel hands st.iframe the same page every
    time — the question travels in the mailbox — and draws it in a
    container of its own, after the header's."""
    source = ui_source()
    panel = _function_source(source, "_render_preview_panel")
    assert "st.iframe(page, height=700)" in panel
    assert "page = build_live_preview_host_html()" in panel
    assert "st.html(preview_mailbox_html(xml))" in panel
    assert "build_interactive_preview_html" not in panel
    assert panel.find("header = st.container()") < panel.find("host = st.container()")
    host_at = panel.find("with host:")
    assert host_at != -1 and panel.find("st.iframe(", host_at) != -1, "the iframe must be drawn inside the host slot"


# --- the three panel toggles and the editor's box order (2026-09-29) ---


def test_three_panel_toggles_in_order_and_all_start_off():
    """Michele, 2026-09-29: chat, editor and preview can each be shown or hidden,
    toggles in that order; since 2026-09-30 all three start off."""
    source = ui_source()
    toggles = _function_source(source, "_render_panel_toggles")
    chat_at = toggles.find('key="show_chat"')
    editor_at = toggles.find('key="show_editor"')
    preview_at = toggles.find('key="show_preview"')
    assert -1 < chat_at < editor_at < preview_at, "the toggles are missing or out of order"
    assert 'st.session_state.setdefault("show_chat", False)' in toggles
    assert 'st.session_state.setdefault("show_editor", False)' in toggles
    assert 'st.session_state.setdefault("show_preview", False)' in toggles
    layout = _function_source(source, "_render_active_session")
    assert "_render_panel_toggles(run)" in layout
    assert "if show_chat:" in layout and "if show_preview:" in layout and "if show_editor:" in layout


def test_with_every_panel_off_the_page_says_what_the_agents_are_for():
    """Michele, 2026-09-30: no bare "every panel is hidden" — a brief account of the agent chat."""
    source = ui_source()
    layout = _function_source(source, "_render_active_session")
    assert "Every panel is hidden" not in layout
    assert layout.index("if not shown:") < layout.index("st.markdown(_AGENT_CHAT_INTRO)")
    intro = source[source.index("_AGENT_CHAT_INTRO = "):source.index("def _render_panel_toggles")]
    for point in ("Manage the banks", "Navigate by chatting", "GitHub issues", "whole team", "Create and edit questions, issue by issue",
                  "its issue closes by itself"):
        assert point in intro


def test_editor_and_preview_are_greyed_out_and_off_until_a_question_is_selected():
    """Michele, 2026-09-30. A question counts as selected when picked in the row, or
    put on screen by an agent (a question record in the log) — the Planner on a new one."""
    toggles = _function_source(ui_source(), "_render_panel_toggles")
    assert 'has_question = bool(st.session_state.get("nav_question")) or any("xml" in r for r in records)' in toggles
    # Switched off before the toggles are drawn, then drawn greyed out.
    off = toggles.index("st.session_state.show_editor = False")
    assert off < toggles.index('key="show_editor"')
    assert "st.session_state.show_preview = False" in toggles
    assert toggles.count("disabled=not has_question") == 2
    chat = toggles[toggles.index('key="show_chat"'):toggles.index('key="show_editor"')]
    assert "disabled" not in chat, "the chat needs no question"


def test_picking_a_question_or_version_turns_the_preview_on():
    """The preview starts hidden, and a pick ONLY previews — without this a
    pick from the navigation row would look like it did nothing."""
    source = ui_source()
    assert "_open_preview_panel()" in _function_source(source, "_on_question_change")
    assert "_open_preview_panel()" in _function_source(source, "_on_version_change")
    assert "st.session_state.show_preview = True" in _function_source(source, "_open_preview_panel")


def test_the_editor_shows_question_variables_first_without_reordering_the_store():
    source = ui_source()
    from agents.editor_store import editor_display_order as order
    labels = ["QUESTIONTEXT", "QUESTIONVARIABLES", "GENERALFEEDBACK", "INPUT ans1", "PRT prt1"]
    assert order(labels) == [1, 0, 2, 3, 4]
    assert order(["QUESTIONTEXT", "INPUT ans1"]) == [0, 1]  # none to move: unchanged
    # Display only: the boxes are drawn in this order, but still keyed and
    # captured by their index in the store (undo/restore/save rely on it).
    panel = _function_source(source, "_render_editor_fragment")
    assert 'for index in _editor_display_order(editor["labels"]):' in panel


# --- every section folds away; INPUT/QTEST keys are fixed labels (2026-09-30) ---


def test_every_editor_section_is_its_own_closed_expander():
    """Michele, 2026-09-30: every part of Edit by hand expandable; the
    question tests as ONE section with a subsection per test (tabs, since
    Streamlit can't nest expanders); no "Show as text" switch."""
    source = ui_source()
    panel = _function_source(source, "_render_editor_fragment")
    assert "with st.expander(label, expanded=False):" in panel  # text sections and each INPUT
    assert 'st.expander(f"Question tests ({len(qtest_indices)})", expanded=False)' in panel
    assert "st.tabs(" in panel and "_render_keyed_section(editor, qtest_index, read_only)" in panel
    assert "st.expander(label, expanded=False)" in _function_source(source, "_render_prt_section")
    for wrapper in ("_render_prt_section", "_render_keyed_section"):
        assert "st.toggle(" not in _function_source(source, wrapper)
    assert "render_keyed_section(" in _function_source(source, "_render_keyed_section")


def test_send_to_preview_opens_a_hidden_preview_panel():
    """Michele, 2026-09-30: clicking it with Live preview off turns it on.
    The toggle's key is written in the on_click callback (before any widget
    is drawn), and only then is the rerun full-page — the preview column
    only appears on one."""
    source = ui_source()
    opener = _function_source(source, "_open_preview_for_send")
    assert "st.session_state.show_preview = True" in opener
    panel = _function_source(source, "_render_editor_fragment")
    assert "on_click=_open_preview_for_send" in panel
    assert 'st.rerun(scope="app" if st.session_state.pop("send_opened_preview", False) else "fragment")' in panel


def test_a_corrected_edit_clears_its_error():
    """Michele, 2026-09-30: an error stayed red after the box was fixed.
    Any change now re-checks that the edit builds and clears or updates it."""
    after = _function_source(store_source(), "after_edit")
    assert "edited_xml(editor)" in after
    assert 'editor["status"] = None' in after


def test_the_preview_header_is_one_line_then_the_title_with_the_variant_beside_it():
    """Michele, 2026-09-30: compact header; the variant button beside the
    question's title; "Save locally" moved out of the preview panel."""
    source = ui_source()
    panel = _function_source(source, "_render_preview_panel")
    assert 'st.subheader("Live preview")' not in panel
    assert 'help=message, width="content")' in panel, "the long record message belongs in the tooltip"
    assert "_render_version_badge(latest, preview_number" in panel
    row_at = panel.find("row = st.columns(")
    title_at = panel.find('row[0].markdown(f"#### {title}")')
    variant_at = panel.find("seed = _render_variant_picker(")
    assert -1 < row_at < title_at < variant_at < panel.find("with host:")
    # The version/idnumber/tags badges go UNDER the title (Michele, 2026-09-30).
    assert title_at < panel.find("_render_version_badge(") < panel.find("with host:")
    assert "export_for_moodle(" not in panel and "Save locally\"," not in panel, "Save locally lives in the editor now"


def test_editor_problems_are_a_red_alarm_in_the_pinned_bar_and_save_locally_is_in_the_grid():
    """Michele, 2026-09-30: the error box took too much space — a small red
    alarm, only when there is a problem, that opens the message; Save
    locally with Validate / Save as commit / All back."""
    source = ui_source()
    panel = _function_source(source, "_render_editor_fragment")
    bar_at = panel.find('with st.container(key="editor_send_bar"):')
    assert panel.find("_render_editor_alarm(*problem)") > bar_at, "the alarm sits in the pinned bar"
    assert "_render_editor_status" not in source, "the old full-width message is back"
    alarm = _function_source(source, "_render_editor_alarm")
    assert 'st.popover("🚨"' in alarm and 'key="editor_alarm"' in alarm
    assert '"error", "warning"' in _function_source(store_source(), "editor_problem")
    grid_at = panel.find("export_col, restore_col = st.columns(2)")
    assert grid_at != -1 and "_export_edit(editor)" in panel[grid_at:bar_at]
    export = _function_source(store_source(), "export_edit")
    assert "edited_xml(editor)" in export and "export_for_moodle(" in export


# --- layout, versions, validate spinner, Moodle-inspired preview (2026-09-30) ---


def test_panel_toggles_sit_together_and_the_switch_is_under_the_chat_box():
    """Michele, 2026-09-30 (second pass): the three toggles side by side on
    the left, not spread across the page; "Talking to / Switch" below the
    box where you type, not in the Bank/Question row."""
    source = ui_source()
    toggles = _function_source(source, "_render_panel_toggles")
    assert "st.container(horizontal=True" in toggles
    assert "horizontal_alignment=" not in toggles and "st.columns(" not in toggles
    nav = _function_source(source, "_render_navigation_row")
    assert "bank_col, question_col, refresh_col, version_col = st.columns(" in nav
    assert "nav_switch" not in nav and "Talking to **" not in nav
    switch = _function_source(source, "_render_agent_switch")
    assert "Talking to" in switch and 'key="nav_switch"' in switch and "pending_navigation" in switch
    layout = _function_source(source, "_render_active_session")
    chat_at = layout.find("_render_chat_fragment(run)")
    assert -1 < chat_at < layout.find("_render_agent_switch(run)") < layout.find("if show_preview:")


def test_settings_start_hidden_behind_a_gear():
    source = ui_source()
    assert 'initial_sidebar_state="collapsed"' in source
    css = re.search(r'_SETTINGS_GEAR_CSS = """(.*?)"""', source, re.S).group(1)
    assert '[data-testid="stExpandSidebarButton"]' in css and 'content: "settings"' in css
    assert "st.html(_SETTINGS_GEAR_CSS)" in source


def test_versions_say_whether_they_are_the_latest():
    """Michele, 2026-09-30: the dropdown and the preview make it clear."""
    source = ui_source()
    namespace = {}
    exec(_function_source(source, "_version_choice_label"), namespace)
    label = namespace["_version_choice_label"]
    from agents.app_service import version_note_label as note

    class Version:
        date, ref_label, subject = "2026-09-30T10:00", "main", "a change"

    versions = [Version(), Version(), Version()]  # newest first
    # Short in the dropdown (Michele, 2026-09-30: it took too much room)...
    assert label(versions, 0) == "v3 ★ latest · 2026-09-30"
    assert label(versions, 2) == "v1 · 2026-09-30"
    # ...in full for the agent, who is told which version the user is on.
    assert note(versions, 2).startswith("v1 (not the latest, which is v3)") and "a change" in note(versions, 2)
    for handler in ("_on_question_change", "_on_version_change"):
        assert "version_note_label(versions" in _function_source(source, handler)
    # The record carries version_number / version_count: BankBrowser.preview_version (tests/test_app_service.py).
    assert "_bank_browser().preview_version(" in _function_source(source, "_preview_version")
    badge = _function_source(source, "_render_version_badge")
    assert "(latest)" in badge
    assert "not the latest" in badge and 'color="orange"' in badge and 'color="green"' in badge


def test_validate_shows_a_spinner_while_it_runs():
    source = ui_source()
    panel = _function_source(source, "_render_editor_fragment")
    # In the button's own column: elsewhere it landed out of sight (browser check).
    assert re.search(r'with validate_col, st\.spinner\([^)]*\):\s*\n\s*_validate_edit\(editor\)', panel)


def test_the_preview_offers_a_variant_list_and_technical_information():
    source = ui_source()
    picker = _function_source(source, "_render_variant_picker")
    assert 'key="preview_variant_choice"' in picker and "st.selectbox(" in picker
    assert picker.find("st.session_state.preview_variant_choice =") < picker.find("st.selectbox(")
    panel = _function_source(source, "_render_preview_panel")
    assert panel.find("st.iframe(page") < panel.find("_render_technical_info(xml)"), "below the question, never moving it"
    info = _function_source(source, "_render_technical_info")
    assert 'key="preview_techinfo", on_change="rerun"' in info
    assert info.find('st.session_state.get("preview_techinfo")') < info.find("technical_info(xml)"), "asked only while open"
    assert "does NOT get full marks" in info


def test_back_to_branch_sits_in_the_badge_row_not_on_its_own_line():
    """Michele, 2026-09-30: the unsaved-edit note and its button took a line
    of their own above the preview and pushed the question down. The violet
    badge says it; the button sits at the end of the badges' row."""
    source = ui_source()
    panel = _function_source(source, "_render_preview_panel")
    assert "YOUR UNSAVED EDIT" not in panel and "back_col" not in panel
    row_at = panel.find("_render_version_badge(latest, preview_number, unsaved_edit=showing_unsaved_edit)")
    assert -1 < row_at < panel.find('key="preview_back_to_branch"') < panel.find("with host:")


def test_no_free_new_sections_box_and_tags_add_sections_instead():
    """Michele, 2026-09-30: the "New sections (optional)" box goes ("I don't
    understand this. Let's take it out"); a tag typed in the question text
    adds its INPUT/PRT section, as Moodle's form does."""
    source = ui_source()
    assert '"New sections (optional)"' not in _function_source(source, "_render_editor_fragment")
    capture = _function_source(source, "_capture_field")
    assert '== "QUESTIONTEXT"' in capture and "_add_tag_sections(editor)" in capture
    store = store_source()
    assert "sections_for_new_tags(" in _function_source(store, "add_tag_sections")
    # An added section emptied again (e.g. by "Back to last save") is left out.
    assert "label in added and not body.strip()" in _function_source(store, "edited_fields_text")


# --- Save & tell Planner, Send to preview only when needed, read-only builds (2026-09-30) ---


def _bar_source(source: str) -> str:
    """The editor's pinned bar and what is drawn just above it."""
    panel = _function_source(source, "_render_editor_fragment")
    return panel[panel.index("tell_shown ="):]


def test_send_to_preview_is_only_there_while_the_real_time_preview_is_off():
    """Michele, 2026-09-30: the button does nothing the real-time preview isn't already doing."""
    bar = _bar_source(ui_source())
    assert "show_send = not auto_preview" in bar
    assert 'if show_send and next(columns).button(\n            "Send to preview' in bar
    # The red alarm stays in the bar whatever the toggle says.
    assert "if problem:" in bar and "_render_editor_alarm(*problem)" in bar


def test_save_and_tell_planner_is_only_offered_while_talking_to_the_planner():
    bar = _bar_source(ui_source())
    assert 'tell_shown = run["agents"].started and current_agent(records) == "planner" and not run["agents"].finished' in bar
    assert '"⬅ Save & tell Planner"' in bar
    # 2026-09-30, found while measuring the page: without run["started"], a
    # Planner message from ANOTHER session (the log is shared) showed this
    # button and "Save & start Planner" together — one column for two
    # buttons, a StopIteration that took the chat and the watcher down too.
    # The two must never be on screen at once.
    widths = re.search(r"widths = (.*)", bar).group(1)
    assert "[3] if tell_shown or start_shown else []" in widths, "one column serves whichever of the two is shown"
    # Greyed out whenever a message couldn't reach the Planner: not its turn
    # (or a build running), or the settings-change pause, which discards text.
    assert 'if read_only or not run["agents"].awaiting:' in bar
    assert 'records[-1]["event"] == "build_round_pause"' in bar
    # It flags the save, then uses the ordinary save path.
    assert bar.index('editor["tell_planner"] = {"note": note}') < bar.index("_save_edit(run, editor)")


def test_the_planner_is_told_after_the_commit_and_before_the_panel_reruns():
    """The message must follow a real commit (so the Planner's resync sees it) and go
    through the same queue as typing — nothing is sent when the save fails."""
    commit = _function_source(ui_source(), "_commit_edit")
    told = commit.index('run["agents"].reply(message)')
    assert commit.index("commit_hand_edit(") < told < commit.index("st.rerun(")
    assert "hand_edit_message(*changed_sections(" in commit


def test_a_plain_save_or_a_cancel_never_tells_the_planner():
    source = ui_source()
    panel = _function_source(source, "_render_editor_fragment")
    plain = panel[panel.index('"💾 Save as commit"'):]
    assert plain.index('editor.pop("tell_planner", None)') < plain.index("_save_edit(run, editor)")
    assert 'editor.pop("tell_planner", None)' in _function_source(source, "_render_pending_save")


def test_save_as_commit_is_the_quieter_button():
    """Michele, 2026-09-30: kept for saving without an agent, but less visible."""
    panel = _function_source(ui_source(), "_render_editor_fragment")
    assert '"💾 Save as commit", type="tertiary"' in panel


# (Whether a build is running is agents/app_service.py's build_running: tests/test_app_service.py.)


def test_the_editor_is_read_only_while_the_author_builds():
    source = ui_source()
    panel = _function_source(source, "_render_editor_fragment")
    assert 'read_only = run["agents"].build_running(records)' in panel and 'run["editor_seen_building"] = read_only' in panel
    # Set before the first early return, or the watcher would rerun the page every tick.
    assert panel.index('run["editor_seen_building"] = read_only') < panel.index("if not previewable:")
    assert "_render_keyed_section(editor, index, read_only)" in panel
    assert '"⟲ All back to last save", width="stretch", disabled=read_only' in panel
    assert "disabled=read_only" in _function_source(source, "_render_text_section")
    assert "disabled=read_only" in _function_source(source, "_render_prt_section")
    assert "disabled=read_only" in _function_source(source, "_render_keyed_section")
    assert "disabled=read_only or" in _function_source(source, "_render_field_buttons")


# --- the workspace opens with no agent running; the chat panel offers a start (2026-09-30) ---


def test_the_page_opens_straight_into_the_workspace_without_starting_an_agent():
    """Michele, 2026-09-30: picking, previewing and editing must not need a (billed) conversation."""
    source = ui_source()
    page = source[source.index("_render_settings_sidebar()\n\nif st.session_state.run is None:"):]
    assert "st.session_state.run = _new_run()" in page
    assert "_render_active_session(st.session_state.run)" in page
    assert 'st.button("Start session")' not in source
    new_run = _function_source(source, "_new_run")
    assert '"agents": AgentRun(_ui_session())' in new_run
    assert ".start(" not in new_run, "a new sitting must not start the agents (and bill)"
    # The sitting's records begin when the workspace opens, not at the start
    # button: AgentRun's first_record (tests/test_app_service.py).


def test_a_new_sitting_keeps_the_selection_and_shows_it_again():
    new_run = _function_source(ui_source(), "_new_run")
    popped = new_run[new_run.index("for key in ("):new_run.index("st.session_state.pop(key, None)")]
    for kept in ("nav_bank", "nav_question", "nav_version", "navigation_cache"):
        assert f'"{kept}"' not in popped, f"{kept} must survive a new sitting"
    assert "_preview_version(run, bank_name, relative_path, versions, index)" in new_run


def test_the_chat_panel_offers_concierge_or_planner_before_any_agent_runs():
    source = ui_source()
    chat = _function_source(source, "_render_chat_fragment")
    assert chat.index("if not agents.started:") < chat.index("_render_start_choice(run)") < chat.index("agents.records()")
    choice = _function_source(source, "_render_start_choice")
    assert '"💬 Start with Concierge"' in choice and '"📝 Start with Planner"' in choice
    # The Planner needs a picked question; the Concierge starts with nothing queued.
    assert "disabled=request is None" in choice
    assert 'run["agents"].start()\n' in choice and 'run["agents"].start(then=request)' in choice
    assert 'if not run["agents"].started:\n        return' in _function_source(source, "_render_agent_switch")


def test_start_with_planner_waits_for_the_concierges_first_prompt():
    """Sent through the Switch button's own route, and only once a prompt is open —
    a request queued blind would be read as the reply to whatever asks next.
    The holding is AgentRun's (tests/test_app_service.py); the chat sends it on."""
    chat = _function_source(ui_source(), "_render_chat_fragment")
    assert "queued = agents.take_queued_navigation()" in chat
    assert "_send_navigation(run, queued)" in chat


def test_saving_needs_no_conversation_before_the_agents_start():
    """The rule is agents/app_service.py's save_blocked (tests/test_app_service.py); both save steps ask it."""
    source = ui_source()
    for step in ("_save_edit", "_commit_edit"):
        assert 'blocked = save_blocked(run["agents"])' in _function_source(source, step)


def test_save_and_start_planner_is_the_left_button_before_any_agent_runs():
    source = ui_source()
    bar = _bar_source(source)
    assert 'start_shown = not run["agents"].started' in bar and '"⬅ Save & start Planner"' in bar
    assert bar.index('editor["start_planner"] = True') < bar.index("_save_edit(run, editor)  # on success _commit_edit starts")
    commit = _function_source(source, "_commit_edit")
    assert commit.index("commit_hand_edit(") < commit.index('run["agents"].start(then=NavigationRequest(')
    # A plain save or a cancel never starts anything.
    panel = _function_source(source, "_render_editor_fragment")
    plain = panel[panel.index('"💾 Save as commit"'):]
    assert plain.index('editor.pop("start_planner", None)') < plain.index("_save_edit(run, editor)")
    assert 'editor.pop("start_planner", None)' in _function_source(source, "_render_pending_save")


def test_the_dropdowns_follow_the_chat_as_well_as_lead_it():
    """2026-09-30, live (Michele): he chatted his way to U15.B01, was handed
    to the Planner, and the Bank/Question dropdowns still named another
    bank's question — the row only worked from the dropdowns to the chat.
    The watcher now notices a move the chat made (ui/navigation_sync.py) and
    sends the full-page rerun the row needs; the row applies it BEFORE its
    widgets are drawn (a widget's value can't be written after)."""
    source = ui_source()
    watcher = _function_source(source, "_watch_session")
    assert "chat_moved = _chat_moved_the_selection(run, records)" in watcher
    assert re.search(r"if handed_off or chat_moved or", watcher), "a chat move must bring the full-page rerun"
    row = _function_source(source, "_render_navigation_row")
    assert -1 < row.find("_follow_chat_move(run)") < row.find('key="nav_bank"'), (
        "the move must be applied before the dropdowns are drawn"
    )
    moved = _function_source(source, "_chat_moved_the_selection")
    # Each record followed once, and only a move somewhere NEW — otherwise
    # the Planner's next draft would snap back a question the user picked
    # meanwhile just to look at it.
    assert 'records[run.get("nav_followed", 0):]' in moved and 'run["nav_followed"] = len(records)' in moved
    assert "went_somewhere_new" in moved and "if not went_somewhere_new:" in moved
    follow = _function_source(source, "_follow_chat_move")
    # The "[Interface note: the user is looking at ...]" about the old pick
    # must not ride the next message once the chat has moved on.
    assert 'st.session_state.pop("nav_previewed", None)' in follow
    assert "not in _bank_browser().questions(bank_name)" in follow, "a value outside the options is a Streamlit error"


def test_each_tab_has_its_own_log_and_its_pipeline_its_own_input_channel_and_stop():
    """Cleanup review D1 (2026-10-02): agents/ui_bridge.py used to replace
    input() for the whole process with one run's queue, so a second tab that
    started its agents took over the first tab's; and every tab wrote to the
    one shared log, so one tab's questions showed in another's preview
    (2026-09-30). Since D4 the run's thread, channel and Stop are AgentRun's
    (tests/test_app_service.py proves two runs never reach each other); the
    page must give each tab its own session and drive its agents only
    through that object."""
    source = ui_source()
    assert "install_ui_input" not in source, "the process-wide input() patch is back"
    assert "new_user_session()" in _function_source(source, "_ui_session"), "a tab without its own session reads other tabs' records"
    for internal in ("threading.Thread", "ui_input(", "stoppable(", "use_session(", "input_queue", "awaiting_event"):
        assert internal not in source, f"the page reaches into the run itself again: {internal}"


def test_the_stop_button_sets_the_runs_stop_and_wakes_a_waiting_run():
    """Cleanup review D2: a Stop beside the status line while an agent works."""
    source = ui_source()
    chat = _function_source(source, "_render_chat_fragment")
    assert "on_click=_request_stop" in chat
    assert "activity_line(" in chat, "the status line is gone: back to a bare 'Working…'"
    # Setting the Stop AND waking a waiting run: AgentRun.stop (tests/test_app_service.py).
    assert 'run["agents"].stop()' in _function_source(source, "_request_stop")


def test_a_stopped_run_is_reported_before_the_finished_summary_is_read():
    """A stopped run is also 'finished' but has no result: reading
    result.sessions first would crash the chat right after a Stop."""
    chat = _function_source(ui_source(), "_render_chat_fragment")
    assert chat.index("elif agents.stopped:") < chat.index("elif agents.finished:")
    assert "stopped_reason={" not in chat, "the raw succeeded=/stopped_reason= summary is back"


def test_a_crash_is_explained_in_plain_words_with_the_details_folded_away():
    source = ui_source()
    assert "The pipeline crashed:" not in source
    crash = _function_source(source, "_render_crash")
    assert "describe_crash(" in crash and 'st.expander("Technical details")' in crash


def test_the_build_round_pause_is_a_continue_button_not_a_reply_box():
    """Cleanup review D3: the pause asked the user to type text no agent reads."""
    source = ui_source()
    assert "Type anything to continue" not in source
    chat = _function_source(source, "_render_chat_fragment")
    assert "on_click=_continue_build" in chat


def test_the_page_reads_the_sessions_stream_not_the_log_file():
    """Cleanup review D5 (2026-10-02): every panel re-read and re-parsed the
    log file from the sitting's start, several times a second; the watcher
    stat-ed it and the live-thinking side file. Now everything comes from the
    session's event stream, in memory, through AgentRun."""
    source = ui_source()
    assert "open(log_path" not in source and "_read_records_since" not in source and ".log_path" not in source
    chat = _function_source(source, "_render_chat_fragment")
    assert "records = agents.records()" in chat and "live = agents.live_thinking()" in chat
    assert "agents.session.events, agents.started" in _function_source(source, "_watch_session")




def test_a_message_that_was_not_sent_says_so_where_it_stays():
    """Regression (Michele, 2026-10-07, "no reply"): the chat's "Not sent" notices were toasts, and the
    st.rerun() right after them wiped them before they showed. Now a warning above the box, until the next send."""
    chat = _function_source(ui_source(), "_render_chat_fragment")
    assert "st.toast(" not in chat
    assert chat.index("st.warning(st.session_state.chat_not_sent)") < chat.index('st.chat_input("Your reply")')
    sending = chat[chat.index('st.chat_input("Your reply")'):]
    assert sending.index('st.session_state.chat_not_sent = ""') < sending.index("agents.reply(")
    assert sending.index('st.session_state.chat_not_sent = f"Not sent: {refusal}"') < sending.index('st.rerun(scope="fragment")')
