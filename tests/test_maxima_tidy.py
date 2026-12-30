"""
The tidy_maxima code tool (agents/maxima_tidy.py): what it mends in the
Maxima a model wrote, and what it hands back, statement by statement, before
STACK reads it. The cases are those of the first Small steps bench
(2026-11-02: prose after the code, `≠`, backticks, a bracket left open) and
what small models write.
"""

from agents.maxima_tidy import tidy


def test_symbols_with_one_reading_are_mended_outside_strings():
    result = tidy('d: is(a ≠ b);\nr: 2π*x;\nk: −3×a;\ns: "a ≠ b, è";', "QUESTIONVARIABLES")

    assert result.problems == []
    assert result.code == 'd: is(a # b);\nr: 2*%pi*x;\nk: -3*a;\ns: "a ≠ b, è";', "a string is kept as written"
    assert "QUESTIONVARIABLES: `≠` became `#` (line 1)" in result.fixes
    assert "QUESTIONVARIABLES: `π` became `%pi` (line 2)" in result.fixes


def test_backticks_a_comment_and_a_missing_semicolon_are_mended():
    result = tidy("a: rand(5)+1 /* a ≥ 1, così */\nb: `a^2`\nc: a+b;", "QUESTIONVARIABLES")

    assert result.problems == []
    assert result.code == "a: rand(5)+1 /* a >= 1, cosi */;\nb: a^2;\nc: a+b;"
    assert set(result.fixes) == {
        "QUESTIONVARIABLES: a comment written in ASCII (line 1)",
        "QUESTIONVARIABLES: backticks removed (line 2)",
        "QUESTIONVARIABLES: a missing `;` added (lines 1, 2)",
    }


def test_a_line_that_goes_on_below_gets_no_semicolon():
    code = "s: if a > 0 then\n  1 else -1;\np: a*x^2 +\n  b*x;\nq: block([t],\n  t: a);"
    assert tidy(code, "QUESTIONVARIABLES").code == code


def test_a_line_of_prose_where_a_statement_starts_becomes_a_comment():
    """2026-11-03: change notes and explanations as lines of code were about a third of all re-asks, every model."""
    code = ("a: rand(5)+1;\nta1: 2*a;\nThe model answer is twice a, since a ≠ 0.\n"
            "fixed definition of g2 (was using a1 instead of a1+1)\ng2: a1+1;")
    result = tidy(code, "QUESTIONVARIABLES")

    assert result.problems == []
    assert result.code == ("a: rand(5)+1;\nta1: 2*a;\n/* The model answer is twice a, since a # 0. */\n"
                           "/* fixed definition of g2 (was using a1 instead of a1+1) */\ng2: a1+1;")
    assert "QUESTIONVARIABLES: a line of prose made a comment (lines 3, 4)" in result.fixes


def test_prose_inside_a_statement_goes_back_with_its_line():
    result = tidy("a: rand(5)+1;\nta1: 2*a the model answer;\n", "QUESTIONVARIABLES")

    assert len(result.problems) == 1
    assert result.problems[0].startswith("QUESTIONVARIABLES, line 2: `ta1: 2*a the model answer`")
    assert "reads as prose (`a the`)" in result.problems[0]


def test_other_languages_spellings_with_one_maxima_reading_are_mended():
    """GLM-5.3 Flash, 2026-11-03 (B9): `==` and `to_string` cost rounds, and the model didn't mend them."""
    result = tidy('b: if a == 2 then to_string(a) else "x == y";\nc: is(a != 1);\nd: a <= 2;', "QUESTIONVARIABLES")

    assert result.problems == []
    assert result.code == 'b: if a = 2 then string(a) else "x == y";\nc: is(a # 1);\nd: a <= 2;'
    assert "QUESTIONVARIABLES: `==` became `=` (line 1)" in result.fixes

    result = tidy('t: if a>0 then pi-phi else -phi end;\ns: if a>0 then "p" else "n" end;', "QUESTIONVARIABLES")
    assert result.problems == []
    assert result.code == 't: if a>0 then %pi-phi else -phi;\ns: if a>0 then "p" else "n";', "B9, 2026-11-03"
    assert tidy("pi: 3.14;\nc: 2*pi*r;", "QUESTIONVARIABLES").code == "pi: 3.14;\nc: 2*pi*r;", "a variable named pi"
    assert tidy('s: if a=1 then "" elif a=-1 then "-" else a;', "QUESTIONVARIABLES").code == 's: if a=1 then "" elseif a=-1 then "-" else a;'
    assert tidy("s: num2str(a);", "QUESTIONVARIABLES").code == "s: string(a);"


