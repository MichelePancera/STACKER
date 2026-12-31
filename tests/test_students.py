"""
The students (session 3 of docs/batch_work_plan.md, 2026-10-22): the one
list of agents, the blind tools, the two students, the Planner's verdicts
and the person's, and the findings kept and re-run. No model, no engine:
fake backends and a fake STACK-API that answers like the real one did
(replies captured from the local STACK-API that day).
"""
import json
import os

import pytest

from agents import agent_registry, agent_settings, definitions, reporting, run_status, students
from agents.finding_board import FindingBoard
from agents.interface_decision import InterfaceDecision, check_decision
from agents.planner import build_review_signal_executor
from agents.retrieved_authoring import BuildResult, summarize_build_result
from agents.session import current_session
from agents.student_view import MAX_PER_CALL, MAX_SUBMISSIONS, BlindQuestion, student_tool_executor
from tests.conftest import FakeResponse

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

XML = """<quiz><question type="stack"><name><text>t</text></name>
<questionvariables><text>a:rand(5)+2; ta:a*x^2;</text></questionvariables>
<questiontext><text>Q</text></questiontext>
<questionnote><text>a={@a@}</text></questionnote>
</question></quiz>"""

MODEL_ANSWER = "SECRET_MODEL_ANSWER"
RENDER = {
    "questionrender": "<p>Differentiate \\(3x^2\\).</p><p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>"
                      "<p>Pick: [[input:ans2]] [[feedback:prt_ans2]]</p><p>[[input:ans3]]</p><p>[[input:ans4]]</p>",
    "questionsamplesolutiontext": "<p>The derivative is \\(6x\\).</p>",
    "questioninputs": {
        "ans1": {"samplesolution": {"": MODEL_ANSWER}, "samplesolutionrender": MODEL_ANSWER,
                 "configuration": {"type": "algebraic", "syntaxHint": "", "syntaxHintType": "value"},
                 "render": '<input type="text" name="stack1__ans1" value="" />'},
        "ans2": {"samplesolution": {"_2": "2"},
                 "configuration": {"type": "checkbox", "options": {"1": "odd", "2": "even"}},
                 "render": "<div class=\"answer\">...</div>"},
        "ans3": {"samplesolution": {"_sub_0_0": MODEL_ANSWER},
                 "configuration": {"type": "matrix", "width": 2, "height": 1}, "render": "<table>...</table>"},
        "ans4": {"samplesolution": {"": MODEL_ANSWER}, "configuration": {"type": "string"},
                 "render": '<input type="text" style="display:none" value="" />'},
    },
    "questionnote": "a=3 SECRET_NOTE",
    "questionseed": 1,
}
GRADE = {
    "isgradable": True, "score": 0.5, "scores": {"prt_ans1": 0, "prt_ans2": 1, "total": 0.5},
    "scoreweights": {"prt_ans1": 0.5, "prt_ans2": 0.5, "total": "1"},
    "specificfeedback": "",
    "prts": {"prt_ans1": "<div class=\"incorrect\"><p>Incorrect answer.</p></div><p>Check the power rule.</p>",
             "prt_ans2": "<div class=\"correct\"><p>Correct answer, well done.</p></div>"},
    "prtresults": {"prt_ans1": {"answernotes": ["SECRET_ANSWERNOTE", "prt_ans1-1-F"]}},
    "responsesummary": "Seed: 1; ans1: 3x [valid] SECRET_SUMMARY",
}
# What STACK really returns when the feedback sits below the question (B1 of the review of 2026-10-22):
# the tags are still in it, and a worked solution can carry one too.
RENDER_TAGGED = {**RENDER, "questionsamplesolutiontext": "<p>Factorise: \\((x-1)(x-2)\\).</p>[[feedback:prt_factorised_form]]"}
GRADE_TAGGED = {**GRADE, "specificfeedback": "<p>[[feedback:prt_ans1]]</p><p>[[feedback:prt_factorised_form]]</p>",
                "prts": {**GRADE["prts"], "prt_factorised_form": "<p>Not factorised.</p>"}}
VALIDATE = {"validation": "<p>Your last answer was interpreted as follows: \\[ 6x \\]</p>"
                          "<input type=\"hidden\" name=\"ans1_val\" value=\"6*x\" />"}


class FakeStack:
    """Answers like the STACK-API's /render, /validate and /grade; records every body it got."""

    def __init__(self, render=RENDER, grade=GRADE):
        self.bodies = []
        self.replies = {"render": render, "grade": grade, "validate": VALIDATE}

    def ask(self, route, body):
        self.bodies.append((route, body))
        return self.replies[route], None


def _all_text(question: BlindQuestion, client) -> str:
    executor = student_tool_executor(question)
    return "\n".join([
        executor("show_question", {}),
        executor("check_answer", {"input": "ans1", "answer": "6*x"}),
        executor("submit_answers", {"answers": {"ans1": "6*x", "ans2": "2", "ans3": "matrix([1,2])"}}),
        question.replay({"ans1": "6*x"}, 1),
    ])


