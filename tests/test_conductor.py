"""
The conductor (agents/conductor.py; design note step 4, 2026-11-25): scripted submits reach retry, then
next; the round limits are the app's; a ticket not the open step's is refused and changes nothing; a
closed terminal loses nothing; the reference desk's finder and readers are steps, read by the desk's own
code, on our real cheat-sheets. The engine is a script of outcomes: the checks themselves are the app's
own functions, covered by its build's tests (one test below checks they are the very same functions).
No STACK-API, no key, no bank write.
"""

import json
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

    def __call__(self, xml, client, bank_root, say=None, steps_off=(), missed_before=None):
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


@pytest.fixture(autouse=True)
def no_desk(monkeypatch):
    """The Author's rounds alone: a pipeline whose code tools are the mends, with no desk shelf, and no students."""
    monkeypatch.setattr(conductor, "_code_tools", lambda: ("tidy_maxima", "tidy_castext"))
    monkeypatch.setattr("agents.students.students_on", lambda: [])


@pytest.fixture
def desk(monkeypatch):
    """Ours with the docs reader on, the examples shelf off (the catalog is the bench's, not the repo's)."""
    monkeypatch.setattr(conductor, "_code_tools", lambda: ("tidy_maxima", "tidy_castext", "docs_reader"))
    conductor._DESKS.clear()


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
    assert "stacker:author" in step.text and "read_reference_file" in step.text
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
    assert not failed and "stacker:author" in text and "Ticket: " not in text  # the brief, for the main model
    run = text.split()[1].rstrip(":")
    content, _ = call("next_step", {"run": run, "full": True})
    ticket = content[0]["text"].split("Ticket: ")[1].split()[0]
    content, failed = call("submit", {"run": run, "ticket": "wrong", "result": FIELDS_FORMAT_EXAMPLE})
    assert failed and "isn't the open step's" in content[0]["text"]
    content, failed = call("submit", {"run": run, "ticket": ticket, "result": FIELDS_FORMAT_EXAMPLE})
    assert not failed and content[0]["text"].startswith("NEXT: PASSED")
    content, failed = call("read_reference_file", {"path": "menu"})
    assert not failed and content[0]["text"].strip()


def _lookup(run):
    return conductor._load(run)["lookup"]


def test_the_desk_runs_first_and_its_quotes_sit_beside_the_author_s_instructions(desk):
    from agents.docs_reader import QUOTED
    run = conductor.start(PLAN)["run"]
    step = conductor.next_step(run)
    assert "the docs finder, for the whole question" in step.text and "stacker:docs-finder" in step.text
    assert "THE INDEX" in step.text and "Matrix" in step.text  # the cheat-sheets' index, with the plan

    said = _submit(run, "not the format")
    assert said.verdict == "retry" and "PAGES:" in said.text
    assert "YOUR LAST REPLY DIDN'T READ" in conductor.next_step(run).text

    said = _submit(run, "PAGES:\nAuthoring/Answer_Tests/Calculus.md")
    assert said.verdict == "next" and "Calculus.md" in said.text
    step = conductor.next_step(run)
    assert "the docs readers" in step.text and "=== PART 1: THE MESSAGE ===" in step.text
    part = _lookup(run)["parts"][0][2]
    line = next(l for l in part.splitlines() if len(l.strip()) > 30)

    assert _submit(run, "not json").verdict == "retry"
    said = _submit(run, '{"1": "QUOTE:\\n' + line.replace('"', '\\"') + '"}')
    assert said.verdict == "next" and "1 passage(s) kept" in said.text
    step = conductor.next_step(run)
    assert "the Author, round 1 of 3" in step.text
    instructions, message = step.text.split("=== THE MESSAGE ===")
    assert QUOTED in instructions and line.strip() in instructions and line.strip() not in message


def test_a_reader_whose_reply_doesn_t_read_is_asked_once_more_then_left_out(desk):
    run = conductor.start(PLAN)["run"]
    _submit(run, "PAGES:\nAI_authors/stack_essentials.md")
    parts = len(_lookup(run)["parts"])
    assert parts > 1
    replies = {str(n): "NOTHING" for n in range(1, parts + 1)}
    replies["2"] = "a sentence of the reader's own"
    said = _submit(run, json.dumps(replies))
    assert said.verdict == "retry" and "part 2" in said.text
    step = conductor.next_step(run)
    assert "=== PART 2: THE MESSAGE ===" in step.text and "=== PART 1: THE MESSAGE ===" not in step.text
    said = _submit(run, json.dumps({"2": "still not a quote"}))
    assert said.verdict == "next" and "0 passage(s)" in said.text
    assert conductor._load(run)["step"] == conductor.AUTHOR


