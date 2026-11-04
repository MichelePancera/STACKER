"""
Notes to an agent while it works (batch work plan, session 2, 2026-10-22):
the queue (agents/agent_notes.py), where each backend hands a note over,
the review's section, and the NOTE command on the server.
"""

import threading
from types import SimpleNamespace

import anthropic

from agents.agent_notes import (
    READ, WAITING, NoteBox, begin_round, close_notes, listening_for_notes, review_notes_text, take_notes, with_notes,
)
from agents.backend import AnthropicBackend
from agents.openai_backend import OpenAICompatibleBackend
from agents.progress_log import emit
from agents.retrieved_authoring import BuildResult, summarize_build_result
from agents.session import new_session, use_session
from tests.test_backend import _FakeAnthropicClient, _GOOD_REPLY, _select_sheets_call, _tool_use_message
from tests.test_openai_backend import _fake_openai_client_sequence, _stop_chunk, _tool_call_chunk
from tests.test_webapp_server import _client, _command, _new_sitting, _state, _until, _wait_for


def _session(tmp_path):
    return new_session(log_path=str(tmp_path / "s.jsonl"))


def _events(session, event):
    return [r for r in session.events.records_from(0) if r.get("event") == event]


# --- The queue -----------------------------------------------------------------------------


def test_a_note_is_read_once_then_repeated_at_each_later_call_until_the_review(tmp_path):
    box, session = NoteBox(), _session(tmp_path)
    with use_session(session), listening_for_notes(box):
        box.post("author", "Use b, not c.")
        assert "Use b, not c." in take_notes("author", start_of_call=False)
        assert take_notes("author", start_of_call=False) == "", "mid-call: only notes not read yet"
        assert "Use b, not c." in with_notes("attempt 2", "author"), "a fresh call keeps no history: repeated"
        assert take_notes("planner", start_of_call=True) == "", "a note goes only to the agent it is for"
        review_notes_text()
        assert with_notes("round 2", "author") == "round 2", "the review closed its round"
    assert len(_events(session, "note_read")) == 1, "read once, however often repeated"


def test_a_note_the_author_had_not_read_reaches_it_after_the_review(tmp_path):
    box, session = NoteBox(), _session(tmp_path)
    with use_session(session), listening_for_notes(box):
        box.post("author", "Shorter feedback.")
        first = review_notes_text()
        assert "not read yet" in first and "Shorter feedback." in first
        assert box.notes()[0].state == WAITING
        assert "Shorter feedback." in with_notes("round 2", "author")
        second = review_notes_text()
        assert "To the Author, read: Shorter feedback." in second, "the next review says it was read"
        assert review_notes_text() == ""


def test_the_planners_notes_are_read_at_the_review(tmp_path):
    box, session = NoteBox(), _session(tmp_path)
    with use_session(session), listening_for_notes(box):
        box.post("planner", "Check the units.")
        text = review_notes_text()
    assert "To you: Check the units." in text
    assert box.notes()[0].state == READ
    assert [r["number"] for r in _events(session, "note_read")] == [1]
    assert all(r["agent"] == "planner" for r in _events(session, "note_read"))


def test_a_planner_note_read_while_planning_is_not_listed_again_in_the_build_review(tmp_path):
    """B4 (review of 2026-10-22): its conversation keeps it; the review listed it again as if just sent."""
    box = NoteBox()
    with use_session(_session(tmp_path)), listening_for_notes(box):
        box.post("planner", "Use the same notation as Q1.", sender="orchestrator")
        assert "Use the same notation" in take_notes("planner", start_of_call=True, repeat_read=False)
        begin_round()
        box.post("planner", "Check the units.")
        text = review_notes_text()
    assert "Check the units." in text and "same notation" not in text


def test_a_note_never_reaches_the_next_question_or_the_translation_pass(tmp_path):
    """B4: a note sent after the Author's last step waited, and the next question's Author read it."""
    box = NoteBox()
    with use_session(_session(tmp_path)), listening_for_notes(box):
        box.post("author", "Shorter feedback.")
        box.post("planner", "Fine by me.")
        close_notes()  # the question's session ended (or its translation pass starts)
        assert with_notes("next question", "author") == "next question"
        assert take_notes("planner", start_of_call=True) == ""
        assert review_notes_text() == ""
        box.post("author", "Translate 'derivata' as 'derivative'.")  # sent during the pass: read there
        assert "derivative" in with_notes("translate", "author")


