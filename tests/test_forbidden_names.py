"""
agents/forbidden_names.py (2026-10-21): the names STACK forbids, fixed where
the fix is exact and refused with the alternative otherwise, before the
STACK-API; and tools/stack_forbidden_names.py, which copies STACK's list.
"""

import json

from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.authoring_loop import propose_and_validate_question
from agents.forbidden_names import fix_forbidden_names, forbidden_name_problems
from agents.stack_api_client import StackApiCheckResult
from agents.stack_forbidden_names import FORBIDDEN_FUNCTIONS, FORBIDDEN_VARIABLES
from tests.conftest import FakeResponse
from tools import stack_forbidden_names as tool

# A question that sets `key` (forbidden as a variable) and says "key" and
# "time (in s)" in its prose.
FIELDS_WITH_KEY = """QUESTIONTEXT:
<p>The key idea: time (in s) is {@key@}. [[if test="is(key>1)"]]big[[/if]]</p>
[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]

QUESTIONVARIABLES:
key: rand(5)+2; /* the key value */
label: "key";

INPUT ans1:
TYPE: algebraic
TANS: key

PRT prt_ans1:
NODE 0:
DESCRIPTION: equal to the key
TANS: key
TRUESCORE: 1
FALSESCORE: 0

QTEST 1:
INPUT ans1: key
EXPECT prt_ans1: T
"""


def test_a_variable_the_question_sets_under_a_forbidden_name_is_renamed_wherever_maxima_uses_it():
    fixed, fixes = fix_forbidden_names(FIELDS_WITH_KEY)

    assert "key_1: rand(5)+2;" in fixed
    assert "{@key_1@}" in fixed and 'test="is(key_1>1)"' in fixed, "CASText's Maxima is renamed too"
    assert "TANS: key_1" in fixed and "INPUT ans1: key_1" in fixed
    assert "The key idea: time (in s)" in fixed, "prose is not Maxima"
    assert "DESCRIPTION: equal to the key" in fixed
    assert '"key"' in fixed and "/* the key value */" in fixed, "strings and comments are left alone"
    assert fixes == ["The build renamed the variable `key` to `key_1` everywhere: STACK forbids the name key.",
                     "The build renamed the variable `label` to `label_1` everywhere: STACK lets students type label, "
                     "which would show them its value."]
    assert forbidden_name_problems(fixed) == []


def test_the_new_name_is_one_the_question_does_not_already_use():
    fixed, _ = fix_forbidden_names(FIELDS_WITH_KEY.replace("label:", "key_1: 0;\nlabel:"))
    assert "key_2: rand(5)+2;" in fixed


def test_random_becomes_rand():
    fixed, fixes = fix_forbidden_names("QUESTIONVARIABLES:\nn: random(6)+1;\n")
    assert fixed == "QUESTIONVARIABLES:\nn: rand(6)+1;\n"
    assert len(fixes) == 1 and "rand" in fixes[0]


def test_a_contrib_library_is_loaded_from_the_servers_own_stack():
    fields = 'QUESTIONVARIABLES:\nstack_include_contrib("prooflib.mac");\nta: 1;\n'
    fixed, fixes = fix_forbidden_names(fields)
    assert fixed == 'QUESTIONVARIABLES:\nstack_include("contribl://prooflib.mac");\nta: 1;\n'
    assert len(fixes) == 1 and "contribl://" in fixes[0]


def test_a_forbidden_function_with_no_exact_replacement_is_named_with_its_alternative():
    fields = "QUESTIONVARIABLES:\ns: printf(false, \"~,2f\", x);\nn: concat(\"a\", 1);\n"
    assert fix_forbidden_names(fields) == (fields, [])
    problems = forbidden_name_problems(fields)
    assert problems == [
        "`printf(` in QUESTIONVARIABLES: STACK forbids this function; use string(x) or sconcat(...) "
        "for text, and dispdp(x, n) to show a number with n decimals.",
        "`concat(` in QUESTIONVARIABLES: STACK forbids this function; use sconcat(...) to join text, "
        "or stack_var_makelist(k, n) for the names k0, ..., kn.",
    ]


def test_the_problem_names_the_field_it_is_in():
    fields = ("PRT prt_ans1:\nFEEDBACKVARIABLES:\nd: display(ans1);\nNODE 0:\nTANS: ta1\n"
              "TRUESCORE: 1\nFALSESCORE: 0\nFALSEFEEDBACK: <p>{@tex(ans1)@}</p>\n")
    problems = forbidden_name_problems(fields)
    assert problems[0].startswith("`display(` in PRT prt_ans1 FEEDBACKVARIABLES:")
    assert problems[1].startswith("`tex(` in PRT prt_ans1 NODE 0 FALSEFEEDBACK:")


