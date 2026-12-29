"""
The Finest pipeline (agents/finest.py) and its exam (agents/exam.py): the exam is written blind and typed by code, only
what the judge upholds is a fault, and the best version is the one kept. No model, no engine.
"""
from types import SimpleNamespace

import pytest

from agents import build_blocks, exam, finest, pipelines
from agents.exam import REFUSED, RIGHT, WRONG, Sitting, read_exam, spread
from agents.retrieved_authoring import BuildResult, summarize_build_result
from agents.student_view import BlindQuestion
from tests.test_students import GRADE, XML, FakeStack


# --- The exam read and judged ---------------------------------------------------------------------

def test_an_exam_is_read_line_by_line_and_what_does_not_read_is_dropped():
    reply = ("1 | ans1=|x|+1 is right ; ans2=(2,3) is wrong | an absolute value; swapped\n"
             "9 | ans1=x is right ; ans2=1 is right | no such variant\n"
             "2 | ans1=x is right | a box left out\n"
             "Some words.\n"
             "2 | ans1=`2*x` is Wrong ; ans2=x is refused | a letter\n"
             "TEXT | \"hence\" isn't clear")
    lines, remarks = read_exam(reply, ["ans1", "ans2"], [1, 2])
    assert lines == [(1, {"ans1": "|x|+1", "ans2": "(2,3)"}, {"ans1": RIGHT, "ans2": WRONG}, "an absolute value; swapped"),
                     (2, {"ans1": "2*x", "ans2": "x"}, {"ans1": WRONG, "ans2": REFUSED}, "a letter")]
    assert remarks == ["\"hence\" isn't clear"]


@pytest.mark.parametrize("deserves, mark, refused, says", [
    (RIGHT, 1, False, ""), (RIGHT, 0.5, False, "a right answer loses marks"), (RIGHT, 0, True, "a right answer is refused"),
    (WRONG, 0, False, ""), (WRONG, 0.5, False, ""), (WRONG, 1, False, "a wrong answer gets full marks"),
    (WRONG, 0, True, ""), (REFUSED, 0, True, ""), (REFUSED, 1, False, "an answer to refuse gets full marks"),
])
def test_what_the_examiner_would_object_to(deserves, mark, refused, says):
    sat = Sitting(1, 7, {"ans1": "x"}, {"ans1": deserves}, "", marks={} if refused else {"ans1": mark}, refused=refused)
    assert says in sat.disagreement() and bool(says) == bool(sat.disagreement())


def test_the_variants_of_a_second_exam_are_others():
    assert spread(10, 3) == [1, 4, 8] and not set(spread(10, 3)) & set(spread(10, 3, 1))
    assert spread(2, 3) == [1, 2] and spread(1, 3, 1) == [1]


def test_marks_for_code_say_the_trees_and_no_answer_from_stack_says_nothing():
    question = BlindQuestion(XML, FakeStack())
    question.show(1)
    scores, feedback, gradable = question.marks({"ans1": "3*x", "ans2": "2", "ans3": "matrix([1,2])"}, 1)
    assert scores == {"prt_ans1": 0, "prt_ans2": 1} and "power rule" in feedback and gradable
    silent = FakeStack(grade={**GRADE, "isgradable": False})
    question = BlindQuestion(XML, silent)
    question.show(1)
    assert question.marks({"ans1": "3*x", "ans2": "2", "ans3": "matrix([1,2])"}, 1) == ({}, "", False)


class _Room:
    """A version of a question that marks as `marking` says: typed answer -> mark."""

    marking: dict = {}

    def __init__(self, xml, client):
        self.xml, self.boxes, self.seeds = xml, ["ans1"], [11, 12, 13, 14]
        self.marks = self.marking[xml]

    def show(self, variant):
        return f"variant {variant} as a student sees it"

    def note(self, seed):
        return f"note {seed}"

    solution = note

    def drawn(self):
        return "every variant"

    def sit(self, s):
        from dataclasses import replace
        return replace(s, marks={"ans1": self.marks.get(s.typed["ans1"], 0)}, feedback="Look at the sign.")

    def sit_all(self, sittings):
        return [self.sit(s) for s in sittings]

    sit_again = sit_all


def test_only_a_disagreement_goes_to_the_judge_and_only_what_it_upholds_is_a_fault(monkeypatch):
    monkeypatch.setattr("agents.bank_analysis._as_model_reads", lambda xml: "the fields")
    monkeypatch.setattr(_Room, "marking", {"v": {"right": 0, "also": 0, "slip": 0}})
    room, asked = _Room("v", None), []
    sittings = room.sit_all([Sitting(1, 11, {"ans1": t}, {"ans1": d}, t) for t, d in
                             (("right", RIGHT), ("slip", WRONG), ("also", RIGHT))])

    def ask(agent, message):
        asked.append((agent, message))
        return "1 | unfair | It is the model answer.\n2 | fair | The text asks for another form."
    assert exam.dispute(room, sittings, ask) == {0: "It is the model answer."}
    assert asked[0][0] == "marking_judge" and "ans1=slip" not in asked[0][1]
    assert exam.dispute(room, [sittings[1]], ask) == {} and len(asked) == 1, "nothing in dispute, nobody is asked"


# --- The build ------------------------------------------------------------------------------------

PLAN = "GOAL: Differentiate."


