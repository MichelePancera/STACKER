"""
agents/qtest_observation.py (2026-10-21): test cases written from what the
engine does. The engine is a stand-in that grades by the value typed.
"""

import re

from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.authoring_loop import propose_and_validate_question
from agents.qtest_observation import attempts, observe_qtests
from agents.question_fields_bridge import apply_fields_to_xml
from agents.stack_api_client import StackApiCheckResult
from tests.conftest import FakeResponse

# The worked example with an EXPECT on its first case, as a question the Author wrote before 2026-10-22.
XML = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE.replace("INPUT ans1: b+2*a*x", "INPUT ans1: b+2*a*x\nEXPECT prt_ans1: T"),
                          "Worked example")


class _Engine:
    """
    Grades each observation case by its recipe: the model answer (ta1) and
    b+2*a*x get full marks, `wobbly` scores 1 on variant 1 and 0 on variant 2,
    anything else 0. `model_misses` makes the model answer score 0.5.
    """

    def __init__(self, model_misses=False):
        self.model_misses = model_misses
        self.xmls = []

    def test(self, xml):
        self.xmls.append(xml)
        results = {}
        for seed in ("1", "2"):
            outcomes = {}
            for case in re.findall(r"<qtest>.*?</qtest>", xml, re.S):
                number = re.search(r"<testcase>(\d+)</testcase>", case).group(1)
                value = re.search(r"<value>(.*?)</value>", case, re.S).group(1)
                value = re.sub(r"^CT:\{#(.*)#\}$", r"\1", value)  # what the student would have typed
                if "ta1" in value and "expand" not in value and "factor" not in value and "simp" not in value:
                    score = 0.5 if self.model_misses else 1.0
                elif "b+2*a*x" in value:
                    score = 1.0
                elif "wobbly" in value:
                    score = 1.0 if seed == "1" else 0.0
                else:
                    score = 0.0
                note = "prt_ans1-1-T" if score == 1.0 else "prt_ans1-1-F"
                outcomes[number] = {
                    "inputs": {"ans1": {"inputentered": value, "inputstatus": "Score", "errors": ""}},
                    "outcomes": {"prt_ans1": {"score": score, "penalty": 0, "answernote": note}},
                }
            results[seed] = {"outcomes": outcomes}
        return {"results": results, "isupgradeerror": False}, None

    def check_question(self, xml):
        return StackApiCheckResult(passed=True, messages=["ok"])


def test_the_build_tries_the_model_answers_the_forms_zero_and_the_authors_open_cases():
    labels = [a.label for a in attempts(XML)]
    assert labels[0] == "the model answers"
    assert "ans1: its model answer expanded" in labels and "ans1: 0" in labels
    assert any(label.startswith("your QTEST 2") for label in labels), "the worked example's QTEST 2 has no EXPECT"
    assert not any("b+2*a*x" in str(a.inputs) for a in attempts(XML)), "QTEST 1 already submits it with its EXPECT"


def test_a_steady_outcome_becomes_a_test_case_and_a_wobbly_one_does_not():
    xml = XML.replace("</question>", "<qtest>\n  <testcase>7</testcase>\n  <testinput>\n    <name>ans1</name>\n"
                                     "    <value>CT:{#wobbly#}</value>\n  </testinput>\n</qtest>\n</question>", 1)
    observation = observe_qtests(xml, _Engine())

    assert observation.observed and observation.problems == []
    assert "the model answers: ans1 = ta1: prt_ans1 1 (prt_ans1-1-T) on all 2 variants" in observation.table
    assert "changes with the variant" in observation.table and "wobbly" in observation.table
    assert "wobbly" not in observation.xml, "an outcome that depends on the variant is not kept"
    assert observation.xml.count("<qtest>") == 1 + len(observation.kept)
    assert "<expectedanswernote>prt_ans1-1-F</expectedanswernote>" in observation.xml  # 0, as observed
    assert "(tried by the build)" in observation.xml


def test_a_model_answer_without_full_marks_is_a_problem():
    observation = observe_qtests(XML, _Engine(model_misses=True))
    assert len(observation.problems) == 1
    assert observation.problems[0].startswith("The model answers don't get full marks")


def test_no_engine_leaves_the_draft_minus_the_cases_that_check_nothing():
    observation = observe_qtests(XML, None)
    assert not observation.observed and observation.table == ""
    assert "power rule forgotten" not in observation.xml.lower()
    assert "another order" in observation.xml


def test_in_the_loop_a_missed_model_answer_fails_the_round_before_the_check():
    engine = _Engine(model_misses=True)
    checks = []
    engine.check_question = lambda xml: checks.append(xml) or StackApiCheckResult(passed=True, messages=["ok"])

    class Backend:
        def generate(self, **kwargs):
            return FakeResponse(text=FIELDS_FORMAT_EXAMPLE, agent_label="author")

    result = propose_and_validate_question(Backend(), "topic", "", "write it", "Q", stack_api_client=engine,
                                           max_rounds=2)
    assert not result.succeeded and checks == [], "no STACK-API check on a draft whose model answer misses"
    assert "The model answers don't get full marks" in result.last_feedback


