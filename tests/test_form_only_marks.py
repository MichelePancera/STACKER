"""agents/form_only_marks.py: a way to full marks must check the answer is right, not only its form (issue #29)."""

from agents.answer_tests import FORM_ONLY_TESTS, form_only_test
from agents.form_only_marks import form_only_mark_problems

# Erasmus-CTM's AlgMap-2.5 (the regression case of issue #29): LowestTerms first, its true branch worth 1,
# so a wrong fraction in lowest terms (their test: 123/127) scored full marks.
_ALGMAP_2_5 = (
    "PRT prt1:\n"
    "NODE 0:\nDESCRIPTION: In lowest terms?\nTEST: LowestTerms\nSANS: ans1\nTANS: ta1\n"
    "TRUESCORE: 1\nFALSESCORE: 0\nFALSENEXT: 1\n"
    "NODE 1:\nDESCRIPTION: Right but not simplified?\nTEST: AlgEquiv\nSANS: ans1\nTANS: ta1\n"
    "TRUESCORE: 0.5\nFALSESCORE: 0\nTRUEFEEDBACK: <p>Simplify the fraction.</p>\n"
)
# Their correction: the value first, the form on its true branch.
_CORRECTED = (
    "PRT prt1:\n"
    "NODE 0:\nDESCRIPTION: Right?\nTEST: AlgEquiv\nSANS: ans1\nTANS: ta1\n"
    "TRUESCORE: 0.5\nFALSESCORE: 0\nTRUENEXT: 1\n"
    "NODE 1:\nDESCRIPTION: In lowest terms?\nTEST: LowestTerms\nSANS: ans1\nTANS: ta1\n"
    "TRUESCORE: 1\nFALSESCORE: 0.5\nFALSEFEEDBACK: <p>Simplify the fraction.</p>\n"
)


def _fields(prt: str) -> str:
    return "QUESTIONTEXT:\n<p>[[input:ans1]]</p>\n\nQUESTIONVARIABLES:\nta1: 3/4;\n\n" + prt


def test_algmap_2_5_full_marks_for_form_alone_is_refused():
    problems = form_only_mark_problems(_fields(_ALGMAP_2_5))
    assert len(problems) == 1
    assert problems[0].startswith("PRT prt1: an answer ending node 0 true gets full marks")
    assert "LowestTerms only looks at its form" in problems[0]
    assert "Check the value first" in problems[0]


def test_the_value_first_then_the_form_passes():
    assert form_only_mark_problems(_fields(_CORRECTED)) == []


def test_a_false_branch_of_a_comparison_does_not_count():
    # "Not equal to the common mistake" says nothing in the answer's favour.
    prt = (
        "PRT prt1:\n"
        "NODE 0:\nDESCRIPTION: The common mistake?\nTEST: AlgEquiv\nSANS: ans1\nTANS: wrong1\n"
        "TRUESCORE: 0\nFALSESCORE: 0\nFALSENEXT: 1\nTRUEFEEDBACK: <p>Check the sign.</p>\n"
        "NODE 1:\nDESCRIPTION: Expanded?\nTEST: Expanded\nSANS: ans1\nTANS: 0\nTRUESCORE: 1\nFALSESCORE: 0\n"
    )
    problems = form_only_mark_problems(_fields(prt))
    assert len(problems) == 1 and "node 0 false → node 1 true" in problems[0]


def test_the_plan_can_allow_form_only_marks():
    plan = "MARKING: any fraction in lowest terms is right. Form only: allowed"
    assert form_only_mark_problems(_fields(_ALGMAP_2_5), plan=plan) == []


def test_a_small_steps_box_that_counts_any_answer_with_a_property_allows_it():
    # Small steps' plan (agents/plan_form.py's ACCEPT_MENU): any answer with the property is right, so there is
    # no single model answer for a comparing test (2026-11-11). Both ways the plan text can carry it.
    for plan in ("PART 1 ACCEPT | has the property: a fraction in lowest terms",
                 "- Counts as right: has the property: a fraction in lowest terms"):
        assert form_only_mark_problems(_fields(_ALGMAP_2_5), plan=plan) == []
    assert form_only_mark_problems(_fields(_ALGMAP_2_5), plan="- Counts as right: a fraction in lowest terms") != []


