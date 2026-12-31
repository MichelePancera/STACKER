"""
agents/qtest_observation.py (2026-10-21): test cases written from what the
engine does. The engine is a stand-in that grades by the value typed.
"""

import json
import re

from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.authoring_loop import propose_and_validate_question
from agents.bank_settings import stamp_stack_version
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


def test_the_build_tries_partly_factored_forms_for_the_planner_to_judge():
    """2026-11-29: a weakened "fully factorised" test gave x*(2*x+10) full marks, and only the students saw it.
    Two partly factored forms are tried (checked on the engine: 2*x*(x+5) gives x*(2*x+10) and 2*(x^2+5*x),
    (5*x-2)*(5*x+2) gives 25*(x^2-4/25); anything not a product comes back as it is, a repeat left out)."""
    tried = {a.label: a.inputs[0][1] for a in attempts(XML)}
    assert "ev(if atom(ta1) or op(factor(ta1))" in tried["ans1: partly factored: its number put back into a bracket"]
    assert "ans1: partly factored: its leading number taken out, the rest expanded" in tried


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


def test_a_test_longer_than_moodle_keeps_is_tried_but_not_kept():
    """270 characters stopped the import of the whole file, with "Error writing to database" (2026-12-30)."""
    long = "b+2*a*x+" + "0*x+" * 65 + "0"
    xml = XML.replace("</question>", "<qtest>\n  <testcase>7</testcase>\n  <testinput>\n    <name>ans1</name>\n"
                                     f"    <value>CT:{{#{long}#}}</value>\n  </testinput>\n</qtest>\n</question>", 1)
    observation = observe_qtests(xml, _Engine())
    assert "longer than Moodle keeps (255 characters)" in observation.table
    assert long not in observation.xml and observation.problems == []


def test_a_model_answer_without_full_marks_is_a_problem():
    observation = observe_qtests(XML, _Engine(model_misses=True))
    assert len(observation.problems) == 1
    assert observation.problems[0].startswith("The model answers don't get full marks")


class _UnfactoredModelEngine(_Engine):
    """The model answer typed as the engine evaluates it on variant 2, a product with a common factor left."""

    def test(self, xml):
        reply, error = super().test(xml)
        for case in reply["results"]["2"]["outcomes"].values():
            if case["inputs"]["ans1"]["inputentered"] == "ta1":
                case["inputs"]["ans1"]["inputentered"] = "(2*x-8)*(2*x+8)"
                case["outcomes"]["prt_ans1"]["feedback"] = "Your answer is not factored. <p>You need to take out a common factor.</p>"
        return reply, error


def test_a_missed_model_answer_says_where_it_ended_on_what_and_why():
    """2026-11-29, a factorising question: FacForm refused (c*x-d)*(c*x+d) where c and d share a factor. The
    Author, shown only "prt_ans2 0 (prt_ans2-2-F)", read the note's 2 as its NODE 2 (the fields count from 0,
    the notes from 1), never saw the value, and weakened the grading instead."""
    problem = observe_qtests(XML, _UnfactoredModelEngine(model_misses=True)).problems[0]
    assert ('variant 2: prt_ans1 0.5, ending NODE 0 false (AlgEquiv), on the model answer ans1 = (2*x-8)*(2*x+8); '
            'STACK said: "Your answer is not factored. You need to take out a common factor."') in problem
    assert "prt_ans1-1-F" not in problem, "the note is named as the fields name its node"


def test_the_test_a_missed_model_answer_failed_on_is_recorded():
    observation = observe_qtests(XML, _UnfactoredModelEngine(model_misses=True))
    assert observation.missed_tests == {("prt_ans1", "AlgEquiv")}
    assert observe_qtests(XML, _Engine()).missed_tests == set()


def test_a_draft_that_passes_without_the_test_that_failed_is_told_to_the_planner():
    """2026-11-29: round 3 passed by swapping FacForm for "is a product" (Michele: "we just notify planner")."""
    from agents.authoring_loop import check_with_engine
    from agents.qtest_observation import dropped_test_warnings
    told = dropped_test_warnings({("prt_ans1", "FacForm")}, XML)
    assert len(told) == 1 and "prt_ans1: an earlier round's model answers failed its FacForm node" in told[0]
    assert dropped_test_warnings({("prt_ans1", "AlgEquiv")}, XML) == [], "the test is still there"
    missed = {("prt_ans1", "FacForm")}
    engine = check_with_engine(XML, _Engine(), None, missed_before=missed)
    assert any("no longer uses FacForm in prt_ans1" in line for line in engine.warnings)
    check_with_engine(XML, _UnfactoredModelEngine(model_misses=True), None, missed_before=missed)
    assert missed == {("prt_ans1", "FacForm"), ("prt_ans1", "AlgEquiv")}, "each round's misses are added"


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


def test_a_choice_input_whose_tree_never_ran_is_told_how_its_options_are_written():
    """Live try, 2026-12-28: a "tick all" question with a plain list as TANS was never told what was wrong with it."""
    asked = XML.replace("<type>algebraic</type>", "<type>checkbox</type>", 1)
    assert asked != XML
    problem = observe_qtests(asked, _SilentEngine()).problems[0]
    assert "ans1 is a checkbox input: its TANS is a list with one [value, true or false]" in problem
    assert "checkbox input" not in observe_qtests(XML, _SilentEngine()).problems[0]


class _TextEngine(_Engine):
    def test(self, xml):
        reply, error = super().test(xml)
        for seed in reply["results"].values():
            for case in seed["outcomes"].values():
                case["inputs"]["ans1"]["inputentered"] = self.typed
        return reply, error


def test_an_interval_taken_as_text_is_refused_and_plain_words_are_not():
    """Live try, 2026-12-28: "(-inf, 6])" as text matched itself, and every right answer scored 0."""
    asked, engine = XML.replace("<type>algebraic</type>", "<type>string</type>", 1), _TextEngine()
    engine.typed = "(-inf, 6])"
    assert any("ans1 takes an interval as text" in p for p in observe_qtests(asked, engine).problems)
    assert not any("as text" in p for p in observe_qtests(XML, engine).problems), "an algebraic input reads it itself"
    engine.typed = "pseudorandom, uniform"
    assert not any("as text" in p for p in observe_qtests(asked, engine).problems)


