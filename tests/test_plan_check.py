"""
The plan's Maxima checked before anything is built (agents/plan_check.py): draws read into Maxima, names
never drawn, words in an expression, and what the engine refuses. No engine: a fake one answers from what
the question variables hold.
"""

import re

from agents.plan_check import check, draw_code, engine_problems, name_problems
from agents.plan_form import ASSISTANT, PERSON, from_rows


class FakeEngine:
    """Renders the plan check's frame: an error for `rand(-3,3)`, else the listed values as `values` gives them."""

    def __init__(self, values="[2*a, a]", error="", down=False):
        self.values, self.error, self.down = values, error, down
        self.rendered = []

    def render(self, xml):
        self.rendered.append(xml)
        if self.down:
            return None, "Could not reach the STACK-API"
        if self.error and self.error[0] in xml:
            return None, self.error[1]
        return {"questionrender": f"<p>EVALVALUE[{self.values}]EVALVALUE</p>"}, None


PLAN = ("GOAL | g\nPARAMETER a | integer 2..9\nPART 1 ASK | d\nPART 1 BOX | algebraic\nPART 1 ACCEPT | any equivalent form\n"
        "PART 1 ANSWER | 2*a\nPART 1 MISTAKE | a | 0 | h")


def test_draws_in_the_plan_s_vocabulary_read_as_maxima():
    # Each written on the bench of 2026-11-05.
    assert draw_code("integer -6..6, not 0") == "rand_with_prohib(-6,6,[0])"
    assert draw_code("integer -5..5, not r1") == "rand_with_prohib(-5,5,[r1])"
    assert draw_code("nonzero integer -7..7") == "rand_with_prohib(-7,7,[0])"
    assert draw_code("multiple of 5 from 10 to 60 (roof height in m)") == "rand_with_step(10,60,5)"
    assert draw_code("one of 2, 3, 4, not f2") == "rand(delete(f2,[2,3,4]))"
    assert draw_code("integer in {-3,-2,2,3}") == "rand([-3,-2,2,3])"
    assert draw_code("decimal 0.5..2.0 step 0.1") == "rand_with_step(0.5,2.0,0.1)"
    assert draw_code("3×3 matrix of integers -5..5").startswith("apply(matrix, makelist(makelist(rand_with_step(-5,5,1)")
    assert draw_code("rand([true,false]) — drawn so both come up") == "rand([true,false])"
    assert draw_code("a*x0 + 1") == "a*x0 + 1"
    assert draw_code("any value between 0.5 and 2.0") is None
    assert draw_code("coprime to m") is None


def test_names_never_drawn_and_words_in_an_expression_go_back_to_the_drafter():
    form = from_rows(PLAN.replace("PART 1 ANSWER | 2*a", "PART 1 ANSWER | 2*a*x0 + PART1")
                     + "\nPART 1 MISTAKE | A*B (entrywise product) | 0 | h2", ASSISTANT)
    found = dict(name_problems(form))
    assert "`PART1`, `x0`" in found["PART 1 ANSWER"]
    assert "has words in it" in found["PART 1 MISTAKES"]


def test_one_letter_variables_keywords_constants_and_functions_are_not_undrawn_names():
    form = from_rows(PLAN.replace("PART 1 ANSWER | 2*a", "PART 1 ANSWER | if a > 2 then diff(x^a, x) else %pi*t"),
                     ASSISTANT)
    assert name_problems(form) == []


def test_a_draw_in_other_words_is_named_with_the_forms_it_can_take():
    form = from_rows(PLAN + "\nPARAMETER m | coprime to a", ASSISTANT)
    what = dict(name_problems(form))["PARAMETER m"]
    assert "integer A..B" in what and "CASES" in what


def test_the_teacher_s_own_rows_are_never_sent_back():
    form = from_rows(PLAN.replace("PART 1 ANSWER | 2*a", "PART 1 ANSWER | 2*a*x0") + "\nPARAMETER m | coprime to a", PERSON)
    assert check(form, FakeEngine()) == []