def test_an_answer_stack_refuses_comes_with_stacks_reason():
    # "STACK could not read these answers" told a teacher nothing of the missing star (T04, 2026-12-30).
    question = BlindQuestion("<question></question>", FakeStack(grade={"isgradable": False}))
    question.show()
    question._BlindQuestion__client.replies["validate"] = {"validation": "<p>You seem to be missing * characters.</p>"}
    said = question.replay({"ans1": "2x"}, 1)
    assert "ans1: You seem to be missing * characters." in said and "Left out: ans2" in said


# --- One list of agents ----------------------------------------------------------------------

def test_every_agent_folder_is_registered_and_the_order_is_the_pipelines():
    folders = sorted(n for n in os.listdir(definitions.AGENTS_DIR) if os.path.isdir(os.path.join(definitions.AGENTS_DIR, n)))
    assert sorted(agent_registry.names()) == folders
    assert agent_registry.names() == ("concierge", "orchestrator", "planner", "retriever", "author", "breaker", "student",
                                      "variant_mode", "variant_writer", "variants", "form_filler", "maxima", "writer", "solver", "diagnostician", "docs_finder", "docs_reader",
                                      "plan_router", "plan_listener", "plan_drafter", "plan_voice", "plan_reader",
                                      "ben_planner", "ben_author", "ben_reviewer", "ben_enricher", "description_keeper",
                                      "analysis_reviewer", "gaps_reader", "bank_organizer", "group_reviewer",
                                      "marking_judge", "teaching_reader", "document_reader", "set_editor", "examiner", "own_reader")


def test_every_list_of_agents_comes_from_the_registry():
    names = agent_registry.names()
    assert agent_settings.AGENT_NAMES == names
    assert tuple(agent_settings.RECOMMENDED) == names
    assert tuple(agent_settings.XAI_ONLY) == names
    assert set(definitions.PLACEHOLDERS) == set(names)
    assert set(reporting.AGENT_NAMES) == set(names)
    assert set(run_status.AGENT_NAMES) == set(names)
    assert definitions.agent_names() == sorted(names)
    from webapp.server.settings import AGENT_ROLES
    assert tuple(AGENT_ROLES) == names


def test_the_students_defaults_and_switches():
    # Both as the Planner and the Author since 2026-10-23: at low effort, and Haiku for the typical
    # student, they stopped early and stayed on variant 1 (Michele, after the live batch test).
    for name in ("breaker", "student"):
        assert agent_settings.RECOMMENDED[name].model == "claude-sonnet-5-6"
        assert agent_settings.RECOMMENDED[name].effort == "medium"
        assert agent_settings.XAI_ONLY[name].model == "grok-4.6"
    assert agent_settings.TOGGLABLE_AGENTS == ("orchestrator", "author", "breaker", "student", "solver", "ben_enricher")
    current_session().settings.set_enabled("breaker", False)
    assert students.students_on() == ["student"]
    with pytest.raises(ValueError):
        current_session().settings.set_enabled("planner", False)


def test_an_agent_file_missing_a_field_is_named(tmp_path):
    (tmp_path / "someone").mkdir()
    (tmp_path / "someone" / "agent.json").write_text(json.dumps({"title": "Someone"}), encoding="utf-8")
    with pytest.raises(ValueError, match="agent.json: missing"):
        agent_registry.load(str(tmp_path))


def test_the_pipeline_arrows_join_every_agent_from_the_concierge():
    """The Pipeline page's arrows (hands_to, 2026-10-23): in each pipeline (agents/pipelines.py,
    2026-11-02), every agent it uses is reached from the Concierge, where every conversation starts,
    and every one passes its work on; every registered agent is in one of ours."""
    from agents import pipelines
    ours = [p for p in pipelines.load().values() if p.ours]
    for pipeline in ours:
        arrows = {}
        for start, end, _what in pipelines.arrows(pipeline):
            arrows.setdefault(start, []).append(end)
        reached, todo = set(), ["concierge"]
        while todo:
            name = todo.pop()
            if name not in reached:
                reached.add(name)
                todo.extend(arrows.get(name, []))
        assert reached == set(pipeline.agents), pipeline.name
        assert set(arrows) == set(pipeline.agents), pipeline.name
    # The person's own readers are in a pipeline of theirs, never in ours (2026-12-29).
    assert set().union(*(p.agents for p in ours)) | {pipelines.OWN_READER} == set(agent_registry.names())
    assert all(what for agent in agent_registry.AGENTS for _, what in agent.hands_to)


def test_an_arrow_to_an_agent_that_does_not_exist_is_named(tmp_path):
    (tmp_path / "someone").mkdir()
    (tmp_path / "someone" / "agent.json").write_text(json.dumps({
        "title": "Someone", "role": "r", "order": 1, "default": {"model": "m", "effort": "low"},
        "xai_only": {"model": "m", "effort": "low"}, "hands_to": [{"to": "nobody", "what": "w"}]}), encoding="utf-8")
    with pytest.raises(ValueError, match="hands_to names 'nobody'"):
        agent_registry.load(str(tmp_path))


