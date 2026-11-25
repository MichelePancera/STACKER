"""
The conductor, Author step only (agents/conductor.py; design note step 4, 2026-11-25): scripted submits
reach retry, then next; the round limits are the app's; a ticket not the open step's is refused and
changes nothing; a closed terminal loses nothing. The engine is a script of outcomes: the checks
themselves are the app's own functions, covered by its build's tests (one test below checks they are
the very same functions). No STACK-API, no key, no bank write.
"""

import os

import pytest

from agents import authoring_loop, conductor, mcp_server
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.qtest_observation import Observation
from agents.stack_api_client import StackApiCheckResult
from tests.test_mcp_server import _Engine

PLAN = "A 2x2 matrix product, random entries; full marks for the product."


class _Script:
    """check_with_engine's outcomes, one per round that reaches the engine."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.calls = 0

    def __call__(self, xml, client, bank_root, say=None):
        self.calls += 1
        kind, value = self.outcomes.pop(0)
        observation = Observation(xml=xml, table="the answers tried", observed=True)
        if kind == "observed":
            observation.problems = [value]
            return authoring_loop.EngineChecked(xml=xml, observation=observation, check_result=None)
        result = (StackApiCheckResult(passed=True, messages=["All checks passed."]) if kind == "pass" else
                  StackApiCheckResult(passed=False, connection_error=value) if kind == "down" else
                  StackApiCheckResult(passed=False, messages=[value]))
        return authoring_loop.EngineChecked(xml=xml, observation=observation, check_result=result)


@pytest.fixture
def engine(monkeypatch):
    def install(*outcomes):
        script = _Script(*outcomes)
        monkeypatch.setattr(conductor, "check_with_engine", script)
        monkeypatch.setattr("agents.seed_choice.deploy_checked_seeds", lambda xml, client: xml)
        return script
    return install


def _submit(run, result, ticket=None):
    ticket = ticket if ticket is not None else conductor.next_step(run).ticket
    return conductor.submit(run, ticket, result, client_factory=_Engine)


def test_the_conductor_runs_the_app_s_own_checks():
    # One door's change reaches the other: the same functions, not copies.
    assert conductor.check_fields is authoring_loop.check_fields
    assert conductor.check_with_engine is authoring_loop.check_with_engine
    assert conductor.read_reply is authoring_loop.read_reply
    assert conductor.MAX_ROUNDS == authoring_loop.MAX_ROUNDS


def test_the_step_carries_the_author_s_instructions_the_message_and_a_ticket():
    run = conductor.start(PLAN, "Matrix product")["run"]
    step = conductor.next_step(run)
    assert step.verdict == "step" and step.ticket and step.ticket in step.text
    assert "round 1 of 3" in step.text and "=== THE AUTHOR'S INSTRUCTIONS ===" in step.text
    assert f"Topic: {PLAN}" in step.text and "Existing fields: none (a new question)." in step.text
    # Asked again (a closed terminal, Esc), the open step comes back with the same ticket.
    assert conductor.next_step(run).ticket == step.ticket


def test_unreadable_then_failing_then_passing_reaches_retry_then_next(engine, tmp_path):
    script = engine(("fail", "Seed 7: 1 test case(s) failed"), ("pass", None))
    out = tmp_path / "q.xml"
    run = conductor.start(PLAN, "Matrix product", save_as=str(out))["run"]

    said = _submit(run, "hello")
    assert said.verdict == "retry" and "doesn't spend the round" in said.text
    assert "round 1 of 3" in conductor.next_step(run).text and script.calls == 0

    said = _submit(run, FIELDS_FORMAT_EXAMPLE)
    assert said.verdict == "retry" and "Seed 7" in said.text
    step = conductor.next_step(run)
    assert "round 2 of 3" in step.text and "Your previous attempt failed this check" in step.text
    assert "Seed 7" in step.text

    said = _submit(run, FIELDS_FORMAT_EXAMPLE)
    assert said.verdict == "next" and "PASSED in round 2" in said.text
    xml = out.read_text(encoding="utf-8")
    assert '<question type="stack">' in xml and "<forbidfloat>" in xml  # written import-safe, never compact
    assert conductor.next_step(run).verdict == "done"
    assert _submit(run, FIELDS_FORMAT_EXAMPLE, ticket="").verdict == "done"  # an ended run changes nothing


def test_a_second_unreadable_reply_spends_the_round(engine):
    engine()
    run = conductor.start(PLAN)["run"]
    _submit(run, "hello")
    said = _submit(run, "hello again")
    assert said.verdict == "retry" and "round 2 of 3" in conductor.next_step(run).text


def test_an_empty_diff_against_a_failure_is_refused(engine):
    engine(("fail", "Seed 7: 1 test case(s) failed"))
    run = conductor.start(PLAN)["run"]
    _submit(run, FIELDS_FORMAT_EXAMPLE)
    said = _submit(run, "[]")
    assert said.verdict == "retry" and "empty diff" in said.text


def test_the_same_stack_error_twice_stops(engine):
    engine(("fail", "Seed 7: 1 test case(s) failed"), ("fail", "Seed 7: 1 test case(s) failed"))
    run = conductor.start(PLAN)["run"]
    _submit(run, FIELDS_FORMAT_EXAMPLE)
    said = _submit(run, FIELDS_FORMAT_EXAMPLE)
    assert said.verdict == "stop" and "same error came twice" in said.text and not said.ticket
    assert conductor.next_step(run).verdict == "stop"


def test_three_failed_rounds_stop_and_write_no_question(engine, tmp_path):
    engine(("observed", "The model answers don't get full marks"), ("fail", "Seed 1: one"), ("fail", "Seed 2: two"))
    out = tmp_path / "q.xml"
    run = conductor.start(PLAN, save_as=str(out))["run"]
    for _ in range(2):
        assert _submit(run, FIELDS_FORMAT_EXAMPLE).verdict == "retry"
    said = _submit(run, FIELDS_FORMAT_EXAMPLE)
    assert said.verdict == "stop" and "after 3 rounds" in said.text and "Seed 2: two" in said.text
    assert not out.exists()


def test_stack_down_stops_at_once(engine):
    engine(("down", "Connection refused"))
    run = conductor.start(PLAN)["run"]
    said = _submit(run, FIELDS_FORMAT_EXAMPLE)
    assert said.verdict == "stop" and "Connection refused" in said.text


def test_a_ticket_not_the_open_step_s_is_refused_and_changes_nothing(engine):
    engine(("fail", "Seed 7: 1 test case(s) failed"))
    run = conductor.start(PLAN)["run"]
    old = conductor.next_step(run).ticket
    _submit(run, FIELDS_FORMAT_EXAMPLE, ticket=old)
    before = open(conductor._path(run), encoding="utf-8").read()
    for ticket in (old, "made-up", ""):
        with pytest.raises(conductor.ConductorError, match="isn't the open step's"):
            _submit(run, FIELDS_FORMAT_EXAMPLE, ticket=ticket)
    assert open(conductor._path(run), encoding="utf-8").read() == before


def test_runs_live_in_the_conductor_folder_and_a_bad_name_is_said():
    run = conductor.start(PLAN)["run"]
    assert os.path.exists(os.path.join(os.environ["CONDUCTOR_DIR"], f"{run}.json"))
    for bad in ("no-such-run", "../escape"):
        with pytest.raises(conductor.ConductorError):
            conductor.next_step(bad)
    with pytest.raises(conductor.ConductorError, match="plan"):
        conductor.start("  ")


def test_the_mcp_tools_start_and_continue_a_run(engine, tmp_path):
    engine(("pass", None))
    plan = tmp_path / "plan.md"
    plan.write_text(PLAN, encoding="utf-8")
    call = lambda name, args: mcp_server.call_tool(name, args, _Engine)  # noqa: E731
    content, failed = call("next_step", {"plan_path": str(plan), "title": "Matrix product",
                                         "save_as": str(tmp_path / "q.xml")})
    text = content[0]["text"]
    assert not failed and "Ticket: " in text
    run = text.split()[1].rstrip(":")
    ticket = text.split("Ticket: ")[1].split()[0]
    content, failed = call("submit", {"run": run, "ticket": "wrong", "result": FIELDS_FORMAT_EXAMPLE})
    assert failed and "isn't the open step's" in content[0]["text"]
    content, failed = call("submit", {"run": run, "ticket": ticket, "result": FIELDS_FORMAT_EXAMPLE})
    assert not failed and content[0]["text"].startswith("NEXT: PASSED")
    content, failed = call("read_reference_file", {"path": "menu"})
    assert not failed and content[0]["text"].strip()