def test_prose_strings_comments_descriptions_and_raw_qtest_inputs_are_not_read():
    fields = (
        "QUESTIONTEXT:\n<p>Print the time (in s) and display it.</p>\n\n"
        "QUESTIONVARIABLES:\nt: \"printf(x)\"; /* concat( here is a comment */\n\n"
        "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: display(x) is not code here\nTANS: ta1\n\n"
        "QTEST 1:\nINPUT ans1: RAW:printf(1)\nEXPECT prt_ans1: NULL\n"
    )
    assert forbidden_name_problems(fields) == []
    assert fix_forbidden_names(fields) == (fields, [])


def test_an_input_named_like_a_forbidden_variable_is_refused_not_renamed():
    """Renaming an input would mean changing its tags and the student's answer name: the Author does that."""
    fields = "QUESTIONVARIABLES:\nta: 1;\n\nINPUT key:\nTYPE: algebraic\nTANS: ta\n\nQTEST 1:\nINPUT key: ta\n"
    fixed, fixes = fix_forbidden_names(fields.replace("ta: 1;", "ta: 1;\nkey: 2;"))
    assert fixes == [] and "key: 2;" in fixed


def test_the_worked_example_has_nothing_to_fix():
    assert fix_forbidden_names(FIELDS_FORMAT_EXAMPLE) == (FIELDS_FORMAT_EXAMPLE, [])
    assert forbidden_name_problems(FIELDS_FORMAT_EXAMPLE) == []


# === In the authoring loop ===================================================

class _Api:
    """Counts check_question() calls and passes."""

    def __init__(self):
        self.calls = []

    def check_question(self, xml):
        self.calls.append(xml)
        return StackApiCheckResult(passed=True, messages=["ok"])


class _Backend:
    def __init__(self, texts):
        self.texts = list(texts)
        self.calls = []

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        return FakeResponse(text=self.texts.pop(0), agent_label="author")


def test_a_forbidden_function_costs_a_free_retry_never_a_stack_api_call():
    with_printf = FIELDS_FORMAT_EXAMPLE.replace("b: rand(10)+1;", "b: rand(10)+1;\ns: printf(false, \"~a\", b);")
    api, backend = _Api(), _Backend([with_printf, FIELDS_FORMAT_EXAMPLE])

    result = propose_and_validate_question(backend, "topic", "", "write it", "Sample Question", stack_api_client=api)

    assert result.succeeded and result.rounds_used == 1
    assert len(api.calls) == 1, "only the corrected fields reach the STACK-API"
    assert "STACK forbids this function" in backend.calls[1]["user_message"]


def test_a_renamed_variable_reaches_the_stack_api_and_the_review_hears_of_it():
    with_key = FIELDS_FORMAT_EXAMPLE.replace("b: rand(10)+1;", "key: rand(10)+1;").replace("{@b@}", "{@key@}") \
        .replace("+b;", "+key;").replace("b+2*a*x", "key+2*a*x").replace("b={@b@}", "b={@key@}")
    api, backend = _Api(), _Backend([with_key])

    result = propose_and_validate_question(backend, "topic", "", "write it", "Sample Question", stack_api_client=api)

    assert result.succeeded and len(backend.calls) == 1
    assert "key_1" in api.calls[0] and "key:" not in api.calls[0]
    assert "renamed the variable `key` to `key_1`" in result.deviations
    assert "key_1: rand(10)+1;" in result.final_fields


# === The reference sheets teach nothing STACK refuses =========================

# Sheets that name a forbidden thing on purpose: to say it's forbidden, to
# document both forms, or outside STACK (the local sandbox, a template).
_SHEETS_NAMING_IT_ON_PURPOSE = {
    ("Authoring/Inclusions.md", "stack_include_contrib"),
    ("CAS/Maxima_background.md", "kill"), ("CAS/Maxima_background.md", "define"),
    ("CAS/Numbers.md", "kill"),
    ("CAS/STACK-Maxima_sandbox.md", "display2d:"),
    ("CAS/Subscripts.md", "tex"),
    ("README.md", "title:"),
    # STACK's own text, copied unchanged (#49): "Maxima's own `random()` is forbidden".
    ("AI_authors/stack_essentials.md", "random"),
    # The same: "`rk` is a protected name, defining it stops the block"; its way to load a contributed library.
    ("AI_authors/stack_essentials.md", "rk"), ("AI_authors/stack_essentials.md", "stack_include_contrib"),
    ("AI_authors/stack_parsons.md", "stack_include_contrib"),
}