def test_a_reader_in_the_cli_may_propose_an_example_whole_as_in_the_app(monkeypatch):
    """2026-11-26: the CLI's readers get the app's offer (with the whole_examples tool on, as in the app), and a WHOLE
    reply reaches the Author as the app's desk shows it."""
    from agents.docs_reader import PROPOSED_WHOLE
    from agents.examples_catalog import Example
    monkeypatch.setattr(conductor, "_code_tools",
                        lambda: ("tidy_maxima", "tidy_castext", "examples_reader", "whole_examples"))
    fields = "QUESTIONTEXT:\n<p>Multiply: [[input:ans1]] [[validation:ans1]]</p>\n\nINPUT ans1:\nTYPE: matrix\nTANS: ta\n"
    product = Example("Features/Product", "Product", "STACK's feature example", fields=fields,
                      source="Features/Product.xml", licence="CC BY-SA 4.0")
    monkeypatch.setattr("agents.examples_catalog.load_catalog", lambda *args, **kwargs: {product.id: product})
    conductor._DESKS.clear()
    run = conductor.start(PLAN)["run"]
    _submit(run, "PAGES:\nFeatures/Product")
    step = conductor.next_step(run)
    assert "THIS IS THE WHOLE QUESTION. If the request could start from it" in step.text and "per answer box" in step.text

    said = _submit(run, json.dumps({"1": "WHOLE\nWHY: a matrix product\nDIFFERS: 3x3; the plan asks 2x2"}))
    assert said.verdict == "next"
    instructions, _message = conductor.next_step(run).text.split("=== THE MESSAGE ===")
    assert PROPOSED_WHOLE in instructions and "=== Features/Product (whole) ===" in instructions
    assert "SOURCE: Features/Product.xml, CC BY-SA 4.0" in instructions and "DIFFERS: 3x3; the plan asks 2x2" in instructions


def test_a_failed_round_asks_the_desk_about_the_failure_and_its_quotes_ride_in_the_retry(desk, engine):
    engine(("fail", "Seed 7: Matrix input: entries must be numbers"), ("pass", None))
    run = conductor.start(PLAN)["run"]
    _submit(run, "PAGES:\nAuthoring/Answer_Tests/Calculus.md")
    _submit(run, '{"1": "NOTHING"}')
    said = _submit(run, FIELDS_FORMAT_EXAMPLE)
    assert said.verdict == "retry" and "docs finder, for round 1's failure" in said.text
    assert "WHAT WENT WRONG" in conductor.next_step(run).text and "Seed 7" in conductor.next_step(run).text
    _submit(run, "PAGES:\nAuthoring/Answer_Tests/Calculus.md")
    part = _lookup(run)["parts"][0][2]
    line = next(l for l in part.splitlines() if len(l.strip()) > 30)
    _submit(run, json.dumps({"1": f"QUOTE:\n{line}"}))
    step = conductor.next_step(run)
    instructions, message = step.text.split("=== THE MESSAGE ===")
    assert "round 2 of 3" in step.text and line.strip() in message and line.strip() not in instructions
    assert _submit(run, FIELDS_FORMAT_EXAMPLE).verdict == "next"


def test_a_format_mistake_doesn_t_send_the_author_back_to_the_desk(desk, engine):
    engine()
    run = conductor.start(PLAN)["run"]
    _submit(run, "PAGES:\nAuthoring/Answer_Tests/Calculus.md")
    _submit(run, '{"1": "NOTHING"}')
    _submit(run, "hello")
    _submit(run, "hello again")  # the round is spent on a reply that never reached STACK
    assert conductor._load(run)["step"] == conductor.AUTHOR and "round 2 of 3" in conductor.next_step(run).text


def test_the_brief_says_what_to_start_and_readers_hand_back_their_own_part(desk):
    run = conductor.start(PLAN)["run"]
    brief = conductor.next_step(run, full=False)
    assert "stacker:docs-finder" in brief.text and f'"run {run}"' in brief.text and not brief.ticket
    assert "THE INDEX" not in brief.text  # the step's text is for the subagent, not the main conversation
    _submit(run, "PAGES:\nAI_authors/stack_essentials.md")
    parts = len(_lookup(run)["parts"])
    brief = conductor.next_step(run, full=False)
    assert "stacker:docs-reader" in brief.text and ", ".join(str(n) for n in range(1, parts + 1)) in brief.text

    one = conductor.next_step(run, part=2)
    assert "=== PART 2: THE MESSAGE ===" in one.text and "=== PART 1: THE MESSAGE ===" not in one.text
    with pytest.raises(conductor.ConductorError, match="isn't one waiting"):
        conductor.next_step(run, part=parts + 1)
    ticket = one.ticket
    said = conductor.submit(run, ticket, "NOTHING", part=2)
    assert said.verdict == "next" and "still out: 1" in said.text and said.ticket == ticket
    with pytest.raises(conductor.ConductorError, match="already"):
        conductor.submit(run, ticket, "NOTHING", part=2)
    assert "2" not in conductor.next_step(run, full=False).text.split("for N in:")[1].split(",")
    for number in range(1, parts + 1):
        if number != 2:
            said = conductor.submit(run, ticket, "NOTHING", part=number)
    assert said.verdict == "next" and "0 passage(s)" in said.text
    assert conductor._load(run)["step"] == conductor.AUTHOR


# --- The students ------------------------------------------------------------------------------------