class _OneSeedBroken(_Engine):
    """The variables divide by zero on one deployed seed only (a community bank's life table, 2026-11-27)."""

    def test(self, xml):
        reply, error = super().test(xml)
        broken = reply["results"]["2"]
        broken["messages"] = "1 1This question generated the following errors at runtime. Division by zero."
        for case in broken["outcomes"].values():
            case["inputs"], case["outcomes"] = [], []
        return reply, error


def test_a_runtime_error_on_some_variants_is_named_with_how_many():
    problem = observe_qtests(XML, _OneSeedBroken()).problems[0]
    assert "variant 2: " in problem and "did not run" in problem
    assert "On 1 of 2 variants the engine reported: This question generated the following errors at runtime. " \
           "Division by zero." in problem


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


# --- A letter in every cell of a matrix (2026-11-24, from Ben Davies's kit) ---------------------------------

def _matrix_question(options: str = "", variables: str = "ta1: matrix([a,2],[3,4]);") -> str:
    return f"""<quiz><question type="stack"><name><text>Matrix</text></name>
<questiontext format="html"><text><![CDATA[<p>[[input:ans1]] [[validation:ans1]]</p>]]></text></questiontext>
<questionvariables><text><![CDATA[a: rand(5)+1; {variables}]]></text></questionvariables>
<input><name>ans1</name><type>matrix</type><tans>ta1</tans><options>{options}</options></input>
<prt><name>prt_ans1</name><node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta1</tans>
<truescore>1</truescore><trueanswernote>prt_ans1-1-T</trueanswernote><falsescore>0</falsescore>
<falseanswernote>prt_ans1-1-F</falseanswernote></node></prt>
</question></quiz>"""


class _MatrixEngine:
    """The model answer is matrix([1,2],[3,4]) (or `symbolic`), at full marks. A letter in a cell is marked 0, or
    refused when the question has a validator (as the local STACK-API does, checked 2026-11-24)."""

    def __init__(self, symbolic=False):
        self.symbolic = symbolic

    def test(self, xml):
        refuses = "validator:" in xml
        outcomes = {}
        for case in re.findall(r"<qtest>.*?</qtest>", xml, re.S):
            number = re.search(r"<testcase>(\d+)</testcase>", case).group(1)
            value = re.search(r"<value>(.*?)</value>", case, re.S).group(1)
            value = re.sub(r"^CT:\{#(.*)#\}$", r"\1", value)  # what the student would have typed
            if "w*(" in value or "zz*(" in value:
                entered = "matrix([w+1,w+2],[w+3,w+4])"
                status, prt = ("Invalid", {"score": None}) if refuses else ("Score", {"score": 0, "answernote": "prt_ans1-1-F"})
            else:
                entered = "matrix([x,2],[3,4])" if self.symbolic else "matrix([1,2],[3,4])"
                status, prt = "Score", {"score": 1.0 if value == "ta1" else 0.0,
                                        "answernote": "prt_ans1-1-T" if value == "ta1" else "prt_ans1-1-F"}
            outcomes[number] = {"inputs": {"ans1": {"inputentered": entered, "inputstatus": status, "errors": ""}},
                                "outcomes": {"prt_ans1": {"penalty": 0, **prt}}}
        return {"results": {"1": {"outcomes": outcomes}}, "isupgradeerror": False}, None


def test_a_matrix_input_gets_a_letter_typed_in_every_cell_with_a_letter_the_question_does_not_use():
    probes = [a for a in attempts(_matrix_question()) if a.kind == "invalid_probe"]
    assert [a.inputs[0] for a in probes] == [("ans1", "ev(ta1 + w*(ta1-ta1+1), simp)")]
    taken = attempts(_matrix_question(variables="w: 2; ta1: matrix([a,w],[3,4]);"))
    assert [a.inputs[0][1] for a in taken if a.kind == "invalid_probe"] == ["ev(ta1 + zz*(ta1-ta1+1), simp)"]


def test_a_numeric_matrix_that_marks_a_letter_fails_the_round_with_the_validator_to_add():
    observation = observe_qtests(_matrix_question(), _MatrixEngine())
    assert len(observation.problems) == 1
    assert "ans1 accepts a letter in its cells and marks it" in observation.problems[0]
    assert "validator:validate_numeric" in observation.problems[0] and "listofvars(ex)" in observation.problems[0]


def test_a_numeric_matrix_with_a_validator_keeps_the_refused_letter_as_a_test_expecting_no_mark():
    observation = observe_qtests(_matrix_question(options="validator:validate_numeric"), _MatrixEngine())
    assert observation.problems == []
    assert "ans1: a letter in every cell" in observation.kept
    case = [c for c in re.findall(r"<qtest>.*?</qtest>", observation.xml, re.S) if "a letter in every cell" in c][0]
    assert "<expectedanswernote>NULL</expectedanswernote>" in case


def test_a_matrix_whose_model_answer_has_letters_may_accept_them():
    observation = observe_qtests(_matrix_question(), _MatrixEngine(symbolic=True))
    assert observation.problems == []
    assert "accepted (the model answer has letters too), not kept" in observation.table


# --- Outcomes computed from the tree, not observed (2026-11-24, from Ben Davies's kit) -----------------------

