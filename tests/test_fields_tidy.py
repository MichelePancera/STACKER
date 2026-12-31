"""
agents/fields_tidy.py: the code tools on the fields text the AI author writes, so ours mends and checks
what Small steps does (2026-11-03). The bank sweep of that day (155 questions) is the guard against
false alarms: on finished questions it reports nothing and mends only `<` in maths and comments.
"""

from agents.fields_tidy import tidy_fields

FIELDS = """QUESTIONTEXT:
<p>Find \\(x\\) with \\(x ≠ {@a@}\\) and \\(-\\pi < \\theta\\), in **radians**, up to \\(@b@\\).</p>
<p>[[input:ans1]] [[validation:ans1]]</p>

QUESTIONVARIABLES:
a: rand(5)+1;
b: if a == 2 then 3 else 4;
The value b depends on a.

GENERALFEEDBACK:
<p>So the answer is {@a@}.</p>

INPUT ans1:
TYPE: algebraic
TANS: a

PRT prt1:
FEEDBACKVARIABLES:
ok: is(ans1 ≠ a);
NODE 0:
TEST: AlgEquiv
SANS: ans1
TANS: a
TRUESCORE: 1
FALSEFEEDBACK: <p>Check **the sign**.</p>
"""


def test_the_tools_mend_each_block_of_the_fields_and_leave_the_rest():
    text, fixes, problems = tidy_fields(FIELDS, ["tidy_maxima", "tidy_castext"])

    assert problems == []
    assert "b: if a = 2 then 3 else 4;" in text and "/* The value b depends on a. */" in text
    assert "ok: is(ans1 # a);" in text
    assert "in <b>radians</b>, up to \\({@b@}\\)" in text and "-\\pi \\lt" in text and "< \\theta" not in text
    assert "FALSEFEEDBACK: <p>Check <b>the sign</b>.</p>" in text
    assert "[[input:ans1]] [[validation:ans1]]</p>" in text, "no tag is added: a PRT is named freely in ours"
    assert "INPUT ans1:\nTYPE: algebraic\nTANS: a" in text and "NODE 0:\nTEST: AlgEquiv" in text
    assert any(fix.startswith("QUESTIONVARIABLES: `==` became `=`") for fix in fixes)


def test_what_has_no_one_reading_comes_back_as_a_problem():
    prose = FIELDS.replace("b: if a == 2 then 3 else 4;", "b: 2*a the double;")
    chinese = prose.replace("<p>So the answer is {@a@}.</p>", "<p>所以 {@a@}</p>")
    _, _, problems = tidy_fields(chinese, ["tidy_maxima", "tidy_castext"])

    assert any("`b: 2*a the double` reads as prose" in p for p in problems)
    assert any(p.startswith("The worked solution is written in Chinese, Japanese or Korean script") for p in problems)


def test_a_hint_in_words_is_a_placeholder_and_one_in_symbols_stays():
    """The box opened with a sentence in it (tester T20, 2026-12-30)."""
    def tidied(hint):
        return tidy_fields(f"INPUT ans1:\nTYPE: numerical\nSYNTAXHINT: {hint}\nBOXSIZE: 15\n", ("tidy_castext",))[0]
    assert "SYNTAXHINT: Give your answer as a fraction.\nSYNTAXATTRIBUTE: 1\n" in tidied("Give your answer as a fraction.")
    for symbols in ("[?,?]", "x = ? or x = ?", "a*x+b", "matrix([1,2],[3,4])", ""):
        assert "SYNTAXATTRIBUTE" not in tidied(symbols), symbols
    twice = tidied("Scrivi la tua risposta")
    assert tidy_fields(twice, ("tidy_castext",))[0] == twice


def test_with_no_tool_on_nothing_changes():
    assert tidy_fields(FIELDS, []) == (FIELDS, [], [])
    text, _, _ = tidy_fields(FIELDS, ["tidy_castext"])
    assert "a == 2" in text, "tidy_maxima off: the Maxima as written"