@pytest.fixture
def students(monkeypatch, engine):
    """A run whose question passed, with both students on; the students' engine answers as STACK does."""
    from tests.test_students import FakeStack
    monkeypatch.setattr("agents.students.students_on", lambda: ["breaker", "student"])
    engine(("pass", None))
    run = conductor.start(PLAN)["run"]
    said = _submit(run, FIELDS_FORMAT_EXAMPLE)
    assert said.verdict == "next" and "now the students try it: breaker, student" in said.text
    stack = FakeStack()
    return run, (lambda: stack)


def _tool(run, student, name, tool_input, factory):
    return conductor.student_tool(run, student, name, tool_input, factory)


def test_after_a_pass_the_students_try_it_blind_each_with_its_own_step(students):
    run, factory = students
    brief = conductor.next_step(run, full=False)
    assert '"run ' + run + ', student NAME"' in brief.text and "breaker, student" in brief.text
    with pytest.raises(conductor.ConductorError, match="Say which student"):
        conductor.next_step(run)
    step = conductor.next_step(run, student="breaker")
    assert "=== YOUR INSTRUCTIONS ===" in step.text and "show_question first" in step.text
    assert "QUESTIONVARIABLES" not in step.text and "<question" not in step.text  # blind: nothing of the XML
    shown = _tool(run, "breaker", "show_question", {}, factory)
    assert shown.startswith("Variant 1") and "SECRET_MODEL_ANSWER" not in shown
    marked = _tool(run, "breaker", "submit_answers", {"tries": [{"answers": {"ans1": "3*x", "ans2": "2"}}]}, factory)
    assert "Mark: 0.5 of 1" in marked


def test_a_report_without_the_typed_answers_is_refused_once_then_the_findings_close_the_run(students):
    run, factory = students
    ticket = conductor.next_step(run, student="breaker").ticket
    _tool(run, "breaker", "show_question", {}, factory)
    _tool(run, "breaker", "submit_answers", {"tries": [{"answers": {"ans1": "3*x", "ans2": "2"}}]}, factory)
    finding = {"about": "marking", "what_happened": "0.5", "why_wrong": "3*x is marked half"}
    said = conductor.submit(run, ticket, json.dumps({"findings": [finding]}), factory, student="breaker")
    assert said.verdict == "retry" and "gives no answers" in said.text
    finding["answers"] = {"ans1": "3*x", "ans2": "2"}
    said = conductor.submit(run, ticket, json.dumps({"findings": [finding]}), factory, student="breaker")
    assert said.verdict == "received" and "still trying: student" in said.text
    with pytest.raises(conductor.ConductorError, match="isn't a student still trying"):
        conductor.submit(run, ticket, "[]", factory, student="breaker")
    said = conductor.submit(run, ticket, "[]", factory, student="student")
    assert said.verdict == "next" and "F1" in said.text and "STACK, re-run on those answers" in said.text
    assert conductor.next_step(run).verdict == "done"


def test_a_student_s_minute_is_up_as_in_the_app(students, monkeypatch):
    run, factory = students
    clock = [100.0]
    monkeypatch.setattr("agents.students._clock", lambda: clock[0])
    _tool(run, "student", "show_question", {}, factory)
    clock[0] += 61
    from agents.students import TIME_UP
    assert _tool(run, "student", "show_question", {}, factory) == TIME_UP


def test_the_student_tools_are_only_for_the_students_step(engine):
    engine()
    run = conductor.start(PLAN)["run"]
    with pytest.raises(conductor.ConductorError, match="aren't trying"):
        conductor.student_tool(run, "breaker", "show_question", {})



def test_a_student_is_told_how_a_finding_is_written_and_a_report_in_another_shape_is_refused(students):
    # Live run of 2026-11-25: one student wrote `problem` for why_wrong, the other plain sentences; both lost.
    run, factory = students
    step = conductor.next_step(run, student="student")
    assert "`why_wrong` (string" in step.text and "`about` (marking|feedback|display" in step.text
    _tool(run, "student", "show_question", {}, factory)
    _tool(run, "student", "submit_answers", {"tries": [{"answers": {"ans1": "3*x", "ans2": "2"}}]}, factory)
    said = conductor.submit(run, step.ticket, json.dumps(["Sums get full marks"]), factory, student="student")
    assert said.verdict == "retry" and "finding 1 is not an object" in said.text
    wrong = {"answers": {"ans1": "3*x", "ans2": "2"}, "problem": "half marks"}
    said = conductor.submit(run, step.ticket, json.dumps({"findings": [wrong]}), factory, student="student")
    assert said.verdict == "retry" and "has no about, what_happened, why_wrong" in said.text
    right = {"about": "marking", "answers": {"ans1": "3*x", "ans2": "2"}, "what_happened": "0.5",
             "why_wrong": "half marks"}
    said = conductor.submit(run, step.ticket, json.dumps({"findings": [right]}), factory, student="student")
    assert said.verdict == "received"
    said = conductor.submit(run, step.ticket, "[]", factory, student="breaker")
    assert "Says: half marks" in said.text and "judge_findings" not in said.text
