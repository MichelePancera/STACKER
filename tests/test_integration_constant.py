"""agents/integration_constant.py (2026-10-21): an Int node's input needs a model answer with +c."""

from agents.integration_constant import integration_constant_problems

FIELDS = """QUESTIONTEXT:
<p>Integrate.</p> [[input:ans3]] [[validation:ans3]] [[feedback:prt_ans3]]

QUESTIONVARIABLES:
a: rand(3)+1;
F: -(2*x^3)/3+a*x^2;
ta3: F;

INPUT ans3:
TYPE: algebraic
TANS: ta3

PRT prt_ans3:
NODE 0:
TEST: Int
TESTOPTIONS: x
TANS: ta3
TRUESCORE: 1
FALSESCORE: 0
"""


def test_a_model_answer_without_a_constant_is_named():
    """2026-10-20: every qtest of that part failed with ATInt_const, a round later."""
    problems = integration_constant_problems(FIELDS)
    assert len(problems) == 1
    assert problems[0].startswith("PRT prt_ans3 NODE 0 grades ans3 with Int")


def test_a_constant_anywhere_in_the_definitions_counts():
    assert integration_constant_problems(FIELDS.replace("ta3: F;", "ta3: F + c;")) == []
    assert integration_constant_problems(FIELDS.replace("F: -(2*x^3)/3+a*x^2;", "F: -(2*x^3)/3+a*x^2+k;")) == []


def test_noconst_and_other_tests_are_left_alone():
    assert integration_constant_problems(FIELDS.replace("TESTOPTIONS: x", "TESTOPTIONS: [x, NOCONST]")) == []
    assert integration_constant_problems(FIELDS.replace("TEST: Int", "TEST: AlgEquiv")) == []


def test_the_variable_of_integration_is_not_a_constant():
    with_t = FIELDS.replace("TESTOPTIONS: x", "TESTOPTIONS: t").replace("x^", "t^").replace("x^2", "t^2")
    assert len(integration_constant_problems(with_t)) == 1
