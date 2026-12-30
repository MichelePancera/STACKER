"""
The dev UI's page, driven for real: Streamlit's AppTest runs ui/app.py, a
stand-in pipeline plays the agents (nothing is billed), and fakes stand in
for the bank's git reads and commits.

WHY (cleanup review D4, D5, F1, 2026-10-02): the page's logic moved into
agents/app_service.py, its live updates into each session's event stream,
and ui/app.py was split into one file per part of the page — with the
standing requirement that the UI behave exactly as before. A scratch
harness compared the whole page before and after, checkpoint by
checkpoint. These tests keep the main paths checked from now on: what a
person sees when they start, talk, stop, crash, use two tabs, and pick,
edit and save a question.

The source checks in tests/test_ui_app.py guard specific constructs; the
service is tested on its own in tests/test_app_service.py. Marked slow:
each page run takes a second or more.
"""

import builtins
import os
import threading
import time
import types

import pytest
import streamlit
from streamlit.testing.v1 import AppTest

import agents.ui_bridge as ui_bridge
from agents import app_service, backend_router, pipeline_runner
from agents.human_edit import SaveTarget
from agents.live_thinking import update_live_thinking
from agents.moodle_import_defaults import make_import_safe
from agents.navigation_request import NAVIGATION_MARKER, parse_navigation_request
from agents.progress_log import emit
from agents.question_bank import EditingSession, QuestionVersion
from agents.question_banks import BankInfo
from agents.run_control import check_stop
from tests.test_session_draft import QUESTION_XML

pytestmark = pytest.mark.slow

APP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "app.py")


class FakeAgents:
    """The pipeline's stand-in: counts its prompts, and can park at a named gate until the test lets it go."""

    def __init__(self):
        self.asked = 0
        self.heard = []
        self._gates = {}

    def ask(self) -> str:
        self.asked += 1
        text = input("You: ")
        self.heard.append(text)
        return text

    def _gate(self, name):
        return self._gates.setdefault(name, (threading.Event(), threading.Event()))

    def park(self, name):
        reached, release = self._gate(name)
        reached.set()
        release.wait(30)

    def wait_parked(self, name):
        assert self._gate(name)[0].wait(30), f"the agents never reached {name}"
        time.sleep(0.2)

    def release(self, name):
        self._gate(name)[1].set()


def _result(*sessions):
    return types.SimpleNamespace(sessions=[types.SimpleNamespace(relative_path=p, stopped_reason=r) for p, r in sessions])


@pytest.fixture
def page(monkeypatch, tmp_path):
    """Opens the real page with `pipeline` standing in for the agents; every write goes to tmp."""
    monkeypatch.setattr(app_service, "session_log_path", lambda session_id: str(tmp_path / f"{session_id}.jsonl"))
    # The page replaces input() for the whole process; put it back afterwards.
    monkeypatch.setattr(builtins, "input", builtins.input)
    monkeypatch.setattr(ui_bridge, "_fallback_input", ui_bridge._fallback_input)
    # AppTest does only full-page runs, where a fragment-scoped rerun raises;
    # a browser does fragment runs. A full rerun shows the same page.
    real_rerun = streamlit.rerun
    monkeypatch.setattr(streamlit, "rerun", lambda *args, scope="app", **kwargs: real_rerun())
    monkeypatch.setattr(backend_router, "build_backend", lambda **kwargs: None)
    pages = []

    def open_page(pipeline) -> AppTest:
        monkeypatch.setattr(pipeline_runner, "run_and_report", lambda **backends: pipeline())
        at = AppTest.from_file(APP, default_timeout=60)
        at.run()
        assert not at.exception, at.exception
        pages.append(at)
        return at

    yield open_page
    for at in pages:  # leave no agents parked behind
        run = at.session_state["run"] if "run" in at.session_state else None
        if run:
            run["agents"].stop()


QUESTION_XML = make_import_safe(QUESTION_XML)   # as a bank holds one: a save then adds no section of its own