_TWO_PARTS = """<quiz><question type="stack"><name><text>Two parts</text></name>
<questiontext format="html"><text><![CDATA[<p>[[input:ans1]] [[validation:ans1]] [[input:ans2]] [[validation:ans2]]</p>]]></text></questiontext>
<questionvariables><text><![CDATA[a: rand(5)+1;
ta1: 2*a;
m1: a;
ta2: ta1+1;]]></text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
<input><name>ans2</name><type>algebraic</type><tans>ta2</tans></input>
<prt><name>prt1</name>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta1</tans><truescore>1</truescore>
<truenextnode>-1</truenextnode><trueanswernote>prt1-1-T</trueanswernote><falsenextnode>1</falsenextnode><falsescore>0</falsescore><falseanswernote>prt1-1-F</falseanswernote></node>
<node><name>1</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>m1</tans><truescore>0</truescore>
<truenextnode>-1</truenextnode><trueanswernote>prt1-2-T</trueanswernote><falsenextnode>-1</falsenextnode><falsescore>0</falsescore><falseanswernote>prt1-2-F</falseanswernote></node>
</prt>
<prt><name>prt2</name><feedbackvariables><text>ft: ans1+1;</text></feedbackvariables>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans2</sans><tans>ft</tans><truescore>1</truescore>
<truenextnode>-1</truenextnode><trueanswernote>prt2-1-T</trueanswernote><falsenextnode>-1</falsenextnode><falsescore>0</falsescore><falseanswernote>prt2-1-F</falseanswernote></node>
</prt>
</question></quiz>"""


class _TwoPartsEngine:
    """Grades by the values typed: the model answers get full marks; m1 ends on node 2 (`mistake_note`); the
    follow-through answer for ans2 scores `ft_score` on prt2."""

    def __init__(self, mistake_note="prt1-2-T", ft_score=1.0):
        self.mistake_note, self.ft_score = mistake_note, ft_score

    def test(self, xml):
        results = {}
        for seed in ("1", "2"):
            outcomes = {}
            for case in re.findall(r"<qtest>.*?</qtest>", xml, re.S):
                number = re.search(r"<testcase>(\d+)</testcase>", case).group(1)
                values = {n: re.sub(r"^CT:\{#(.*)#\}$", r"\1", v) for n, v in
                          re.findall(r"<name>(ans\d)</name>\s*<value>(.*?)</value>", case, re.S)}
                one = values.get("ans1", "")
                prt1 = (1.0, "prt1-1-T") if one == "ta1" else (0.0, self.mistake_note if one == "m1" else "prt1-2-F")
                two = values.get("ans2", "")
                prt2 = (1.0, "prt2-1-T") if two == "ta2" else (
                    (self.ft_score, "prt2-1-T" if self.ft_score == 1.0 else "prt2-1-F") if "(m1)" in two else (0.0, "prt2-1-F"))
                outcomes[number] = {
                    "inputs": {n: {"inputentered": v, "inputstatus": "Score", "errors": ""} for n, v in values.items()},
                    "outcomes": {"prt1": {"score": prt1[0], "penalty": 0, "answernote": prt1[1]},
                                 "prt2": {"score": prt2[0], "penalty": 0, "answernote": prt2[1]}}}
            results[seed] = {"outcomes": outcomes}
        return {"results": results, "isupgradeerror": False}, None


def test_a_follow_through_part_gets_a_test_built_from_a_wrong_earlier_answer():
    found = {a.label: a for a in attempts(_TWO_PARTS)}
    ft = found["ans2 consistent with a wrong ans1 (ans1 = m1)"]
    # The wrong ans1 written into the formula: ev(..., ans1 = m1) substituted nothing once STACK had given
    # ans1 a value (B72 on Haiku, the night of 2026-11-24).
    assert ft.inputs[:2] == [("ans2", "ev((m1)+1, simp)"), ("ans1", "m1")]
    assert ft.full_marks_prt == "prt2"
    assert found["ans1 = m1"].own_node == ("prt1", "prt1-2-T")


def test_follow_through_and_a_mistake_on_its_own_node_are_kept_as_test_cases():
    observation = observe_qtests(_TWO_PARTS, _TwoPartsEngine())
    assert observation.problems == []
    assert "ans2 consistent with a wrong ans1 (ans1 = m1)" in observation.kept and "ans1 = m1" in observation.kept


def test_a_follow_through_without_full_marks_fails_the_round():
    """B76 on 2026-11-24 (the app's defaults and Haiku): part (b) right for the student's M scored 0."""
    observation = observe_qtests(_TWO_PARTS, _TwoPartsEngine(ft_score=0.0))
    assert [p for p in observation.problems if p.startswith("Follow-through: ans2 consistent with a wrong ans1")]


def test_a_named_mistake_caught_by_another_node_fails_the_round():
    observation = observe_qtests(_TWO_PARTS, _TwoPartsEngine(mistake_note="prt1-1-F"))
    assert [p for p in observation.problems if "not on its own node (prt1-2-T)" in p]


def test_near_misses_are_tried_not_only_a_trivially_wrong_zero():
    """2026-11-24, from Ben Davies's kit: wrong answers as offsets from the teacher's, which no draw makes right."""
    labels = [a.label for a in attempts(XML)]
    assert "ans1: its model answer plus 1" in labels
    matrix = {a.label: a for a in attempts(_matrix_question())}
    assert matrix["ans1: its model answer with one entry off"].inputs[0] == (
        "ans1", "ev(ta1 + ematrix(length(ta1), length(transpose(ta1)), 1, 1, 1), simp)")


def test_a_follow_through_on_a_later_node_is_found_too():
    """B76 on 2026-11-24: prt_ans2 compared with the true answer first, and with `ft` on its second node."""
    later = _TWO_PARTS.replace(
        "<prt><name>prt2</name><feedbackvariables><text>ft: ans1+1;</text></feedbackvariables>\n<node><name>0</name>",
        "<prt><name>prt2</name><feedbackvariables><text>ft: ans1+1;</text></feedbackvariables>\n"
        "<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans2</sans><tans>ta2</tans><truescore>1</truescore>"
        "<truenextnode>-1</truenextnode><trueanswernote>prt2-0-T</trueanswernote><falsenextnode>1</falsenextnode>"
        "<falsescore>0</falsescore><falseanswernote>prt2-0-F</falseanswernote></node>\n<node><name>1</name>")
    assert later != _TWO_PARTS
    labels = [a.label for a in attempts(later) if a.kind == "followthrough"]
    assert labels == ["ans2 consistent with a wrong ans1 (ans1 = m1)"]


