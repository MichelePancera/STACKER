"""agents/silent_marks.py: a way through a PRT that loses marks must give a hint, unless the plan allows it (2026-10-22)."""

from agents.silent_marks import silent_mark_problems

_PRT_SILENT = (
    "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: Is it right?\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\n"
)
_PRT_HINTED = _PRT_SILENT + "FALSEFEEDBACK: <p>Differentiate each term separately.</p>\n"
_PRT_TWO_NODES = (
    "PRT prt_ans1:\n"
    "NODE 0:\nDESCRIPTION: Is it right?\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\nFALSENEXT: 1\n"
    "FALSEFEEDBACK: <p></p>\n"
    "NODE 1:\nDESCRIPTION: The power rule forgotten?\nTANS: wrong1\nTRUESCORE: 0\nFALSESCORE: 0\n"
    "TRUEFEEDBACK: <p>The power rule brings the exponent down.</p>\n"
)


def _fields(prt: str) -> str:
    return "QUESTIONTEXT:\n<p>[[input:ans1]]</p>\n\nQUESTIONVARIABLES:\nta1: 2*x;\n\n" + prt


def test_a_wrong_answer_told_nothing_is_refused():
    problems = silent_mark_problems(_fields(_PRT_SILENT))
    assert problems == [
        "PRT prt_ans1: an answer ending node 0 false (0) loses marks and is told nothing. "
        "Give a branch on each of these routes a short hint on the method (TRUEFEEDBACK/FALSEFEEDBACK), not the answer."
    ]


def test_a_hint_on_the_branch_is_enough():
    assert silent_mark_problems(_fields(_PRT_HINTED)) == []


def test_each_route_is_checked_and_empty_html_says_nothing():
    # node 0 false → node 1 true has a hint; node 0 false → node 1 false has only "<p></p>".
    problems = silent_mark_problems(_fields(_PRT_TWO_NODES))
    assert len(problems) == 1
    assert "node 0 false → node 1 false (0)" in problems[0]
    assert "node 1 true" not in problems[0]


def test_the_plan_can_allow_silent_marks():
    # The person's rules or instructions asked for no hints: the Planner writes this in FEEDBACK.
    plan = "FEEDBACK (negotiable): none, this is an exam. Silent marks: allowed"
    assert silent_mark_problems(_fields(_PRT_SILENT), plan=plan) == []


def test_an_edit_checks_only_the_prts_it_changes():
    old = _fields(_PRT_SILENT)
    assert silent_mark_problems(old, existing_fields=old) == []
    changed = _fields(_PRT_SILENT.replace("TANS: ta1", "TANS: ta1+0"))
    assert len(silent_mark_problems(changed, existing_fields=old)) == 1


def test_a_prt_followed_by_test_cases_is_still_checked():
    """Regression (2026-11-26, issue #66): the last PRT took in the QTESTs after it, didn't read, and was skipped."""
    with_tests = _fields(_PRT_SILENT) + "\nQTEST 1:\nDESCRIPTION: A right answer\nINPUT ans1: 2*x\n"
    assert silent_mark_problems(with_tests) == silent_mark_problems(_fields(_PRT_SILENT)) != []
