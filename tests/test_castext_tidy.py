"""
The tidy_castext code tool (agents/castext_tidy.py): the answer-box tags code
places in the question text, which question variables can be negative, and
the sign written in front of one of them (`x - {@a@}`, printing `x - -5`),
named before STACK renders anything. The cases are the two slips of the
Small steps bench (2026-11-02, Haiku) and the draws the bench's questions use.
"""

from types import SimpleNamespace

from agents.castext_tidy import (language_problems, names_that_can_be_negative, parenthesised_negatives, plain_markup, sign_problems, signs_inline, tidy_tags)
from agents.small_steps_format import input_tag_problems


# --- The three tags of an answer box ---------------------------------------------------------------

def test_a_missing_feedback_tag_goes_right_after_the_validation_tag():
    text, fixes = tidy_tags("<p>Find \\(x\\). [[input:ans1]] [[validation:ans1]]</p>", ["ans1"])

    assert text == "<p>Find \\(x\\). [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>"
    assert fixes == ["`[[feedback:prt_ans1]]` added after `[[validation:ans1]]` in the question text"]


def test_a_missing_validation_and_feedback_pair_follows_the_input_tag_and_the_check_passes():
    answers = [SimpleNamespace(name="ans1"), SimpleNamespace(name="ans2")]
    text, fixes = tidy_tags("<p>(a) [[input:ans1]]</p><p>(b) [[input:ans2]] [[validation:ans2]] "
                            "[[feedback:prt_ans2]]</p>", answers)

    assert "[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>" in text
    assert fixes == ["`[[validation:ans1]]` added after `[[input:ans1]]` in the question text",
                     "`[[feedback:prt_ans1]]` added after `[[validation:ans1]]` in the question text"]
    assert input_tag_problems(text, answers) == [], "the pipeline's own tag check reads the tidied text"


def test_no_tag_is_added_twice():
    complete = "[[input:ans1]] [[validation:ans1]] <br>[[ feedback:prt_ans1 ]]"
    assert tidy_tags(complete, ["ans1"]) == (complete, [])

    # The validation tag placed elsewhere stays where it is; the feedback tag follows it there.
    text, fixes = tidy_tags("[[validation:ans1]] then [[input:ans1]]", ["ans1"])
    assert text == "[[validation:ans1]] [[feedback:prt_ans1]] then [[input:ans1]]"
    assert text.count("[[validation:ans1]]") == 1
    assert len(fixes) == 1


def test_nothing_is_done_without_the_input_tag():
    text = "<p>Find it. [[validation:ans1]]</p>"
    assert tidy_tags(text, ["ans1"]) == (text, [])
    assert tidy_tags(text, ["ans10"]) == (text, []), "ans1's tags are not ans10's"


# --- Which question variables can be negative ------------------------------------------------------

def test_a_draw_with_a_negative_lower_end_can_be_negative():
    variables = ("a: rand_with_prohib(-5,5,[0]);\nb: rand(10)+1;\nc: rand([-3,-2,2,3]);\n"
                 "d: rand_with_step(-4, 4, 2);\ne: rand(19)-9;\nr: 2+rand(8);")
    assert names_that_can_be_negative(variables) == {"a", "c", "d", "e"}


def test_a_derived_difference_can_be_negative_and_a_shift_that_stays_positive_cannot():
    variables = ("a: rand(10)+1; b: rand(10)+1; c: a - b;\n"
                 "n: rand(5)+2; m: n - 1; k: 2*n - 3; sq: (a - b)^2;\n"
                 "big: a + 1 + rand(3); gap: big - a;")
    found = names_that_can_be_negative(variables)

    assert "c" in found
    assert not {"a", "b", "m", "k", "sq", "gap"} & found, "n-1, 2n-3, a square and a gap built above a stay positive"


def test_a_definition_it_cannot_follow_counts_by_its_minus_sign_or_a_negative_name():
    variables = ('p: rand(5)-2; /* p can be -2 */\n'
                 'q: if p=0 then [-2,-1,1,2][rand(4)+1] else rand(5)-2;\n'
                 'f: p*x^2 + 1;\n'
                 'g: x^2 + 1;\n'
                 's: "a - b";\n'
                 'w: mod(rand(10)+3, 11) - 5;')
    found = names_that_can_be_negative(variables)

    assert {"p", "q", "f", "w"} <= found
    assert not {"g", "s"} & found, "no minus and no negative name; a minus in a string or comment doesn't count"