def test_in_the_loop_the_passing_draft_carries_the_observed_cases_and_the_table():
    result = propose_and_validate_question(
        type("B", (), {"generate": lambda self, **k: FakeResponse(text=FIELDS_FORMAT_EXAMPLE, agent_label="author")})(),
        "topic", "", "write it", "Q", stack_api_client=_Engine())
    assert result.succeeded
    assert "(tried by the build)" in result.final_xml
    assert result.answers_tried.startswith("Answers tried, graded by STACK's engine on 2 variants")


# === Found by the Author bench, 2026-10-22 =====================================

def test_a_parsons_input_typed_with_a_capital_still_gets_its_model_answer():
    from agents.qtest_observation import _model_recipe
    item = type("Input", (), {"tans": "tans2", "type": "Parsons", "name": "ans2"})()
    assert _model_recipe(item) == "parsons_answer(first(tans2), second(tans2))"


def test_a_prt_reading_a_notes_box_need_not_give_full_marks():
    from agents.qtest_observation import _prts_answered_by_model
    from agents.question_model import parse_question_xml
    fields = FIELDS_FORMAT_EXAMPLE.replace(
        "INPUT ans1:\nTYPE:", "INPUT ans5:\nTYPE: notes\nTANS: ta5\n\nINPUT ans1:\nTYPE:").replace(
        "QTEST 1:", "PRT prt_ans5:\nNODE 0:\nSANS: ans5\nTANS: ta5\nTRUESCORE: 1\nFALSESCORE: 0\n\nQTEST 1:").replace(
        "b: rand(10)+1;", "b: rand(10)+1;\nta5: \"\";").replace(
        "[[feedback:prt_ans1]]", "[[feedback:prt_ans1]] [[input:ans5]] [[validation:ans5]] [[feedback:prt_ans5]]")
    model = parse_question_xml(apply_fields_to_xml("", fields, "Q"))
    assert _prts_answered_by_model(model) == ["prt_ans1"]


def test_a_prt_that_reads_no_input_must_still_give_the_model_answers_full_marks():
    """The planner bench, 2026-11-06 (B58): a node comparing a question variable built from ans3 scored 0, and passed."""
    from agents.qtest_observation import _prts_answered_by_model
    from agents.question_model import parse_question_xml
    fields = FIELDS_FORMAT_EXAMPLE.replace(
        "QTEST 1:", "PRT prt_flag:\nNODE 0:\nSANS: cflag\nTANS: true\nTRUESCORE: 1\nFALSESCORE: 0\n\nQTEST 1:").replace(
        "b: rand(10)+1;", "b: rand(10)+1;\ncflag: is(ans1 = ta1);").replace(
        "[[feedback:prt_ans1]]", "[[feedback:prt_ans1]] [[feedback:prt_flag]]")
    model = parse_question_xml(apply_fields_to_xml("", fields, "Q"))
    assert set(_prts_answered_by_model(model)) == {"prt_ans1", "prt_flag"}


# === Found by the planner bench, 2026-11-06 ===================================

_MAYBE_BLANK = FIELDS_FORMAT_EXAMPLE.replace("b: rand(10)+1;", 'b: rand(10)+1;\nhint: "";')


def test_a_model_answer_that_can_be_the_empty_string_is_typed_as_a_blank_box():
    """B6 on Haiku: "" was typed as two quote marks, so a PRT comparing with "" passed and a real blank scored 0."""
    assert attempts(XML)[0].inputs == [("ans1", "ta1")], 'no "" in the question variables: typed as it is'
    typed = attempts(apply_fields_to_xml("", _MAYBE_BLANK, "Q"))[0].inputs
    assert typed == [("ans1", 'if is((ta1) = "") then EMPTYANSWER else ta1')]


class _BlankModelEngine(_Engine):
    """The model answer is the empty string: typed as a blank box, it reaches the PRT as EMPTYANSWER and scores 0."""

    def test(self, xml):
        reply, error = super().test(xml)
        for seed in reply["results"].values():
            for case in seed["outcomes"].values():
                if "EMPTYANSWER" in case["inputs"]["ans1"]["inputentered"]:
                    case["inputs"]["ans1"]["inputentered"] = "EMPTYANSWER"
                    case["outcomes"]["prt_ans1"] = {"score": 0.0, "penalty": 0, "answernote": "prt_ans1-1-F"}
        return reply, error


def test_a_blank_box_that_misses_full_marks_is_told_about_emptyanswer():
    observation = observe_qtests(apply_fields_to_xml("", _MAYBE_BLANK, "Q"), _BlankModelEngine())
    assert observation.problems and 'reaches the PRT as EMPTYANSWER, never as ""' in observation.problems[0]
    assert "EMPTYANSWER" not in " ".join(observe_qtests(XML, _Engine(model_misses=True)).problems)