class _RouteEngine(_TwoPartsEngine):
    """As _TwoPartsEngine, with the routes STACK 4.13+ reports: m1 goes node 1 false, node 2 true, and the
    engine's own answer-test note sits in the route too."""

    def test(self, xml):
        reply, error = super().test(xml)
        for seed in reply["results"].values():
            for case in seed["outcomes"].values():
                prt1 = case["outcomes"]["prt1"]
                if prt1["answernote"] == "prt1-2-T":
                    prt1["answernotes"] = ["ATAlgEquiv_false.", "prt1-1-F", "prt1-2-T"]
        return reply, error


def _route_case(xml):
    observation = observe_qtests(xml, _RouteEngine())
    return [c for c in re.findall(r"<qtest>.*?</qtest>", observation.xml, re.S) if "ans1 = m1" in c][0], observation


def test_observed_tests_expect_the_whole_route_on_a_moodle_that_checks_it():
    """2026-11-24 (Michele: "fai test su percorso completo"): the route, the tree's node notes only, for a
    question stamped for STACK 4.13 or later (its bank's STACK version)."""
    case, observation = _route_case(stamp_stack_version(_TWO_PARTS, "2026080600"))
    assert "<expectedanswernote>prt1-1-F | prt1-2-T</expectedanswernote>" in case
    assert "ATAlgEquiv" not in observation.xml


def test_the_last_note_alone_for_an_older_or_unknown_stack():
    """2026-11-24: Michele's Moodle runs STACK 4.11.1, which fails a route; unstamped, the version is unknown."""
    for xml in (stamp_stack_version(_TWO_PARTS, "2026010500"), _TWO_PARTS):
        case, _ = _route_case(xml)
        assert "<expectedanswernote>prt1-2-T</expectedanswernote>" in case


# --- Two more probes from Ben Davies's kit (2026-11-24) --------------------------------------------------------

class _StrayLetterEngine(_TwoPartsEngine):
    """As _TwoPartsEngine, but prt1 grades by a property: ans1 times a letter still gets full marks there,
    unless the input refuses the letter (`refuses`, as checkvars:1 does)."""

    def __init__(self, refuses=False, **kwargs):
        super().__init__(**kwargs)
        self.refuses = refuses

    def test(self, xml):
        reply, error = super().test(xml)
        for case_xml in re.findall(r"<qtest>.*?</qtest>", xml, re.S):
            if "(ta1)*w" not in case_xml:
                continue
            number = re.search(r"<testcase>(\d+)</testcase>", case_xml).group(1)
            for seed in reply["results"].values():
                case = seed["outcomes"][number]
                if self.refuses:
                    case["inputs"]["ans1"]["inputstatus"] = "Invalid"
                    case["outcomes"]["prt1"] = {"score": None}
                else:
                    case["outcomes"]["prt1"] = {"score": 1.0, "penalty": 0, "answernote": "prt1-1-T"}
        return reply, error


def test_an_algebraic_answer_times_a_new_letter_is_tried_on_the_prt_grading_it_alone():
    probes = [a for a in attempts(_TWO_PARTS) if a.kind == "stray_letter"]
    # Where the model answer is 0, 0*w is the right answer itself, so the letter alone is tried there: on STACK's
    # library (issue #74) 22 of 25 findings were `(k2-k1)/cf1` with k1 = k2; checked on the local engine.
    times = "ev(if freeof(w, ev(({0})*w, simp)) then w else ({0})*w, simp)"
    assert [(a.inputs[0], a.reads) for a in probes] == [
        (("ans1", times.format("ta1")), ("prt1",)),   # prt2 reads ans1 too, but grades ans2 by it
        (("ans2", times.format("ta2")), ())]


def test_full_marks_for_the_answer_times_a_new_letter_fails_the_round_with_checkvars():
    observation = observe_qtests(_TWO_PARTS, _StrayLetterEngine())
    problem = [p for p in observation.problems if p.startswith("ans1: its model answer times w gets full marks on prt1")]
    assert problem and "checkvars:1" in problem[0]


def test_where_the_student_names_the_constant_a_second_letter_in_it_is_no_fault():
    """C*w*e^(-x^2) is a general solution too: refusing it failed three builds of four, a minute each (T31, 2026-12-30)."""
    asks = _TWO_PARTS.replace("<p>[[input:ans1]]", "<p>Find the general solution. [[input:ans1]]")
    observation = observe_qtests(asks, _StrayLetterEngine())
    assert not [p for p in observation.problems if "times w" in p]
    assert "another letter in a constant the student names: not a fault" in observation.table


def test_an_input_that_checks_its_letters_already_is_not_told_to_again():
    """The same advice, already followed, failed a right question three rounds running (T08, 2026-12-30)."""
    checked = _TWO_PARTS.replace("<tans>ta1</tans>", "<tans>ta1</tans><options>checkvars:1</options>")
    observation = observe_qtests(checked, _StrayLetterEngine())
    assert not [p for p in observation.problems if "ans1: its model answer times w" in p]


def test_the_answer_times_a_new_letter_refused_by_the_input_is_fine():
    observation = observe_qtests(_TWO_PARTS, _StrayLetterEngine(refuses=True))
    assert not [p for p in observation.problems if "times w" in p]


def test_an_answer_put_right_gets_a_question_test_once():
    """An expert who had two answers put right found no test of either (tester T29, 2026-12-30)."""
    from agents.qtest_observation import with_tests_of
    slip = [("ans1", "m1")]
    tested, added = with_tests_of(_TWO_PARTS, [slip, slip], _TwoPartsEngine())
    assert added == 2 and tested.count("<qtest>") == 2, "the model answers, as it had no test, and the slip once"
    assert "<description>Its marking was put right: m1</description>" in tested and "<expectedanswernote>prt1-2-T</expectedanswernote>" in tested
    assert with_tests_of(tested, [slip], _TwoPartsEngine()) == (tested, 0)
    assert with_tests_of(_TWO_PARTS, [slip], None) == (_TWO_PARTS, 0), "no STACK, the question as it was"