def test_no_sheet_example_uses_a_name_stack_forbids():
    """
    2026-10-21: Variables.md illustrated assignment with `key : value;` (key
    cost a round on 2026-09-02), Statistics.md said to call `load("stats")`,
    and five sheets wrote `stack_include_contrib` against the house rule.
    The Author copies examples, so a sheet's code must be code STACK takes.
    """
    import glob
    import os
    import re
    root = os.path.join(os.path.dirname(__file__), "..", "reference", "stack-docs", "cheat-sheets")
    fence, inline = re.compile(r"```[^\n]*\n(.*?)```", re.S), re.compile(r"`([^`\n]+)`")
    mask = re.compile(r'"(?:[^"\\]|\\.)*"|/\*.*?\*/', re.S)
    call = re.compile(r"(?<![A-Za-z0-9_%])([A-Za-z_%][A-Za-z0-9_%]*)\s*\(")
    assign = re.compile(r"(?<![A-Za-z0-9_%])([A-Za-z_%][A-Za-z0-9_%]*)\s*:(?![:=])")
    found = set()
    for path in glob.glob(os.path.join(root, "**", "*.md"), recursive=True):
        sheet = os.path.relpath(path, root).replace(os.sep, "/")
        text = open(path, encoding="utf-8").read()
        pieces = [m.group(1) for m in fence.finditer(text)] + [m.group(1) for m in inline.finditer(fence.sub("", text))]
        for code in pieces:
            masked = mask.sub('""', code)
            found |= {(sheet, m.group(1)) for m in call.finditer(masked) if m.group(1) in FORBIDDEN_FUNCTIONS}
            found |= {(sheet, m.group(1) + ":") for m in assign.finditer(masked) if m.group(1) in FORBIDDEN_VARIABLES}
            if "stack_include_contrib(" in code:
                found.add((sheet, "stack_include_contrib"))
    assert found - _SHEETS_NAMING_IT_ON_PURPOSE == set()


# === The copy of STACK's list ================================================

def test_the_copy_holds_the_names_that_cost_rounds():
    assert {"concat", "printf", "random", "display"} <= FORBIDDEN_FUNCTIONS
    assert {"key", "title", "grid"} <= FORBIDDEN_VARIABLES
    assert "rand" not in FORBIDDEN_FUNCTIONS and "sconcat" not in FORBIDDEN_FUNCTIONS


def test_the_tool_reads_the_names_stack_marks_forbidden(tmp_path):
    (tmp_path / "stack" / "cas").mkdir(parents=True)
    (tmp_path / "stack" / "cas" / "security-map.json").write_text(json.dumps({
        "concat": {"function": "f"}, "rand": {"function": "s"},
        "key": {"variable": "f"}, "%pi": {"constant": "s"}, "%badc": {"constant": "f"},
        "error": {"function": "f", "variable": "f"},
    }), encoding="utf-8")
    (tmp_path / "version.php").write_text(
        "$plugin->version   = 2026062900;\n$plugin->release   = '4.13.0 for Moodle 4.2+';\n", encoding="utf-8")

    functions, variables = tool.forbidden_names(tmp_path)
    known = tool.known_functions(tmp_path)

    assert functions == ["concat", "error"]
    assert variables == ["%badc", "error", "key"]
    assert known == ["rand"], "a function the map lists and doesn't forbid"
    assert tool.stack_release(tmp_path) == "2026062900 (4.13.0 for Moodle 4.2+)"
    namespace = {}
    exec(tool.module_text(functions, variables, "x", known), namespace)
    assert namespace["FORBIDDEN_FUNCTIONS"] == frozenset(functions)
    assert namespace["FORBIDDEN_VARIABLES"] == frozenset(variables)
    assert namespace["KNOWN_FUNCTIONS"] == frozenset(known)
    exec(tool.module_text([], [], "x"), namespace)
    assert namespace["KNOWN_FUNCTIONS"] == frozenset()


# === Names a student may type (2026-12-29, STACK 4.15.0) ======================

def _with_variables(code: str, tans: str = "a") -> str:
    return (FIELDS_WITH_KEY.replace("key: rand(5)+2; /* the key value */\nlabel: \"key\";", code)
            .replace("{@key@}", "{@" + tans + "@}").replace("is(key>1)", f"is({tans}>1)")
            .replace("TANS: key", f"TANS: {tans}").replace("INPUT ans1: key", f"INPUT ans1: {tans}"))


def test_a_question_variable_students_could_read_by_typing_its_name_is_renamed():
    """STACK 4.15.0 runs no question test while `mu` is set, and on any version typing mu gives the value away."""
    fixed, fixes = fix_forbidden_names(_with_variables("mu: rand(5)+2;", "mu"))
    assert "mu_1: rand(5)+2;" in fixed and "{@mu_1@}" in fixed and "TANS: mu_1" in fixed
    assert "is(mu_1>1)" in fixed
    assert any("`mu` to `mu_1`" in line and "show them its value" in line for line in fixes)


