"""agents/display_check.py: what the student reads, on every variant the build checks (2026-10-22)."""

from agents.display_check import display_problems, text_problems


def test_a_sign_written_twice_is_found_across_the_maths_delimiters():
    # `x - {@a@}` with a = -3 renders as `x - \(-3\)`.
    assert text_problems(r"<p>Solve \(x\) - \(-3\) = 0</p>") == ["a sign written twice: `Solve x - -3 = 0`"]
    assert text_problems(r"<p>\(2 + {-1}\)</p>") == ["a sign written twice: `2 + -1`"]


def test_a_bare_negative_factor_is_found():
    assert text_problems(r"\(3\cdot -2\)") == ["a bare negative factor: `3· -2`"]
    assert text_problems("3 × -2") == ["a bare negative factor: `3 · -2`"]


def test_what_reads_well_is_left_alone():
    for fine in (
        r"\(x - \left(-3\right)\)",                         # a parenthesised negative
        r"\(x^{-2} - 3\)", r"\(e^{-x}\)",                   # negative exponents
        r"\(\begin{pmatrix} -1 & -2 \\ -3 & -4 \end{pmatrix}\)",  # matrix rows
        r"\[\begin{array}{c} a \\[2pt] b \end{array}\]",    # an array's line break is no delimiter
        "<!-- a comment -- here --><p>Fine.</p>",
        # A raw `<` in the maths is no tag (bank sweep 2026-10-22: 10 false alarms).
        r"<p>\(f(x)=\begin{cases} 1 & x\ge 0 \\ -1 & x<0 \end{cases}\)</p><p>\(0\)</p>",
    ):
        assert text_problems(fine) == [], fine


def test_a_delimiter_left_open_or_closed_twice_is_found():
    assert text_problems(r"<p>\(x+1\)\)</p>") == [r"a maths delimiter `\)` left open or closed twice"]
    assert text_problems(r"<p>\(x+1</p>") == [r"a maths delimiter `\(` left open or closed twice"]


class _FakeClient:
    """Renders seed N with `-N` in place of the variable, so only some variants go wrong."""

    def __init__(self):
        self.rendered = []

    def render(self, xml):
        seed = xml.split("<deployedseed>")[1].split("</deployedseed>")[0]
        self.rendered.append(seed)
        value = "-2" if seed == "2" else "2"
        return {"questionrender": rf"<p>\(x\) - \({value}\)</p>", "questionsamplesolutiontext": ""}, None


def test_every_variant_is_rendered_and_the_first_bad_one_is_named():
    client = _FakeClient()
    xml = "<question type=\"stack\">" + "".join(f"<deployedseed>{s}</deployedseed>" for s in (1, 2, 3)) + "</question>"
    already = {"questionrender": r"<p>\(x\) - \(2\)</p>", "questionsamplesolutiontext": ""}

    problems = display_problems(xml, client, ["1", "2", "3"], already, "1")

    assert sorted(client.rendered) == ["2", "3"]  # seed 1's render is reused
    assert problems[0] == "Variant 2, question text: a sign written twice: `x - -2`."
    assert problems[-1].startswith("Write the calculation inside the braces")


def test_nothing_to_say_when_every_variant_reads_well():
    client = _FakeClient()
    xml = "<question type=\"stack\"><deployedseed>1</deployedseed></question>"
    assert display_problems(xml, client, ["1"]) == []


