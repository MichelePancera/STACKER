"""
The planner bench (tools/planner_bench.py): the conversations it runs and what it records, on scripted
Planners and a scripted teacher. No model, no bank, no engine: a case's question is given here.
"""

import json

import tools.planner_bench as bench
from agents.plan_form import PlanForm
from tests.test_plan_reader import QUESTION


def test_the_small_arm_talks_until_the_plan_is_ready_and_keeps_the_form():
    talk = bench.talk_small({"id": "B0", "path": "calculus/x"}, "Test bank", bench.ScriptedTeacher(), "THE QUESTION",
                            bench.REFERENCE_MODEL, dry_run=True, max_turns=8)
    assert talk["ready"] and not talk["abandoned"]
    assert talk["teacher_messages"] == 3, "the request, yes to the goal and parts, yes to the whole plan"
    assert isinstance(talk["form"], PlanForm) and talk["plan"].startswith("GOAL (non-negotiable):")
    assert talk["transcript"][0] == {"who": "teacher", "text": bench.ScriptedTeacher.REQUEST}


def test_the_small_arm_stops_at_the_turn_limit():
    class Stubborn(bench.ScriptedTeacher):
        def generate(self, **kwargs):
            response = super().generate(**kwargs)
            response.text = response.text if "first message" in kwargs["user_message"] else "Hmm."
            return response

    talk = bench.talk_small({"id": "B0", "path": "x/y"}, "Test bank", Stubborn(), "Q", bench.REFERENCE_MODEL,
                            dry_run=True, max_turns=3)
    assert not talk["ready"] and talk["teacher_messages"] == 3


def test_the_ours_arm_is_ready_when_today_s_planner_saves_the_plan_ready_to_build():
    talk = bench.talk_ours({"id": "B0", "path": "x/y"}, "", bench.ScriptedTeacher(), "Q", bench.REFERENCE_MODEL,
                           dry_run=True, max_turns=8)
    assert talk["ready"] and talk["plan"] == bench.ScriptedOurs.PLAN and talk["teacher_messages"] == 2


def test_the_teacher_is_shown_the_question_and_its_code_is_dropped():
    teacher = bench.ScriptedTeacher()
    text, _response = bench.teacher_turn(teacher, "THE ORIGINAL", [])
    assert text == bench.ScriptedTeacher.REQUEST and "THE QUESTION YOU WANT:\nTHE ORIGINAL" in teacher.messages[0]

    class Coder(bench.ScriptedTeacher):
        def generate(self, **kwargs):
            response = super().generate(**kwargs)
            response.text = "Use ta1:=2*a. Draw a from 1 to 5."
            return response

    text, _response = bench.teacher_turn(Coder(), "Q", [{"who": "planner", "text": "Which values?"}])
    assert text == "Draw a from 1 to 5.", "a teacher writes no Maxima: such a sentence is dropped"


def test_the_teacher_s_instructions_are_the_part_below_the_dashes():
    prompt = bench._teacher_prompt()
    assert prompt.startswith("You are a mathematics teacher") and "DRAFT" not in prompt


def test_cases_are_chosen_by_set_and_id(tmp_path):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({"cases": [{"id": "B1", "set": "simple"}, {"id": "B2", "set": "choice"},
                                          {"id": "B3", "set": "simple"}]}), encoding="utf-8")
    assert [c["id"] for c in bench.load_cases(str(path), set_name="simple")] == ["B1", "B3"]
    assert [c["id"] for c in bench.load_cases(str(path), wanted="B2, B3")] == ["B2", "B3"]


def test_the_report_says_how_many_plans_were_ready_and_how_close_they_came(tmp_path):
    records = [{"case": "B1", "ready": True, "teacher_messages": 3, "fidelity": 0.8, "cost_usd": 0.01,
                "planning_cost_usd": 0.004, "seconds": 20, "differences": ["parts: 1 planned, 2 built"]},
               {"case": "B2", "error": "the case's question isn't in the bank"}]
    path = bench.write_report(records, str(tmp_path), "trial")
    text = open(path, encoding="utf-8").read()
    assert "1 of 2 plans ready" in text and "| B1 | yes | 3 | 0.8 |" in text
    assert "parts: 1 planned, 2 built" in text and "isn't in the bank" in text


def test_a_question_s_fields_view_is_what_the_teacher_remembers():
    assert "QUESTIONTEXT" in bench._fields_view(QUESTION.replace("<quiz>", "").replace("</quiz>", ""))
