"""
agents/replay_backend.py's record/replay pair (see that file's docstring and
PROJECT_LOG.md for why it exists: a free, deterministic way to re-run a real
sitting's model responses through the code, so a parsing/orchestration
regression is caught without a billed live test).

What these tests pin down — all deterministic, no model, no API:
- RecordingBackend returns the real backend's response untouched AND writes it
  to the cassette (so a recording run behaves like a normal run plus a file).
- It flushes per call, so a crash mid-run still leaves the earlier responses
  captured.
- One shared Cassette records several agents' calls in global order.
- ReplayBackend returns the recorded responses in order, reconstructing every
  AgentResponse field faithfully, and NEVER calls a model, nor a
  tool_executor for anything but a decision signal (below).
- The two loud-failure guards fire: a cassette run dry (CassetteExhausted) and
  a changed call order (CassetteMismatch), the latter suppressible.
- A cassette stays loadable after AgentResponse gains/loses a field.
- Decision signals are replayed (2026-10-07): a recorded terminal tool, and
  with stop_when a recorded Planner/Concierge signal tool, run again through
  the caller's executor, in order; any other tool never does.
- Replay writes the real backend's transcript records (thinking with its
  seconds, tool_call, the reply under emit_event), and a paced replay feeds
  the live-thinking slot.
"""

import json

import pytest

from agents import replay_backend
from agents.backend import AgentBackend, AgentResponse
from agents.pipeline_runner import make_pipeline_backends
from agents.planner import build_planning_signal_executor, build_review_signal_executor
from agents.replay_backend import (
    Cassette, CassetteExhausted, CassetteMismatch, RecordingBackend, ReplayBackend,
)


class _ScriptedBackend(AgentBackend):
    """
    A real AgentBackend that returns pre-built AgentResponses instead of calling
    a model — stands in for AnthropicBackend as the thing RecordingBackend wraps.

    Returns genuine AgentResponse objects (not conftest's FakeResponse) on
    purpose: RecordingBackend serialises its delegate's response with
    dataclasses.asdict, which only works on the real dataclass, so this
    exercises the actual recording path.
    """

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        return self.responses.pop(0)


def _make_response(text="hello", agent_label="planner", **overrides):
    """A fully-populated AgentResponse, so a round-trip has every field to preserve."""
    fields = dict(
        text=text,
        model="claude-sonnet-5",
        input_tokens=100,
        output_tokens=50,
        cache_creation_input_tokens=10,
        cache_read_input_tokens=20,
        cache_ttl="1h",
        tool_calls=["read_reference_file({'path': 'Inputs/Algebraic.md'})"],
        tool_calls_detail=[{"name": "read_reference_file", "input": {"path": "Inputs/Algebraic.md"}}],
        hit_tool_round_limit=True,
        deviations="Left the second input as algebraic per the plan.",
        agent_label=agent_label,
    )
    fields.update(overrides)
    return AgentResponse(**fields)


def _call(backend, agent_label="planner", user_message="Plan a quadratics question", **extra):
    """Invoke a backend's generate() with the minimum a real caller passes."""
    return backend.generate(
        system_prompt="You are the Planner.",
        user_message=user_message,
        agent_label=agent_label,
        **extra,
    )


# --- Recording -------------------------------------------------------------

def test_recording_returns_delegate_response_untouched(tmp_path):
    original = _make_response(text="the real answer")
    delegate = _ScriptedBackend([original])
    backend = RecordingBackend(delegate, Cassette(str(tmp_path / "c.json")))

    returned = _call(backend)

    # Same object the real backend produced — recording is transparent.
    assert returned is original
    assert len(delegate.calls) == 1