class _MistakeVariesWithTheVariant(_TwoPartsEngine):
    """m1 ends on its own node on variant 1, and on variant 2 on `there` (another node's branch) with `score`."""

    def __init__(self, there, score, **kwargs):
        super().__init__(**kwargs)
        self.there, self.score = there, score

    def test(self, xml):
        reply, error = super().test(xml)
        for case in reply["results"]["2"]["outcomes"].values():
            if case["outcomes"]["prt1"]["answernote"] == "prt1-2-T":
                case["outcomes"]["prt1"] = {"score": self.score, "penalty": 0, "answernote": self.there}
        return reply, error


def test_a_named_mistake_equal_to_another_named_answer_on_some_variant_fails_the_round():
    """2026-11-24 (STACK's rule, from Ben Davies's kit; B68 on Haiku that evening: a+n*d is d*n when a = 0):
    ending on the true branch of another node comparing the same box, it equals that node's answer there and
    gets its feedback; the Author is told to restrict the draw."""
    observation = observe_qtests(_TWO_PARTS, _MistakeVariesWithTheVariant("prt1-1-T", 0.0))
    problem = [p for p in observation.problems if p.startswith("ans1 = m1, a mistake the tree names")]
    assert problem and "1 of 2 variants only" in problem[0]
    assert "on variant 2 it equals another answer the tree names and ends on prt1-1-T" in problem[0]
    assert "ans1 = m1" not in observation.kept


def test_a_named_mistake_elsewhere_on_a_variant_of_another_case_is_for_the_review():
    """The night's measure (B6 on Haiku): two roots, a double root or none by variant, so "the second root in
    box 3" lands on its node on one case only. Failing it would have the Author undo the cases."""
    observation = observe_qtests(_TWO_PARTS, _MistakeVariesWithTheVariant("prt1-2-F", 0.0))
    assert not [p for p in observation.problems if "ans1 = m1" in p]
    assert "its own node on 1 of 2 variants; on the others it ends elsewhere (prt1-2-F)" in observation.table


def test_a_named_mistake_giving_the_right_answer_on_some_variants_is_for_the_review():
    """B80 on Haiku, the evening of 2026-11-24: "forgot to divide by d" is right when d = 1, a variety the plan wanted."""
    observation = observe_qtests(_TWO_PARTS, _MistakeVariesWithTheVariant("prt1-1-T", 1.0))
    assert not [p for p in observation.problems if "ans1 = m1" in p]
    assert "on variant 2 it gets full marks, the mistake giving the right answer there" in observation.table


def test_a_named_mistake_reported_for_the_review_counts_its_route_as_seen():
    """So the unseen-marks check (agents/answer_probes.py) doesn't ask for a fixed case no draw can give (B80)."""
    for there, score in (("prt1-1-T", 1.0), ("prt1-2-F", 0.0)):
        observation = observe_qtests(_TWO_PARTS, _MistakeVariesWithTheVariant(there, score))
        assert observation.seen == {"prt1-2-T"}
    assert observe_qtests(_TWO_PARTS, _TwoPartsEngine()).seen == set()


def test_with_no_named_mistake_the_wrong_earlier_answer_is_computed_not_typed_as_a_sum():
    """B85, the night of 2026-11-24: "171+1" typed in a box for an explicit integer was refused."""
    import re as _re
    no_mistake = _re.sub(r"<node><name>1</name>.*?</node>\n", "", _TWO_PARTS, count=1, flags=_re.S)
    no_mistake = no_mistake.replace("<falsenextnode>1</falsenextnode>", "<falsenextnode>-1</falsenextnode>", 1)
    ft = [a for a in attempts(no_mistake) if a.kind == "followthrough"]
    assert [a.inputs[:2] for a in ft] == [[("ans2", "ev((ev((ta1)+1, simp))+1, simp)"), ("ans1", "ev((ta1)+1, simp)")]]


class _RefusesTheWrongEarlierAnswer(_TwoPartsEngine):
    def test(self, xml):
        reply, error = super().test(xml)
        for seed in reply["results"].values():
            for case in seed["outcomes"].values():
                if "(m1)" in case["inputs"].get("ans2", {}).get("inputentered", ""):
                    case["inputs"]["ans1"]["inputstatus"] = "Invalid"
                    case["outcomes"]["prt2"] = {"score": None}
        return reply, error


def test_an_input_refusing_the_build_s_own_follow_through_answer_is_no_fault_of_the_question():
    observation = observe_qtests(_TWO_PARTS, _RefusesTheWrongEarlierAnswer())
    assert not [p for p in observation.problems if p.startswith("Follow-through")]
    assert "an input refuses the build's answer" in observation.table


class _TenVariants(_TwoPartsEngine):
    """_TwoPartsEngine on variants 1..10, m1 ending on prt1-1-T (another named answer's node) on `coinciding`."""

    def __init__(self, coinciding=("7",), **kwargs):
        super().__init__(**kwargs)
        self.coinciding = set(coinciding)

    def test(self, xml):
        reply, error = super().test(xml)
        one = reply["results"]["1"]
        results = {}
        for seed in [str(s) for s in range(1, 11)]:
            copied = json.loads(json.dumps(one))
            if seed in self.coinciding:
                for case in copied["outcomes"].values():
                    if case["outcomes"]["prt1"]["answernote"] == "prt1-2-T":
                        case["outcomes"]["prt1"] = {"score": 0.0, "penalty": 0, "answernote": "prt1-1-T"}
            results[seed] = copied
        return {"results": results, "isupgradeerror": False}, None


def test_a_mistake_equal_to_another_answer_on_few_variants_leaves_them_out_and_says_so():
    """2026-11-26 (Michele: "togliere la variante dalle estrazioni in automatico, se sono sufficientemente poche
    varianti, e indicarlo"): on 1 of 10 variants, that variant is left out, the round passes, a warning says it."""
    observation = observe_qtests(_TWO_PARTS, _TenVariants(("7",)))
    assert not [p for p in observation.problems if "ans1 = m1" in p]
    assert observation.drop_seeds == ["7"]
    assert any("on variant 7" in line and "left out" in line for line in observation.warnings)


def test_a_mistake_equal_to_another_answer_on_many_variants_still_fails_the_round():
    observation = observe_qtests(_TWO_PARTS, _TenVariants(("3", "5", "7")))
    assert [p for p in observation.problems if p.startswith("ans1 = m1, a mistake the tree names")]
    assert observation.drop_seeds == []


