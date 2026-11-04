"""agents/call_arity.py (2026-10-21): a STACK function called with the wrong number of arguments."""

from agents.call_arity import argument_count_problems


def test_rand_with_prohib_with_its_first_two_arguments_as_one_list():
    """The 2026-10-02 and 2026-10-20 mistake: STACK refused it a round later."""
    problems = argument_count_problems("QUESTIONVARIABLES:\na: rand_with_prohib([-5,-4,-3,3,4,5],[0]);\n")
    assert problems == ["`rand_with_prohib(` in QUESTIONVARIABLES: STACK's rand_with_prohib(lower, upper, list) "
                        "takes 3 arguments; this call passes 2."]


def test_a_right_call_with_nested_lists_strings_and_comments_passes():
    fields = ('QUESTIONVARIABLES:\na: rand_with_prohib(-5, 5, [0, f(1, 2)]); /* rand_with_prohib(1) */\n'
              's: dispdp(x, 2); t: "parsons_answer(1)";\n')
    assert argument_count_problems(fields) == []


def test_a_function_the_question_redefines_is_its_own():
    fields = "QUESTIONVARIABLES:\ndispdp(x) := x;\nb: dispdp(3);\n"
    assert argument_count_problems(fields) == []


def test_a_call_in_casText_and_in_a_qtest_counts_too():
    fields = ("QUESTIONTEXT:\n<p>{@dispdp(x)@}</p>\n\nQTEST 1:\nINPUT ans1: dispdp(ta, 2, 3)\nEXPECT prt_ans1: T\n")
    problems = argument_count_problems(fields)
    assert [p.split(":")[0] for p in problems] == ["`dispdp(` in QUESTIONTEXT", "`dispdp(` in QTEST 1 INPUT ans1"]


def test_the_authors_worked_example_calls_stack_functions_rightly():
    """
    2026-10-21: the worked example in the Author's instructions wrote
    rand_with_prohib([2,3,4,5],[0]), the exact call STACK refused on
    2026-10-02 and 2026-10-20: the Author had copied its own example.
    """
    from agents.author_fields import FIELDS_FORMAT_EXAMPLE
    assert argument_count_problems(FIELDS_FORMAT_EXAMPLE) == []