def test_recording_writes_the_response_to_the_cassette(tmp_path):
    path = tmp_path / "c.json"
    delegate = _ScriptedBackend([_make_response(text="saved answer", agent_label="author")])
    backend = RecordingBackend(delegate, Cassette(str(path)))

    _call(backend, agent_label="author")

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved["records"]) == 1
    entry = saved["records"][0]
    assert entry["agent_label"] == "author"
    assert entry["call_index"] == 0
    assert entry["response"]["text"] == "saved answer"
    # A readable scrap of the task is kept for skimming the file by eye.
    assert "Plan a quadratics" in entry["user_message_preview"]
    # The fingerprint is present (its exact value is an implementation detail).
    assert entry["request_fingerprint"]


def test_recording_flushes_each_call_for_crash_safety(tmp_path):
    path = tmp_path / "c.json"
    cassette = Cassette(str(path))
    delegate = _ScriptedBackend([_make_response(text="one"), _make_response(text="two"), _make_response(text="three")])
    backend = RecordingBackend(delegate, cassette)

    _call(backend)
    _call(backend)
    # Simulate reading the file after a crash that happened before the 3rd call:
    # the two completed responses must already be on disk.
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [r["response"]["text"] for r in saved["records"]] == ["one", "two"]


def test_one_cassette_records_several_agents_in_global_order(tmp_path):
    path = tmp_path / "sitting.json"
    cassette = Cassette(str(path))
    concierge = RecordingBackend(_ScriptedBackend([_make_response(text="c1", agent_label="concierge")]), cassette)
    planner = RecordingBackend(
        _ScriptedBackend([_make_response(text="p1", agent_label="planner"), _make_response(text="p2", agent_label="planner")]),
        cassette,
    )
    author = RecordingBackend(_ScriptedBackend([_make_response(text="a1", agent_label="author")]), cassette)

    # Interleave, the way a real sitting does.
    _call(concierge, agent_label="concierge")
    _call(planner, agent_label="planner")
    _call(author, agent_label="author")
    _call(planner, agent_label="planner")

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [r["agent_label"] for r in saved["records"]] == ["concierge", "planner", "author", "planner"]
    assert [r["call_index"] for r in saved["records"]] == [0, 1, 2, 3]


# --- Replay ----------------------------------------------------------------

def _record_then_load(tmp_path, responses, agent_label="planner"):
    """Record a list of responses through one backend, then load the cassette for replay."""
    path = tmp_path / "c.json"
    cassette = Cassette(str(path))
    backend = RecordingBackend(_ScriptedBackend(list(responses)), cassette)
    for response in responses:
        _call(backend, agent_label=response.agent_label or agent_label)
    return Cassette.load(str(path))


def test_replay_returns_responses_in_order(tmp_path):
    cassette = _record_then_load(tmp_path, [_make_response(text="first"), _make_response(text="second")])
    replay = ReplayBackend(cassette)

    assert _call(replay).text == "first"
    assert _call(replay).text == "second"


def test_replay_reconstructs_every_field(tmp_path):
    original = _make_response(text="full", agent_label="retriever")
    cassette = _record_then_load(tmp_path, [original])
    replayed = _call(ReplayBackend(cassette), agent_label="retriever")

    assert replayed.text == original.text
    assert replayed.model == original.model
    assert replayed.input_tokens == original.input_tokens
    assert replayed.output_tokens == original.output_tokens
    assert replayed.cache_creation_input_tokens == original.cache_creation_input_tokens
    assert replayed.cache_read_input_tokens == original.cache_read_input_tokens
    assert replayed.cache_ttl == original.cache_ttl
    assert replayed.tool_calls == original.tool_calls
    assert replayed.tool_calls_detail == original.tool_calls_detail
    assert replayed.hit_tool_round_limit == original.hit_tool_round_limit
    assert replayed.deviations == original.deviations
    assert replayed.agent_label == original.agent_label


def test_replay_never_calls_a_tool_executor(tmp_path):
    cassette = _record_then_load(tmp_path, [_make_response(text="answer")])

    def exploding_tool_executor(name, tool_input):
        raise AssertionError("Replay must not run tools — the recorded final response already reflects them.")

    replayed = _call(ReplayBackend(cassette), tool_executor=exploding_tool_executor, tools=[{"name": "x"}])
    assert replayed.text == "answer"