def test_pairs_drawn_together_and_text_built_to_print_a_sign_are_read_as_on_the_bench():
    # From the bench (2026-11-02): a pair of negative roots drawn together, shown through their opposites,
    # and a value turned into text with its own parentheses. Neither `x+{@pa@}` nor `{@t1s@}` is a slip.
    variables = ("caso: rand(3);\n[a,b]: [[-1,-2],[-1,-3],[-2,-3]][caso+1];\n"
                 "[A,B]: [[1,2],[2,-1]][rand(2)+1];\npa: -a;\n"
                 't1: rand_with_prohib(-9,9,[0]);\nt1s: if t1<0 then sconcat("(",string(t1),")") else string(t1);')
    found = names_that_can_be_negative(variables)

    assert {"a", "b", "B", "t1"} <= found
    assert not {"caso", "A", "pa", "t1s"} & found


# --- A sign in front of a variable that can be negative --------------------------------------------

def test_a_sign_in_front_of_a_variable_that_can_be_negative_is_named_with_the_fix():
    problems = sign_problems("<p>Solve \\(x - {@a@} = 0\\) and \\(y = 2x^2 + {@b@}x\\).</p>",
                             {"a", "b"}, "the question text")

    assert len(problems) == 2
    assert problems[0].startswith("In the question text, `x - {@a@}`: `a` can be negative")
    assert "`p | x - a, shown with its sign right`" in problems[0]
    assert "`y = 2x^2 + {@b@}x`: `b` can be negative" in problems[1]
    assert "`p | 2x^2 + bx, shown with its sign right`" in problems[1], "what an `=` leaves aside isn't asked for"


def test_a_simple_sign_before_a_variable_that_can_be_negative_is_shown_by_a_variable_code_defines():
    """GLM-5.3 Flash, 2026-11-03 (B14): the variable asked for came back with its sign flipped, three rounds."""
    variables = "a: rand_with_prohib(-9, 9, [0]);\nk: 3;\nb: rand(5)+1;"
    text, made = signs_inline("<p>\\(\\lvert x - {@a@} \\rvert = {@b@}\\), \\(3 + {@a@}\\), \\(k - {@a@}\\), "
                              "\\(2x - {@a@}\\), \\(x + {@b@}\\), \\(4 + {@b@}\\)</p>", {"a"}, variables)

    assert text == ("<p>\\(\\lvert {@show_x_minus_a@} \\rvert = {@b@}\\), \\({@show_3_plus_a@}\\), \\(k - {@a@}\\), "
                    "\\(2x - {@a@}\\), \\({@show_x_plus_b@}\\), \\(4 + {@b@}\\)</p>"), \
        "k is a question variable, 2x isn't one term; after a letter either way, after a number only if negative"
    assert made == {"show_x_minus_a": "x-a", "show_3_plus_a": "3+a", "show_x_plus_b": "x+b"}
    assert signs_inline("\\(x - {@a@}\\)", {"a"}, "simp: false;\na: rand(3)-1;") == ("\\(x - {@a@}\\)", {}), \
        "with simp: false STACK would print x-(-1)"


def test_no_sign_an_unsigned_name_a_hash_injection_or_a_case_block_is_left_alone():
    signed = {"a"}
    assert sign_problems("<p>\\({@a@}\\) is the value.</p>", signed, "the question text") == []
    assert sign_problems("\\(x + {@p@}\\)", signed, "the question text") == [], "p can't be negative"
    assert sign_problems("\\(x - {#a#}\\)", signed, "the question text") == []
    assert sign_problems('[[if test="apos"]]\\(x - {@a@}\\)[[else]]\\(x + {@na@}\\)[[/if]]',
                         signed, "the question text") == []
    assert sign_problems("\\(y =-{@a@}\\)", signed, "the worked solution")[0].startswith(
        "In the worked solution, `y =-{@a@}`")