def test_what_a_student_would_read_as_typed_is_found():
    """GLM-5.3 Flash, 2026-11-03: questions that passed every check showed these (B19, B9, B18, B7)."""
    assert text_problems(r"<p>\(\int_{-2}^{\,@q_disp@} f\)</p>") == [r"a value that never printed: `\int_-2^ @q_disp@ f`"]
    assert text_problems("<p>so theta = %pi - theta0</p>") == ["Maxima as typed: `so theta = %pi - theta0`"]
    assert text_problems("<p>Per scrivere \\(\\pi\\), digita %pi .</p>") == [], "an instruction on typing (bank, U07.01)"
    assert text_problems("<p>is entered as <code>(6/5)*exp(%i*%pi/7)</code>.</p>") == [], \
        "typed on purpose in <code> (STACK's Complex_cube_roots, issue #74)"
    assert text_problems(r"<p>(recall, the expression \(e^{ax}\) is entered as %e^(a*x) in STACK).</p>") == [], \
        "how to type it, said in words (a community bank, 2026-11-27, issue #74)"
    assert text_problems("<p>Type your answer. So theta = %pi - theta0</p>")[0].startswith("Maxima as typed"), \
        "a hint well before the maths does not excuse it"
    assert text_problems("<p>Give the angle in radians (type %pi for 180°, 2*%pi for 360° and so on).</p>") == [], \
        "the hint earlier in the same sentence (a community bank's Direct-proof, 2026-11-28, issue #74)"
    assert text_problems("<p>in **radians**</p>") == ["Markdown as typed: `in **radians**`"]
    assert text_problems(r"<p>\(\frac{-12}{-3}\), e-mail@host, 50% off, \(x^{2}\)</p>") == []


def test_a_solution_in_another_script_than_the_question_is_found_with_its_own_advice():
    class Client:
        def render(self, xml):
            return {"questionrender": "<p>Find the angle.</p>", "questionsamplesolutiontext": "<p>\u4f60\u7684</p>"}, None

    xml = "<question type=\"stack\"><deployedseed>1</deployedseed></question>"
    assert display_problems(xml, Client(), ["1"]) == [
        "Variant 1, worked solution: written in another script than the question.",
        "Write it in the question's language."]


def test_latex_that_lost_its_backslash_in_the_maths_is_found():
    """GLM-5.3 Flash, 2026-11-03 (B24): sconcat(deg, "^{\\\\circ}") shown with {@...@} printed `30^{circ}`."""
    assert text_problems(r"<p>\(\alpha = {30^{circ}}\)</p>")[0].startswith("LaTeX that lost its backslash: `circ`")
    assert text_problems(r"<p>\(30^{\circ}\), the circle, \(x^{2}\)</p>") == []


def test_every_feedback_branch_the_tests_reach_is_read_too_and_goes_to_its_slot():
    """STACK's own review list (upstream issue 1925): "every reachable feedback branch"; 2026-11-03 night."""
    from agents.small_steps import _owner
    from agents.stack_api_client import branch_feedback
    xml = ("<question><qtest><testcase>2</testcase><description>The mistake m1_1: forgot it</description></qtest>"
           "<deployedseed>1</deployedseed><deployedseed>2</deployedseed></question>")
    test_data = {"results": {"2": {"outcomes": {"2": {"outcomes": {
        "prt_ans1": {"feedback": r"<p>You wrote \(x\) - \(-2\).</p>"}, "prt_ans2": {"feedback": ""}}}}}}}
    feedback = branch_feedback(test_data, xml)
    assert feedback == {"2": [("the feedback m1_1 of prt_ans1", r"<p>You wrote \(x\) - \(-2\).</p>")]}

    class Fine(_FakeClient):
        def render(self, xml):
            return {"questionrender": "<p>Fine.</p>", "questionsamplesolutiontext": ""}, None
    problems = display_problems(xml, Fine(), ["1", "2"], feedback=feedback)
    assert problems[0].startswith("Variant 2, the feedback m1_1 of prt_ans1: a sign written twice: `You wrote x - -2")
    assert _owner(problems[0]) == ("writer", "feedback ans1")


class _BoxesClient(_FakeClient):
    """Renders seed 2 with its second box left out, as an `[[if]]` false on that variant does."""

    def render(self, xml):
        seed = xml.split("<deployedseed>")[1].split("</deployedseed>")[0]
        second = "" if seed == "2" else '<div style="display:none;" id="stack-reveal-1">[[input:ans2]]</div>'
        return {"questionrender": f"<p>Roots?</p>[[input:ans1]]{second}", "questionsamplesolutiontext": ""}, None


