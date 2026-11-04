"""
agents/answer_tests.py — STACK's 41 answer tests as facts the code checks
(issue #24, 2026-10-19): which need options, what goes there, which compare
a decimal. One table, from which the hand editor's lists are derived.
"""

import pytest

from agents.answer_tests import (
    ANSWER_TEST_TABLE, FLOAT_ANSWER_TESTS, MAX_OPTIONS_LENGTH, answer_test_problem,
)
from agents.prt_form import ANSWER_TESTS, TEST_OPTIONS_NEEDED


def test_every_stack_answer_test_is_in_the_table():
    """STACK 4.13's registry has 41 (tools/answer_test_brief.py --check-table compares a clone)."""
    assert len(ANSWER_TEST_TABLE) == 41
    assert len(ANSWER_TESTS) == 41 and ANSWER_TESTS[0] == ("AlgEquiv", "AlgEquiv")


@pytest.mark.parametrize("test", ["PartFrac", "CompSquare", "NumAbsolute", "NumRelative", "Levenshtein", "Validator"])
def test_the_editor_now_asks_for_the_options_its_old_list_forgot(test):
    """The hand-kept list missed these six, all refused by Moodle without options."""
    assert TEST_OPTIONS_NEEDED[test]


@pytest.mark.parametrize("test, options, refused", [
    ("AlgEquiv", "", False),
    ("FacForm", "", True),
    ("FacForm", "x", False),
    ("NumSigFigs", "  ", True),        # blank is missing
    ("SubstEquiv", "", False),         # optional
    ("Factored", "x", True),           # not a test
    ("NumRelative", "0" * (MAX_OPTIONS_LENGTH + 1), True),
])
def test_what_moodle_would_refuse(test, options, refused):
    assert bool(answer_test_problem(test, options)) is refused


def test_the_float_tests_are_the_numerical_and_units_ones():
    assert FLOAT_ANSWER_TESTS == {
        "NumAbsolute", "NumRelative", "NumSigFigs", "NumDecPlaces", "NumDecPlacesWrong", "SigFigsStrict",
        "Units", "UnitsStrict", "UnitsAbsolute", "UnitsRelative", "UnitsStrictAbsolute", "UnitsStrictRelative",
    }
