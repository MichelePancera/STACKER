"""
Minimalistic Streamlit chat UI — Slice 1: drives the full Concierge <->
Planner <-> Retriever <-> Author <-> STACK-API pipeline end to end
(agents/planned_authoring.py's run_planned_pipeline(), via
agents/pipeline_runner.py's run_and_report()) through a single chat
window, instead of a terminal.

WHY THIS TOUCHES NO PIPELINE/ORCHESTRATION CODE:
This is a third entry point, exactly like run_planned_experiment.py (a
real terminal) and run_live_test.py (an outside process writing to files,
see agents/turn_bridge.py) — the two existing entry points already differ
only in HOW the interactive "You:" prompts get answered, never in what
the pipeline itself does. This one answers them via agents/ui_bridge.py's
in-memory queue instead. Every agent reply is read back from this
session's own event stream (agents/event_stream.py: every emit() lands
there, and agents/backend.py emits a "message" event with the complete
text of every turn), rather than tracked separately in Streamlit's own
session state, so the pipeline itself never needs to know a UI exists.

"THIS SESSION'S OWN" IS LOAD-BEARING, NOT DECORATION: the stream (and the
log file kept as its record) belongs to the session (see ui/tab_state.py's
_ui_session() and agents/session.py), not one path baked into this file.
Since 2026-10-02 (cleanup review D1) each browser tab has its own log under
experiments/ui_sessions/, and its own input channel (agents/ui_bridge.py):
because the transcript IS the log here, a shared file let one tab's
questions and messages show up in another. Since the same day (D5) the
page reads the stream, in memory, instead of re-reading that file.

THE PAGE DRAWS; agents/app_service.py DOES THE WORK (cleanup review D4,
2026-10-02): starting and stopping the agents, replies, who the user is
talking to, browsing the banks, saving a hand edit. A second front end
(the web app) would call the same.

WHAT'S ON THE PAGE, AND WHERE (split out of this file the same day, F1):
- this file: the layout (_render_active_session), the three panel
  toggles, the page's one timer (_watch_session), a new sitting (_new_run).
- ui/navigation_row.py: Bank / Question / Version above the panels, and
  "Talking to / Switch" under the chat.
- ui/chat_panel.py: the conversation, the thinking in flight, the start
  buttons, Stop, Continue, a crash, the end of a sitting.
- ui/editor_panel.py and ui/editor_store.py: "Edit by hand", its boxes
  and its save flow (the editing logic is agents/human_edit.py).
- ui/preview_panel.py: the live, interactive question preview, following
  whatever question is in play.
- ui/settings_sidebar.py: each agent's model, effort and on/off.
- ui/tab_state.py: what this browser tab keeps between reruns.

RUN WITH: streamlit run ui/app.py
"""

import os
import sys

# Streamlit puts the SCRIPT'S own folder (ui/) on sys.path, not the repo
# root — so `from agents import ...` only ever worked when the launch
# happened to run from the root, an accident of the launch directory
# rather than a property of this file. Michele hit the failure live on
# 2026-09-01 (ModuleNotFoundError: No module named 'agents') launching
# from elsewhere. State the import location explicitly instead: this
# file's grandparent IS the repo root, wherever the launch came from.
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import streamlit as st

from agents.agent_settings import TOGGLABLE_AGENTS
from agents.app_service import AgentRun
from ui import live_typing
from ui.chat_panel import _render_chat_fragment
from ui.editor_highlight import editor_highlight_html
from ui.editor_panel import _editor_needs_full_rerun, _render_editor_fragment, _render_live_channel
from ui.navigation_row import (
    _chat_moved_the_selection,
    _conversation_handed_off,
    _preview_version,
    _render_agent_switch,
    _render_navigation_row,
)
from ui.preview_panel import _render_preview_fragment
from ui.session_watch import POKE_CSS, panels_to_poke, poke_html, watch_stamp
from ui.settings_sidebar import _enabled_toggle_key, _render_settings_sidebar
from ui.tab_state import _bank_browser, _ui_session


