"""
agents/golden_steps.py: each Small steps step's golden reply, read from a finished question's
XML, reads back with the step's own parser; and similar() finds the plan most like another,
never the question being built.

The question is written the way Small steps writes one (agents/small_steps_format.py's core,
PRTs and fields, then agents/question_fields_bridge.py's apply_fields_to_xml), so these tests
also hold the reader to what the pipeline's own writer produces. No network, engine or bank.
"""

import json

from agents.golden_steps import load_corpus, similar, steps_from_xml, variable_rows_from_maxima
from agents.question_fields_bridge import apply_fields_to_xml
from agents.small_steps_format import (
    Answer, Core, Grading, Mistake, defined_names, fields, parse_core, parse_grading, parse_text, prt_block,
    qtest_blocks,
)

BUILT = ["algebraic", "numerical", "matrix"]
TEXT = ("<p>Differentiate \\(x^{@a@}\\).</p>\n"
        "<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n"
        "<p>[[input:ans2]] [[validation:ans2]] [[feedback:prt_ans2]]</p>")


def _question_xml() -> str:
    """A two-part question as Small steps builds it: ans1 by AlgEquiv with a named mistake, ans2 by a flag."""
    core = Core(
        # A comment on a statement's line, none on others, and a statement over two lines.
        variables=("a: rand([2,3,5]); /* the coefficient */\n"
                   "ta1: a*x^(a-1); /* the derivative */\n"
                   "m1_1: a*x^a;\n"
                   "b: rand([2,4]);\n"
                   "ta2: b/2 +\n  1;"),
        answers=[Answer("ans1", "algebraic", "ta1", "the derivative"), Answer("ans2", "numerical", "ta2", "")],
        mistakes=[Mistake("m1_1", "ans1", "0.5", "kept the power")],
    )
    gradings = {"ans1": Grading("ans1", "AlgEquiv", forbid=["diff"]),
                "ans2": Grading("ans2", "flag", feedback_variables="ok: is(abs(ans2-ta2)<0.01);")}
    feedback = {"m1_1": "<p>Lower the power.</p>", "wrong": "<p>Use the power rule.</p>"}
    prts = {"ans1": prt_block(core.answers[0], core.mistakes, gradings["ans1"], feedback),
            "ans2": prt_block(core.answers[1], [], gradings["ans2"], {"wrong": "<p>Not yet.</p>"})}
    qtests, _cases = qtest_blocks(core, gradings)
    return apply_fields_to_xml("", fields(core, TEXT, prts=prts, gradings=gradings, qtests=qtests), "Power rule")


def test_the_core_reads_back_with_its_answers_variables_and_mistakes():
    reasons = []
    core = parse_core(steps_from_xml(_question_xml(), reasons)["core"], BUILT)

    assert [(a.name, a.type, a.tans) for a in core.answers] == [("ans1", "algebraic", "ta1"),
                                                                ("ans2", "numerical", "ta2")]
    assert {"a", "ta1", "m1_1", "b", "ta2"} <= defined_names(core.variables)
    assert "ta2: b/2 + 1;" in core.variables  # the two lines joined into one row
    assert core.meanings == {"a": "the coefficient", "ta1": "the derivative"}
    assert [(m.name, m.input, m.score, m.meaning) for m in core.mistakes] == [("m1_1", "ans1", "0.5", "kept the power")]
    assert reasons == []


def test_each_grading_reads_back_the_test_or_the_flag():
    gradings = steps_from_xml(_question_xml())["gradings"]
    first = Answer("ans1", "algebraic", "ta1", "")
    second = Answer("ans2", "numerical", "ta2", "")

    by_test = parse_grading(gradings["ans1"], first, [])
    assert (by_test.test, by_test.options, by_test.forbid) == ("AlgEquiv", "", ["diff"])
    by_flag = parse_grading(gradings["ans2"], second, ["ans1"])
    assert by_flag.test == "flag" and "ok" in defined_names(by_flag.feedback_variables)
    assert "FORBID" not in gradings["ans2"]  # the words code adds to every numerical input aren't the author's


def test_a_flag_named_otherwise_is_renamed_ok():
    """The banks name the flag `part1_ok`, `flag_exact`...; Small steps calls it `ok`."""
    xml = _question_xml().replace("<sans>ok</sans>", "<sans>right2</sans>").replace("ok: is(", "right2: is(")
    grading = steps_from_xml(xml)["gradings"]["ans2"]
    assert "ok: is(abs(ans2-ta2)<0.01);" in grading and "right2" not in grading


def test_the_text_reads_back_and_one_that_computes_is_dropped():
    text = steps_from_xml(_question_xml())["text"]
    assert parse_text(text)[0] == TEXT

    reasons = []
    computing = _question_xml().replace("{@a@}", "{@a-1@}")
    assert steps_from_xml(computing, reasons)["text"] is None
    assert any(r.startswith("text: computes") for r in reasons)


def test_another_kind_of_input_means_no_core():
    reasons = []
    # Choice boxes are built since 2026-11-02 (their cores are examples): units are still another kind.
    xml = _question_xml().replace("<type>numerical</type>", "<type>units</type>")
    pieces = steps_from_xml(xml, reasons)
    assert pieces["core"] is None and "core: an input of another type (units)" in reasons
    assert list(pieces["gradings"]) == ["ans1"]  # a units box's grading isn't a Small steps example either


def test_statements_become_rows_with_the_comment_on_their_line():
    rows, meanings = variable_rows_from_maxima(
        'a: 2; /* the slope */\n/* Section heading */\nb: [1,\n  2];\nlabel: "x;y";\nf(x) := a*x;\ntexput(p, "p");')
    assert rows == ["a | 2 | the slope", "b | [1, 2] |", 'label | "x;y" |', "f(x) | a*x |", 'texput(p, "p");']
    assert meanings == {"a": "the slope"}


CORPUS = [
    {"path": "calculus/power_rule_derivative", "plan": "Differentiate a power of x with the power rule; mistake: keeps the power."},
    {"path": "algebra/solve_linear_equation", "plan": "Solve a linear equation in x; one answer box, a number."},
    {"path": "linear-algebra/inverse_2x2", "plan": "Find the inverse of a 2x2 matrix with nonzero determinant."},
    {"path": "statistics/empty_plan", "plan": ""},
]


def test_similar_ranks_the_closest_plan_first_and_never_the_excluded_one():
    plan = "Differentiate x to a power using the power rule."
    assert similar(plan, CORPUS, k=1)[0]["path"] == "calculus/power_rule_derivative"
    assert len(similar(plan, CORPUS, k=2)) == 2

    left_out = similar(plan, CORPUS, k=3, exclude="power_rule_derivative")
    assert "calculus/power_rule_derivative" not in [e["path"] for e in left_out]
    assert "statistics/empty_plan" not in [e["path"] for e in left_out]  # no plan, nothing to compare


def test_similar_ignores_numbers_only_tokens():
    # The only shared words are numbers: nothing to choose by, so the corpus order stands.
    assert similar("2 2 2 2x2", CORPUS, k=1)[0]["path"] == "linear-algebra/inverse_2x2"
    assert similar("2 2 2", CORPUS, k=1)[0]["path"] == "calculus/power_rule_derivative"


def test_load_corpus_reads_the_file_and_is_empty_without_one(tmp_path):
    assert load_corpus(str(tmp_path / "missing.json")) == []
    path = tmp_path / "golden_steps.json"
    path.write_text(json.dumps({"about": "", "steps": CORPUS}), encoding="utf-8")
    assert load_corpus(str(path)) == CORPUS