def test_an_answer_box_missing_from_a_variant_is_found_and_goes_to_the_text_author():
    """B6, 2026-11-04: its second part inside an `[[if]]` false on every variant passed every check."""
    from agents.small_steps import _owner, _with_advice
    xml = ("<question><input><name>ans1</name></input><input>\n<name>ans2</name></input>"
           "<deployedseed>1</deployedseed><deployedseed>2</deployedseed></question>")
    problems = display_problems(xml, _BoxesClient(), ["1", "2"])

    assert problems[0] == "Variant 2, question text: an answer box not on the page: ans2, so the student can't answer it."
    assert problems[1].startswith("Put every answer box where it shows on every variant")
    assert _owner(_with_advice(problems)[0]) == ("writer", "text")


def test_a_box_a_reveal_hides_is_on_the_page():
    xml = ("<question><input><name>ans1</name></input><input><name>ans2</name></input>"
           "<deployedseed>1</deployedseed><deployedseed>3</deployedseed></question>")
    assert display_problems(xml, _BoxesClient(), ["1", "3"]) == []


# --- 2026-11-24, from Ben Davies's render sweep ----------------------------------------------------------------

def test_a_coefficient_zero_or_one_printed_before_a_letter_is_flagged_in_the_maths_only():
    from agents.display_check import text_problems
    for shown in (r"\(1 v_1 + 2 v_2\)", r"\(x^2 -1x + 3\)", r"\((-1) e_2\)", r"\(2y + 0x\)", r"\(1\cdot x\)"):
        assert any(p.startswith("a coefficient 0 or ±1 printed") for p in text_problems(shown)), shown
    for fine in (r"\(x_1 v + 10x\)", r"\(e^{-1}x\)", r"\(\frac{1}{2}x\)", r"\(0 < x < 1\)",
                 r"\(\begin{pmatrix}1 & 0\\0 & 1\end{pmatrix}\)", "<p>Take 1 apple.</p>"):
        assert not any(p.startswith("a coefficient") for p in text_problems(fine)), fine


def test_a_line_break_straight_before_a_value_is_flagged_from_the_source():
    from agents.display_check import display_problems

    class NoRender:
        def render(self, xml):
            return None, "not needed"
    xml = r"<questiontext><text>\(\begin{pmatrix}{@a@}\\{@b@}\end{pmatrix}\)</text></questiontext>"
    assert any("a line break straight before a value" in line for line in display_problems(xml, NoRender(), ["1"]))
    assert display_problems(xml.replace(r"\\{@b", r"\\ {@b"), NoRender(), ["1"]) == []


def test_a_clumsy_but_right_display_is_told_and_a_broken_one_still_blocks():
    """2026-11-26 (Michele: it "dovrebbe risultare come passata, ma con un messaggio allo user"): a coefficient
    1 printed or `x - -3` is a warning; a value that never printed still fails the round, the clumsy line with it."""
    from agents.display_check import split_display_problems
    clumsy = "Variant 3, question text: a coefficient 0 or ±1 printed: `1x^2`."
    broken = "Variant 2, question text: a value that never printed: `{@a@}`."
    advice = "Write the calculation inside the braces."
    assert split_display_problems([clumsy, advice]) == ([], [clumsy, advice])
    assert split_display_problems([broken, clumsy, advice]) == ([broken, clumsy, advice], [])
    assert split_display_problems([]) == ([], [])


def test_markdown_in_a_markdown_field_is_not_markdown_as_typed():
    # HELM's questions (2026-12-01): questiontext format="markdown" shows `**30.1 E1 Rounding**` as typed in
    # /render, but Moodle makes it bold; four of five failed for it. An HTML field still fails.
    class Client:
        def render(self, xml):
            return {"questionrender": "<p>**30.1 E1 Rounding** Round each number.</p>",
                    "questionsamplesolutiontext": "<p>in **radians**</p>"}, None

    markdown_text = ('<question type="stack"><questiontext format="markdown"><text>**30.1**</text></questiontext>'
                     '<generalfeedback format="html"><text></text></generalfeedback></question>')
    problems = display_problems(markdown_text, Client(), ["1"])
    assert not any("question text: Markdown as typed" in line for line in problems), problems
    assert any("worked solution: Markdown as typed" in line for line in problems), problems
    assert text_problems("<p>in **radians**</p>", markdown=True) == []