def test_replay_raises_when_cassette_runs_dry(tmp_path):
    cassette = _record_then_load(tmp_path, [_make_response(text="only one")])
    replay = ReplayBackend(cassette)

    _call(replay)  # consumes the single recorded response
    with pytest.raises(CassetteExhausted):
        _call(replay)


def test_replay_raises_on_changed_call_order(tmp_path):
    # Recorded a Planner call; the code now asks for an Author response next.
    cassette = _record_then_load(tmp_path, [_make_response(agent_label="planner")])
    with pytest.raises(CassetteMismatch):
        _call(ReplayBackend(cassette), agent_label="author")


def test_replay_order_check_can_be_disabled(tmp_path):
    cassette = _record_then_load(tmp_path, [_make_response(text="whoever", agent_label="planner")])
    replayed = _call(ReplayBackend(cassette, check_agent_label=False), agent_label="author")
    assert replayed.text == "whoever"


def test_replay_request_fingerprint_check_catches_a_stale_cassette(tmp_path):
    # Recorded with one system prompt; replay with check_request on and a
    # DIFFERENT prompt (as if the agent's prompt had since been edited).
    path = tmp_path / "c.json"
    cassette = Cassette(str(path))
    backend = RecordingBackend(_ScriptedBackend([_make_response()]), cassette)
    backend.generate(system_prompt="ORIGINAL prompt", user_message="task", agent_label="planner")

    replay = ReplayBackend(Cassette.load(str(path)), check_request=True)
    with pytest.raises(CassetteMismatch):
        replay.generate(system_prompt="EDITED prompt", user_message="task", agent_label="planner")


def test_replay_echo_prints_the_reply_for_a_watchable_interactive_replay(tmp_path, capsys):
    cassette = _record_then_load(tmp_path, [_make_response(text="the planned question", agent_label="planner")])
    _call(ReplayBackend(cassette, echo=True))

    printed = capsys.readouterr().out
    assert "Planner: the planned question" in printed


def test_replay_is_silent_by_default(tmp_path, capsys):
    cassette = _record_then_load(tmp_path, [_make_response(text="quiet", agent_label="planner")])
    _call(ReplayBackend(cassette))

    assert capsys.readouterr().out == ""


def test_replay_tolerates_an_unknown_field_in_an_old_cassette(tmp_path):
    # Hand-write a cassette whose response carries a field AgentResponse no
    # longer has — it must still load (the stale key is dropped), so the
    # format survives the dataclass evolving.
    path = tmp_path / "old.json"
    path.write_text(json.dumps({"records": [{
        "call_index": 0,
        "agent_label": "planner",
        "request_fingerprint": "abc123",
        "user_message_preview": "task",
        "response": {
            "text": "still works",
            "model": "claude-sonnet-5",
            "input_tokens": 1,
            "output_tokens": 1,
            "a_since_removed_field": "ignore me",
        },
    }]}), encoding="utf-8")

    replayed = _call(ReplayBackend(Cassette.load(str(path))))
    assert replayed.text == "still works"
    # A field not recorded falls back to the dataclass default, not a crash.
    assert replayed.deviations == ""


# --- make_pipeline_backends factory ---------------------------------------

def test_make_pipeline_backends_replay_shares_one_cassette(tmp_path):
    # An empty cassette is enough to build the backends (nothing is replayed here).
    path = tmp_path / "sitting.json"
    path.write_text(json.dumps({"records": []}), encoding="utf-8")

    backends = make_pipeline_backends(replay=str(path))

    assert set(backends) == {"author_backend", "retriever_backend", "planner_backend", "concierge_backend"}
    assert all(isinstance(b, ReplayBackend) for b in backends.values())
    # All four must share ONE cassette (one cursor), so replay enforces the
    # global call order across agents, not four independent sequences.
    assert len({id(b.cassette) for b in backends.values()}) == 1


def test_make_pipeline_backends_rejects_record_and_replay_together(tmp_path):
    with pytest.raises(ValueError):
        make_pipeline_backends(record="a.json", replay="b.json")