def test_comparisons_inside_maths_are_written_for_mathjax():
    """B9 on the bench (2026-11-02): a comparison in maths read by the browser as the start of an HTML tag."""
    from agents.castext_tidy import math_comparisons
    text, fixes = math_comparisons(r"<p>Take \(-\pi < \theta \le \pi\) and \[a>=b\]; <b>bold</b> stays.</p>")
    assert text == r"<p>Take \(-\pi \lt  \theta \le \pi\) and \[a\ge b\]; <b>bold</b> stays.</p>"
    assert fixes == ["`<` or `>` inside maths written for MathJax (2 spans)"]
    assert math_comparisons("<p>no maths <em>here</em></p>") == ("<p>no maths <em>here</em></p>", [])


def test_a_sign_before_a_fraction_with_a_signed_numerator_goes_back():
    """Bench B40 (2026-11-02): a plus sign before a fraction whose numerator is a negative variable."""
    from agents.castext_tidy import sign_problems
    problems = sign_problems(r"<p>\(f(x)=x^2 + \frac{{@a@}}{x}\)</p>", {"a"}, "the worked solution")
    assert len(problems) == 1 and "`a` can be negative" in problems[0]
    assert sign_problems(r"<p>\(f(x)=\frac{{@a@}}{x}\)</p>", {"a"}, "the worked solution") == []


def test_markup_a_student_would_see_as_written_is_mended_outside_the_injections():
    """GLM-5.3 Flash, 2026-11-03: B19 showed `@q_disp@` in the integral's limit; B18 had `**radians**`."""
    text, fixes = plain_markup("\\int_{ {@p@} }^{\\,@q@} in **radians**, {@a**2@}, e@mail@x, {#b#}")

    assert text == "\\int_{ {@p@} }^{\\,{@q@}} in <b>radians</b>, {@a**2@}, e@mail@x, {#b#}"
    assert len(fixes) == 2


def test_a_text_in_another_script_than_the_question_goes_back():
    """GLM-5.3 Flash, 2026-11-03 (B18): the feedback on part (b) came in Chinese, the question in English."""
    assert language_problems("<p>\u4f60\u7684 {@ans1@}</p>", "<p>Find the angle.</p>", "The feedback wrong") == [
        "The feedback wrong is written in Chinese, Japanese or Korean script, but the question isn't: "
        "write it in the question's language."]
    assert language_problems("<p>Il tuo valore \\(\\alpha\\)</p>", "<p>Trova</p>", "x") == []


def test_a_value_that_can_be_negative_after_a_times_sign_or_a_bracket_goes_in_parentheses():
    """GLM-5.3 Flash loops, 2026-11-03: `m·-4` (B22), `-27 - -5/3` (B17, B19), each a round on the display check."""
    text, fixes = parenthesised_negatives(
        "\\(m \\cdot {@x0@} + q\\), \\(F(3) - {@Fp@}\\), \\({@Fq@} - {@Fp@}\\), \\(2 \\cdot {@n@}\\), "
        '[[if test="pos"]]\\(F(3) - {@Fp@}\\)[[/if]]', {"x0", "Fp"})
    assert text == ("\\(m \\cdot \\left({@x0@}\\right) + q\\), \\(F(3) - \\left({@Fp@}\\right)\\), "
                    "\\({@Fq@} - \\left({@Fp@}\\right)\\), \\(2 \\cdot {@n@}\\), "
                    '[[if test="pos"]]\\(F(3) - {@Fp@}\\)[[/if]]'), "n can't be negative; a case block is the author's"
    assert fixes == ["3 values that can be negative put in parentheses (`m \\cdot (-4)`)"]



def test_a_backslash_before_an_injection_is_removed():
    """GLM-5.3 Flash, 2026-11-03 (B30): `e^{\\{@a@}x}` printed `e^{\\{3}x}`, a stray brace, on the engine."""
    text, fixes = plain_markup("\\(e^{\\{@a@}x}\\) and \\(\\{1, 2\\}\\)")
    assert text == "\\(e^{{@a@}x}\\) and \\(\\{1, 2\\}\\)" and fixes


def test_an_injection_with_an_at_typed_twice_is_mended():
    r"""GLM-5.3 Flash, 2026-11-03 (B31): `\approx @{@ta1r@}` failed the render twice."""
    text, _ = plain_markup(r"\(\approx @{@ta1r@}\) and {@{ta2@}")
    assert text == r"\(\approx {@ta1r@}\) and {@ta2@}"