@pytest.fixture
def fake_bank(monkeypatch, tmp_path):
    """One bank with two questions and two versions of each; saves are recorded, not committed."""
    bank = BankInfo(name="Fake bank", path=str(tmp_path / "bank"), layout="native")
    commits = []
    monkeypatch.setattr(app_service, "list_known_banks", lambda: [bank])
    monkeypatch.setattr(app_service, "resolve_bank", lambda name: bank)
    monkeypatch.setattr("ui.navigation_row.list_known_banks", lambda: [bank])
    monkeypatch.setattr(app_service, "fetch_bank", lambda bank_root=None: None)
    monkeypatch.setattr(app_service, "list_question_files", lambda **kwargs: ["algebra/q.xml", "algebra/r.xml"])
    monkeypatch.setattr(app_service, "read_all_question_files", lambda **kwargs: {"algebra/q.xml": QUESTION_XML})
    monkeypatch.setattr(app_service, "open_pull_request_branches", lambda **kwargs: [])
    monkeypatch.setattr(app_service, "questions_changed_on_branch", lambda *args, **kwargs: [])
    monkeypatch.setattr(app_service, "list_question_versions", lambda *args, **kwargs: [
        QuestionVersion(commit="c2", date="2026-10-01T10:00:00", subject="second", ref_label="main"),
        QuestionVersion(commit="c1", date="2026-09-01T10:00:00", subject="first", ref_label="main"),
    ])
    monkeypatch.setattr(app_service, "read_version_xml", lambda *args, **kwargs: QUESTION_XML)  # issue #32
    monkeypatch.setattr(app_service, "save_targets_for_question",
                        lambda *args, **kwargs: [SaveTarget(branch_name=None, current_xml=QUESTION_XML)])
    branch = EditingSession(branch_name="human-edit/q", relative_path="algebra/q.xml", bank_root=bank.path,
                            worktree_path=str(tmp_path / "wt"), pr_url="https://example.invalid/pr/1", layout="native")
    monkeypatch.setattr(app_service, "open_session_for_save", lambda *args, **kwargs: branch)
    monkeypatch.setattr(app_service, "commit_human_edit", lambda session, path, xml, change, log=True, push=True: commits.append((path, xml)))
    return commits


# --- reading and driving the page ------------------------------------------------------


def _texts(at) -> str:
    """Everything the page says in words, in one string."""
    parts = []
    for kind in ("markdown", "caption", "info", "success", "warning", "error", "subheader"):
        parts += [str(element.value) for element in getattr(at, kind)]
    return "\n".join(parts)


def _button(at, label):
    for button in at.button:
        if button.label == label:
            return button
    raise AssertionError(f"no {label!r} button; the page has {[b.label for b in at.button]}")


def _agents(at):
    return at.session_state["run"]["agents"]


def _wait(at, agents: FakeAgents = None, asked: int = None, finished: bool = False):
    """Until the run waits for prompt number `asked`, or is over; then redraw the page."""
    deadline = time.time() + 30
    while time.time() < deadline:
        run = _agents(at)
        if (run.finished if finished else run.awaiting and agents.asked >= asked):
            break
        time.sleep(0.05)
    else:
        raise AssertionError("the agents never settled")
    time.sleep(0.2)
    at.run()
    assert not at.exception, at.exception


def _start_chat(at):
    at.toggle(key="show_chat").set_value(True).run()
    _button(at, "💬 Start with Concierge").click().run()


# --- the tests ---------------------------------------------------------------------------


def test_the_page_opens_with_no_agent_running_and_offers_a_start(page):
    """Michele, 2026-09-30: picking, previewing and editing need no (billed) conversation."""
    at = page(lambda: pytest.fail("no agent may start by itself"))
    assert not _agents(at).started
    assert "Question Bank and Authoring STACK Assistant(s)" in [title.value for title in at.title]
    at.toggle(key="show_chat").set_value(True).run()
    assert "No agent is running." in _texts(at)
    assert not _button(at, "💬 Start with Concierge").disabled
    assert _button(at, "📝 Start with Planner").disabled, "the Planner needs a picked question"
    assert not _agents(at).started


def test_a_conversation_shows_both_sides_the_thinking_in_flight_and_the_end(page):
    agents = FakeAgents()

    def pipeline():
        text = agents.ask()
        update_live_thinking("concierge", "Looking through the bank")
        agents.park("thinking")
        emit("concierge", "message", f"You said: {text}", console=False)
        agents.ask()
        return _result(("algebra/q.xml", "approved"))

    at = page(pipeline)
    _start_chat(at)
    _wait(at, agents, asked=1)
    assert at.chat_input, "the reply box is there once the Concierge waits"
    at.chat_input[0].set_value("hello there").run()
    agents.wait_parked("thinking")
    at.run()
    words = _texts(at)
    assert "hello there" in words, "the user's own line is on the transcript"
    assert "Guide thinking (live)" in words and "Looking through the bank" in words
    assert "⏳ Guide is thinking…" in words
    assert _button(at, "⏹️ Stop")
    agents.release("thinking")
    _wait(at, agents, asked=2)
    words = _texts(at)
    assert "You said: hello there" in words and "thinking (live)" not in words
    at.chat_input[0].set_value("done").run()
    _wait(at, finished=True)
    assert "Finished. This sitting's questions:" in _texts(at)
    assert agents.heard == ["hello there", "done"]
    _button(at, "Start a new session").click().run()
    assert not _agents(at).started