def test_every_registered_agent_is_on_the_pipeline_map():
    """The map's agent table and the graph name every agent (docs/pipeline/)."""
    with open(os.path.join(PROJECT_ROOT, "docs", "pipeline", "pipeline_map.md"), encoding="utf-8") as f:
        table = f.read().split("## Agents and default models", 1)[1].split("\n## ", 1)[0]
    with open(os.path.join(PROJECT_ROOT, "docs", "pipeline", "pipeline-graph.js"), encoding="utf-8") as f:
        graph = f.read()
    for agent in agent_registry.AGENTS:
        assert f"| {agent.title} |" in table, agent.name
        assert f'id: "{agent.name}"' in graph or f"definitions/agents/{agent.name}/" in graph, agent.name


def test_settings_switch_any_switchable_agent_and_still_read_the_old_author_flag():
    from webapp.server.settings import enabled_choices
    assert enabled_choices({}) == {"orchestrator": True, "author": True, "breaker": True, "student": True, "solver": True,
                                   "ben_enricher": False}
    assert enabled_choices({"author_enabled": False})["author"] is False
    chosen = enabled_choices({"enabled": {"breaker": False, "planner": False}})
    assert chosen == {"orchestrator": True, "author": True, "breaker": False, "student": True, "solver": True,
                      "ben_enricher": False}


# --- The blind tools -------------------------------------------------------------------------

def test_the_student_never_sees_the_model_answer_notes_or_question_note():
    client = FakeStack()
    text = _all_text(BlindQuestion(XML, client), client)
    for secret in (MODEL_ANSWER, "SECRET_ANSWERNOTE", "SECRET_NOTE", "SECRET_SUMMARY", "prt_ans1", "questionvariables",
                   "rand(5)"):
        assert secret not in text, secret


def test_the_student_never_sees_a_prts_name_in_the_feedback_or_the_worked_solution():
    """B1: STACK keeps [[feedback:prtX]] in the feedback below the question; a PRT's name can give the answer away."""
    client = FakeStack(render=RENDER_TAGGED, grade=GRADE_TAGGED)
    text = _all_text(BlindQuestion(XML, client), client)
    for secret in ("prt_", "factorised_form", "[[feedback", "[[validation"):
        assert secret not in text, secret
    assert "Feedback below the question" not in text, "tags only: each box is listed already"
    assert "[feedback 3]" in text.split("Worked solution", 1)[1], "the solution's tag, numbered like the boxes"

    worded = FakeStack(render=RENDER, grade={**GRADE, "specificfeedback": "<p>See [[feedback:prt_ans1]] first.</p>"})
    question = BlindQuestion(XML, worded)
    question.show()
    assert "Feedback below the question: See [feedback 1] first." in question.submit({"ans1": "6*x"})


def test_the_blind_question_holds_no_readable_xml():
    question = BlindQuestion(XML, FakeStack())
    readable = {name: value for name, value in vars(question).items() if not name.startswith("_BlindQuestion__")}
    assert not any(isinstance(value, str) and "<question" in value for value in readable.values())


def test_show_turns_inputs_into_boxes_and_feedback_into_numbered_places():
    client = FakeStack()
    shown = BlindQuestion(XML, client).show()
    assert shown.startswith("Variant 1 of 10.")  # randomised: the check's ten seeds
    assert "[input ans1: type your answer (algebraic)]" in shown
    assert "choose one or more option numbers, comma-separated: 1) odd; 2) even" in shown
    assert "a 1x2 grid of boxes" in shown
    assert "can't operate it" in shown  # a hidden (dragged or drawn) input
    assert "[feedback 1]" in shown and "[feedback 2]" in shown
    assert "[[validation" not in shown


def test_answers_go_to_stack_as_moodles_form_sends_them():
    client = FakeStack()
    question = BlindQuestion(XML, client)
    question.show()
    question.submit({"ans1": "6*x", "ans2": "1, 2", "ans3": "matrix([1,f(2,3)])"}, variant=3)
    route, body = client.bodies[-2]  # the grade; the last is the worked solution's render
    assert route == "grade" and body["seed"] == 3
    assert body["answers"] == {"ans1": "6*x", "ans2_1": "1", "ans2_2": "2", "ans3_sub_0_0": "1", "ans3_sub_0_1": "f(2,3)"}
    assert "<deployedseed>3</deployedseed>" in body["questionDefinition"]


def test_a_grid_is_filled_however_its_written_and_what_isnt_a_grid_is_said_to_be_about_the_tool():
    """T55, 2026-12-31: [[1,0,1]] "could not be read", the student reported the question, and its text went out asking for matrix(...)."""
    from agents.student_view import _matrix_cells
    row = {"ans_sub_0_0": "1", "ans_sub_0_1": "0", "ans_sub_0_2": "1"}
    assert _matrix_cells("ans", "[[1,0,1]]", 1) == _matrix_cells("ans", "[1, 0, 1]", 1) == _matrix_cells("ans", "matrix([1,0,1])", 1) == row
    assert _matrix_cells("ans", "[[1],[2]]", 2) == _matrix_cells("ans", "[1,2]", 2) == {"ans_sub_0_0": "1", "ans_sub_1_0": "2"}
    question = BlindQuestion(XML, FakeStack())
    assert "types no brackets and no matrix()" in question.show()
    assert "no fault of the question" in question.submit({"ans3": "1, 2"})