def test_maxima_constants_inside_a_string_go_back():
    """GLM-5.3 Flash, 2026-11-03 (B9): the solution showed "so theta = %pi - theta0" as typed."""
    result = tidy('r: sconcat("so theta = %pi - theta0");\nt: sconcat("50% off");', "ADD")
    assert result.problems == ['ADD, line 1: `r: sconcat("so theta = %pi - theta0")` has `%pi` inside a string, '
                               "which a student would read as typed: keep maths out of strings; the text shows it "
                               "with {@...@}."]


def test_an_open_bracket_is_named_at_its_statement():
    result = tidy("L: makelist(k/100, k, 20, 250;\nT: 2*%pi*sqrt(L/g);", "QUESTIONVARIABLES")

    assert result.problems == ["QUESTIONVARIABLES, line 1: `L: makelist(k/100, k, 20, 250` "
                               "leaves `(` open: close it before the `;`."]


def test_keywords_loops_functions_and_strings_are_not_prose():
    code = ('s: if a > 0 then "positivo" else "negativo";\n'
            'v: block([t: 0], for i: 1 thru 5 do t: t + i, t);\n'
            'f(x) := x^2 + 1;\n'
            'lbl: sconcat("la risposta è ", string(a));')
    result = tidy(code, "QUESTIONVARIABLES")

    assert result.problems == [] and result.fixes == []
    assert result.code == code


def test_a_string_left_open_is_named_where_it_starts():
    result = tidy('a: 1;\nt: "unfinished;\nb: 2;', "ADD")
    assert result.problems == ['ADD, line 2: a string (`"`) starts here and is never closed.']


def test_latex_outside_a_string_goes_back():
    result = tidy("t: \\frac{1}{2};", "FEEDBACKVARIABLES")
    assert result.problems == ["FEEDBACKVARIABLES, line 1: `t: \\frac{1}{2}` has `@` or `\\` outside a string: "
                               "LaTeX belongs in a string or in the text."]


def test_a_variable_named_after_a_maxima_setting_goes_back_but_the_setting_stays():
    """Grok, 2026-11-02 (B15): `simp: x+a` turned simplification off; every test entered `false`."""
    result = tidy("simp: false;\nden: x-a;\nsimp: if caso=0 then (x+a) else (x-s);\ndomain: [1, 5];", "QUESTIONVARIABLES")

    assert result.problems == [
        "QUESTIONVARIABLES, line 3: `simp: if caso=0 then (x+a) else (x-s)` names a variable `simp`, "
        "one of Maxima's own settings: give it another name.",
        "QUESTIONVARIABLES, line 4: `domain: [1, 5]` names a variable `domain`, "
        "one of Maxima's own settings: give it another name.",
    ]


def test_det_is_determinant_unless_the_code_defines_its_own():
    """GLM-5.3 Flash, 2026-11-03 (B48): `det(` isn't Maxima's; the core went round on it."""
    assert tidy("d: det(A);", "QUESTIONVARIABLES").code == "d: determinant(A);"
    own = "det(M) := M[1,1]*M[2,2]-M[1,2]*M[2,1];\nd: det(A);"
    assert tidy(own, "QUESTIONVARIABLES").code == own