def test_the_model_answers_are_tried_even_when_a_case_of_the_author_s_submits_them():
    """B58 on Sonnet, read again on its final file: the author's own case had made the full-marks check skip them."""
    xml = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE.replace("INPUT ans1: b+2*a*x", "INPUT ans1: ta1\nEXPECT prt_ans1: F"),
                              "Q")
    first = attempts(xml)[0]
    assert first.label == "the model answers" and not first.keep
    assert observe_qtests(xml, _Engine(model_misses=True)).problems[0].startswith("The model answers don't get full marks")
    observation = observe_qtests(xml, _Engine())
    assert observation.problems == [] and "(already a test case)" in observation.table
    assert "the model answers" not in observation.kept, "not kept twice"


class _SilentEngine(_Engine):
    """A runtime error in the question: STACK reports the case with no input and no PRT at all."""

    def test(self, xml):
        reply, error = super().test(xml)
        for seed in reply["results"].values():
            seed["messages"] = "1 1 1This question generated the following errors at runtime."
            for case in seed["outcomes"].values():
                case["inputs"], case["outcomes"] = [], []
        return reply, error


def test_an_outcome_with_no_prt_at_all_is_not_full_marks():
    observation = observe_qtests(XML, _SilentEngine())
    assert observation.problems and "did not run" in observation.problems[0]
    assert "The engine reported: This question generated the following errors at runtime." in observation.problems[0]


class _TwoFiguresEngine(_Engine):
    """The model answer typed as 2.1 where 3 significant figures are asked: half marks."""

    def test(self, xml):
        reply, error = super().test(xml)
        for seed in reply["results"].values():
            seed["outcomes"]["9301"]["outcomes"]["prt_ans1"] = {
                "score": 0.5, "penalty": 0, "answernote": "ATNumSigFigs_WrongDigits. | prt_ans1-1-F | prt_ans1-3-T"}
        return reply, error


def test_a_model_answer_that_lost_its_zeros_gets_the_way_to_keep_them():
    observation = observe_qtests(XML, _TwoFiguresEngine())
    assert "`ta1_shown: dispsf(x, 3)`" in observation.problems[0]


# === Wrong answers to a choice or Parsons input (2026-10-22) ===================

def _as_type(kind: str) -> str:
    return apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE.replace("TYPE: algebraic", f"TYPE: {kind}"), "Q")


def test_a_choice_input_gets_two_wrong_options_tried():
    for kind in ("radio", "dropdown"):
        tried = {a.label: a.inputs[0][1] for a in attempts(_as_type(kind))}
        assert tried["ans1: its first wrong option"] == "first(mcq_incorrect(ta1))"
        assert tried["ans1: its last wrong option"] == "last(mcq_incorrect(ta1))"
        assert "ans1: 0" not in tried, "the algebraic forms are not tried on a choice input"


def test_a_checkbox_gets_a_right_option_left_out_and_a_wrong_one_added():
    tried = {a.label: a.inputs[0][1] for a in attempts(_as_type("checkbox"))}
    # With one right option, leaving it out would be a blank answer: a wrong option instead (2026-11-02).
    assert tried["ans1: a right option left out (a wrong one instead, when only one is right)"] == (
        "if length(mcq_correct(ta1)) > 1 then rest(mcq_correct(ta1)) else [first(mcq_incorrect(ta1))]")
    assert tried["ans1: a wrong option added"] == "append(mcq_correct(ta1), [first(mcq_incorrect(ta1))])"


class _BlankEngine(_Engine):
    """Enters the `0` probe as a blank answer, as a checkbox's empty list of options arrives."""

    def test(self, xml):
        reply, error = super().test(xml)
        for seed in reply["results"].values():
            for case in seed["outcomes"].values():
                if case["inputs"]["ans1"]["inputentered"] == "0":
                    case["inputs"]["ans1"]["inputentered"] = ""
                    case["outcomes"] = {}
        return reply, error


def test_an_answer_entered_blank_everywhere_is_not_kept_as_a_test_case():
    """2026-11-02, local STACK: a kept blank case failed every variant ("Empty question tests are not permitted!")."""
    observation = observe_qtests(XML, _BlankEngine())

    assert observation.observed and observation.problems == []
    assert "ans1: 0" not in observation.kept
    assert "ans1: 0: ans1 = (blank): every answer blank, not kept" in observation.table
    assert "<value>CT:{#0#}</value>" not in observation.xml


def test_a_parsons_answer_gets_its_last_two_blocks_swapped_without_local_variables():
    # Checked on the STACK-API (4.13) on the Test bank's induction questions: 0.857, one edit in 7.
    # A block([...]) with assignments came back invalid: a CT:{#...#} recipe can't assign.
    tried = {a.label: a.inputs[0][1] for a in attempts(_as_type("parsons"))}
    swap = tried["ans1: its last two blocks swapped"]
    assert swap.startswith("parsons_answer(ev(apply(op(first(ta1)), append(")
    assert "block(" not in swap and swap.endswith(", second(ta1))")
