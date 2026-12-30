"""
agents/matrix_feedback.py (2026-11-06): a wrong matrix gets STACK's red entries from one node, not from each.
Found by the planner bench: B75 on Haiku printed three blocks that disagreed.
"""

from agents.matrix_feedback import repeated_matrix_feedback_problems

_FIELDS = """QUESTIONTEXT:
<p>Find \\(AB\\).</p>
[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]

QUESTIONVARIABLES:
A: matrix([1,2],[3,4]);
B: matrix([0,1],[1,0]);
ta1: A.B;
ba: B.A;
ent: A*B;

GENERALFEEDBACK:
<p>Row by column.</p>

QUESTIONNOTE:
x

INPUT ans1:
TYPE: matrix
TANS: ta1

PRT prt_ans1:
NODE 0:
DESCRIPTION: The product AB?
TANS: ta1
TRUESCORE: 1
FALSESCORE: 0
FALSENEXT: 1
NODE 1:
DESCRIPTION: BA instead?
TANS: ba
FALSESCORE: 0
TRUEFEEDBACK: <p>That is BA: the order matters.</p>
FALSENEXT: 2{quiet1}
NODE 2:
DESCRIPTION: Entry by entry?
TANS: ent
TRUEFEEDBACK: <p>Entry by entry is not the matrix product.</p>
FALSEFEEDBACK: <p>Row i of A times column j of B.</p>{quiet2}

QTEST 1:
INPUT ans1: ta1
"""


def _fields(quiet1="", quiet2=""):
    return _FIELDS.replace("{quiet1}", quiet1).replace("{quiet2}", quiet2)


def test_mistake_nodes_that_each_underline_a_wrong_matrix_are_a_problem():
    problems = repeated_matrix_feedback_problems(_fields())
    assert len(problems) == 1
    assert "fails nodes 0, 1, 2" in problems[0] and "3 blocks" in problems[0]
    assert "QUIET: 1 on nodes 1, 2" in problems[0], "the node comparing with the right answer keeps its highlight"


def test_quiet_mistake_nodes_leave_one_block_and_no_problem():
    assert repeated_matrix_feedback_problems(_fields("\nQUIET: 1", "\nQUIET: 1")) == []


def test_one_loud_mistake_node_besides_the_right_one_is_still_two_blocks():
    problems = repeated_matrix_feedback_problems(_fields("\nQUIET: 1"))
    assert len(problems) == 1 and "fails nodes 0, 2" in problems[0] and "QUIET: 1 on node 2," in problems[0]


def test_an_algebraic_input_is_not_checked_and_an_unchanged_prt_is_left_alone():
    algebraic = _fields().replace("TYPE: matrix", "TYPE: algebraic")
    assert repeated_matrix_feedback_problems(algebraic) == []
    assert repeated_matrix_feedback_problems(_fields(), existing_text=_fields()) == [], "an edit that keeps the PRT"


_SWAPPED = """QUESTIONTEXT:
<p>x and y</p>

PRT prt_ans2:
FEEDBACKVARIABLES:
pair: [ans2, ans3];
NODE 0:
DESCRIPTION: swapped?
SANS: [ans2,ans3]
TANS: [y0,x0]
TRUESCORE: 0
FALSENEXT: 1
NODE 1:
DESCRIPTION: both right?
SANS: pair
TANS: [x0,y0]
TRUESCORE: 1
FALSENEXT: 2
NODE 2:
DESCRIPTION: x right?
SANS: ans2
TANS: x0
TRUESCORE: 0.5
FALSESCORE: 0
"""


def test_a_list_the_question_makes_of_two_boxes_never_shows_red_marks_on_right_answers():
    """Careful on Sonnet 5.6, 2026-12-30: "The entries underlined in red are incorrect", beside "Both values are correct"."""
    from agents.matrix_feedback import quiet_own_lists
    text, fixes = quiet_own_lists(_SWAPPED)
    assert "SANS: [ans2,ans3]\nQUIET: 1\n" in text and "SANS: pair\nQUIET: 1\n" in text
    assert "SANS: ans2\nTANS: x0" in text and len(fixes) == 2     # a box of the student's keeps STACK's words
    assert quiet_own_lists(text) == (text, [])                     # once is enough
    other_test = _SWAPPED.replace("SANS: [ans2,ans3]", "TEST: EqualComAss\nSANS: [ans2,ans3]").replace("SANS: pair", "SANS: ans3")
    assert quiet_own_lists(other_test) == (other_test, [])


def test_a_true_or_false_the_question_worked_out_never_brings_stacks_words_about_equations():
    """T31, 2026-12-30: "Your answer should be an equation, inequality or a logical combination", three times over."""
    from agents.matrix_feedback import quiet_own_lists
    fields = _SWAPPED.replace("SANS: [ans2,ans3]", "SANS: famok").replace("TANS: [y0,x0]", "TANS: true")
    text, fixes = quiet_own_lists(fields)
    assert "TANS: true" in fields, "the fixture still has the list this swaps"
    assert "SANS: famok\nQUIET: 1\n" in text and any("true or false" in fix for fix in fixes)