def test_e_to_a_power_is_eulers_and_latex_in_a_string_is_left_to_the_display_check():
    """GLM-5.3 Flash, 2026-11-03: "^{\\circ}" printed `30^{circ}` (B24); `e^(a*x)` with e a bare symbol (B30)."""
    # LaTeX inside a string is left to the display check: texput and choice options use it rightly.
    assert tidy('texput(lam, "\\\\lambda");', "QUESTIONVARIABLES").problems == []
    assert tidy("f: x*e^(a*x);\ng: exp(x);", "QUESTIONVARIABLES").code == "f: x*%e^(a*x);\ng: exp(x);"
    assert tidy("e: 3;\nf: e^2;", "QUESTIONVARIABLES").code == "e: 3;\nf: e^2;", "a variable named e"


def test_a_comparison_inside_a_strings_maths_is_written_for_mathjax():
    """A `<y` in an option's maths starts a tag in a browser; \\lt is right for `x<0` too (B46, 2026-11-03)."""
    # As Maxima source writes LaTeX in a string: every backslash doubled.
    code = r'o: [[1, true, "\\(\\begin{cases} 1 & x\\ge 0 \\\\ -1 & x<0 \\end{cases}\\)"]];' + "\nc: column(M, 1);"
    result = tidy(code, "QUESTIONVARIABLES")
    assert result.problems == []
    assert r"x\\lt 0" in result.code and "x<0" not in result.code and "c: col(M, 1);" in result.code
    assert tidy('s: "a < b, outside maths";', "QUESTIONVARIABLES").code == 's: "a < b, outside maths";'


def test_stacks_equivalence_named_short_is_stacks_and_the_numcheck_names_stay():
    """Held-out measure 3, 2026-11-03 (B75); real_number_p and equal_p are the numcheck block's, defined by code."""
    result = tidy("f: alg_equivalence(ans2, ta2);\nok: real_number_p(ans1) and equal_p(ans1, ta1);", "FEEDBACKVARIABLES")
    assert result.problems == []
    assert result.code == "f: algebraic_equivalence(ans2, ta2);\nok: real_number_p(ans1) and equal_p(ans1, ta1);"


def test_a_function_defined_with_a_colon_gets_its_colon_equals():
    """Held-out measure 3, 2026-11-03 (B73): `ftest(x, tt): ev(...)` left ftest undefined three rounds."""
    result = tidy("ftest(x, tt): ev(x - v0, t=tt)$\nok: is(ftest(ans2, 1) = 0);", "FEEDBACKVARIABLES")
    assert result.code == "ftest(x, tt) := ev(x - v0, t=tt)$\nok: is(ftest(ans2, 1) = 0);"
    assert "FEEDBACKVARIABLES: a function defined with `:` given `:=` (line 1)" in result.fixes
    kept = "A[1,1]: 3;\nf(x) := x^2;\ns: \"g(x): text\";"
    assert tidy(kept, "QUESTIONVARIABLES").code == kept, "an entry, a real definition and a string stay"


def test_c_style_and_or_are_maximas():
    """Held-out measure 2, 2026-11-03 (B75): `&&` in a flag failed validation every round."""
    assert tidy("ok: a && not(b) || c;", "FEEDBACKVARIABLES").code == "ok: a and not(b) or c;"
    assert tidy('s: "a && b";', "QUESTIONVARIABLES").code == 's: "a && b";', "a string as written"


def test_a_random_place_in_a_list_is_worked_out_even_when_nothing_is_simplified():
    """T17 on Haiku, 2026-12-29: "subscript must be an integer; found: 1+1"."""
    done = tidy("a: [2,3,5][rand(3)+1];\nb: L[1+rand(length(L))];\nc: rand(3)+1;", "QUESTIONVARIABLES")
    assert done.code == "a: [2,3,5][ev(rand(3)+1,simp)];\nb: L[ev(1+rand(length(L)),simp)];\nc: rand(3)+1;"
    assert tidy(done.code, "QUESTIONVARIABLES").code == done.code