def test_ours_gets_the_numcheck_block_its_grading_calls_and_a_question_defining_its_own_keeps_it():
    """Loop 15, 2026-11-03: `real_number_p` called as the sheet says, the block left out (agents/numcheck_block.py)."""
    calls = FIELDS.replace("ok: is(ans1 ≠ a);", "ok: real_number_p(ans1) and equal_p(ans1, a);")
    text, fixes, problems = tidy_fields(calls, ["tidy_maxima"])
    variables = text.split("QUESTIONVARIABLES:\n", 1)[1]
    assert variables.startswith("/* @forbidwords") and variables.index("equal_p(nc_x, nc_y) :=") < variables.index("a: rand(5)+1;")
    assert any("the numcheck block added" in fix for fix in fixes)
    own = calls.replace("a: rand(5)+1;", "real_number_p(t) := numberp(t);\nequal_p(s, t) := is(s = t);\na: rand(5)+1;")
    assert "nc_" not in tidy_fields(own, ["tidy_maxima"])[0]
    assert "nc_" not in tidy_fields(calls, ["tidy_castext"])[0], "the block comes with tidy_maxima only"


def test_random_numbers_are_worked_out_when_simplification_is_off():
    """`[2,3,5][rand(3)+1]` stopped a question whose repair had switched simplification off, three tries long (T17, 2026-12-30)."""
    from agents.fields_tidy import random_numbers_worked_out
    fields = ("QUESTIONVARIABLES:\nk: rand(3)+2;\np: [2,3,5][rand(3)+1];\nq: rand(5);\nn: rand([2,3]);\ne: rand(3)*x+0;\nm: 2*rand(4)-1;\n\n"
              "SETTINGS:\nQUESTIONSIMPLIFY: {}\n")
    text, fixes = random_numbers_worked_out(fields.format(0))
    assert "k: ev(rand(3)+2, simp);" in text and "[2,3,5][ev(rand(3)+1,simp)]" in text and "m: ev(2*rand(4)-1, simp);" in text
    assert "q: rand(5);" in text and "n: rand([2,3]);" in text and "e: rand(3)*x+0;" in text, "nothing to work out, or meant as written"
    assert len(fixes) == 1 and "k, m" in fixes[0]
    assert random_numbers_worked_out(fields.format(1)) == (fields.format(1), [])
    assert random_numbers_worked_out(text) == (text, []), "once is enough"


def test_marks_shared_out_inside_the_trees_go_into_their_weights():
    """T50, 2026-12-30: two boxes "each worth half" scored 0.5 at best, and an author's try went on the arithmetic."""
    from agents.fields_tidy import full_marks_within_reach
    from agents.prt_qtest_format import parse_prt_spec, prt_score_problems
    tree = "NODE 0:\nTANS: h\nTRUESCORE: 0.5\nFALSENEXT: 1\nNODE 1:\nTANS: -h\nTRUESCORE: 0.25\nFALSESCORE: 0"
    fields = f"QUESTIONTEXT:\nx\n\nPRT prt_ansx:\n{tree}\n\nPRT prt_ansy:\nNODE 0:\nTANS: k\nTRUESCORE: 1\nFALSESCORE: 0\n\nQTEST 1:\nINPUT ansx: -h\nEXPECT prt_ansx: NODE1-T SCORE=0.25\nEXPECT prt_ansy: T SCORE=0.5"
    now, fixes = full_marks_within_reach(fields)
    body = now.split("PRT prt_ansx:\n")[1].split("\n\nPRT")[0]
    spec = parse_prt_spec("prt_ansx", body)
    assert [n.truescore for n in spec.nodes] == ["1", "0.5"] and float(spec.value) == 0.5 and not prt_score_problems(spec)
    assert "EXPECT prt_ansx: NODE1-T SCORE=0.5" in now and "EXPECT prt_ansy: T SCORE=0.5" in now and len(fixes) == 1
    assert full_marks_within_reach(now) == (now, [])
    added = fields.replace("TRUESCORE: 0.25", "TRUESCORE: 0.25\nTRUESCOREMODE: +")
    assert full_marks_within_reach(added)[1] == []