def test_submit_shows_the_mark_and_feedback_and_the_worked_solution_once():
    client = FakeStack()
    question = BlindQuestion(XML, client)
    question.show()
    first = question.submit({"ans1": "3*x"})
    assert "Mark: 0.5 of 1." in first
    assert "Feedback 1 (0 of 1 for this part): Incorrect answer.\nCheck the power rule." in first
    assert "Worked solution" in first and "6x" in first
    assert "Worked solution" not in question.submit({"ans1": "6*x"})


def test_the_student_must_look_first_and_has_a_limit():
    question = BlindQuestion(XML, FakeStack())
    assert question.submit({"ans1": "x"}).startswith("Error: look at the question first")
    question.show()
    assert "no input ans9" in question.submit({"ans9": "x"})
    assert "variants 1 to 10" in question.show(variant=11)
    for _ in range(MAX_SUBMISSIONS - question.submissions):
        question.submit({"ans1": "x"})
    assert question.submit({"ans1": "x"}).startswith(f"Error: that's {MAX_SUBMISSIONS} submissions")
    assert "Mark:" in question.replay({"ans1": "x"})  # the code's own re-run has no limit


def test_several_tries_go_in_one_call_each_headed_and_counted():
    """Michele, 2026-11-02, "students should not take so long": one model round carries up to MAX_PER_CALL tries."""
    question = BlindQuestion(XML, FakeStack())
    run = student_tool_executor(question)
    run("show_question", {})
    reply = run("submit_answers", {"tries": [{"answers": {"ans1": "3*x"}}, {"answers": {"ans1": "6*x"}, "variant": 2}]})
    assert reply.startswith('1. {"ans1": "3*x"} (variant 1):\nVariant 1. Mark: 0.5 of 1.')
    assert '\n\n2. {"ans1": "6*x"} (variant 2):\nVariant 2. Mark: 0.5 of 1.' in reply
    assert question.submissions == 2, "each try counts against the limit"
    checks = run("check_answer", {"checks": [{"input": "ans1", "answer": "6*x"}, {"input": "ans1", "answer": "6x"}]})
    assert checks.startswith("1. ans1 = 6*x (variant 1):") and checks.count("interpreted as follows") == 2
    # The single form a model may still send, and a list sent as a JSON string, work too.
    assert run("submit_answers", {"answers": {"ans1": "x"}}).startswith("Variant 1. Mark:")
    assert run("submit_answers", {"tries": json.dumps([{"answers": {"ans1": "x"}}])}).startswith("Variant 1. Mark:")
    too_many = run("submit_answers", {"tries": [{"answers": {"ans1": "x"}}] * (MAX_PER_CALL + 1)})
    assert too_many.endswith(f"Only the first {MAX_PER_CALL} were tried: send the rest in another call.")
    # A finding may quote any answer of a call that carried several.
    assert ("ans1", "6*x") in students._typed([("submit_answers", {"tries": [{"answers": {"ans1": "6 * x"}}]}, "")])


def test_an_engine_failure_is_a_line_the_model_reads():
    class Down:
        def ask(self, route, body):
            return None, "Could not reach the STACK API"
    assert BlindQuestion(XML, Down()).show().startswith("Error: STACK could not show the question")


# --- The students ----------------------------------------------------------------------------

# The report's check (answers with each finding about a mark) is off in the tests that
# script a student's tries: they test what a report carries; the check has its own.
REAL_REPORT_REFUSAL = students._report_refusal


@pytest.fixture(autouse=True)
def no_report_floor(monkeypatch):
    monkeypatch.setattr(students, "_report_refusal", lambda *args: "")


class ScriptedStudent:
    """A fake backend that calls the tools it is given, in order, then reports."""

    def __init__(self, calls, findings):
        self.calls, self.findings, self.seen = calls, findings, []

    def generate(self, **kwargs):
        self.seen.append(kwargs)
        for name, tool_input in self.calls:
            kwargs["tool_executor"](name, tool_input)
        for answers in _answers_in(self.findings):  # a finding quotes answers it really typed
            kwargs["tool_executor"]("submit_answers", {"answers": answers})
        kwargs["tool_executor"]("report_findings", {"findings": self.findings})
        return FakeResponse(text="", agent_label=kwargs["agent_label"])


def _answers_in(findings) -> list:
    """The answers a scripted report quotes, whatever shape it was sent in."""
    findings = students._as_list(findings)
    found = []
    for entry in findings:
        entry = students._decoded(entry)
        answers = students._decoded(entry.get("answers")) if isinstance(entry, dict) else None
        if isinstance(answers, dict) and answers:
            found.append(answers)
    return found


def _finding(answers=None, why="wrong"):
    return {"variant": 1, "answers": answers or {}, "what_happened": "got 0", "why_wrong": why}