def _new_run() -> dict:
    """
    A sitting whose pipeline hasn't started yet: the workspace works (pick,
    preview, edit, validate, save, export) and no agent is running
    (Michele, 2026-09-30: "I don't want to spend money just to start a
    conversation that I then do not use"). The chat panel offers "Start
    with Concierge" / "Start with Planner" (_render_start_choice), and
    AgentRun.start (agents/app_service.py) starts the agents then.

    The sitting's records begin HERE, not at the start button (AgentRun's
    first_record): the preview and editor read only records after it, and
    a question picked before any agent starts is a record written now.

    A selection kept from a finished sitting ("Start a new session") is
    previewed again, so the editor and preview aren't left blank under the
    new offset.
    """
    run = {
        # The agents themselves: start, stop, replies, state, records
        # (cleanup review D4). Everything else in this dict is the page's
        # own notes about what it last drew, kept per sitting so a new
        # sitting starts with clean ones.
        "agents": AgentRun(_ui_session()),
        # Who the page last saw the user talking to — the "Talking to"
        # label follows it (see _conversation_handed_off).
        "seen_agent": "concierge",
    }
    # A fresh sitting: no pending interrupt prompt or notice. The selection
    # itself stays (Bank/Question/Version), and so do the bank listings.
    for key in ("pending_navigation", "navigation_notice", "nav_committed_question", "nav_told"):
        st.session_state.pop(key, None)
    bank_name, relative_path = st.session_state.get("nav_bank"), st.session_state.get("nav_question")
    if bank_name and relative_path:
        try:
            versions = _bank_browser().versions(bank_name, relative_path)
        except (RuntimeError, ValueError):
            versions = []
        index = st.session_state.get("nav_version") or 0
        if 0 <= index < len(versions):
            _preview_version(run, bank_name, relative_path, versions, index)
    return run


@st.fragment(run_every="1s")
def _watch_session(run: dict, show_editor: bool) -> None:
    """
    The page's one timer (2026-09-30) — it replaced five: see
    ui/session_watch.py for the measurements and the mechanism. Renders
    nothing on a quiet tick. When something changed (the stamp moved):

    - a change that lives OUTSIDE the chat and preview — the conversation
      handed off (the navigation row), the editor's question switched or a
      build started/ended (the editor, see _editor_needs_full_rerun), an
      agent's on/off setting changed under the sidebar's checkbox — gets
      one full-page rerun, which redraws everything;
    - otherwise the chat and/or the preview get redrawn, each on its own,
      by clicking its hidden poke button (never a full-page rerun: that
      would repaint the editor's boxes and lose text being typed).

    Each stamp is acted on once — it is stored before any rerun — so no
    condition here can turn into a rerun loop: a full-page run finds the
    stamp it just stored and does nothing.

    `show_editor`: the editor's checks only mean something while it is on
    screen (a hidden editor never updates its marks, so they would fire on
    every new log line).
    """
    agents = run["agents"]
    settings = _ui_session().settings
    enabled = tuple(settings.get(name).enabled for name in TOGGLABLE_AGENTS)
    stamp = watch_stamp(
        agents.session.events, agents.started, agents.awaiting, agents.finished,
        agents.error is not None, st.session_state.get("human_edit_preview"), enabled,
    )
    before = run.get("watch_stamp")
    if stamp == before:
        return
    run["watch_stamp"] = stamp
    records = agents.records()
    previews_before, previews_now = run.get("watch_previews"), sum(1 for r in records if "xml" in r)
    run["watch_previews"] = previews_now

    sidebar_stale = any(
        st.session_state.get(_enabled_toggle_key(name), on) != on for name, on in zip(TOGGLABLE_AGENTS, enabled)
    )
    handed_off = _conversation_handed_off(run, records)
    chat_moved = _chat_moved_the_selection(run, records)
    if handed_off or chat_moved or sidebar_stale or (show_editor and _editor_needs_full_rerun(run, records)):
        st.rerun(scope="app")

    panels = panels_to_poke(before, stamp, previews_before, previews_now)
    if panels:
        run["watch_nonce"] = run.get("watch_nonce", 0) + 1
        st.html(poke_html(panels, run["watch_nonce"]), unsafe_allow_javascript=True)