def test_recording_forwards_terminal_tools_to_the_delegate(tmp_path):
    """
    RecordingBackend wraps the real backend transparently — a kwarg dropped
    here would make a recorded sitting behave differently from a live one:
    the Retriever's select_sheets would turn back into an ordinary tool and
    the empty-reply crash (2026-08-13 x3, 2026-08-24) would be back, but
    only when recording. See AgentBackend.generate()'s terminal_tools.
    """
    delegate = _ScriptedBackend([_make_response(agent_label="retriever")])
    backend = RecordingBackend(delegate, Cassette(str(tmp_path / "c.json")))

    decided = lambda: True
    _call(backend, agent_label="retriever", terminal_tools={"select_sheets"}, stop_when=decided)

    assert delegate.calls[0]["terminal_tools"] == {"select_sheets"}
    assert delegate.calls[0]["stop_when"] is decided, "the conditional sibling (2026-10-01) must pass through too"


# --- Decision signals are replayed, nothing else (2026-10-07) ---------------

def _cassette_with(tmp_path, *entries):
    """A cassette of hand-written entries: (agent_label, response fields[, thinking])."""
    records = []
    for index, (agent_label, fields, *thinking) in enumerate(entries):
        record = {"call_index": index, "agent_label": agent_label, "request_fingerprint": "",
                  "user_message_preview": "", "response": {"model": "scripted", "input_tokens": 0,
                                                           "output_tokens": 0, "agent_label": agent_label, **fields}}
        if thinking:
            record["thinking"] = thinking[0]
        records.append(record)
    return Cassette(str(tmp_path / "scripted.json"), records=records)


def test_a_recorded_finalize_plan_is_run_again_so_the_replayed_planner_finalizes(tmp_path):
    cassette = _cassette_with(tmp_path, ("planner", {"text": "", "tool_calls_detail": [
        {"name": "finalize_plan", "input": {"plan": "GOAL (non-negotiable): factorise."}}]}))
    executor, outcome = build_planning_signal_executor()

    _call(ReplayBackend(cassette), tool_executor=executor, stop_when=outcome.decided)

    assert outcome.finalized_plan == "GOAL (non-negotiable): factorise."
    assert outcome.decided()


def test_a_refused_signal_is_refused_again_and_the_accepted_one_after_it_still_lands(tmp_path):
    # Live, the review executor refused an APPROVE missing its verdict and the
    # model then sent a complete one; both were recorded, in that order.
    observation = type("Obs", (), {"testcase": "4", "prt_name": "prt_ans1", "invalid": False})()
    cassette = _cassette_with(tmp_path, ("planner", {"text": "Approved.", "tool_calls_detail": [
        {"name": "submit_review_decision", "input": {"decision": "APPROVE", "keep_draft": True}},
        {"name": "submit_review_decision", "input": {"decision": "APPROVE", "keep_draft": True, "qtest_verdicts": [
            {"testcase": "4", "prt": "prt_ans1", "verdict": "intended"}]}},
    ]}))
    executor, outcome = build_review_signal_executor(observations=[observation])

    _call(ReplayBackend(cassette), tool_executor=executor, stop_when=outcome.decided)

    assert outcome.review_decision.decision == "APPROVE"
    assert outcome.review_decision.qtest_verdicts == {("4", "prt_ans1"): "intended"}


def test_a_terminal_tool_is_run_again(tmp_path):
    cassette = _cassette_with(tmp_path, ("retriever", {"text": "", "tool_calls_detail": [
        {"name": "select_sheets", "input": {"paths": ["Authoring/Answer_Tests/Form.md"]}}]}))
    ran = []

    _call(ReplayBackend(cassette), agent_label="retriever",
          tool_executor=lambda name, tool_input: ran.append((name, tool_input)) or "ok",
          terminal_tools={"select_sheets"})

    assert ran == [("select_sheets", {"paths": ["Authoring/Answer_Tests/Form.md"]})]