def test_both_students_try_it_and_findings_are_numbered_with_the_engines_reply():
    client = FakeStack()
    breaker = ScriptedStudent([("show_question", {})], [_finding({"ans1": "6*x"}, "correct but 0")])
    student = ScriptedStudent([("show_question", {})], [_finding(why="feedback unclear")])
    findings, responses, silent = students.run_students(XML, client, {"breaker": breaker, "student": student})
    assert [f.number for f in findings] == ["F1", "F2"] and silent == []
    assert findings[0].student == "breaker" and "Mark: 0.5 of 1." in findings[0].engine
    assert findings[1].engine == ""  # no answers, nothing to re-run
    assert len(responses) == 2
    seen = breaker.seen[0]
    assert seen["agent_label"] == "breaker" and seen.get("terminal_tools") is None and seen["stop_when"]()
    assert "XML" not in seen["user_message"] and "<question" not in seen["system_prompt"]
    assert {tool["name"] for tool in seen["tools"]} == {"show_question", "check_answer", "submit_answers", "report_findings"}


def test_a_reader_is_tried_on_one_question_and_says_what_it_found(monkeypatch):
    monkeypatch.setattr("agents.pricing.response_cost_usd", lambda response: 0.0012)
    reader = {"name": "Plain language", "looks_for": "hard words"}
    model = ScriptedStudent([("show_question", {})], [_finding({"ans1": "6*x"}, "a hard word")])
    tried = students.try_reader(reader, XML, FakeStack(), model)
    assert tried == {"findings": [{"saw": "got 0", "says": "a hard word", "variant": 1, "answers": "ans1: 6*x"}], "silent": "", "cost_usd": 0.0012}
    assert "hard words" in model.seen[0]["system_prompt"]


def test_a_stop_ends_the_students_step_at_once_without_waiting_for_one_still_trying():
    # Issue #40: Stop showed "Stopping after this step…" for minutes while the students' calls ran on.
    import threading
    import time

    from agents.run_control import RunStopped, stoppable

    released = threading.Event()

    class SlowStudent:
        def generate(self, **kwargs):
            released.wait(30)  # a call in flight that nothing interrupts
            return FakeResponse(text="", agent_label=kwargs["agent_label"])

    stop = threading.Event()
    threading.Timer(0.2, stop.set).start()
    started = time.monotonic()
    try:
        with stoppable(stop), pytest.raises(RunStopped):
            students.run_students(XML, FakeStack(), {"breaker": SlowStudent()})
        assert time.monotonic() - started < 5
    finally:
        released.set()


def test_at_most_five_findings_each():
    many = [_finding(why=str(n)) for n in range(8)]
    findings, _, _ = students.run_students(XML, FakeStack(), {"breaker": ScriptedStudent([], many)})
    assert len(findings) == students.MAX_FINDINGS


@pytest.mark.parametrize("reported", [
    json.dumps([_finding({"ans1": "6*x"}, "sent as a JSON string")]),   # Grok and DeepSeek can
    _finding({"ans1": "6*x"}, "one finding sent as a dict"),
    [{**_finding(why="answers sent as text"), "answers": json.dumps({"ans1": "6*x"})}],
    [json.dumps(_finding({"ans1": "6*x"}, "each entry a JSON string"))],
])
def test_a_report_in_another_shape_keeps_its_findings(reported):
    """B2: a dict, or an answer list as text, crashed the build round; a JSON string lost every finding."""
    findings, _, silent = students.run_students(XML, FakeStack(), {"breaker": ScriptedStudent([], reported)})
    assert len(findings) == 1 and silent == []
    assert "Mark: 0.5 of 1." in findings[0].engine and findings[0].answers == {"ans1": "6*x"}


@pytest.mark.parametrize("reported", [5, "not json", [3, None, "x"], {"answers": 7, "why_wrong": "w"}])
def test_a_report_that_is_no_list_of_findings_crashes_nothing(reported):
    findings, _, silent = students.run_students(XML, FakeStack(), {"breaker": ScriptedStudent([], reported)})
    assert silent == []  # it did report: what it sent just holds no usable finding
    assert all(f.answers == {} for f in findings)


class SilentStudent:
    """A fake backend that tries an answer and ends in plain text (or at its round limit) without reporting."""

    def __init__(self, reports_when_asked):
        self.reports_when_asked, self.seen = reports_when_asked, []

    def generate(self, **kwargs):
        self.seen.append(kwargs)
        if len(self.seen) == 1:
            kwargs["tool_executor"]("show_question", {})
            kwargs["tool_executor"]("submit_answers", {"answers": {"ans1": "3*x"}})
        elif self.reports_when_asked:
            kwargs["tool_executor"]("report_findings", {"findings": [_finding({"ans1": "3*x"}, "asked again")]})
        return FakeResponse(text="I think it's fine.", agent_label=kwargs["agent_label"])


def test_a_student_that_stops_without_reporting_is_asked_once_with_only_the_report_tool():
    """B3: at the round limit the last call has no tools, so report_findings could never be called."""
    assert students.MAX_TOOL_ROUNDS > 2 * MAX_SUBMISSIONS
    breaker = SilentStudent(reports_when_asked=True)
    findings, responses, silent = students.run_students(XML, FakeStack(), {"breaker": breaker})
    assert [f.why_wrong for f in findings] == ["asked again"] and silent == []
    assert len(responses) == 2, "both calls are billed: both count"
    first, again = breaker.seen
    assert first["max_tool_rounds"] == students.MAX_TOOL_ROUNDS
    assert [tool["name"] for tool in again["tools"]] == ["report_findings"] and again["terminal_tools"] == {"report_findings"}
    assert 'submit_answers {"answers": {"ans1": "3*x"}}: Variant 1. Mark: 0.5 of 1.' in again["user_message"]