def _render_active_session(run: dict) -> None:
    """
    Lays out the chat, editor and preview fragments side by side — each
    one shown or hidden by its own toggle (see _render_panel_toggles), the
    visible ones sharing the width equally — see each fragment's own
    docstring.
    """
    _render_navigation_row(run)
    show_chat, show_editor, show_preview = _render_panel_toggles(run)
    if show_editor:
        # Live colours in the editor's boxes — see ui/editor_highlight.py.
        st.html(editor_highlight_html(), unsafe_allow_javascript=True)
    # One equal column per panel that is on, in the toggles' order.
    shown = [name for name, on in (("chat", show_chat), ("editor", show_editor), ("preview", show_preview)) if on]
    if not shown:
        # What the agents are for, briefly (Michele, 2026-09-30), in place
        # of a bare "every panel is hidden".
        st.markdown(_AGENT_CHAT_INTRO)
    columns = dict(zip(shown, st.columns(len(shown)))) if shown else {}
    if show_editor:
        with columns["editor"]:
            with st.container(height=750):
                _render_editor_fragment(run)
            if live_typing.ENABLED:  # live typing (ui/live_typing.py)
                _render_live_channel()
    if show_chat:
        with columns["chat"]:
            _render_chat_fragment(run)
            # Right below the box where you type (see its docstring).
            _render_agent_switch(run)
    if show_preview:
        with columns["preview"]:
            _render_preview_fragment(run)
    # The page's one timer (ui/session_watch.py). Mounted only when
    # something can change without a full-page rerun: an agent has been
    # started, or the editor is open (its edits go to the preview). Before
    # that, nothing ticks at all.
    #
    # LAST, AFTER THE EDITOR — CONFIRMED LIVE (Michele, 2026-09-29): on a
    # full-page run a fragment runs inline, in source order. The editor's
    # old watcher, drawn before it, saw "editor never seeded", restarted
    # the page, and the restart stopped the script before the editor could
    # seed — so the same thing happened again, forever: the page faded in
    # a loop, the editor never appeared, and a chat message typed meanwhile
    # was never handed to the pipeline. Drawn last, everything above (the
    # editor seeding and setting its marks included) is done first.
    if run["agents"].started or show_editor:
        st.html(POKE_CSS)
        _watch_session(run, show_editor)


# Shown while every panel is off — the page as it first opens.
_AGENT_CHAT_INTRO = """
**💬 Agent chat** — AI agents that work with you on your question banks:

- **Manage the banks:** what's in each one, what's unfinished, general and specific details,
  explore existing issues and create new ones.
- **Navigate by chatting:** explore the banks and decide what to work on, then you're taken to the
  Planner automatically, and once the plan is done, you choose whether the agents will act on your
  plan or if you want to edit by hand, or a combination of the two.
- **Plan the work as GitHub issues:** one issue per question or task, so the whole team sees
  what's planned, who's on it, and the discussion around it.
- **Create and edit questions, issue by issue:** the Planner designs a question with you from what
  its issue asks for, the Author builds it and checks it against STACK, and every change lands on
  its own branch and pull request for review. Once the work is merged, its issue closes by itself.

Pick a question above to preview it or edit it by hand. Nothing is billed until you talk to an agent.
"""


def _render_panel_toggles(run: dict) -> tuple:
    """
    The three show/hide toggles, one per panel, in the panels' own order:
    Agent chat, Edit by hand, Live preview (Michele, 2026-09-29 — before
    that only the editor could be hidden). All three start off (Michele,
    2026-09-30); the preview turns itself on when a question is picked from
    the navigation row (see _open_preview_panel). Outside every fragment,
    like the old single toggle: a flip is one full-page rerun, whereas a
    toggle inside a ticking fragment would be redrawn every second.

    EDITOR AND PREVIEW NEED A QUESTION (Michele, 2026-09-30): greyed out,
    and off, until one is picked in the navigation row or an agent has put
    one on screen (a question record in this sitting's log — e.g. the
    Planner on a brand-new question, which no dropdown shows).

    Defaults go in through setdefault rather than value=: a toggle given
    both a key already in session_state and a value= warns, and the preview
    toggle's key is also written by _open_preview_panel.
    """
    st.session_state.setdefault("show_chat", False)
    st.session_state.setdefault("show_editor", False)
    st.session_state.setdefault("show_preview", False)
    records = run["agents"].records()
    has_question = bool(st.session_state.get("nav_question")) or any("xml" in r for r in records)
    if not has_question:
        # Written before the toggles are drawn — the one moment a widget's
        # key may be — so a question cleared from the row closes both panels.
        st.session_state.show_editor = False
        st.session_state.show_preview = False
    needs_question = None if has_question else "Pick a question first."
    # Side by side on the left, as one group (Michele, 2026-09-30 — spreading
    # them left/centre/right under their panels was tried the same day and
    # dropped: three switches that belong together read as unrelated).
    with st.container(horizontal=True, gap="medium"):
        show_chat = st.toggle(
            "💬 Agent chat", key="show_chat", width="content", help="Show the conversation with the agents.",
        )
        show_editor = st.toggle(
            "✏️ Edit by hand", key="show_editor", width="content", disabled=not has_question,
            help=needs_question or "Open a panel of editable boxes for the question on screen.",
        )
        show_preview = st.toggle(
            "👁 Live preview", key="show_preview", width="content", disabled=not has_question,
            help=needs_question or "Show the question as a student sees it.",
        )
    return show_chat, show_editor, show_preview