def _model_answer_as(tans: str, simplify: str = "") -> str:
    """The worked example with its input's model answer written as `tans`, and a <questionsimplify> if given."""
    xml = XML.replace("<type>algebraic</type>\n<tans>ta1</tans>", f"<type>algebraic</type>\n<tans>{tans}</tans>", 1)
    if simplify:
        xml = xml.replace("</questionvariables>", f"</questionvariables>\n<questionsimplify>{simplify}</questionsimplify>", 1)
    return xml


def test_a_model_answer_written_as_a_calculation_is_typed_simplified_when_the_question_simplifies():
    # The open bank's pass (issue #74): STACK simplifies the teacher's answer, but a test input is not
    # simplified, so `diff(fx,x)` typed as it is reached the PRT unsimplified and 30-odd correct questions failed.
    assert attempts(_model_answer_as("diff(fx,x)"))[0].inputs == [("ans1", "ev(diff(fx,x), simp)")]
    assert attempts(_model_answer_as("diff(fx,x)", "1"))[0].inputs == [("ans1", "ev(diff(fx,x), simp)")]
    assert attempts(_model_answer_as("diff(fx,x)", "0"))[0].inputs == [("ans1", "diff(fx,x)")], "simplification off"
    assert attempts(XML)[0].inputs == [("ans1", "ta1")], "a variable is already evaluated as the question says"


def test_a_node_giving_full_marks_compares_with_the_right_answer_not_a_mistake():
    # STACK's Int questions: model answer `int(p,v)+c`, node Int(ans1, ta1) with ta1 the integral alone.
    labels = [a.label for a in attempts(_model_answer_as("ta1+0"))]
    assert "ans1 = ta1" not in labels


def test_an_answer_of_lines_is_sent_as_written_not_as_text():
    # The open bank's pass (issue #74): an equiv or textarea model answer wrapped as CT:{#ta#} reached the input
    # as the text "x = 2 or x = 5", refused, so the PRT never ran; STACK's own test cases write `ta`.
    for kind in ("equiv", "textarea"):
        engine = _Engine()
        observe_qtests(XML.replace("<type>algebraic</type>", f"<type>{kind}</type>", 1), engine)
        sent = engine.xmls[0]
        assert "<value>ta1</value>" in sent and "CT:{#ta1#}" not in sent, kind
    engine = _Engine()
    observe_qtests(XML, engine)
    assert "CT:{#ta1#}" in engine.xmls[0], "an algebraic input still gets its recipe evaluated first"


def test_the_number_a_model_answer_displays_is_the_right_answer_not_a_mistake():
    # Stats Gold's Pivot-Tables-1 (2026-11-27): the model answer `ta_1_shown: dispdp(ta_1, 2)`, and a node giving
    # half marks for ta_1 within 0.01 (right value, wrong decimals) was tried as the mistake "ans1 = ta_1".
    xml = XML.replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b;\n/* shown to 2 dp */\nta1_shown: dispdp(ta1, 2);", 1)
    xml = xml.replace("<tans>ta1</tans>", "<tans>ta1_shown</tans>", 1).replace("<truescore>1</truescore>",
                                                                              "<truescore>0.5</truescore>", 1)
    found = {a.label: a for a in attempts(xml)}
    assert "ans1 = ta1" not in found, list(found)
    direct = xml.replace("<tans>ta1_shown</tans>", "<tans>dispdp(ta1, 2)</tans>", 1)
    assert "ans1 = ta1" not in {a.label for a in attempts(direct)}, "the display call written in the input itself"
    assert "ans1 = ta1" in [a.label for a in attempts(XML.replace("<truescore>1</truescore>", "<truescore>0.5</truescore>", 1)
                                                         .replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b;\nm1: ta1+1;", 1)
                                                         .replace("<tans>ta1</tans>", "<tans>m1</tans>", 1))], \
        "a variable a node compares with, not the one shown, is still a mistake"


def test_a_model_answer_held_as_a_noun_form_is_sent_as_written():
    # STACK's Proof_gaps_induction_series (issue #74): `ta3: 'sum(...)+...` as text is `'sum(...)`, and the input
    # refuses the apostrophe; STACK's own test case writes `ta3`. A quote inside a string is not a noun quote.
    noun = XML.replace("ta1: 2*a*x+b;", "ta1: 'diff(fx,x)+0*b;", 1)
    engine = _Engine()
    observe_qtests(noun, engine)
    assert "<value>ta1</value>" in engine.xmls[0] and "CT:{#ta1#}" not in engine.xmls[0]
    in_a_string = XML.replace("ta1: 2*a*x+b;", 'ta1: 2*a*x+b+0*slength("Euler\'s");', 1)
    engine = _Engine()
    observe_qtests(in_a_string, engine)
    assert "CT:{#ta1#}" in engine.xmls[0], "an apostrophe inside a string leaves the recipe evaluated first"
    # A community linear algebra bank (2026-11-28): `ta4: -sum(a[i]*v[i],i,1,m); ta5: ta4/(a[m+1]);` has no quote,
    # but a sum to a letter stays a noun, `'sum(...)`, and the model answer ta5 reaches it through ta4.
    unevaluated = XML.replace("ta1: 2*a*x+b;", "s: -sum(c[i]*x^i,i,1,m);\nta1: s/b+0*a;", 1)
    engine = _Engine()
    observe_qtests(unevaluated, engine)
    assert "<value>ta1</value>" in engine.xmls[0] and "CT:{#ta1#}" not in engine.xmls[0]
    # `depends(y,x); tta: diff(y,x); ta1: ... + tta = 0` (a community calculus bank): diff(y,x) stays `'diff(y,x)`.
    implicit = XML.replace("ta1: 2*a*x+b;", "depends(y,x);\ntta: diff(y,x);\nta1: 2*a*x+b*tta;", 1)
    engine = _Engine()
    observe_qtests(implicit, engine)
    assert "<value>ta1</value>" in engine.xmls[0] and "CT:{#ta1#}" not in engine.xmls[0]
    # One variable a line, no `;` (a community applied maths bank): `demodel : 'diff(theta,t)=...` on a later line.
    no_semicolons = XML.replace("ta1: 2*a*x+b;", "k1: 2\nta1: 'diff(fx,x)+0*b+0*k1", 1)
    engine = _Engine()
    observe_qtests(no_semicolons, engine)
    assert "<value>ta1</value>" in engine.xmls[0] and "CT:{#ta1#}" not in engine.xmls[0]