@pytest.fixture
def built(monkeypatch):
    """build_finest with everything billed or typed replaced: what the author is told, and each version's marking."""
    said, versions = SimpleNamespace(first=[], again=[], asked=[]), []

    def result(xml, **more):
        return BuildResult(succeeded=True, final_xml=xml, final_fields=f"FIELDS {xml}", stopped_reason="passed", **more)

    def build_question(_backend, _plan, **kwargs):
        said.first.append(kwargs["instruction"])
        return result("v1")

    def again(_backend, _plan, fields, instruction, *_args, **kwargs):
        said.again.append((fields, instruction))
        xml = versions[len(said.again)] if len(said.again) < len(versions) else None
        return SimpleNamespace(succeeded=xml is not None, final_xml=xml, final_fields=f"FIELDS {xml}", history=[],
                               observations=[], warnings=[], deviations="", answers_tried="")

    def ask_with(_responses):
        def ask(agent, _message):
            said.asked.append(agent)
            if agent == "marking_judge":
                return "1 | unfair | It is right.\n2 | unfair | It is right."
            return "1 | ans1=6*x is right | the answer\n1 | ans1=x*6 is right | another order\n1 | ans1=3*x is wrong | not doubled"
        return ask

    def run(marking, instruction=None, **kwargs):
        versions[:] = list(marking)
        monkeypatch.setattr(_Room, "marking", marking)
        settings = {name: default for name, (_kind, default) in pipelines.BUILD_BLOCKS["finest"].items()}
        return finest.build_finest(object(), PLAN, question_title="Q", settings=settings, instruction=instruction,
                                   stack_api_client=object(), **kwargs)

    monkeypatch.setattr(finest, "build_question", build_question)
    monkeypatch.setattr(finest, "propose_and_validate_question", again)
    monkeypatch.setattr(finest, "_bill", ask_with)
    monkeypatch.setattr(finest.exam, "Room", _Room)
    monkeypatch.setattr("agents.bank_analysis._as_model_reads", lambda xml: "the fields")
    monkeypatch.setattr("agents.qtest_observation.as_shown_with_full_marks", lambda xml, client: [])
    return SimpleNamespace(run=run, said=said)


FAIR, UNFAIR = {"6*x": 1, "x*6": 1}, {"6*x": 1}


def test_the_author_reads_its_question_again_and_a_fair_one_is_not_sent_back(built):
    result = built.run({"v1": UNFAIR, "v2": FAIR})
    assert result.final_xml == "v2" and result.final_fields == "FIELDS v2"
    assert finest.EXCELLENT in built.said.first[0]
    (fields, instruction), = built.said.again
    assert fields == "FIELDS v1" and "ans1=x*6" in instruction.split("THE EXAM")[0], "the fault is named as one"
    assert "Look at the sign." in instruction and "note 11" in instruction, "the feedback each answer met, and the worked solution"
    assert built.said.asked == ["examiner", "marking_judge", "examiner"], "the second exam has nothing in dispute"
    assert "Every answer is marked as it deserves." in summarize_build_result(result, PLAN)


def test_what_the_second_exam_finds_goes_back_alone_and_the_fairest_version_is_kept(built):
    result = built.run({"v1": FAIR, "v2": {}, "v3": UNFAIR})
    assert result.final_xml == "v1", "a later version never replaces a fairer one"
    mend = built.said.again[1][1]
    assert mend.startswith(finest._MEND) and "change nothing else" in mend and finest.EXCELLENT not in mend


def test_a_warning_is_mended_but_never_brings_back_an_earlier_version(built, monkeypatch):
    monkeypatch.setattr(finest, "_left", lambda result, client: [] if result.final_xml == "v1" else ["no test case reaches a way"])
    assert built.run({"v1": FAIR, "v2": FAIR}).final_xml == "v2"
    assert "no test case reaches a way" in built.said.again[1][1]


def test_a_fault_left_is_told_to_the_review(built):
    result = built.run({"v1": UNFAIR, "v2": UNFAIR, "v3": UNFAIR})
    assert result.final_xml == "v3" and "Still marked unfairly" in result.exam and "ans1=x*6" in result.exam


def test_a_version_that_does_not_pass_stack_is_dropped(built):
    assert built.run({"v1": FAIR}).final_xml == "v1"
    assert len(built.said.again) == 1


def test_a_change_asked_for_is_only_that_change(built):
    result = built.run({"v1": FAIR}, instruction="Smaller numbers.", existing_fields="OLD", existing_xml="<old/>")
    assert built.said.first == ["Smaller numbers."] and not built.said.again and result.exam


def test_a_step_that_breaks_never_loses_the_question(built, monkeypatch):
    monkeypatch.setattr(finest.exam, "write_exam", lambda *a: (_ for _ in ()).throw(RuntimeError("no engine")))
    result = built.run({"v1": FAIR, "v2": FAIR})
    assert result.succeeded and result.final_xml == "v1"
    assert not result.exam, "never examined: the practice students try it as usual"


# --- The pipeline ---------------------------------------------------------------------------------

def test_the_block_builds_new_questions_and_changes(monkeypatch):
    called = []
    monkeypatch.setattr(finest, "build_finest", lambda *a, **k: called.append(k) or BuildResult(True, "x", "f", "passed"))
    pipeline = pipelines.get("finest")
    assert pipeline.assistants["author"]["model"] == "claude-opus-5-6"
    build_blocks.build(pipeline.block, object(), PLAN, question_title="Q", settings=pipeline.settings)
    assert called[0]["settings"]["exam_variants"] == 3 and "docs_reader" in called[0]["code_tools"]
    assert "practice students" in " ".join(pipelines.view(pipeline)["build"]["steps"])