# The page's "Words used here" (see where it is drawn, at the bottom).
_GLOSSARY = """
- **Question bank**: a GitHub repository that holds questions.
- **Issue**: a note on GitHub about one piece of work on a question, where the team sees what's
  planned and discusses it.
- **Branch**: a separate copy of the bank where one question's work happens, so the bank's main
  version stays untouched until the work is approved.
- **Commit**: one saved change on a branch, with a note saying what changed. Every earlier
  version can be looked at again (the Version list).
- **Pull request (PR)**: the request to take a branch's work into the bank's main version, where
  the change can be reviewed.
- **Merge**: taking approved work into the bank's main version. The issue then closes by itself.
- **PRT (potential response tree)**: STACK's grading logic for an answer: the checks it makes,
  and the marks and feedback for each outcome.
- **qtest (question test)**: a sample answer with the marks it should get. STACK runs them to
  check the grading.
- **Effort**: how hard an agent's AI model thinks before it answers: higher is slower and costs
  more.
- **The agents**: the **Concierge** finds your way around the banks and starts the work; the
  **Planner** plans each question with you and reviews the drafts; the **Retriever** picks the
  STACK reference sheets the Author needs; the **Author** writes the question and checks it
  with STACK.
"""


# The sidebar's "open" button shows a gear instead of Streamlit's ">>"
# (Michele, 2026-09-30: the sidebar is the session settings). Streamlit
# draws that icon as a Material Symbols ligature — the word in the span is
# what the font turns into the picture — so the rule hides the arrow's word
# and draws the font's "settings" (a gear) in its place. Selectors checked
# in a real browser on Streamlit 1.57.
_SETTINGS_GEAR_CSS = """
<style>
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] { font-size: 0 !important; }
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"]::after {
  content: "settings";
  font-size: 1.5rem;
}
</style>
"""

# The session settings (the sidebar) start hidden, opened by a gear (Michele,
# 2026-09-30) — see _SETTINGS_GEAR_CSS.
st.set_page_config(page_title="Question Bank and Authoring STACK Assistant(s)", layout="wide", initial_sidebar_state="collapsed")
st.html(_SETTINGS_GEAR_CSS)
st.title("Question Bank and Authoring STACK Assistant(s)")
st.caption("Baby assistant grew up... And it made some friends!")
# The terms the agents and the controls use, one click away (cleanup review
# D3, 2026-10-02: commit, branch, PR, PRT, qtest and effort appeared
# unexplained).
with st.popover("📖 Words used here"):
    st.markdown(_GLOSSARY)

if "run" not in st.session_state:
    st.session_state.run = None  # holds the dict describing an active/finished run, or None before one starts

if "preview_variant_index" not in st.session_state:
    st.session_state.preview_variant_index = 0  # which random variant the preview shows — see _render_variant_picker()

# Every control here works both before the agents start and while they run.
_render_settings_sidebar()

if st.session_state.run is None:
    # The workspace opens straight away, with no agent running (Michele,
    # 2026-09-30) — see _new_run.
    st.session_state.run = _new_run()
_render_active_session(st.session_state.run)