def test_a_follow_through_through_two_feedback_variables_is_typed_with_both_written_out():
    # STACK's test_2_rectangle (issue #74): `v1: first(listofvars(ans1)); ftm: ...solve(ans1, v1)`: typed with
    # v1 unbound, the consistent answer was {} and a right follow-through failed.
    xml = _TWO_PARTS.replace("<text>ft: ans1+1;</text>", "<text>k: ans1*1;\nft: k+1;</text>")
    found = {a.label: a for a in attempts(xml)}
    typed = dict(found["ans2 consistent with a wrong ans1 (ans1 = m1)"].inputs)["ans2"]
    assert typed == "ev(((m1)*1)+1, simp)", typed


def test_the_expression_shown_typed_back_for_full_marks_is_seen():
    # Blind test, 2026-12-28: "Expand (x+4)(x-2)" took (x+4)(x-2), and all its own tests passed.
    from agents.qtest_observation import as_shown_with_full_marks
    xml = """<quiz><question type="stack"><name><text>E</text></name>
<questiontext format="html"><text><![CDATA[<p>Expand {@p@}. [[input:ans1]] [[validation:ans1]]</p>]]></text></questiontext>
<questionvariables><text>p:(x+4)*(x-2);
ta1:expand(p);</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
<prt><name>prt1</name><value>1</value><node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta1</tans></node></prt>
</question></quiz>"""

    class Engine:
        def __init__(self, score, typed="(x+4)*(x-2)"):
            self.score, self.typed = score, typed

        def test(self, sent):
            def case(typed, score):
                return {"inputs": {"ans1": {"inputentered": typed, "inputstatus": "score"}},
                        "outcomes": {"prt1": {"score": score, "penalty": 0}}}
            assert sent.count("<qtest>") == 2
            return {"results": {"1": {"outcomes": {"9301": case("x^2+2*x-8", 1), "9302": case(self.typed, self.score)}}}}, None
    assert as_shown_with_full_marks(xml, Engine(1)) == ["p"]
    assert as_shown_with_full_marks(xml, Engine(0)) == []
    assert as_shown_with_full_marks(xml, Engine(1, "x^2+2*x-8")) == []      # what is shown is the answer itself there
    assert as_shown_with_full_marks(xml.replace("{@p@}", "{@ta1@}"), None) == []


def test_a_sum_of_fractions_shown_in_pieces_and_an_unreduced_answer_are_tried():
    # Live try, 2026-12-28: "lowest terms" gave full marks to 1/9+1/12 and to 14/72, and the check saw neither.
    from agents.qtest_observation import UNREDUCED, _fractions_shown, as_shown_with_full_marks
    shown = r"\(\frac{{@a@}}{{@b@}} + \frac{{@c@}}{{@d@}}\)"
    assert _fractions_shown(shown) == ["((a)/(b))+((c)/(d))"]
    xml = f"""<quiz><question type="stack"><name><text>S</text></name>
<questiontext format="html"><text><![CDATA[<p>{shown} in lowest terms. [[input:ans1]] [[validation:ans1]]</p>]]></text></questiontext>
<questionvariables><text>a:1; b:9; c:1; d:12; ta1:7/36;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
<prt><name>prt1</name><value>1</value><node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta1</tans></node></prt>
</question></quiz>"""

    class Engine:
        def test(self, sent):
            number = 9300 + sent.count("<qtest>")   # the last one tried is the fraction not reduced
            assert "CT:({#ev(2*num(ev(ta1, simp)), simp)#})/({#ev(2*denom(ev(ta1, simp)), simp)#})" in sent
            def case(typed, score):
                return {"inputs": {"ans1": {"inputentered": typed, "inputstatus": "score"}}, "outcomes": {"prt1": {"score": score, "penalty": 0}}}
            return {"results": {"1": {"outcomes": {"9301": case("7/36", 1), str(number): case("(14)/(72)", 1)}}}}, None
    assert as_shown_with_full_marks(xml, Engine()) == [UNREDUCED]


def test_a_matching_question_s_model_answer_is_a_matching_and_not_a_proof():
    """STACK's own sample, 2026-12-29: read as a proof, "the model answer gets 0" on a newcomer's first report."""
    xml = _as_type("parsons").replace("</questionvariables>", "/* stack_include(\"contribl://matchlib.mac\") */</questionvariables>", 1)
    tried = attempts(xml if "matchlib" in xml else xml + "<!-- matchlib.mac -->")
    assert tried[0].inputs[0][1].startswith("if length(ta1) > 2 then match_answer(first(ta1), second(ta1), third(ta1))")
    assert not any("swapped" in a.label for a in tried)


def test_an_example_asked_for_has_many_right_answers():
    kinds = lambda xml: {a.kind for a in attempts(xml)}
    assert "stray_letter" in kinds(_TWO_PARTS)
    assert "stray_letter" not in kinds(_TWO_PARTS + "<!-- Give an example of an odd function -->")


def test_a_tree_that_did_not_run_says_what_was_typed_and_why_it_was_refused():
    from agents.qtest_observation import _missed_line
    typed = (("ans1", "0.2", "Invalid", "Your answer contains floating point numbers."),)
    line = _missed_line("3", typed, {"prt1": None}, {}, ["prt1"], {"prt1": {"ans1"}}, {}, set())
    assert line == ("variant 3: prt1 did not run (the model answer typed there: ans1 = 0.2, "
                    "refused: Your answer contains floating point numbers.)")