def test_an_edit_checks_only_the_prts_it_changes():
    old = _fields(_ALGMAP_2_5)
    assert form_only_mark_problems(old, existing_fields=old) == []
    changed = _fields(_ALGMAP_2_5.replace("TRUESCORE: 0.5", "TRUESCORE: 0.4"))
    assert len(form_only_mark_problems(changed, existing_fields=old)) == 1


def test_a_score_that_depends_on_a_variable_is_skipped():
    assert form_only_mark_problems(_fields(_ALGMAP_2_5.replace("TRUESCORE: 1\n", "TRUESCORE: s1\n", 1))) == []


def test_the_form_only_tests_are_the_ones_stacks_docs_name():
    assert FORM_ONLY_TESTS == {"LowestTerms", "Expanded", "SigFigsStrict", "SameType", "AddConst", "Validator"}
    # Each of these also checks equivalence, and SRegExp's pattern is the teacher's own check.
    for test in ("AlgEquiv", "FacForm", "SingleFrac", "PartFrac", "CompSquare", "SRegExp", "NumSigFigs"):
        assert not form_only_test(test, "3")
    # NumSigFigs with options [n,0] checks the figures only (STACK's docs, Numerical.md).
    assert form_only_test("NumSigFigs", "[3, 0]") and not form_only_test("NumSigFigs", "[3,1]")


# The Test bank's cubic_critical_points_classification (the sweep of 2026-11-11): node 0 asks whether the
# part applies to this variant, and gives full marks when it doesn't. That is a gate, not a judgement.
_GATE = (
    "PRT prt1:\nFEEDBACKVARIABLES:\napplicable1: is(ncrit=1) or is(ncrit=2);\n"
    "NODE 0:\nDESCRIPTION: Does this part apply?\nSANS: applicable1\nTANS: true\nTRUENEXT: 1\nFALSESCORE: 1\n"
    "NODE 1:\nDESCRIPTION: Right?\nSANS: ans1\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\n"
    "FALSEFEEDBACK: <p>Solve f'(x)=0.</p>\n"
)


def test_a_gate_on_the_variant_is_not_a_judgement_on_the_answer():
    assert form_only_mark_problems(_fields(_GATE)) == []


def test_a_gates_true_branch_does_not_count_as_checking_the_answer():
    gated_form = _GATE.replace("SANS: ans1\nTANS: ta1", "TEST: LowestTerms\nSANS: ans1\nTANS: 0")
    problems = form_only_mark_problems(_fields(gated_form))
    assert len(problems) == 1 and "node 0 true → node 1 true" in problems[0]
    assert "(LowestTerms only looks at its form)" in problems[0]


def test_a_feedback_variable_built_from_the_answer_is_the_answer():
    prt = (
        "PRT prt1:\nFEEDBACKVARIABLES:\nsa: ans1^2;\nsb: sa+1;\n"
        "NODE 0:\nDESCRIPTION: Right?\nSANS: sb\nTANS: ta1^2+1\nTRUESCORE: 1\nFALSESCORE: 0\n"
        "FALSEFEEDBACK: <p>Square it.</p>\n"
        "NODE 1:\nDESCRIPTION: unused\nSANS: sa\nTANS: 0\n"
    )
    assert form_only_mark_problems(_fields(prt)) == []




def test_a_prt_followed_by_test_cases_is_still_checked():
    """Regression (2026-11-26, issue #66): the last PRT took in the QTESTs after it, didn't read, and was skipped."""
    with_tests = _fields(_ALGMAP_2_5) + "\nQTEST 1:\nDESCRIPTION: A wrong fraction in lowest terms\nINPUT ans1: 123/127\n"
    assert form_only_mark_problems(with_tests) == form_only_mark_problems(_fields(_ALGMAP_2_5)) != []