def test_stop_ends_a_working_run_from_the_page(page):
    agents = FakeAgents()

    def pipeline():
        agents.ask()
        agents.park("working")  # returns at once: the loop below is the work
        while True:
            check_stop()
            time.sleep(0.02)

    at = page(pipeline)
    agents.release("working")
    _start_chat(at)
    _wait(at, agents, asked=1)
    at.chat_input[0].set_value("go").run()
    agents.wait_parked("working")
    at.run()
    _button(at, "⏹️ Stop").click().run()
    _wait(at, finished=True)
    assert "Stopped. Nothing more runs or is billed." in _texts(at)
    assert _agents(at).stopped


def test_a_crash_is_explained_in_plain_words_with_the_details_folded_away(page):
    agents = FakeAgents()

    def pipeline():
        agents.ask()
        raise RuntimeError("boom: the stand-in crashed")

    at = page(pipeline)
    _start_chat(at)
    _wait(at, agents, asked=1)
    at.chat_input[0].set_value("go").run()
    _wait(at, finished=True)
    assert at.error and "Traceback" not in at.error[0].value, "a plain-words message, not the raw error"
    assert "Technical details" in [expander.label for expander in at.expander]
    assert any("RuntimeError: boom" in code.value for code in at.code)
    assert _button(at, "Start a new session")


def test_two_tabs_keep_their_own_agents_and_transcripts(page):
    """Cleanup review D1, at the page: one tab's message reaches only its own agents."""
    first, second = FakeAgents(), FakeAgents()

    def make(agents):
        def pipeline():
            text = agents.ask()
            emit("concierge", "message", f"heard: {text}", console=False)
            agents.ask()
        return pipeline

    tab_one = page(make(first))
    _start_chat(tab_one)
    _wait(tab_one, first, asked=1)
    tab_two = page(make(second))
    _start_chat(tab_two)
    _wait(tab_two, second, asked=1)
    tab_one.chat_input[0].set_value("from tab one").run()
    _wait(tab_one, first, asked=2)
    tab_two.run()
    assert first.heard == ["from tab one"] and second.heard == []
    assert "heard: from tab one" in _texts(tab_one)
    assert "from tab one" not in _texts(tab_two)


def test_pick_preview_edit_save_and_the_planner_opens_on_it(page, fake_bank):
    """The workspace path: pick a question, see it, edit it by hand, save and start the Planner on it."""
    agents = FakeAgents()

    def pipeline():
        while True:
            text = agents.ask()
            request = parse_navigation_request(text) if NAVIGATION_MARKER in text else None
            if request is not None:
                emit("planner", "message", f"Planner here, on {request.relative_path}.", console=False)

    at = page(pipeline)
    at.selectbox(key="nav_bank").select("Fake bank").run()
    at.selectbox(key="nav_question").select("algebra/q.xml").run()
    assert at.toggle(key="show_preview").value, "picking a question opens the preview"
    words = _texts(at)
    assert "Version 2 (latest)" in words and "#### Sample" in words
    assert not _agents(at).started, "a pick only previews: nothing is sent, nothing starts"

    at.toggle(key="show_editor").set_value(True).run()
    box = next(area for area in at.text_area if area.label == "QUESTIONTEXT")
    box.input("<p>What is 5+5?</p>").run()
    at.run()  # Streamlit's newer AppTest redraws only the panel typed in, and shows nothing of the others (red on GitHub, 1.69)
    assert "Your unsaved edit" in _texts(at), "the real-time preview follows the edit"

    at.toggle(key="show_chat").set_value(True).run()
    _button(at, "⬅ Save & start Planner").click().run()
    assert len(fake_bank) == 1 and "5+5" in fake_bank[0][1], "the edit is committed, on the question's new branch"
    _wait(at, agents, asked=1)  # the chat hands the queued "go to the Planner" over
    _wait(at, agents, asked=2)
    words = _texts(at)
    assert "Planner here, on algebra/q.xml." in words
    assert "Human edit committed on the branch: algebra/q.xml" in words
    assert "Talking to **Planner**" in words
    assert _button(at, "⬅ Save & tell Planner")
