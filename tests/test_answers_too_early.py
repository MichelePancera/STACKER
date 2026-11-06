"""
agents/answers_too_early.py (2026-11-06): no student answer in the question variables, where none exists yet.
Found by the planner bench: B58 on Sonnet computed `cflag` from ans3 there, and the right answer scored 0.
"""

from agents.answers_too_early import answers_too_early_problems
from agents.author_fields import FIELDS_FORMAT_EXAMPLE


def test_an_input_read_in_the_question_variables_is_a_problem():
    fields = FIELDS_FORMAT_EXAMPLE.replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b;\ncflag: is(ans1 = ta1);")
    problems = answers_too_early_problems(fields)
    assert len(problems) == 1
    assert problems[0].startswith("QUESTIONVARIABLES use ans1") and "FEEDBACKVARIABLES" in problems[0]


def test_a_name_in_a_string_or_comment_or_inside_another_name_is_not_one():
    fields = FIELDS_FORMAT_EXAMPLE.replace(
        "ta1: 2*a*x+b;", 'ta1: 2*a*x+b; /* checked against ans1 later */\nlabel: "ans1";\nans10: 3;')
    assert answers_too_early_problems(fields) == []


def test_a_function_s_own_parameter_named_like_an_input_is_not_one():
    """The Linear Algebra bank's U4.11: a grading function defined here, called from the feedback variables."""
    fields = FIELDS_FORMAT_EXAMPLE.replace(
        "ta1: 2*a*x+b;", "ta1: 2*a*x+b;\ngrade1(ans1, d) := block([k], is(ans1 = d));\nok: lambda([ans1], ans1 > 0);")
    assert answers_too_early_problems(fields) == []


def test_on_an_edit_only_a_name_the_edit_brings_in_is_reported():
    old = FIELDS_FORMAT_EXAMPLE.replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b;\ncflag: is(ans1 = ta1);")
    assert answers_too_early_problems(old, existing_text=old) == []
    assert answers_too_early_problems(old, existing_text=FIELDS_FORMAT_EXAMPLE) != []