def test_the_orchestrators_note_names_its_sender(tmp_path):
    box = NoteBox()
    with use_session(_session(tmp_path)), listening_for_notes(box):
        box.post("planner", "Q1's plan is locked.", sender="orchestrator")
        assert "the orchestrator" in take_notes("planner", start_of_call=True)


def test_the_author_is_told_a_note_comes_before_the_plan_the_planner_is_not(tmp_path):
    box = NoteBox()
    with use_session(_session(tmp_path)), listening_for_notes(box):
        box.post("author", "a")
        box.post("planner", "b")
        assert "comes before the plan" in take_notes("author", start_of_call=True)
        assert "comes before the plan" not in take_notes("planner", start_of_call=True)


def test_a_run_with_no_box_reads_no_notes():
    assert take_notes("author", start_of_call=True) == ""
    assert with_notes("hi", "author") == "hi"
    assert review_notes_text() == ""


def test_the_review_summary_ends_with_the_notes():
    result = BuildResult(succeeded=True, final_xml=None, stopped_reason="passed")
    assert summarize_build_result(result, notes="Notes sent during this build:\n- To you: x").endswith("- To you: x")
    assert "Notes sent" not in summarize_build_result(result)


# --- Where each backend hands a note over ----------------------------------------------------


def _lookup():
    return _tool_use_message([SimpleNamespace(type="tool_use", id="toolu_1", name="read_reference_file",
                                              input={"path": "a.md"})])


def _anthropic(monkeypatch, replies):
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    backend = AnthropicBackend(model="claude-haiku-4-5")
    backend.client = _FakeAnthropicClient(replies)
    return backend


def test_anthropic_a_note_sent_during_a_tool_call_follows_its_result(monkeypatch, tmp_path):
    box = NoteBox()
    backend = _anthropic(monkeypatch, [_lookup(), _GOOD_REPLY()])

    def execute(name, arguments):
        box.post("author", "Use b, not c.")  # typed while the tool ran
        return "the sheet"

    with use_session(_session(tmp_path)), listening_for_notes(box):
        backend.generate(system_prompt="sys", user_message="the plan", agent_label="author",
                         tools=[{"name": "read_reference_file"}], tool_executor=execute)
    last = backend.client.stream_calls[1]["messages"][-1]
    assert last["role"] == "user"
    assert last["content"][0]["type"] == "tool_result"
    assert last["content"][-1]["type"] == "text" and "Use b, not c." in last["content"][-1]["text"]
    assert box.notes()[0].state == READ


def test_anthropic_a_waiting_note_goes_at_the_end_of_the_calls_message(monkeypatch, tmp_path):
    box = NoteBox()
    box.post("author", "Use b, not c.")
    backend = _anthropic(monkeypatch, [_GOOD_REPLY()])
    with use_session(_session(tmp_path)), listening_for_notes(box):
        backend.generate(system_prompt="sys", user_message="the plan", agent_label="author")
    content = backend.client.stream_calls[0]["messages"][0]["content"]
    assert content.startswith("the plan") and content.endswith("Use b, not c.")


def test_a_note_is_not_taken_by_a_call_that_ends_at_its_decision(monkeypatch, tmp_path):
    """The model would never see it: it stays waiting for the agent's next call."""
    box = NoteBox()
    backend = _anthropic(monkeypatch, [_select_sheets_call(["a.md"])])

    def execute(name, arguments):
        box.post("planner", "Wait.")
        return "ok"

    with use_session(_session(tmp_path)), listening_for_notes(box):
        backend.generate(system_prompt="sys", user_message="x", agent_label="planner",
                         tools=[{"name": "select_sheets"}], tool_executor=execute, terminal_tools={"select_sheets"})
    assert box.notes()[0].state == WAITING