def test_an_empty_last_reply_at_the_round_limit_is_asked_to_report_too():
    """At the limit the backend's last call has no tools; an empty reply there raises, after it was journalled."""
    from agents.backend import EmptyFinalReplyError

    class EmptyAtTheLimit(SilentStudent):
        def generate(self, **kwargs):
            if not self.seen:
                self.seen.append(kwargs)
                raise EmptyFinalReplyError("empty final reply", agent_label="breaker")
            return super().generate(**kwargs)

    findings, _, silent = students.run_students(XML, FakeStack(), {"breaker": EmptyAtTheLimit(reports_when_asked=True)})
    assert [f.why_wrong for f in findings] == ["asked again"] and silent == []


def test_a_student_that_never_reports_is_named_in_the_review_not_read_as_a_clean_pass():
    breaker = SilentStudent(reports_when_asked=False)
    findings, _, silent = students.run_students(XML, FakeStack(), {"breaker": breaker})
    assert findings == [] and len(breaker.seen) == 2, "asked once more, not again and again"
    text = students.findings_text(findings, [], silent)
    assert "Students with no report on this draft:" in text
    assert "Tricky student: didn't report (it stopped without report_findings)" in text and "not that it is fine" in text


class DiligentStudent:
    """A fake backend that reports early, then, if refused, does what the refusal asks and reports again."""

    def __init__(self, first_tries, report, after_refusal):
        self.first_tries, self.report, self.after_refusal = first_tries, report, after_refusal
        self.replies, self.seen = [], []

    def generate(self, **kwargs):
        self.seen.append(kwargs)
        run = kwargs["tool_executor"]
        run("show_question", {})
        for answers, variant in self.first_tries:
            run("submit_answers", {"answers": answers, "variant": variant})
        self.replies.append(run("report_findings", {"findings": self.report}))
        if kwargs["stop_when"]():
            return FakeResponse(text="", agent_label=kwargs["agent_label"])
        for answers, variant in self.after_refusal:
            run("submit_answers", {"answers": answers, "variant": variant})
        self.replies.append(run("report_findings", {"findings": self.report}))
        assert kwargs["stop_when"](), "the second report is taken whatever it stands on"
        return FakeResponse(text="", agent_label=kwargs["agent_label"])


def test_a_report_on_few_answers_is_taken_and_the_start_says_how_many_variants(monkeypatch):
    """No hard minimum (Michele, 2026-10-23): a true/false question has two answers to try."""
    monkeypatch.setattr(students, "_report_refusal", REAL_REPORT_REFUSAL)
    breaker = DiligentStudent([({"ans1": "6*x"}, 1)], [], [])
    findings, responses, silent = students.run_students(XML, FakeStack(), {"breaker": breaker})
    assert breaker.replies == ["Recorded."] and findings == [] and silent == [] and len(responses) == 1
    assert "it has 10 variant(s)" in breaker.seen[0]["user_message"]


def test_variant_one_comes_with_the_start_which_saves_a_round():
    breaker = ScriptedStudent([], [])
    students.run_students(XML, FakeStack(), {"breaker": breaker})
    start = breaker.seen[0]["user_message"]
    assert "variant 1 is below" in start and "Variant 1 of 10." in start and "Differentiate" in start
    assert "[input ans1: type your answer (algebraic)]" in start and MODEL_ANSWER not in start


def test_after_a_minute_a_student_is_asked_to_report(monkeypatch):
    """Michele, 2026-11-02: "students should not take so long". The tries it made are kept for the report."""
    now = [0.0]
    monkeypatch.setattr(students, "_clock", lambda: now[0])

    class SlowTrier:
        def __init__(self):
            self.seen, self.replies = [], []

        def generate(self, **kwargs):
            self.seen.append(kwargs)
            run = kwargs["tool_executor"]
            if len(self.seen) == 1:
                self.replies.append(run("submit_answers", {"tries": [{"answers": {"ans1": "3*x"}}]}))
                now[0] = students.TIME_LIMIT + 1
                self.replies.append(run("submit_answers", {"tries": [{"answers": {"ans1": "6*x"}}]}))
                assert kwargs["stop_when"](), "its turn ends after this round"
            else:
                run("report_findings", {"findings": [_finding({"ans1": "3*x"}, "in time")]})
            return FakeResponse(text="", agent_label=kwargs["agent_label"])

    breaker = SlowTrier()
    findings, responses, silent = students.run_students(XML, FakeStack(), {"breaker": breaker})
    assert "Mark:" in breaker.replies[0] and breaker.replies[1] == students.TIME_UP
    again = breaker.seen[1]
    assert again["user_message"].startswith("Time's up.") and '"ans1": "3*x"' in again["user_message"]
    assert [tool["name"] for tool in again["tools"]] == ["report_findings"]
    assert [f.why_wrong for f in findings] == ["in time"] and silent == [] and len(responses) == 2


