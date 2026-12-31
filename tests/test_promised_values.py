"""agents/promised_values.py: what a plan promises of variant 1 is in the question (T36, 2026-12-31)."""
import pytest

from agents.author_fields import FIELDS_FORMAT_EXAMPLE, parse_author_fields
from agents.promised_values import promised_values_problems

PLAN = "RANDOMIZATION (negotiable):\n- k, the number in front: drawn from {1, 2, 3}, each about equally often. Variant 1 has k = 1.\n- p, q: integers."


def _with(variables):
    old = parse_author_fields(FIELDS_FORMAT_EXAMPLE).question_variables.strip()
    assert old in FIELDS_FORMAT_EXAMPLE
    return FIELDS_FORMAT_EXAMPLE.replace(old, variables)


DRAWN, GIVEN = _with("k: rand(3)+1;"), _with("k: if stack_seed = 1 then 1 else rand(3)+1;")


def test_a_promise_the_question_draws_over_is_sent_back_with_the_way_to_keep_it():
    problems = promised_values_problems(DRAWN, "", PLAN)
    assert len(problems) == 1 and "Variant 1 has k = 1" in problems[0] and "stack_seed = 1" in problems[0]
    assert promised_values_problems(GIVEN, "", PLAN) == []


@pytest.mark.parametrize("plan", ["Variant 1 is x^2+5x+6, your example.", "variant 1 has p = 2, q = 3", "La variante 1 ha k = 1"])
def test_the_ways_a_plan_promises(plan):
    assert promised_values_problems(DRAWN, "", plan)


@pytest.mark.parametrize("plan", ["", "k is drawn from 1 to 3.", "Variant 1 is not fixed to k=1, p=2, q=3.", "Variant 10 has k = 1.", "Variant 1 is drawn like the others: k = 1..3"])
def test_no_promise_no_problem(plan):
    assert promised_values_problems(DRAWN, "", plan) == []


def test_nothing_drawn_or_an_edit_that_leaves_the_variables_alone():
    assert promised_values_problems(_with("k: 1;"), "", PLAN) == []
    assert promised_values_problems(DRAWN, DRAWN, PLAN) == []
    assert promised_values_problems(DRAWN, _with("k: 2;"), PLAN)