def test_openai_a_note_sent_during_a_tool_call_is_a_user_message_after_the_results(monkeypatch, tmp_path):
    box = NoteBox()
    client = _fake_openai_client_sequence([
        [_tool_call_chunk("read_reference_file", '{"path": "a.md"}')], [_stop_chunk("done")]])
    backend = OpenAICompatibleBackend(model="deepseek-v4-pro", effort="high")
    monkeypatch.setattr(backend, "_get_client", lambda model: client)

    def execute(name, arguments):
        box.post("author", "Use b, not c.")
        return "the sheet"

    with use_session(_session(tmp_path)), listening_for_notes(box):
        backend.generate(system_prompt="SYS", user_message="the plan", agent_label="author",
                         tools=[{"name": "read_reference_file", "description": "d", "input_schema": {"type": "object"}}],
                         tool_executor=execute)
    messages = client.calls[1]["messages"]
    assert [m["role"] for m in messages[-2:]] == ["tool", "user"]
    assert "Use b, not c." in messages[-1]["content"]


# --- The NOTE command ---------------------------------------------------------------------------


def _building_pipeline(heard, go_on):
    """A stand-in that plans, builds until told to go on, then reviews: what the Author and the review read."""

    def pipeline():
        emit("pipeline", "new_question", "Starting", bank_name="Bank", save_path="q.xml")
        emit("planner", "message", "What should it do?")
        heard.append(input("You: "))
        emit("pipeline", "round_start", "=== round 1 ===", round=1)
        go_on.wait(5)
        heard.append(with_notes("the plan", "author"))
        heard.append(review_notes_text())
        emit("pipeline", "review_ready", "passed", round=1, build_passed=True, observations=[])
        emit("planner", "message", "Here it is.")
        heard.append(input("You: "))
    return pipeline


def test_a_note_reaches_the_author_and_the_review_and_never_answers_a_prompt(tmp_path):
    heard, go_on = [], threading.Event()
    client = _client(tmp_path, pipeline=_building_pipeline(heard, go_on))
    sitting = _new_sitting(client)
    client.post(f"/api/sittings/{sitting}/start")
    _wait_for(client, sitting, "waiting_for_user", "chat")

    refused = _command(client, sitting, "note", "n0", text="hi", agent="author")
    assert refused.status_code == 409 and "send it as a message" in refused.json()["detail"], "while planning: a message"
    assert _command(client, sitting, "reply", "r1", text="Factorise").status_code == 200
    assert _until(lambda: _state(client, sitting)["conversation"]["phase"] == "building")

    assert _command(client, sitting, "note", "n1", text="Use b, not c.", agent="author").status_code == 200
    assert _command(client, sitting, "note", "n2", text="Check the units.", agent="planner").status_code == 200
    assert _command(client, sitting, "note", "n3", text="x", agent="concierge").status_code == 422
    assert _command(client, sitting, "note", "n4", text="  ", agent="author").status_code == 422
    go_on.set()

    _wait_for(client, sitting, "waiting_for_user", "chat")
    assert heard[1].endswith("Use b, not c.") and "Check the units." not in heard[1]
    assert "To the Author, read: Use b, not c." in heard[2] and "To you: Check the units." in heard[2]
    assert _command(client, sitting, "reply", "r2", text="Looks good").status_code == 200
    assert _until(lambda: len(heard) == 4)
    assert heard[3] == "Looks good", "the notes never reached a prompt"
    _wait_for(client, sitting, "finished")


def test_the_orchestrator_can_note_a_busy_planner_while_planning(tmp_path):
    """post_note: no phase check, the sender named; refused once the sitting is over."""
    heard, go_on = [], threading.Event()
    client = _client(tmp_path, pipeline=_building_pipeline(heard, go_on))
    host = client.app.state.host
    sitting = _new_sitting(client)
    client.post(f"/api/sittings/{sitting}/start")
    _wait_for(client, sitting, "waiting_for_user", "chat")
    assert host.post_note(sitting, "planner", "Q1's plan is locked.", sender="orchestrator") == 1
    records = host.sitting(sitting).run.records()
    assert [(r["agent"], r["to"]) for r in records if r.get("event") == "note"] == [("orchestrator", "planner")]
    host.command(sitting, "stop", {}, "s1")
    _wait_for(client, sitting, "stopped")
    try:
        host.post_note(sitting, "planner", "late", sender="orchestrator")
    except Exception as refused:
        assert "isn't running" in str(refused)
    else:
        raise AssertionError("a note to a sitting that is over must be refused")