def test_correct_is_taken_out_of_the_full_marks_branch_only_where_stack_says_it():
    prt = "PRT prt1:\n{style}NODE 0:\nTEST: AlgEquiv\nTRUESCORE: {score}\nTRUEFEEDBACK: <p>Correct. It opens upwards.</p>\n"
    said = lambda **how: tidy_fields(prt.format(**{"style": "", "score": 1, **how}), ["tidy_castext"])[0]
    assert "Correct." not in said() and "It opens upwards." in said()
    assert "Correct." in said(score="0.5") and "Correct." in said(style="FEEDBACKSTYLE: 2\n")


def test_a_sentence_the_node_before_has_just_said_is_not_said_again():
    # Half the fence instead of a side: "Not the side that maximises the area." twice under one answer (T08, 2026-12-30).
    text = ("QUESTIONTEXT:\n<p>Find x. [[input:ans1]] [[validation:ans1]] [[feedback:prt1]]</p>\n\nPRT prt1:\nNODE 0:\nTANS: ta1\nTRUESCORE: 1\n"
            "FALSENEXT: 1\nFALSESCORE: 0\nFALSEFEEDBACK: <p>Not the best side. Write the area with one letter.</p>\n"
            "NODE 1:\nTANS: 2*ta1\nTRUESCORE: 0\nTRUEFEEDBACK: <p>That is two sides.</p>\nFALSESCORE: 0\n"
            "FALSEFEEDBACK: <p>Not the best side. The two sides add to half the fence.</p>\n")
    tidied, fixes, _ = tidy_fields(text, ["tidy_castext"])
    assert tidied.count("Not the best side.") == 1 and "FALSEFEEDBACK: <p>The two sides add to half the fence.</p>" in tidied
    assert any("just said" in fix for fix in fixes)
    # Reached from the true branch too, which says nothing of it: the sentence is needed there.
    both = text.replace("TRUESCORE: 1\n", "TRUESCORE: 1\nTRUENEXT: 1\n", 1)
    assert tidy_fields(both, ["tidy_castext"])[0].count("Not the best side.") == 2


def test_on_an_edit_only_a_hint_the_edit_wrote_is_shown_grey():
    """A sentence added as the box's hint was its content, to be deleted by the student first (T47, 2026-12-30)."""
    from agents.fields_tidy import hints_in_words
    fields = "INPUT ans1:\nTYPE: algebraic\nSYNTAXHINT: Please enter an algebraic expression\nSYNTAXATTRIBUTE: 0\n"
    mended, fixes = hints_in_words(fields, "INPUT ans1:\nTYPE: algebraic\n")
    assert "SYNTAXATTRIBUTE: 1" in mended and len(fixes) == 1
    assert hints_in_words(fields, fields) == (fields, [])   # as it was: the teacher's own


FORM_FIRST = """PRT prt_ans1:
NODE 0:
TEST: SingleFrac
SANS: ans1
TANS: ta1
TRUESCORE: 1
FALSESCORE: 0
TRUENEXT: 1
FALSEFEEDBACK: <p>One fraction, please.</p>
NODE 1:
TEST: AlgEquiv
SANS: ans1
TANS: ta1
TRUESCORE: 1
FALSESCORE: 0
FALSENEXT: 2
FALSEFEEDBACK: <p>Common denominator first.</p>
NODE 2:
TEST: AlgEquiv
SANS: ans1
TANS: wa
TRUESCORE: 0
FALSESCORE: 0
TRUEFEEDBACK: <p>Don't add the denominators.</p>

QTEST 1:
INPUT ans1: c/d+a/b
EXPECT prt_ans1: NODE0-F

QTEST 2:
INPUT ans1: ta1
EXPECT prt_ans1: NODE1-T
"""