_EIGENVECTOR = """QUESTIONTEXT:
<p>An eigenvector of \\({@AA@}\\) for 3.</p>
[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]

QUESTIONVARIABLES:
AA: matrix([3,0],[0,1]);
ta1: matrix([1],[0]);
validate_numeric(ex) := if listofvars(ex) = [] and freeof(%i, ev(ex, simp)) then "" else "Numbers only; no letters.";

QUESTIONNOTE:
none
PENALTY: 0.1

INPUT ans1:
TYPE: matrix
TANS: ta1
OPTIONS: validator:validate_numeric

PRT prt_ans1:
NODE 0:
DESCRIPTION: right?
TANS: ta1
TRUESCORE: 1
FALSESCORE: 0
FALSEFEEDBACK: <p>No.</p>

QTEST 1:
DESCRIPTION: Model answers
INPUT ans1: ta1

QTEST 2:
DESCRIPTION: Scaled eigenvector
INPUT ans1: -3*ta1
"""


def test_a_matrix_question_s_own_tests_are_plain_and_prove_something():
    """Quick on Sonnet, 2026-12-30: "a scaled eigenvector" was typed as a product, which a matrix box refuses, so the test
    expected no mark at all; and a validator's "" made the model answer's test an `if ... EMPTYANSWER` nobody could read."""
    tried = {a.label: dict(a.inputs)["ans1"] for a in attempts(apply_fields_to_xml("", _EIGENVECTOR, "Eigenvector"))}
    assert tried["the model answers"] == "ta1"
    assert tried["your QTEST 2 (Scaled eigenvector)"] == "ev(-3*ta1, simp)"


def test_the_author_s_model_answers_are_not_kept_beside_the_build_s():
    twice = FIELDS_FORMAT_EXAMPLE + "\n\nQTEST 3:\nDESCRIPTION: Correct answer\nINPUT ans1: ta1\n"
    seen = observe_qtests(apply_fields_to_xml("", twice, "Twice"), _Engine())
    assert "Correct answer" not in seen.xml and "The model answers" in seen.xml
    assert "not kept twice" in seen.table


def test_a_penalty_on_its_label_s_line_is_the_penalty_and_not_the_note_s_text():
    from agents.author_fields import parse_author_fields
    fields = parse_author_fields(_EIGENVECTOR)
    assert (fields.penalty, fields.question_note) == ("0.1", "none")


def test_an_answer_that_never_changes_while_the_numbers_do_is_told():
    from types import SimpleNamespace
    from agents.qtest_observation import always_the_same_answer

    def said(values, variables="a: rand(5)+1;", kinds=("algebraic",)):
        model = SimpleNamespace(question_variables=SimpleNamespace(content=variables),
                                inputs=[SimpleNamespace(name=f"ans{n}", type=kind) for n, kind in enumerate(kinds, 1)])
        return always_the_same_answer(model, [{f"ans{n}": v for n, v in enumerate(one, 1)} for one in values])
    assert "ans1 = 0 on all 5 variants" in said([("0",)] * 5)[0]
    assert not said([("0",)] * 3)                                  # three can agree by chance
    assert not said([("0",)] * 5, variables="a: 3; /* rand(2) */")   # nothing is drawn
    assert not said([("0",)] * 4 + [("1",)])
    assert not said([("",)] * 5)                                   # nothing was worked out
    assert not said([("0", str(n)) for n in range(5)], kinds=("algebraic", "algebraic"))   # another part changes
    assert not said([("1",)] * 5, kinds=("radio",))                # a choice has its own line


def test_a_choice_with_the_same_right_option_on_every_variant_is_told():
    from agents.qtest_observation import always_the_same_option
    from agents.question_model import parse_question_xml

    def said(variables, tans="ta1", kind="radio"):
        return always_the_same_option(parse_question_xml(apply_fields_to_xml("", f"""QUESTIONTEXT:
<p>Which?</p> [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]

QUESTIONVARIABLES:
{variables}

INPUT ans1:
TYPE: {kind}
TANS: {tans}

PRT prt_ans1:
NODE 0:
DESCRIPTION: right?
TANS: first(mcq_correct(ta1))
TRUESCORE: 1
FALSESCORE: 0
""", "Which")))
    written = 'ta1: [["big", true, "too big; always"], ["small", false, "too small"]];'
    assert said("k: rand(4)+1;\n" + written) and said("k: rand(4)+1;\n" + written, kind="dropdown")
    assert not said("k: 3;\n" + written)                                             # nothing is drawn
    assert not said("k: rand(2);\nta1: [[1, is(k=0), \"Yes\"], [2, is(k=1), \"No\"]];")   # it changes
    assert not said("k: rand(4)+1;\nta1: [[k*x, true], [x^k, false]];")                # its options change


def test_a_right_answer_factorised_only_in_part_is_tried_where_the_question_says_factorise():
    """T36, 2026-12-31: x*(x+5)+6 got full marks, and the check said all was as expected."""
    from agents.qtest_observation import PARTLY, as_shown_with_full_marks
    xml = """<quiz><question type="stack"><name><text>F</text></name>
<questiontext format="html"><text><![CDATA[<p>VERB \\(x^2+5x+6\\). [[input:ans1]] [[validation:ans1]]</p>]]></text></questiontext>
<questionvariables><text>ta1:(x+2)*(x+3);</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
<prt><name>prt1</name><value>1</value><node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta1</tans></node></prt>
</question></quiz>"""
    sent = []

    class Engine:
        def test(self, asked):
            sent.append(asked)
            def case(typed):
                return {"inputs": {"ans1": {"inputentered": typed, "inputstatus": "score"}}, "outcomes": {"prt1": {"score": 1, "penalty": 0}}}
            return {"results": {"1": {"outcomes": {"9301": case("(x+2)*(x+3)"), str(9300 + asked.count("<qtest>")): case("(x*(x+5))+(6)")}}}}, None
    assert as_shown_with_full_marks(xml.replace("VERB", "Factorise"), Engine()) == [PARTLY] and "hipow" in sent[0]
    for other in ("Expand", "Write a factor of"):
        assert PARTLY not in as_shown_with_full_marks(xml.replace("VERB", other), Engine())