def test_a_non_terminal_tool_is_still_never_run(tmp_path):
    # A lookup and an issue write recorded alongside the decision: only the
    # decision runs again, so a replay can never re-create an issue.
    cassette = _cassette_with(tmp_path, ("planner", {"text": "", "tool_calls_detail": [
        {"name": "read_reference_file", "input": {"path": "CAS/Random.md"}},
        {"name": "create_or_use_issue", "input": {"title": "A new issue"}},
        {"name": "finalize_plan", "input": {"plan": "GOAL: x"}},
    ]}))
    ran = []

    _call(ReplayBackend(cassette), tool_executor=lambda name, tool_input: ran.append(name) or "ok",
          terminal_tools={"select_sheets"}, stop_when=lambda: False)

    assert ran == ["finalize_plan"]


def test_a_signal_tool_is_not_run_when_the_caller_asked_for_no_decision(tmp_path):
    # describe_final_question sends the signal tools but no stop_when: there
    # is no decision to land, and its executor would only refuse it anyway.
    cassette = _cassette_with(tmp_path, ("planner", {"text": "GOAL: ...", "tool_calls_detail": [
        {"name": "finalize_plan", "input": {"plan": "GOAL: x"}}]}))

    def exploding(name, tool_input):
        raise AssertionError("no tool may run on a call that awaits no decision")

    assert _call(ReplayBackend(cassette), tool_executor=exploding, tools=[{"name": "finalize_plan"}]).text == "GOAL: ..."


# --- The transcript a replay writes --------------------------------------------

def test_replay_writes_the_real_backends_records_in_order(tmp_path, isolated_session):
    cassette = _cassette_with(tmp_path, ("planner", {"text": "Here is the plan.", "tool_calls_detail": [
        {"name": "read_reference_file", "input": {"path": "CAS/Random.md"}}]},
        {"text": "The roots should be distinct.", "seconds": 4}))
    start = isolated_session.events.record_count()

    _call(ReplayBackend(cassette), tool_executor=lambda name, tool_input: "ok")

    records = isolated_session.events.records_from(start)
    assert [(r["agent"], r["event"]) for r in records] == [
        ("planner", "thinking"), ("planner", "tool_call"), ("planner", "message")]
    assert records[0]["message"] == "The roots should be distinct." and records[0]["seconds"] == 4
    assert records[1]["tool_name"] == "read_reference_file"
    assert records[2]["message"] == "Here is the plan."


def test_replay_logs_the_reply_under_the_callers_event(tmp_path, isolated_session):
    cassette = _cassette_with(tmp_path, ("planner", {"text": "GOAL: ..."}))
    start = isolated_session.events.record_count()

    _call(ReplayBackend(cassette), emit_event="final_description")

    assert [r["event"] for r in isolated_session.events.records_from(start)] == ["final_description"]


def test_a_paced_replay_shows_its_thinking_live_before_logging_it(tmp_path, monkeypatch):
    shown, waits = [], []
    monkeypatch.setattr(replay_backend, "update_live_thinking", lambda agent, text: shown.append((agent, text)))
    monkeypatch.setattr(replay_backend, "sleep_unless_stopped", waits.append)
    words = " ".join(f"word{n}" for n in range(10))
    cassette = _cassette_with(tmp_path, ("author", {"text": "QUESTIONTEXT: ..."}, {"text": words, "seconds": 12}))

    _call(ReplayBackend(cassette, pace_seconds=0.2), agent_label="author")

    assert shown[0] == ("author", "word0 word1 word2 word3 ")
    assert shown[-1] == ("author", words)
    assert waits and all(wait == 0.2 for wait in waits)


def test_an_unpaced_replay_never_waits(tmp_path, monkeypatch):
    monkeypatch.setattr(replay_backend, "sleep_unless_stopped",
                        lambda seconds: pytest.fail("an unpaced replay must not wait"))
    cassette = _cassette_with(tmp_path, ("author", {"text": "x"}, {"text": "thinking", "seconds": 1}))
    assert _call(ReplayBackend(cassette), agent_label="author").text == "x"
