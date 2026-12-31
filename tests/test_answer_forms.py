"""
agents/answer_forms.py (2026-12-30): right answers written another way, and parts that build on an earlier answer. Every
case is from the eight questions Haiku wrote that night, or from the banks swept for false alarms.
"""
import re

import pytest

from agents.answer_forms import after_its_label, earlier_answer_problems, equation_forms, own_constant
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.qtest_observation import attempts, observe_qtests
from agents.question_fields_bridge import apply_fields_to_xml

ANTIDERIVATIVE = r"<p>Find an antiderivative of \(f\). Include the constant of integration \(c\).</p>"


@pytest.mark.parametrize("tans, variables, text, typed", [
    ("ta1", "Fx: x^2;\nta1: Fx+c;", ANTIDERIVATIVE, "ev(subst(K, c, ta1), simp)"),
    ("ta1", "ta1: m+K*%e^(-a*t);", r"Give the general solution, using a constant of your choice (for example \(K\))",
     "ev(subst(C, K, ta1), simp)"),
    ("ta1", "ta1: x^2+c;", "<p>Differentiate.</p>", ""),                       # no constant of the student's own
    ("ta1", "c: 3;\nta1: x^2+c;", ANTIDERIVATIVE, ""),                          # c is the question's
    ("p", "p: c(1,2)+t*c(2,3);", "Give the general solution", ""),              # a column vector, not a constant
    ("ta1", "ta1: c*%e^x;", r"Use the letter \(c\) to denote the arbitrary constant in the general solution.", ""),
])
def test_the_constant_under_another_letter_is_tried_where_the_student_chooses_it(tans, variables, text, typed):
    assert own_constant(tans, variables, text) == typed


def test_an_equation_is_tried_with_its_sides_swapped_and_with_one_side_changed():
    swapped, moved = equation_forms("ta", "m: 4;\nta: y = m*x-1;", "Give the equation of the tangent line.")
    assert swapped == "ev(rhs(ta), simp) = ev(lhs(ta), simp)" and moved == "ev(lhs(ta)+1, simp) = ev(rhs(ta), simp)"
    swapped, moved = equation_forms("ta", "ta: y = 4*x-1;", "Give it in the form y = mx + q.")
    assert swapped == "" and moved, "the form is asked for; a wrong left side is still wrong"
    for other in ("x=1, y=0", "[x=1, y=0]", "x=1 or x=2", "if a>=2 then 1 else 3", "f(x=2)", "x>=2"):
        assert equation_forms(other, "", "") == ("", ""), other


def test_a_box_after_a_printed_y_equals_takes_the_rest_alone():
    text = r"<p>The tangent: \(y=\) [[input:ans1]] and [[input:ans2]]</p>"
    assert after_its_label("ta", "ta: y = 8*x+9;", text, "ans1") == "ev(rhs(ta), simp)"
    assert after_its_label("ta", "ta: y = 8*x+9;", text, "ans2") == "", "no label before this one"
    assert after_its_label("ta", "ta: 8*x+9;", text, "ans1") == "", "the model answer is the rest already"


def test_long_definitions_that_name_each_other_do_not_grow_without_end():
    """A community bank's tables of data: the sweep never came back."""
    variables = "a0: x+1;\n" + "\n".join(f"a{i}: [{', '.join([f'a{i - 1}'] * 40)}];" for i in range(1, 30))
    assert equation_forms("a29", variables, "") == ("", "")


# --- On the engine's answers ---------------------------------------------------------------------------------------

QUESTION = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "Worked example")


class _Marks:
    """Full marks for the answers `right` accepts, 0 for the others, on two variants."""

    def __init__(self, right):
        self.right = right

    def test(self, xml):
        prt = re.search(r"<prt>\s*<name>(\w+)", xml).group(1)
        outcomes = {}
        for case in re.findall(r"<qtest>.*?</qtest>", xml, re.S):
            value = re.search(r"<value>(.*?)</value>", case, re.S).group(1)
            score = 1.0 if self.right(value) else 0.0
            outcomes[re.search(r"<testcase>(\d+)", case).group(1)] = {
                "inputs": {"ans1": {"inputentered": value, "inputstatus": "Score", "errors": ""}},
                "outcomes": {prt: {"score": score, "penalty": 0, "answernote": f"{prt}-1-{'T' if score else 'F'}"}}}
        return {"results": {seed: {"outcomes": outcomes} for seed in ("1", "2")}, "isupgradeerror": False}, None


def _question(definition: str, text: str) -> str:
    return re.sub(r"ta1:[^;]*;", f"ta1: {definition};", QUESTION).replace("<p>", f"<p>{text} ", 1)