def test_the_engine_names_what_it_refuses():
    # B77 on the bench, 2026-11-05: rand(-3,3), which STACK refuses.
    form = from_rows(PLAN.replace("integer 2..9", "rand(-3,3)"), ASSISTANT)
    engine = FakeEngine(error=("rand(-3,3)", "Too many arguments supplied to rand(ex); found: [-3,3]"))
    found = engine_problems(form, engine)
    assert found == [("PARAMETER a", "the values drawn don't compute on the engine: Too many arguments supplied to "
                                     "rand(ex); found: [-3,3]")]


def test_a_mistake_with_the_right_answer_s_value_on_every_draw_is_named():
    form = from_rows(PLAN.replace("PART 1 MISTAKE | a | 0 | h", "PART 1 MISTAKE | a+a | 0 | h"), ASSISTANT)
    found = engine_problems(form, FakeEngine(values="[6, 6]"))
    assert found and "right answer's value on every draw" in found[0][1]
    assert engine_problems(form, FakeEngine(values="[6, 3]")) == []


def test_one_render_a_draw_and_nothing_said_when_the_engine_is_down():
    engine = FakeEngine()
    form = from_rows(PLAN, ASSISTANT)
    assert engine_problems(form, engine) == [] and len(engine.rendered) == 3
    assert re.search(r"a: rand_with_step\(2,9,1\);", engine.rendered[0])
    assert engine_problems(form, FakeEngine(down=True)) == []
    assert check(form, None) == [], "no engine: the names only"


def test_a_choice_s_answer_is_not_checked_as_maxima():
    form = from_rows(PLAN.replace("PART 1 BOX | algebraic", "PART 1 BOX | radio")
                     .replace("PART 1 ACCEPT | any equivalent form", "PART 1 ACCEPT | the right option")
                     .replace("PART 1 ANSWER | 2*a", "PART 1 ANSWER | the second option"), ASSISTANT)
    assert check(form, FakeEngine()) == []


def test_stack_s_emptyanswer_is_not_an_undrawn_name():
    form = from_rows(PLAN.replace("PART 1 ANSWER | 2*a", "PART 1 ANSWER | EMPTYANSWER"), ASSISTANT)
    assert name_problems(form) == []


def test_maxima_is_read_by_what_it_is_not_by_a_few_characters():
    # Round 4 of the bench, 2026-11-05 (B6, B89): an if and a set refused as "not a draw".
    assert draw_code('if qtype = 3 then "" else r1') == 'if qtype = 3 then "" else r1'
    assert draw_code("{a,b,c,d,e,f}") == "{a,b,c,d,e,f}"
    assert draw_code("s1a ∪ s1b'") is None, "a set in maths notation, not Maxima"


def test_maxima_s_settings_and_a_maxima_label_are_read_as_maxima():
    # Round 4 of the bench, 2026-11-05: `ev(A.B, simp)` (B67) and `Maxima: (m*g)/k` (B73).
    form = from_rows(PLAN.replace("PART 1 ANSWER | 2*a", "PART 1 ANSWER | ev(2*a, simp)"), ASSISTANT)
    assert name_problems(form) == []
    assert draw_code("Maxima: (m*g)/k") == "(m*g)/k"


def test_a_named_box_s_answer_is_checked_under_its_own_key():
    form = from_rows("GOAL | g\nPARAMETER a | integer 2..9\nPART 1 ASK | the point\nPART 1 BOX x | algebraic\n"
                     "PART 1 ANSWER x | a\nPART 1 BOX y | algebraic\nPART 1 ANSWER y | y0", who=ASSISTANT)
    found = dict(name_problems(form))
    assert "PART 1 ANSWER y" in found and "`y0`" in found["PART 1 ANSWER y"] and "PART 1 ANSWER x" not in found