def test_a_finding_about_a_mark_needs_the_answers_a_display_one_doesnt(monkeypatch):
    monkeypatch.setattr(students, "_report_refusal", REAL_REPORT_REFUSAL)
    enough = [({"ans1": "6*x"}, 1)]
    report = [{"about": "marking", "what_happened": "got 0", "why_wrong": "right answer"},
              {"about": "display", "what_happened": "a stray brace", "why_wrong": "looks broken"}]
    breaker = DiligentStudent(enough, report, [])
    findings, _, _ = students.run_students(XML, FakeStack(), {"breaker": breaker})
    assert "finding 1 is about a mark or the feedback but gives no answers" in breaker.replies[0]
    assert "finding 2" not in breaker.replies[0]
    assert [f.about for f in findings] == ["marking", "display"]

    report[0]["answers"] = {"ans1": "6*x"}
    breaker = DiligentStudent(enough, report, [])
    findings, _, _ = students.run_students(XML, FakeStack(), {"breaker": breaker})
    assert breaker.replies == ["Recorded."], "answers given: taken at once"
    assert "about the marking" in findings[0].describe() and "Mark: 0.5 of 1." in findings[0].engine


def test_with_both_students_on_one_broken_the_others_findings_reach_the_review():
    """T5: the earlier test had one switched off, so it never showed the other's findings survive."""
    class Broken:
        def generate(self, **kwargs):
            raise RuntimeError("provider down")
    student = ScriptedStudent([("show_question", {})], [_finding({"ans1": "6*x"}, "feedback unclear")])
    findings, responses, silent = students.run_students(XML, FakeStack(), {"breaker": Broken(), "student": student})
    assert [(f.number, f.student, f.why_wrong) for f in findings] == [("F1", "student", "feedback unclear")]
    assert len(responses) == 1 and len(silent) == 1 and "Tricky student" in silent[0]
    text = students.findings_text(findings, [], silent)
    assert "F1 (Typical student)" in text and "Tricky student: didn't report (it could not finish)" in text


def test_each_student_runs_in_a_copy_of_the_runs_context():
    """T6: Stop, notes and the cost journal follow a student into its thread only through the context copy."""
    from agents.agent_notes import NoteBox, current_box, listening_for_notes
    from agents.run_context import current_run, use_run
    seen = {}

    class Looking(ScriptedStudent):
        def generate(self, **kwargs):
            seen[kwargs["agent_label"]] = (current_box(), current_run(), current_session())
            return super().generate(**kwargs)

    box = NoteBox()
    with listening_for_notes(box), use_run("algebra/q/q.xml") as run:
        students.run_students(XML, FakeStack(), {"breaker": Looking([], []), "student": Looking([], [])})
    assert set(seen) == {"breaker", "student"}
    for name, (their_box, their_run, their_session) in seen.items():
        assert their_box is box and their_run is run and their_session is current_session(), name


def test_a_student_switched_off_or_failing_doesnt_stop_the_review():
    current_session().settings.set_enabled("student", False)

    class Broken:
        def generate(self, **kwargs):
            raise RuntimeError("provider down")
    findings, responses, silent = students.run_students(XML, FakeStack(), {"breaker": Broken(), "student": ScriptedStudent([], [_finding()])})
    assert findings == [] and responses == []
    assert silent == ["- Tricky student: didn't report (it could not finish); that says nothing about this draft, "
                      "not that it is fine."]


def test_the_review_summary_puts_the_students_before_the_notes():
    findings, _, _ = students.run_students(XML, FakeStack(), {"breaker": ScriptedStudent([], [_finding({"ans1": "6*x"})])})
    summary = summarize_build_result(BuildResult(succeeded=True, final_xml=XML, stopped_reason="passed"),
                                     notes="Notes sent during this build:", students=students.findings_text(findings))
    assert summary.index("What the students found") < summary.index("Notes sent during this build:")
    assert "F1 (Tricky student), variant 1" in summary and "judge_findings" in summary
    assert students.findings_text([]) == ""


# --- Verdicts: the Planner's, the person's ---------------------------------------------------

def _open_board(n=2) -> FindingBoard:
    board = current_session().findings
    board.open(1, [{"number": f"F{i}", "student": "breaker", "answers": {"ans1": "x"}} for i in range(1, n + 1)])
    return board


def test_the_person_overrules_the_planner():
    board = _open_board()
    assert board.judge("F1", "defect", "really wrong") == ""
    assert board.judge("F9", "defect").startswith("Error: there is no finding")
    assert board.judge("F1", "maybe").startswith("Error")
    board.overrule("F1", "not_a_defect")
    assert board.verdict("F1") == "not_a_defect"
    board.overrule("F1", "")
    assert board.verdict("F1") == "defect"
    row = board.view()[0]
    assert row["planner_verdict"] == "defect" and row["planner_reason"] == "really wrong"