def test_a_constant_with_another_letter_that_misses_full_marks_fails_the_round():
    xml = _question("x^2+c", "Find an antiderivative.")
    assert [a.kind for a in attempts(xml)].count("right_too") == 1
    strict = observe_qtests(xml, _Marks(lambda value: "subst" not in value))
    assert [p for p in strict.problems if "another letter for the constant" in p and "Int" in p]
    kind = observe_qtests(xml, _Marks(lambda value: True))
    assert not [p for p in kind.problems if "another letter for the constant" in p]


def test_an_equation_marked_by_one_side_only_fails_the_round_both_ways():
    xml = _question("y = 4*x-1", "Give the tangent line.")
    one_side = observe_qtests(xml, _Marks(lambda value: "ev(rhs(ta1), simp) = " not in value))   # it reads rhs(ans1)
    assert [p for p in one_side.problems if "sides swapped" in p and "does not get full marks" in p]
    assert [p for p in one_side.problems if "1 added to the left side" in p and "gets full marks" in p]
    whole = observe_qtests(xml, _Marks(lambda value: "+1, simp) =" not in value))
    assert not [p for p in whole.problems if "equation" in p]


def test_a_list_with_one_element_more_marked_right_fails_the_round():
    """[1,2,0,0] got full marks for a vector orthogonal to one of three components (T55, 2026-12-30)."""
    xml = _question("[2, -1, 0]", "Give a nonzero vector orthogonal to v, entered as a list [x,y,z].")
    found = [p for p in observe_qtests(xml, _Marks(lambda value: True)).problems if "one element more" in p]
    assert found and "length(ans1) = length(ta1)" in found[0]
    assert not [p for p in observe_qtests(xml, _Marks(lambda value: "append" not in value)).problems if "one element more" in p]
    assert not [a for a in attempts(_question("x^2", "Give it.")) if "one element more" in a.label]
    assert not [a for a in attempts(_question("[2, 3]", "Give at least two divisors.")) if "one element more" in a.label]


# --- A part that uses the student's own earlier answer ---------------------------------------------------------------

TWO_PARTS = r"""QUESTIONTEXT:
<p>(a) Find the Taylor polynomial. [[input:ans1]] [[validation:ans1]] [[feedback:prt1]]</p>
<p>(b) Use your polynomial from part (a) at \(x=1\). [[input:ans2]] [[validation:ans2]] [[feedback:prt2]]</p>

QUESTIONVARIABLES:
ta1: 1+x;
ta2: 2;

INPUT ans1:
TYPE: algebraic
TANS: ta1

INPUT ans2:
TYPE: algebraic
TANS: ta2

PRT prt1:
NODE 0:
DESCRIPTION: right
SANS: ans1
TANS: ta1

PRT prt2:
NODE 0:
DESCRIPTION: right
SANS: ans2
TANS: ta2
"""


def test_a_part_told_to_use_the_earlier_answer_must_read_it():
    problems = earlier_answer_problems(TWO_PARTS)
    assert len(problems) == 1 and problems[0].startswith("ans2:") and "never reads ans1" in problems[0]
    follows = TWO_PARTS.replace("PRT prt2:\n", "PRT prt2:\nFEEDBACKVARIABLES:\nft: subst(1, x, ans1);\n")
    assert earlier_answer_problems(follows) == []
    assert earlier_answer_problems(TWO_PARTS.replace("Use your polynomial from part (a)", "Find the value")) == []
    assert earlier_answer_problems(TWO_PARTS, "", "Follow-through: no") == [], "the plan decides"
    assert earlier_answer_problems(TWO_PARTS, TWO_PARTS) == [], "an old question isn't held up by what it had"


def test_a_number_is_no_constant_of_integration():
    from agents.answer_forms import number_for_constant
    text, given = "<p>Include the constant of integration.</p>", "p: 2*x;\nq: int(p,x);\nta1: q+k_c;"
    assert number_for_constant("ta1", given, text) == "ev(subst(5, k_c, ta1), simp)" and own_constant("ta1", given, text) == "ev(subst(C, k_c, ta1), simp)"
    assert number_for_constant("ta1", given, "<p>Find an antiderivative.</p>") == "" == number_for_constant("q", given, text)


def test_the_unit_is_tried_after_a_space():
    """"18.8 m/s", refused in three rounds from boxes written three ways (T54, 2026-12-31)."""
    from agents.answer_forms import unit_after_a_space
    text = "<p>Give it with its unit.</p>"
    assert unit_after_a_space("ta1", "v: 3;\nta1: stackunits(v, m/s);", text) == "CT:{#first(args(ta1))#} m/s"
    assert unit_after_a_space("ta1", "v: 3;\nta1: v*m/s;", text) == "CT:{#ev((ta1)/(m/s), simp)#} m/s"
    assert unit_after_a_space("ta1", "ta1: 3*x;", text) == "" == unit_after_a_space("ta1", "m: 2;\nta1: 3*m;", text)