def test_a_latex_groups_brace_taken_for_the_values_gets_the_value_its_own():
    r"""The varied set, 2026-11-03 night (B78): `\frac{@f5a@ + {@m@}}{6}` printed as typed."""
    from agents.castext_tidy import plain_markup
    text, fixes = plain_markup(r"\[ \frac{@f5a@ + {@m@}}{6} \] and {@a@} stays")
    assert text == r"\[ \frac{{@f5a@} + {@m@}}{6} \] and {@a@} stays"
    assert fixes == ["a LaTeX group's brace taken for the value's: `{@a@ ...` written `{{@a@} ...`"]


def test_a_tag_right_after_a_bracket_gets_a_space():
    r"""`\[[[input:ans1]]\]`: STACK prints the tag as text and the box is gone, with no error (STACK #1965)."""
    from agents.castext_tidy import SWALLOWED_TAG
    fixed, fixes = plain_markup(r"<p>\[[[input:ans1]]\] and [[[validation:ans1]]]</p>")
    assert fixed == r"<p>\[ [[input:ans1]]\] and [ [[validation:ans1]]]</p>"
    assert len(fixes) == 1
    assert plain_markup(fixed) == (fixed, [])
    for fine in ("[[input:ans1]] [[validation:ans1]]", "<![CDATA[[[if test='true']]x[[/if]]]]>", "{@[[[1,2]]]@}"):
        assert plain_markup(fine) == (fine, []) and not SWALLOWED_TAG.search(fine)


def test_a_choice_with_no_else_never_prints_false():
    """STACK shows "false" or "als" when no branch of an [[if]]..[[elif]] holds (a feedback of 2026-12-29 ended with it)."""
    one = '[[if test="a"]]A[[elif test="b"]]B[[/if]]'
    text, fixes = plain_markup(f"<p>{one} x</p>")
    assert text == '<p>[[if test="a"]]A[[elif test="b"]]B[[else]][[/if]] x</p>' and "else" in fixes[0]
    nested = f'[[if test="c"]]{one}[[elif test="d"]]D[[else]]E[[/if]]'
    assert plain_markup(nested)[0].count("[[else]]") == 2
    for fine in ('[[if test="a"]]A[[/if]]', '[[if test="a"]]A[[elif test="b"]]B[[else]]C[[/if]]', "no tags", "[[/if]]"):
        assert plain_markup(fine) == (fine, [])


def test_maths_between_dollars_goes_in_stacks_own_brackets_and_money_stays():
    r"""`$h(t)=-{@a@}t^2$` breaks in pieces round the value (a set written by Haiku, 2026-12-29)."""
    from agents.castext_tidy import dollar_maths, math_comparisons
    text, fixes = math_comparisons("<p>A ball: $h(t)=-{@a@}t^2+{@b@}t$ with $t<3$.</p>$$x^2$$ $\\(5\\)$")
    assert text == r"<p>A ball: \(h(t)=-{@a@}t^2+{@b@}t\) with \(t\lt 3\).</p>\[x^2\] \(5\)"
    assert len(fixes) == 2
    assert math_comparisons(text) == (text, [])
    for fine in ("a pen is $5 and a book $7", "$5-$7", r"\(\$5\) and \(\$7\)", "<p>$5</p><p>7$</p>",
                 "[[jsxgraph]]var a = `$x$`;[[/jsxgraph]]", ""):
        assert dollar_maths(fine) == (fine, []), fine


def test_a_percentage_inside_the_maths_is_written_so_latex_shows_it():
    """2026-12-30, a blind tester: "Work out {p}% of {a}." read "Work out 30 of 160."."""
    from agents.castext_tidy import math_comparisons, percents_in_maths
    assert percents_in_maths(r"\({@p@}% of 20\) and 5%")[0] == r"\({@p@}\% of 20\) and 5%"
    assert math_comparisons(r"\(20%\)")[0] == r"\(20\%\)"
    for fine in (r"\({@%pi@}\)", r"\(20\%\)", "20% of 5", "\\[ x^{2}% a comment\n\\]"):
        assert percents_in_maths(fine) == (fine, []), fine


def test_a_plot_is_taken_out_of_the_maths_signs():
    from agents.castext_tidy import plots_out_of_maths
    plot = "{@plot([x^2,[discrete,[[1,2]]]],[x,-6,6])@}"
    assert plots_out_of_maths(f"<p>\\({plot}\\)</p>")[0] == f"<p>{plot}</p>"
    assert plots_out_of_maths(f"\\[ {plot} \\]") == (plot, ["took a plot out of the maths signs"])
    kept = f"<p>{plot} \\({{@a@}}\\)</p>"
    assert plots_out_of_maths(kept) == (kept, [])


