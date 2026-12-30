"""Small steps' form (agents/question_form.py): what a small model writes, read and mended; most cases are slips seen in traces."""

import pytest

from agents import question_form as q
from tests.form_example import FORM


def _problems(form: str) -> str:
    with pytest.raises(q.FormProblem) as found:
        q.parse_form(form)
    return "\n".join(found.value.problems)


def test_a_form_reads_and_becomes_a_whole_question():
    form = q.parse_form(FORM)
    assert [v.name for v in form.values] == ["a", "b"] and "0" not in form.values[0].items
    fields = q.fields(form, [(["2", "3"], ""), (["-1", "4"], "")])
    for part in ("QUESTIONTEXT:", "QUESTIONVARIABLES:", "GENERALFEEDBACK:", "[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]",
                 "[2, 3]", "ta1: diff(fx, x);", "m1_1: a*x+b;", "QTEST 2:"):
        assert part in fields, part


@pytest.mark.parametrize("written, items", [
    ("non-zero integer -7..7", 14), ("a nonzero integer from -3 to 3", 6), ("non-zero integers between -3 and 3", 6),
    ("positive integer 1..4", 4), ("1..5", 5), ("-5..5 not 0", 10), ("-5..5 (not 0)", 10), ("one of 2, 3, 5", 3), ("one of -2..-1, 1..2", 4),
    ("10..100 integer", 91), ("90..99 %", 10), ("1..10 integer (µF)", 10), ("1e-6..9e-6 step 1e-6", 9), ("1000..10000", 901),
    ("0.1..0.5 step 0.1", 5), ("matrix 2x2 of 1..3", 3)])
def test_the_ways_a_value_is_written(written, items):
    assert len(q._value(f"a | {written}").items) == items


@pytest.mark.parametrize("written, read", [
    ("2x+1", "2*x+1"), ("(x+1)(x-2)", "(x+1)*(x-2)"), ("a ≠ 0", "a # 0"), ("a#b & c>0", "a#b and c>0"), ("det(A)", "determinant(A)"),
    ("a#b#c", "a # b and a # c and b # c"), ("λ + 1", "lam + 1"),
    ("matrix([[a,b],[c,d]])/2", "matrix([a,b],[c,d])/2"), ("matrix([a,b],[c,d])", "matrix([a,b],[c,d])"), ("(* note *) a", "a"), ("a in {1, 2}", "member(a, [1, 2])")])
def test_maxima_as_people_write_it_is_mended(written, read):
    assert q._maxima(written) == read


@pytest.mark.parametrize("written, read", [
    (r"\\({@a@}\\)", r"\({@a@}\)"), (r"\(@a@x+@b@\)", r"\({@a@}x+{@b@}\)"), (r"\(@ev(a*x,simp=false)@\)", r"\({@ev(a*x,simp=false)@}\)"),
    (r"\({@m}@\)", r"\({@m@}\)"), (r"an.\n(exact)", "an. (exact)"), (r"\(x \ne 0\)", r"\(x \ne 0\)"),
    ("[Insert an answer box below]", ""), (r"\({@a@}<p>", r"\({@a@}\)<p>")])
def test_a_text_s_slips_are_mended(written, read):
    assert q._castext(written) == read


@pytest.mark.parametrize("check, test", [("expanded", "Expanded"), ("lowest terms", "EqualComAss")])
def test_a_form_is_looked_at_only_once_the_value_is_right(check, test):
    """`expanded` named a test STACK doesn't have, and 1/3 "in lowest terms" got full marks for 3/4 (2026-12-29)."""
    from agents.prt_qtest_format import parse_prt_spec
    form = q.parse_form(f"TEXT:\n<p>Go. [[ans1]]</p>\nBOX ans1: algebraic\nANSWER: 3/4\nCHECK: {check}\nMISTAKE: 4/3 | 0 | <p>Upside down.</p>\n"
                        "NEARLY: 0.5 | <p>As asked.</p>\nOTHERWISE: <p>No.</p>\nSOLUTION: <p>\\({@ta1@}\\)</p>")
    lines, at = q._tree(form, form.boxes[0], numeric=True)
    first, mistake, last = parse_prt_spec("prt_ans1", "\n".join(lines[1:])).nodes
    assert (first.test, first.truenext, first.falsenext) == ("AlgEquiv", 2, 1) and at == {1: 1}
    assert (last.test, last.truescore, last.falsescore) == (test, "1", "0.5") and mistake.falsescore == "0"
    assert "EXPECT prt_ans1: NODE2-T" in q.fields(form, [([], "")], {"ans1"})


def test_surds_in_lowest_terms_keep_stack_s_own_test():
    """EqualComAss refuses 2*sqrt(2)/3 for the same number written by Maxima."""
    form = q.parse_form("TEXT:\n<p>Go. [[ans1]]</p>\nBOX ans1: algebraic\nANSWER: 2*sqrt(2)/3\nCHECK: lowest terms\nOTHERWISE: <p>No.</p>\nSOLUTION: <p>\\({@ta1@}\\)</p>")
    assert "TEST: LowestTerms" in "\n".join(q._tree(form, form.boxes[0], numeric=True)[0])


@pytest.mark.parametrize("check", [f"{name} {dict(number='2', variable='x', condition='ans1 > 0')[kind]}" if kind else name
                                   for name, (_test, kind) in q.CHECKS.items()])