def test_approve_needs_every_finding_judged_and_none_a_defect():
    board = _open_board()
    assert "F1, F2 still need a verdict" in board.approve_problem()
    board.judge("F1", "not_a_defect")
    board.judge("F2", "defect")
    assert "F2 is a real problem" in board.approve_problem()
    board.overrule("F2", "not_a_defect")
    assert board.approve_problem() == ""


def test_the_planner_judges_with_its_tool_and_cant_approve_past_a_finding():
    _open_board(1)
    executor, outcome = build_review_signal_executor(observations=[])
    refused = executor("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})
    assert refused.startswith("Error: Finding F1 still needs a verdict")
    assert outcome.review_decision is None
    assert executor("judge_findings", {"verdicts": [{"finding": "f1", "verdict": "not_a_defect", "reason": "its slip"}]}) == "Recorded."
    executor("submit_review_decision", {"decision": "APPROVE", "keep_draft": True})
    assert outcome.review_decision.decision == "APPROVE"


def test_judge_findings_with_no_findings_and_in_planning_is_refused():
    executor, _ = build_review_signal_executor(observations=[])
    assert "lists no students' findings" in executor("judge_findings", {"verdicts": []})
    from agents.planner import build_planning_signal_executor
    planning, _ = build_planning_signal_executor()
    assert planning("judge_findings", {"verdicts": []}).startswith("Error: judge_findings is for reviewing")


def test_add_to_bank_checks_the_findings_too():
    board = _open_board(1)
    decision = InterfaceDecision("APPROVE")
    assert "still needs a verdict" in check_decision(decision, [], True, findings=board)
    board.overrule("F1", "not_a_defect")
    assert check_decision(decision, [], True, findings=board) == ""
    assert check_decision(InterfaceDecision("PAUSE"), [], True, findings=_open_board(1)) == ""


# --- Kept and re-run --------------------------------------------------------------------------

def test_confirmed_findings_are_kept_in_the_log_and_rerun_free():
    defects = [{"number": "F1", "student": "breaker", "variant": 2, "answers": {"ans1": "6*x"},
                "what_happened": "0 marks", "why_wrong": "correct answer marked wrong", "engine": "…"}]
    metadata = students.keep_entry("# Metadata\n", defects)
    metadata = students.keep_entry(metadata, [dict(defects[0], answers={}, why_wrong="display")])
    kept = students.kept_findings(metadata)
    assert [k["why_wrong"] for k in kept] == ["correct answer marked wrong", "display"]
    assert "engine" not in kept[0]
    client = FakeStack()
    replays = students.replay_kept(XML, client, kept)
    assert len(replays) == 1 and "Was: correct answer marked wrong" in replays[0] and "Mark: 0.5 of 1." in replays[0]
    assert [route for route, _ in client.bodies] == ["render", "grade"]
    assert "re-run on this draft" in students.findings_text([], replays)


def test_a_confirmed_defect_reaches_the_author_word_for_word():
    from agents.planned_authoring import _defect_text
    text = _defect_text({"number": "F2", "variant": 3, "answers": {"ans1": "6*x"}, "engine": "Mark: 0 of 1.",
                         "why_wrong": "6x is right"})
    assert text == '- F2, variant 3: submitted {"ans1": "6*x"}; STACK: Mark: 0 of 1.; wrong because: 6x is right'


def test_a_findings_answers_must_be_ones_the_student_typed(monkeypatch):
    """Live batch test 2026-10-23: a student wrote a note into the answers field, and its re-run was unreadable."""
    monkeypatch.setattr(students, "_report_refusal", REAL_REPORT_REFUSAL)
    noted = [{"about": "marking", "answers": {"ans1": "6*x (checked via check_answer)"},
              "what_happened": "got 0.5", "why_wrong": "right answer"}]
    breaker = DiligentStudent([({"ans1": "6*x"}, 1)], noted, [])
    findings, _, _ = students.run_students(XML, FakeStack(), {"breaker": breaker})
    assert "answers are not exactly what you typed" in breaker.replies[0]
    assert findings[0].answers == {} and findings[0].engine == "", "the second report is taken, its note never re-run"

    typed = [{"about": "marking", "answers": {"ans1": "6*x"}, "what_happened": "got 0.5", "why_wrong": "right answer"}]
    breaker = DiligentStudent([({"ans1": "6 * x"}, 1)], typed, [])
    findings, _, _ = students.run_students(XML, FakeStack(), {"breaker": breaker})
    assert breaker.replies == ["Recorded."] and "Mark: 0.5 of 1." in findings[0].engine, "spaces don't count"


def test_an_equation_typed_where_a_value_is_asked_is_stacks_own_to_tell():
    """`x=9/5`, told by STACK itself, was reported as a fault and a right question rebuilt wrong (T20, 2026-12-30)."""
    from agents.students import _findings_from
    question = BlindQuestion(XML, FakeStack())
    told = {"about": "feedback", "answers": {"ans1": "x=9/5"},
            "what_happened": "Marked 0: You have entered an equation, but an equation is not expected here."}
    assert _findings_from("student", [told], question) == []
    assert len(_findings_from("student", [{**told, "answers": {"ans1": "9/5"}}], question)) == 1, "said to a plain number, it is a fault"