def test_a_mistake_with_a_hint_of_its_own_is_told_only_that():
    """T36, 2026-12-31: the wrong signs got "Not yet, check the next step" and then their own note; every wrong sum too, had the tree been longer."""
    from agents.fields_tidy import one_message_each
    node = "NODE {}:\nTEST: AlgEquiv\nSANS: ans1\nTANS: {}\n{}"
    tree = ("PRT prt_ans1:\n" + node.format(0, "ta1", "TRUESCORE: 1\nFALSESCORE: 0\nFALSENEXT: 1\nFALSEFEEDBACK: <p>Not yet.</p>\n")
            + node.format(1, "wrong", "TRUESCORE: 0.4\nFALSESCORE: 0\nTRUEFEEDBACK: <p>The signs.</p>\nFALSEFEEDBACK: <p>Two numbers.</p>\n"))
    text, fixes = one_message_each(tree)
    assert fixes and "Not yet" not in text and "The signs" in text and "Two numbers" in text


def test_the_right_answer_is_not_told_not_yet_on_its_way():
    """T36, 2026-12-31: "Not yet. Look for two numbers..." stood over "Correct"."""
    from agents.fields_tidy import one_message_each
    tree = """PRT prt_ans1:
NODE 0:
TEST: Expanded
SANS: ans1
TANS: ta2
TRUESCORE: 0
FALSESCORE: 0
FALSENEXT: 1
TRUEFEEDBACK: <p>As a product, please.</p>
FALSEFEEDBACK: <p>Not yet.</p>
NODE 1:
TEST: AlgEquiv
SANS: ans1
TANS: ta1
TRUESCORE: 1
FALSESCORE: 0
FALSEFEEDBACK: <p>Look for two numbers.</p>
"""
    text, fixes = one_message_each(tree)
    assert len(fixes) == 1 and "Not yet" not in text and "As a product" in text and "Look for two numbers" in text
    assert one_message_each(text) == (text, [])
    assert one_message_each(tree, tree)[1] == [], "a tree already so is its author's"
    alone = tree.replace("FALSEFEEDBACK: <p>Look for two numbers.</p>\n", "")
    assert one_message_each(alone) == (alone, []), "a wrong answer would be told nothing"


def test_the_value_is_asked_before_its_form():
    """SingleFrac says no to a wrong value too, so every wrong sum was told "one fraction, please" (T41, 2026-12-31)."""
    from agents.fields_tidy import value_before_form
    from agents.prt_qtest_format import parse_prt_spec
    text, fixes = value_before_form(FORM_FIRST)
    assert len(fixes) == 1
    body = text.split("PRT prt_ans1:\n")[1].split("QTEST 1:")[0]
    first, second, third = parse_prt_spec("prt_ans1", body).nodes
    assert (first.test, first.truenext, first.falsenext, first.falsefeedback) == ("AlgEquiv", 1, 2, "<p>Common denominator first.</p>")
    assert (second.test, second.truescore, second.truenext, second.falsenext, second.falsefeedback) == ("SingleFrac", "1", None, None, "<p>One fraction, please.</p>")
    assert third.tans == "wa" and "EXPECT prt_ans1: NODE1-F" in text and "EXPECT prt_ans1: NODE1-T" in text
    assert value_before_form(text) == (text, []) and value_before_form(FORM_FIRST, FORM_FIRST)[1] == [], "a tree already so is its author's"


def test_a_branch_back_to_where_it_came_from_stops():
    """T42, 2026-12-31: "TRUENEXT: 0" was meant as "stop", and the question didn't work at its first try, nor at the second."""
    fields = FIELDS + "TRUENEXT: 0\nFALSENEXT: 1\n\nNODE 1:\nTEST: AlgEquiv\nSANS: ans1\nTANS: -a\nTRUESCORE: 0\nTRUENEXT: 1\nFALSENEXT: 0\n"
    text, fixes, _ = tidy_fields(fields, ["tidy_maxima", "tidy_castext"])
    assert text.count("NEXT: -1") == 3 and "FALSENEXT: 1" in text
    assert "a branch that went back to where it came from stops there" in str(fixes)