def test_every_check_of_the_menu_is_a_question_stack_takes(check):
    from agents.author_fields import parse_author_fields
    from agents.question_assembler import assemble_xml
    form = q.parse_form(f"TEXT:\n<p>Go. [[ans1]]</p>\nBOX ans1: algebraic\nANSWER: x+1\nCHECK: {check}\nOTHERWISE: <p>No.</p>\nSOLUTION: <p>\\({{@ta1@}}\\)</p>")
    assert "<prt>" in assemble_xml(parse_author_fields(q.fields(form, [([], "")])), "Any")


def test_a_value_shown_as_a_matrix_stays_in_the_text():
    """Leaving out how to type a matrix dropped the matrix the question was about (2026-12-29)."""
    form = q.parse_form(r"""VALUES:
a | 1..5
TEXT:
<p>Find the inverse of \(A = {@matrix([a,1],[0,1])@}\), as matrix([a,b],[c,d]). [[ans1]]</p>
BOX ans1: matrix
ANSWER: invert(matrix([a,1],[0,1]))
OTHERWISE: <p>No.</p>
SOLUTION: <p>\({@ta1@}\)</p>""")
    assert "{@matrix([a,1],[0,1])@}" in form.text and "[c,d]" not in form.text


def test_boxes_the_text_left_out_go_to_their_parts():
    form = q.parse_form(r"""VALUES:
a | 1..5
TEXT:
<p>(a) What is \({@a@}+1\)?</p><p>(b) What is \({@a@}+2\)? <input name="x" /></p>
BOX ans1: numerical
ANSWER: a+1
OTHERWISE: <p>No.</p>
BOX ans2: numerical
ANSWER: a+2
OTHERWISE: <p>No.</p>
SOLUTION: <p>\({@a+1@}\), \({@a+2@}\)</p>""")
    first, second = form.text.split("(b)")
    assert "[[input:ans1]]" in first and "[[input:ans2]]" in second


def test_boxes_with_no_part_to_go_to_send_the_text_back():
    two = FORM.replace(" [[ans1]]", "") + "BOX ans2: algebraic\nANSWER: a\nOTHERWISE: <p>No.</p>\n"
    assert "TEXT: write [[ans1]] once" in _problems(two)


@pytest.mark.parametrize("change, said", [
    (("[[ans1]]", "[[ans1]] [[ans1]]"), "TEXT: write [[ans1]] once"),
    (("{@fx@}", "ax^2+bx"), "TEXT: the student never sees the values"),
    (("ANSWER: diff(fx, x)", "ANSWER: subst(x = c, diff(fx, x))"), "TEXT: the right answers depend on `c`"),
    (("ANSWER: diff(fx, x)", "ANSWER: 4*x+3"), "no ANSWER uses the VALUES"),
    (("a | -5..5 not 0", "kind | one of local maximum, local minimum"), "VALUES draws numbers only"),
    (("OTHERWISE: <p>Differentiate term by term.</p>\n", ""), "BOX ans1, OTHERWISE: missing"),
    (("fx | a*x^2+b*x", "fx | rand(5)*x"), "only VALUES says what is drawn"),
    (("a*x+b | 0", "a*x+b | 1"), "a mistake scores less than 1"),
])
def test_what_does_not_read_is_named_by_its_label(change, said):
    assert change[0] in FORM
    assert said in _problems(FORM.replace("b | 1..10\n", "b | 1..10\nc | 1..4\n").replace(*change))


def test_a_product_of_two_letters_is_a_product():
    """`2ax+b`, as people type it, was right on `ax`, a letter of its own: the question passed and marked the right answer wrong."""
    form = q.parse_form(FORM.replace("ANSWER: diff(fx, x)", "ANSWER: 2ax+b"))
    assert form.boxes[0].answer == "2*a*x+b"


def test_values_with_an_equals_sign_or_a_colon():
    form = q.parse_form(FORM.replace("a | -5..5 not 0\nb | 1..10", "a = 2, 3\nb: from 1 to 10").replace("fx | ", "fx = "))
    assert [len(v.items) for v in form.values] == [2, 10] and form.computed[0] == ("fx", "a*x^2+b*x")


def test_a_mistake_that_is_any_other_is_the_otherwise():
    form = q.parse_form(FORM.replace("OTHERWISE: <p>Differentiate term by term.</p>", "MISTAKE: any other | 0 | <p>Look again.</p>"))
    assert len(form.boxes[0].mistakes) == 1 and form.boxes[0].otherwise == "<p>Look again.</p>"


def test_a_limit_of_an_integral_gets_no_brackets():
    """`\\int_{@p@}^{@q@}` with p = -4 printed `\\int_\\left(-4\\right)^2`, which no browser draws (2026-12-29)."""
    text = r"\(\int_{@p@}^{@q@} x\,dx + {@p@}^2\)"
    assert q.mend_signs(text, {"p": "nn", "q": ".."}).startswith(r"\(\int_{@p@}^{@q@}")


def test_only_the_fields_replied_change():
    merged = q.merge(q.split(FORM), "BOX ans1:\nANSWER: 2*a*x+b")
    form = q.parse_form(merged)
    assert form.boxes[0].answer == "2*a*x+b" and form.boxes[0].mistakes and form.text


def test_a_solution_that_never_reaches_the_answer_is_said():
    form = q.parse_form(FORM)
    at = [look[0] for look in q.looks(form)].index("reaches")
    letters = "." * 30
    probe = q.Probe(2, {}, [(1, [], "x", ""), (2, [], "y", "")], {1: letters, 2: letters})
    assert "right answer to ans1" in q.unreached(form, probe)[0]
    there = letters[:at] + "1" + letters[at + 1:]
    assert q.unreached(form, q.Probe(2, {}, probe.rows, {1: there, 2: there})) == []