def test_a_power_of_a_value_that_can_be_negative_is_left_to_the_engine():
    r"""`{@a@}^2` with a = -2 is read as -4; {@ev(a^2,simp=false)@} prints (-2)^2, and 3^2 for 3 (on the engine, 2026-12-30)."""
    text, fixes = parenthesised_negatives(r"\({@a@}^2 + {@a@}^{3} + {@b@}^2 + {@a@}^n + {@a@}^12\)", {"a"})
    assert text == r"\({@ev(a^2,simp=false)@} + {@ev(a^3,simp=false)@} + {@b@}^2 + {@a@}^n + {@a@}^12\)"
    assert fixes == ["2 powers of a value that can be negative left to the engine (`(-2)^2`)"]


def test_two_languages_are_written_as_stacks_own_blocks():
    """T47, 2026-12-30: a question made bilingual with Moodle's spans could only be seen in English."""
    from agents.castext_tidy import language_blocks
    both = '<p><span lang="fr" class="multilang">Résolvez \\(x\\).</span> <span class="multilang" lang="en">Solve \\(x\\).</span></p>'
    text, fixes = language_blocks(both)
    assert text == "<p>[[lang code='fr,other']]Résolvez \\(x\\).[[/lang]][[lang code='en']]Solve \\(x\\).[[/lang]]</p>" and fixes
    for kept in ('<span lang="fr">mot</span> <span lang="en">word</span>', '<span class="multilang" lang="fr">seul</span>', text):
        assert language_blocks(kept) == (kept, []), kept


def test_right_or_wrong_is_said_in_every_language_of_the_question():
    from agents.castext_tidy import standard_words_in_every_language
    own = '<prtcorrect format="html"><text>[[lang code="fr"]]Oui[[/lang]]</text></prtcorrect>'
    stock = '<prtincorrect format="html">\n<text><![CDATA[<p>Incorrect answer.</p>]]></text>\n</prtincorrect>'
    xml = f'<question type="stack"><questiontext><text>[[lang code="en,other"]]a[[/lang]]</text></questiontext>{own}{stock}</question>'
    now, fixes = standard_words_in_every_language(xml)
    assert own in now and "Incorrect answer." not in now and fixes
    assert 'key="defaultprtincorrectfeedback"' in now and 'key="defaultprtpartiallycorrectfeedback"' in now
    assert standard_words_in_every_language(now) == (now, [])
    assert standard_words_in_every_language("<question></question>") == ("<question></question>", [])


def test_an_answer_box_is_taken_out_of_the_maths_signs():
    """T08, 2026-12-30: students read "Vertex \\\\(V = " and "\\\\)" around the box."""
    from agents.castext_tidy import boxes_out_of_maths
    assert boxes_out_of_maths(r"<p>Vertex \(V = [[input:ans1]] \) [[validation:ans1]]</p>")[0] == r"<p>Vertex \(V =\) [[input:ans1]] [[validation:ans1]]</p>"
    assert boxes_out_of_maths(r"\(x=[[input:ans1]]\text{ or }x=[[input:ans2]]\)")[0] == r"\(x=\) [[input:ans1]] \(\text{ or }x=\) [[input:ans2]]"
    for fine in (r"\(x\) [[input:ans1]] and \(y\) [[input:ans2]]", r"\(\left([[input:ans1]]\right)\)"):
        assert boxes_out_of_maths(fine) == (fine, [])


def test_a_set_keeps_its_braces():
    """T08, 2026-12-31: "as a set, for example" was followed by 1, 2, and "enter the empty set" by nothing."""
    from agents.castext_tidy import sets_with_braces
    assert sets_with_braces(r"such as \({1, 2}\), or \({}\)")[0] == r"such as \(\{1, 2\}\), or \(\{\}\)"
    assert sets_with_braces(r"\({ {@r1@}, {@r2@} }\)")[0] == r"\(\{ {@r1@}, {@r2@} \}\)" and sets_with_braces(r"\({ {@r@} }\)")[0] == r"\(\{ {@r@} \}\)"
    for fine in (r"\({@p@}\)", r"\({x}\)", r"\({@a@}+{@b@}\)", r"\(\{1,2\}\)", r"\(x_{1,2}\)", r"\({#a#}\)", r"\({\bf x}\)"):
        assert sets_with_braces(fine) == (fine, [])


