"""agents/plan_answer_tests.py (2026-10-21): a test the plan names has its sheet entry next to the task."""

from agents.plan_answer_tests import answer_test_notes, named_tests, without_entries

PLAN = (
    "GOAL (non-negotiable): integrate, then round.\n\n"
    "ANSWER TESTS (negotiable):\n- (a) Int on x.\n- (b) NumSigFigs, 3 significant figures.\n\n"
    "FEEDBACK (negotiable):\n- (a) Int would be the wrong word here, but it's not the ANSWER TESTS section.\n"
)


def test_only_the_answer_tests_section_names_tests():
    assert named_tests(PLAN) == ["Int", "NumSigFigs"]
    assert named_tests("GOAL: use FacForm.\n") == [], "a test named elsewhere in the plan doesn't count"


def test_an_entry_keeps_its_indented_lines():
    notes, covered = answer_test_notes(PLAN)
    assert covered == ["Int", "NumSigFigs"]
    assert "- **Int** — SANS and TANS are antiderivatives" in notes
    assert "  - Constant: `+c` in any letter" in notes, "Int's sub-bullets are part of its entry"
    assert "- **NumSigFigs** —" in notes


def test_a_plan_naming_no_test_adds_nothing():
    assert answer_test_notes("ANSWER TESTS:\n- the answer, equivalent\n") == ("", [])


def test_without_entries_replaces_the_whole_entry_with_a_pointer():
    sheet = "- **Int** — first line.\n  - Constant: second line.\n- **Diff** — kept.\n"
    assert without_entries(sheet, ["Int"]) == (
        "- **Int**: its entry is in the task, next to the plan.\n- **Diff** — kept.\n"
    )