def test_a_loops_counter_a_blocks_own_name_and_a_students_variable_stay():
    """As STACK's own check: only what the question variables set at the top level counts."""
    for code in ("a: 1; for i:1 thru 3 do a: a+i;", "a: block([tau], tau: 2, tau+1);", "a: 2+3*i;", "f(theta) := 2*theta; a: f(1);"):
        text = _with_variables(code)
        assert fix_forbidden_names(text) == (text, [])


def test_an_input_or_a_setting_with_a_student_readable_name_is_left_alone():
    boxed = _with_variables("a: 1;").replace("ans1", "mu")
    assert fix_forbidden_names(boxed)[0] == boxed
    text = _with_variables("simp: false; logexpand: false; a: 1;")
    assert fix_forbidden_names(text) == (text, [])


def test_the_copy_of_the_student_readable_names_leaves_out_settings():
    from agents.stack_forbidden_names import STUDENT_READABLE
    assert {"mu", "tau", "theta", "tan"} <= STUDENT_READABLE
    assert not {"simp", "logexpand", "logabs", "a", "n", "ta1"} & STUDENT_READABLE


def test_a_variable_named_as_a_maxima_setting_is_renamed_and_the_setting_itself_is_not():
    fields = ("QUESTIONVARIABLES:\nnumer: if c=1 then p*x+1 else x;\nta: ev(float(1/3), numer);\nsimp: false;\n\n"
              "QUESTIONTEXT: <p>{@numer@}</p>\n")
    fixed, fixes = fix_forbidden_names(fields)
    assert "numer_1: if c=1" in fixed and "{@numer_1@}" in fixed, "numer: x^2 turns every value of the question into a decimal"
    assert "ev(float(1/3), numer)" in fixed and "simp: false;" in fixed
    assert len(fixes) == 1 and "Maxima's own settings" in fixes[0]


def test_a_setting_used_as_one_is_left_alone():
    fields = "QUESTIONVARIABLES:\nnumer: true;\nsimp:false;\na: 1;\n"
    assert fix_forbidden_names(fields) == (fields, [])


def test_a_formula_with_doubled_backslashes_is_mended_and_nothing_else():
    """Improve on Haiku, 2026-12-29: `\\\\({@a@}\\\\,y\\\\)` in a feedback, which no page draws and STACK's checks pass."""
    from agents.forbidden_names import single_backslashes
    fields = ("QUESTIONTEXT:\n<p>\\(\\begin{pmatrix}1\\\\(2)\\end{pmatrix}\\) and \\[a\\\\[2pt]b\\]</p>\n\n"
              'QUESTIONVARIABLES:\ns: "\\\\(x\\\\)";\n\nPRT prt1:\nNODE 0:\nFALSEFEEDBACK: <p>In \\\\({@a@}\\\\,y\\\\), divide by \\({@a@}\\).</p>\n')
    mended, count = single_backslashes(fields)
    assert count == 1
    assert mended == fields.replace("In \\\\({@a@}\\\\,y\\\\)", "In \\({@a@}\\,y\\)")
    assert single_backslashes(mended) == (mended, 0)


def test_and_written_before_its_parts_is_put_between_them():
    """`ok1: and(is(w=0), ...)` was refused by STACK three rounds running (Haiku's eigenvalues, 2026-12-30)."""
    fields = FIELDS_WITH_KEY.replace('label: "key";', 'ok: and(is(f(1,2)=0), not(is(b=0) and is(c=0)), or(p, q));\nfine: p and (q);')
    fixed, fixes = fix_forbidden_names(fields)
    assert "ok: (is(f(1,2)=0) and not(is(b=0) and is(c=0)) and (p or q));" in fixed
    assert "fine: p and (q);" in fixed
    assert any("`(a and b)`" in fix for fix in fixes)


def test_a_variable_under_a_letter_the_student_may_choose_is_renamed():
    """With k: 3, a student's 2+k*e^(-t) read 2+3*e^(-t), and was no general solution (Haiku's linear ODE, 2026-12-30)."""
    fields = FIELDS_WITH_KEY.replace("key: rand(5)+2;", "k: rand(5)+2;").replace("TANS: key", "TANS: k").replace("{@key@}", "{@k@}")
    assert "k: rand(5)+2;" in fix_forbidden_names(fields)[0], "no constant to choose: left alone"
    fixed, fixes = fix_forbidden_names(fields.replace("The key idea:", "Give the general solution."))
    assert "given_k: rand(5)+2;" in fixed and "TANS: given_k" in fixed and "{@given_k@}" in fixed
    assert any("students choose the letter" in fix for fix in fixes)