def test_what_only_says_correct_again_goes_from_the_branch_that_ends_the_tree():
    """T08, 2026-12-31: "Correct.", "The x-coordinate is correct.", "Both coordinates are correct.", for one right answer."""
    from agents.castext_tidy import nothing_but_correct
    from agents.fields_tidy import tidy_fields
    assert nothing_but_correct("<p>Both coordinates are correct.</p>")[0] == ""
    for fine in ("<p>The side is correct. Now find the area.</p>", "<p>The value \\(x=2\\) is correct.</p>", "The mean is 3."):
        assert nothing_but_correct(fine) == (fine, [])
    text = ("QUESTIONTEXT:\n<p>Find. [[input:ans1]] [[validation:ans1]] [[feedback:prt1]]</p>\n\nPRT prt1:\nNODE 0:\nTANS: ta1\nTRUENEXT: 1\nTRUESCORE: 1\n"
            "TRUEFEEDBACK: <p>The x-coordinate is correct.</p>\nFALSESCORE: 0\nNODE 1:\nTANS: ta2\nTRUESCORE: 1\nTRUEFEEDBACK: <p>Both coordinates are correct.</p>\nFALSESCORE: 0.5\n")
    tidied = tidy_fields(text, ["tidy_castext"])[0]
    assert "The x-coordinate is correct." in tidied and "Both coordinates" not in tidied


def test_correct_is_said_once():
    from agents.castext_tidy import correct_said_once
    assert correct_said_once("<p>Correct. The vertex is at (-3, 0).</p>")[0] == "<p>The vertex is at (-3, 0).</p>"
    assert correct_said_once("Correct.")[0] == "" and correct_said_once("<p>Corretto!</p>")[0] == ""
    for fine in ("Correct for the first part, not for the second.", "The sign is correct."):
        assert correct_said_once(fine) == (fine, [])


def test_a_drawing_starts_in_the_place_stack_gives_it():
    """T50, 2026-12-30: `initBoard(box, ...)` drew nothing, and every check passed."""
    from agents.castext_tidy import drawings_that_start
    said, fixes = drawings_that_start('[[jsxgraph width="520" height="420px"]]var b = JXG.JSXGraph.initBoard(box, {axis: true});[[/jsxgraph]]')
    assert said == '[[jsxgraph width="520px" height="420px"]]var b = JXG.JSXGraph.initBoard(divid, {axis: true});[[/jsxgraph]]' and len(fixes) == 2
    for fine in ("[[jsxgraph]]JXG.JSXGraph.initBoard(divid,{});[[/jsxgraph]]", "[[jsxgraph]]JXG.JSXGraph.initBoard('jxgbox',{});[[/jsxgraph]]",
                 "[[jsxgraph]]var where = divid; JXG.JSXGraph.initBoard(where,{});[[/jsxgraph]]", "initBoard(box) in the text"):
        assert drawings_that_start(fine) == (fine, [])


def test_an_answer_box_in_a_fraction_is_drawn_by_the_page():
    """T41, 2026-12-31: the student read \\frac{\\;\\text{ and } around the box."""
    from agents.castext_tidy import box_left_in_maths, boxes_out_of_maths
    now = boxes_out_of_maths(r"\(\frac{{@a@}}{{@b@}} = \frac{\;\text{[[input:ans1]]}\;}{ {@n@} }\).")[0]
    assert now.startswith(r"\(\frac{{@a@}}{{@b@}} =\) <span") and not box_left_in_maths(now)
    held = r"\(\left([[input:ans1]]\right)\)"
    assert boxes_out_of_maths(held) == (held, []) and len(box_left_in_maths(held)) == 1, "told to the author"
    now = boxes_out_of_maths(r"<p>\(x=\frac{\;\text{[[input:ans1]]}\;}{ {@n@} }\)</p>")[0]
    assert now.startswith(r"<p>\(x=\) <span") and ">[[input:ans1]]</span>" in now and r">\({@n@}\)</span></span></p>" in now and not box_left_in_maths(now)
    fine = r"\(\frac{1}{2}\) [[input:ans1]]"
    assert boxes_out_of_maths(fine) == (fine, []) and box_left_in_maths(fine) == []