def test_a_root_the_engine_turned_into_a_power_is_told_not_blocked():
    """3*sqrt(8) showed as 3·2^{3/2} to a teacher who had asked for (6+3√8)/3 (blind test T17, 2026-12-29)."""
    from agents.display_check import split_display_problems

    class Shows:
        def render(self, xml):
            return {"questionrender": r"<p>\(\frac{3\cdot 2^{\frac{3}{2}}+6}{3}\)</p>"}, None
    lines = display_problems("<text>a: 3*sqrt(8);</text>", Shows(), ["1"])
    assert "a root shown as a power: `2^{\\frac{3}{2}}`" in lines[0]
    blocking, told = split_display_problems(lines)
    assert blocking == [] and told == lines
    assert display_problems("<text>a: 2^(3/2);</text>", Shows(), ["1"]) == [], "a question on powers means them"


def test_a_fraction_is_not_read_as_one_line():
    r"""T05, 2026-12-29: `\frac{{2}x+1}{x}` was said to print a coefficient 1, "1x"."""
    assert text_problems(r"<p>\(\frac{{2}x+1}{x}\) and \(\frac{\frac{1}{2}+1}{y}\)</p>") == []
    assert any("coefficient" in p for p in text_problems(r"<p>\(\frac{1x+2}{3}\)</p>"))
    assert text_problems(r"<p>\(\frac12 y+\frac{3}{4\)</p>") is not None


def test_a_number_in_brackets_it_does_not_need():
    """T08, 2026-12-29: "y = x^2 + (-4)x + (9)" in a question's text."""
    from agents.display_check import _NEEDLESS_BRACKETS as needless
    assert needless.search("y = x^2 + (-4)x + 9") and needless.search("x^2+4x + (9)")
    for fine in ("3 + (-4)", "2 - (3)(4)", "x + (2)·y", "f(9)", "x^2 + (3)/(4)", "x - (2)^2"):
        assert not needless.search(fine), fine


def test_a_step_that_prints_its_value_twice_is_told_and_a_statement_is_not():
    """Careful on Sonnet 5.6, 2026-12-30: "m = f'(5) = -6 = -6", the substitution simplified as it was shown."""
    from agents.display_check import split_display_problems, text_problems
    twice = text_problems("<p>\\[m = f'(5) = {-6} = {-6}.\\]</p>")
    assert len(twice) == 1 and twice[0].startswith("the same value twice in a row: `= -6 = -6`")
    assert split_display_problems([f"Variant 1, worked solution: {twice[0]}."])[0] == []       # told, never blocking
    assert not text_problems("\\(0 = 0\\)") and not text_problems("\\(f(1) = 2\\cdot 3 = 6\\), \\(x = 6\\)")
    assert not text_problems("\\(6 = 6\\) and \\(a \\le b = b\\)")


def test_a_value_glued_to_what_follows_is_found():
    r"""`{@a@}^2` with a = -2 prints -2^2, which is -4; `{@k@}{@b@}y` prints 35y (Haiku, judged blind, 2026-12-30)."""
    def kinds(text):
        return [p.split(":")[0] for p in text_problems(text)]
    assert "a negative value raised to a power" in kinds(r"\(\frac{e^{{-2}x}}{{-2}^2}\)")
    assert "two values side by side" in kinds(r"\({3}x+{3}{5}y={97}\)")
    assert "a letter followed by a number" in kinds(r"\(f(x)=x{2}-1\)")


def test_maths_that_only_looks_glued_is_left_alone():
    """Each from a question of the banks, met on the sweep of 2026-12-30."""
    for fine in (r"\(\int_{-2}^{2}f(x)\,dx\)", r"\({\bf E}_{{1} {2}}({5})\)", r"\(\frac{3}{5}\)", r"\(\sqrt{2}\)", r"\(x^{2}{y}\)",
                 r"\(x_{2}\)", r"\(\left(-2\right)^{2}\)", r"\(e^{-2}\)", r"\(\binom{5}{3}\)", r"\({3}\cdot{5}\)"):
        assert not [p for p in text_problems(fine) if p.startswith(("a negative value", "two values", "a letter followed"))], fine
