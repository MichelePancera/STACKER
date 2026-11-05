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


def test_the_library_can_hold_the_case_s_own_question_or_be_off():
    from agents.plan_library import PlanEntry
    from agents.plan_search import PlanIndex
    own = PlanEntry(id="bank:Test bank/calculus/x", title="x", kind="bank", rows="GOAL | the derivative of a power of x\n"
                    "KEYWORDS | derivative power rule\nPART 1 ASK | d\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form")
    index = PlanIndex({own.id: own})
    case = {"id": "B0", "path": "calculus/x"}
    shown = {}
    for library in ("on", "with-own", "off"):
        talk = bench.talk_small(case, "Test bank", bench.ScriptedTeacher(), "Q", bench.REFERENCE_MODEL, dry_run=True,
                                max_turns=8, index=index, library=library)
        shown[library] = "SIMILAR QUESTIONS" in talk["transcript"][1]["text"]
    assert shown == {"on": False, "with-own": True, "off": False}


def test_the_teacher_sees_the_assistant_s_last_message_whole():
    # The bench, 2026-11-05: cut at 400 characters, it read as a plan cut off (B71, B80, B10).
    teacher = bench.ScriptedTeacher()
    long_plan = "THE PLAN\n" + "- a line of the plan\n" * 60 + "- the last line"
    bench.teacher_turn(teacher, "Q", [{"who": "teacher", "text": "hi"}, {"who": "planner", "text": long_plan}])
    assert "- the last line" in teacher.messages[0] and teacher.messages[0].count("- the last line") == 1


def test_with_own_puts_the_case_s_question_in_the_library_when_the_bank_no_longer_has_it():
    # Round 2, 2026-11-05: 9 of the 20 cases' questions had moved or gone from today's bank.
    from agents.plan_search import PlanIndex
    index = PlanIndex({})
    case = {"id": "B0", "path": "calculus/tangent", "bank": "No such bank", "commit": "x"}
    new = bench.with_own(index, case, "Test bank", QUESTION)
    entry = new.library["bank:Test bank/calculus/tangent"]
    assert entry.title == "Tangent" and [p.box for p in entry.form().parts] == ["algebraic", "numerical"]
    assert bench.with_own(new, case, "Test bank", QUESTION) is new, "already there: the index as it is"


def test_the_ours_arm_searches_the_library_when_asked_and_again_on_the_first_draft():
    from agents.similar_questions import SimilarQuestions
    from tests.test_similar_questions import LIBRARY
    from agents.plan_search import PlanIndex
    similar = SimilarQuestions(k=3, index=PlanIndex(LIBRARY), load=None)
    talk = bench.talk_ours({"id": "B0", "path": "x/y"}, "", bench.ScriptedTeacher(), "Q", bench.REFERENCE_MODEL,
                           dry_run=True, max_turns=8, similar=similar)
    assert talk["ready"]
    assert similar.searches == ["derivative power rule", "(the first draft)"]
    assert similar.proposals and similar.proposals[0][0].title == "Diff of one power"


def test_reading_ours_plan_keeps_the_reply_that_reads_best(monkeypatch):
    """The third try of the reader can be its worst (B70, 2026-11-05): each reply is read row by row, the best kept."""
    from agents.backend import AgentResponse
    replies = iter([
        "PART 1 ASK | the derivative\nPART 1 BOX | algebraic\nPART 1 ANSWER | 3*x^2\nPART 1 MISTAKE | x^2 | a hint",
        "GOAL | the derivative of a cube\nWORKED SOLUTION | ...",
        "GOAL | the derivative of a cube\nANSWER BOX | algebraic",
    ])

    class Reader:
        def generate(self, **kwargs):
            return AgentResponse(text=next(replies), model="claude-haiku-4-5", input_tokens=0, output_tokens=0,
                                 agent_label=kwargs["agent_label"])

    monkeypatch.setattr(bench, "_backend", lambda *args: Reader())
    form, responses = bench.read_plan("GOAL: the derivative of a cube", "any", dry_run=False)
    assert len(responses) == 3
    assert form.parts[0].box == "algebraic" and form.parts[0].answer == "3*x^2"
    assert form.parts[0].mistakes == [], "the row that doesn't read is dropped, the others kept"


def test_mistakes_kept_counts_the_original_s_mistakes_the_plan_names():
    from agents.plan_form import from_rows
    original = from_rows("PART 1 ASK | a\nPART 1 MISTAKE | B.A | 0 | x\nPART 1 MISTAKE | A*B | 0 | y")
    planned = from_rows("PART 1 ASK | a\nPART 1 MISTAKE | B . A | 0 | z")
    assert bench.mistakes_kept(planned, original) == (1, 2)
