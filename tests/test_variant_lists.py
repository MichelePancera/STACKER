"""
The variant_lists tool (2026-12-02/03): the variants chooser picks how a question's variants are made (Maxima's
draws, a list by hand, a list made by Python); the variants writer makes the list with the conditions every
variant meets; code computes them on every row, leaves out the rows that fail (saying so), writes the list into
the question, one seed per row, and the Maxima author computes from it, drawing nothing. No Docker here: the
sandbox is a fake, except in the last test, which runs the real container only with STACKER_DOCKER_TESTS=1.
"""

import importlib.util
import os
import re

import pytest

from agents import python_sandbox, variant_checks
from agents.author_fields import parse_author_fields
from agents.python_sandbox import SandboxRows, command, read_report
from agents.python_tidy import PythonProblem, tidy
from agents.small_steps import ROWS_GIVEN
from agents.small_steps_format import Answer, Core, fields
from agents.stack_api_client import StackApiCheckResult
from agents.variant_checks import check_code, read_report as read_variant_report
from agents.variant_rows import (ROWS, VariantRows, VariantsProblem, cell_problem, conditions_code, given_problem,
                                 make_rows, parse_more, parse_written, read_conditions)
from tests.test_small_steps import CORE, SETTINGS, FakeStack, Steps, _build

HARNESS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sandbox", "python", "harness.py")
LISTS = {**SETTINGS, "tools": ["variant_lists"]}


def _harness():
    spec = importlib.util.spec_from_file_location("sandbox_harness", HARNESS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- The tidy for Python ------------------------------------------------------------------------------

def test_tidy_mends_fences_and_tabs():
    tidied = tidy("```python\nrows = []\nfor k in range(3):\n\trows.append({'a': k})\n```")
    assert "```" not in tidied.code and "\t" not in tidied.code
    assert "took out the ``` fences" in tidied.fixes and "indented with spaces, not tabs" in tidied.fixes


@pytest.mark.parametrize("code, said", [
    ("rows = [{'a': 1}\n", "Python can't read line"),
    ("import os\nrows = []", "imports `os`"),
    ("from subprocess import run\nrows = []", "imports from `subprocess`"),
    ("rows = [{'a': eval('1')}]", "uses `eval`"),
    ("x = (1).__class__\nrows = []", "uses `__class__`"),
    ("def make():\n    rows = [{'a': 1}]\n    return rows\n", "never sets `rows`"),
    ("", "has no code"),
])
def test_tidy_names_what_is_wrong(code, said):
    with pytest.raises(PythonProblem) as problem:
        tidy(code)
    assert said in str(problem.value)


def test_tidy_lets_the_allowed_libraries_through():
    code = ("import sympy as sp\nfrom fractions import Fraction\nimport itertools, random\n"
            "rows = [{'M': sp.Matrix([[1, 2], [3, 4]]), 'h': Fraction(1, 2)}]\n")
    assert tidy(code).code == code


# --- What runs inside the container (harness.py), read without it -------------------------------------

def test_the_harness_writes_values_as_maxima():
    harness = _harness()
    from fractions import Fraction
    out = harness.read_rows([{"a": 3, "h": Fraction(-3, 4), "ok": True, "L": [1, Fraction(1, 2)]},
                             {"a": -2, "h": Fraction(4, 2), "ok": False, "L": (2, 3)}])
    assert out == {"names": ["a", "h", "ok", "L"],
                   "rows": [["3", "-3/4", "true", "[1,1/2]"], ["-2", "2", "false", "[2,3]"]]}


@pytest.mark.parametrize("rows, said", [
    ([{"a": 0.5}], "is a float"),
    ([{"a": "x^2"}], "is a str"),
    ([{"a": 1}, {"a": 1}], "rows 1 and 2 are the same variant"),
    ([{"a": 1}, {"b": 2}], "every row has the same names"),
    ([], "`rows` is empty"),
    ([{"a": k} for k in range(51)], "at most 50"),
    ({"a": 1}, "must be a list of dicts"),
])
def test_the_harness_refuses_what_maxima_cant_take(rows, said):
    harness = _harness()
    with pytest.raises(harness.Refused) as refused:
        harness.read_rows(rows)
    assert said in str(refused.value)


def test_the_harness_writes_matrices():
    sympy = pytest.importorskip("sympy")
    harness = _harness()
    assert harness.to_maxima(sympy.Matrix([[1, sympy.Rational(1, 2)], [0, -3]]), "x") == "matrix([1,1/2],[0,-3])"


def test_a_scripts_error_names_its_own_line():
    harness = _harness()
    script = "a = 1\nrows = [{'a': a / 0}]\n"
    try:
        exec(compile(script, "variants.py", "exec"), {})
    except ZeroDivisionError as error:
        said = harness.script_error(error, script)
    assert said.splitlines() == ["line 2: rows = [{'a': a / 0}]", "ZeroDivisionError: division by zero"]


# --- The sandbox's command and report -----------------------------------------------------------------

def test_the_container_is_cut_off():
    args = command("stacker-py-test", "stacker-python-sandbox:abc")
    for flag in (["--network", "none"], ["--read-only"], ["--cap-drop", "ALL"], ["--pids-limit", "64"],
                 ["--security-opt", "no-new-privileges"], ["--user", "65534:65534"]):
        assert " ".join(flag) in " ".join(args), flag
    assert not any(arg in ("-v", "--volume", "--mount") for arg in args), "nothing of the machine is mounted"


def test_the_report_is_read_back():
    good = read_report('noise\nSANDBOXROWS{"names": ["a"], "rows": [["1"], ["2"]]}SANDBOXROWS\n')
    assert good.names == ["a"] and good.rows == [["1"], ["2"]] and not good.error
    assert "no" in read_report('SANDBOXROWS{"error": "no"}SANDBOXROWS').error
    assert "stopped before giving its rows" in read_report("", "Killed").error


def test_no_docker_means_no_sandbox(monkeypatch):
    def missing(*args, **kwargs):
        raise OSError("docker not found")
    monkeypatch.setattr(python_sandbox, "_docker", missing)
    python_sandbox.forget()
    try:
        assert python_sandbox.ready() == (False, "Docker isn't installed or doesn't answer")
        with pytest.raises(python_sandbox.SandboxUnavailable):
            python_sandbox.run_rows("rows = [{'a': 1}]")
    finally:
        python_sandbox.forget()


# --- The rows in the question ------------------------------------------------------------------------

def _runner(names=("a", "M"), count=3, error=""):
    def run(code):
        rows = [[str(k + 1), f"matrix([{k + 1},0],[0,1])"] for k in range(count)]
        return SandboxRows(names=list(names), rows=rows, error=error)
    return run


def test_rows_become_a_header_for_agents_and_a_list_for_the_engine():
    rows = make_rows("rows = []  # */ inside\n", runner=_runner())
    variables = rows.attach("ta1: determinant(M);")
    assert ROWS + ": [" not in variables, "the agents never read the list"
    assert "row 1: a = 1, M = matrix([1,0],[0,1])" in variables and "M: sv_rows[sv_i][2];" in variables
    expanded = rows.expand(variables)
    assert "sv_rows: [\n  [1, matrix([1,0],[0,1])],\n  [2, matrix([2,0],[0,1])]," in expanded
    assert "sv_i: 1 + mod(stack_seed - 1, 3);" in expanded and "rows = []  # * / inside" in expanded
    assert "Made by the Python below" in expanded
    assert expanded.count("*/") == 1, "the code in the comment can't close it early"
    assert rows.seeds() == ["1", "2", "3"]
    # The header the agent copied back into its next reply is not doubled.
    assert rows.attach(variables).count("sv_rows[sv_i][1]") == 1


def test_the_same_code_keeps_the_same_rows():
    first = make_rows("rows = [{'a': 1}]", runner=_runner())
    assert make_rows("rows = [{'a': 1}]", previous=first, runner=_runner(count=9)) is first
    assert make_rows("rows = [{'a': 2}]", previous=first, runner=_runner(count=9)).count == 9


@pytest.mark.parametrize("runner, said", [
    (_runner(error="line 1: boom"), "Your PYTHON code failed: line 1: boom"),
    (_runner(names=("ta1", "M")), "can't set ta1"),
    (_runner(names=("sv_x", "M")), "can't set sv_x"),
])
def test_a_rows_problem_is_the_writers_to_fix(runner, said):
    with pytest.raises(VariantsProblem) as problem:
        make_rows("rows = [{'a': 1}]", runner=runner)
    assert said in str(problem.value)


def test_the_fields_carry_the_list_and_a_note_per_row():
    rows = make_rows("rows = [{'a': 1}]", runner=_runner())
    core = Core(variables=rows.attach("ta1: determinant(M);"),
                answers=[Answer("ans1", "algebraic", "ta1", "the determinant")], rows=rows)
    parsed = parse_author_fields(fields(core, "<p>{@M@} [[input:ans1]] [[validation:ans1]]</p>"))
    assert "sv_rows: [" in parsed.question_variables and "STACKER variants:" in parsed.question_variables
    assert parsed.question_note.startswith("row {@sv_i@}")


def test_the_variant_check_walks_every_row_once():
    variables = "sv_rows: [[1],[2],[3]];\nsv_i: 1 + mod(stack_seed - 1, 3);\na: sv_rows[sv_i][1];\nb: 1/(a-2);"
    code = check_code(variables, {}, [], rows=3, shown=["a"])
    assert "stack_seed" not in code and "vc_k, 1, 3)" in code
    report = 'VCREPORT[[1]#|#vc_error#|#[3]]VCREPORT'
    check = read_variant_report(report, [], {}, variables, shown=["a"])
    assert check.ran and check.broken == [2] and check.draws == 2


# --- A list written by hand ---------------------------------------------------------------------------

LIST_REPLY = """CONDITIONS:
a # 0 | the leading coefficient isn't zero
NAMES:
a | b
VARIANTS:
2 | 1
-3 | 5
4 | -7"""


def test_a_list_by_hand_is_read_with_its_conditions():
    rows = parse_written(LIST_REPLY, "list")
    assert rows.source == "list" and rows.names == ["a", "b"] and rows.rows == [["2", "1"], ["-3", "5"], ["4", "-7"]]
    assert rows.conditions == [("a # 0", "the leading coefficient isn't zero")]
    block = rows.block()
    assert "Written by hand by the variants writer." in block
    assert "Every row meets: the leading coefficient isn't zero [a # 0]." in block
    assert "sv_i: 1 + mod(stack_seed - 1, 3);" in block


@pytest.mark.parametrize("reply, said", [
    (LIST_REPLY.replace("4 | -7", "4 | -7 | 9"), "Row 3 (`4 | -7 | 9`) has 3 values; NAMES has 2"),
    (LIST_REPLY.replace("4 | -7", "2.5 | 1"), "no decimals"),
    (LIST_REPLY.replace("4 | -7", "4 | rand(3)"), "no `;`, `$`, comment, assignment, rand"),
    (LIST_REPLY.replace("4 | -7", "4 | [1,2"), "brackets don't match"),
    (LIST_REPLY.replace("4 | -7", "2 | 1"), "Rows 1 and 3 are the same variant"),
    (LIST_REPLY.replace("a | b", "ta1 | b"), "can't set ta1"),
    (LIST_REPLY.replace("CONDITIONS:\na # 0 | the leading coefficient isn't zero\n", ""), "no CONDITIONS section"),
    (LIST_REPLY.replace("NAMES:\na | b\n", ""), "no NAMES section"),
])
def test_a_slip_in_the_list_names_its_row(reply, said):
    with pytest.raises(VariantsProblem) as problem:
        parse_written(reply, "list")
    assert said in str(problem.value)


def test_values_and_conditions_are_maxima_with_nothing_that_breaks_the_list():
    assert cell_problem("matrix([1,2],[3,4])") == "" and cell_problem("-3/4") == "" and cell_problem('"x"') == ""
    assert cell_problem("a: 3") and cell_problem("1; 2") and cell_problem("") and cell_problem("stack_seed")


def test_python_mode_reads_the_code_and_keeps_the_conditions():
    reply = "CONDITIONS:\n(none)\nPYTHON:\nrows = [{'a': 1}]"
    rows = parse_written(reply, "python", runner=_runner())
    assert rows.source == "python" and rows.count == 3 and rows.conditions == []
    with pytest.raises(VariantsProblem, match="no PYTHON section"):
        parse_written("CONDITIONS:\n(none)", "python", runner=_runner())


# --- The conditions, on every row ---------------------------------------------------------------------

def test_the_conditions_are_computed_on_every_row_in_one_render():
    rows = parse_written(LIST_REPLY, "list")
    code = conditions_code(rows)
    assert "is(a # 0)" in code and "vc_k, 1, 3)" in code and "stack_seed" not in code


def test_a_row_failing_a_condition_is_left_out_and_said():
    rows = parse_written(LIST_REPLY, "list")
    check = read_conditions("VCREPORT[[2, 1]#;#true#|#[-3, 5]#;#false#|#[4, -7]#;#true]VCREPORT", rows)
    assert check.ran and not check.problem and check.failed == {2: "not: the leading coefficient isn't zero"}
    kept = rows.without(check.failed)
    assert kept.rows == [["2", "1"], ["4", "-7"]] and kept.seeds() == ["1", "2"]
    block = kept.block()
    assert "Left out by code, as they failed a condition: a = -3, b = 5 (not: the leading coefficient isn't zero)." in block
    assert "sv_i: 1 + mod(stack_seed - 1, 2);" in block, "the list is indexed again"


def test_every_row_failing_or_a_condition_that_never_computes_is_the_writers_to_change():
    rows = parse_written(LIST_REPLY, "list")
    every = read_conditions("VCREPORT[[2, 1]#;#false#|#[-3, 5]#;#false#|#[4, -7]#;#false]VCREPORT", rows)
    assert "Every variant fails a condition" in every.problem
    never = read_conditions("VCREPORT[[2, 1]#;#vc_error#|#[-3, 5]#;#vc_error#|#[4, -7]#;#vc_error]VCREPORT", rows)
    assert "can't be computed on any variant" in never.problem
    broken = read_conditions("VCREPORT[vc_error#|#vc_error#|#vc_error]VCREPORT", rows)
    assert "Maxima can't compute the list" in broken.problem, "one bad value breaks every row: the writer's to fix"
    assert not read_conditions("no report here", rows).ran, "no report: the engine couldn't say, nothing left out"


def test_the_writer_may_add_rows_or_keep_those_left():
    rows = parse_written(LIST_REPLY, "list").without({2: "not: a # 0"})
    assert parse_more("KEEP", rows) is None
    more = parse_more("VARIANTS:\n5 | 2", rows)
    assert more.rows == [["2", "1"], ["4", "-7"], ["5", "2"]] and more.dropped == rows.dropped
    # The likeliest answer: the whole list written again. The rows it already has are taken out, not refused.
    again = parse_more("CONDITIONS:\na # 0 | x\nNAMES:\na | b\nVARIANTS:\n2 | 1\n4 | -7\n6 | 1", rows)
    assert again.rows == [["2", "1"], ["4", "-7"], ["6", "1"]]
    with pytest.raises(VariantsProblem, match="Rows 3 and 4 are the same variant"):
        parse_more("VARIANTS:\n5 | 2\n5 | 2", rows)
    python = parse_written("CONDITIONS:\n(none)\nPYTHON:\nrows = [{'a': 1}]", "python", runner=_runner())
    with pytest.raises(VariantsProblem, match="PYTHON"):
        parse_more("VARIANTS:\n9 | matrix([9,0],[0,1])", python)


def test_a_core_given_the_list_draws_nothing_and_leaves_its_names_alone():
    rows = parse_written(LIST_REPLY, "list")
    assert given_problem(rows.attach("fx: a*x^2+b*x;\nta1: 2*a*x+b;"), rows) == ""
    assert "Take out rand" in given_problem(rows.attach("c: rand(5);\nta1: c;"), rows)
    assert "don't set them again" in given_problem(rows.attach("a: 3;\nta1: a;"), rows)


# --- In a Small steps build --------------------------------------------------------------------------

LIST_CORE = """QUESTIONVARIABLES:
fx | a*x^2+b*x | the quadratic
ta1 | 2*a*x+b | its derivative
m1_1 | a*x+b | the exponent not brought down
ANSWERS:
ans1 | algebraic | ta1 | the derivative of fx
MISTAKES:
m1_1 | ans1 | 0 | forgot to bring the exponent down"""


class ListStack(FakeStack):
    """The engine with the conditions' report given: the first render asked for one gets `report`."""

    def __init__(self, report="", **kwargs):
        super().__init__(**kwargs)
        self.report = report

    def render(self, xml):
        if self.report and variant_checks.REPORT in xml:
            report, self.report = self.report, ""
            return {"questionrender": report, "questionsamplesolutiontext": ""}, None
        return super().render(xml)


@pytest.fixture
def no_docker(monkeypatch):
    monkeypatch.setattr(python_sandbox, "ready", lambda: (False, "Docker isn't running"))


def _messages(steps, agent, ask=None):
    return [kw["user_message"] for kw in steps.asked(agent, ask)]


def test_a_list_by_hand_is_given_to_the_core_and_every_row_deployed(no_docker):
    steps = Steps(variant_mode__choose=["MODE: LIST\nWHY: the leading coefficient must not vanish."],
                  variant_writer__write=[LIST_REPLY], maxima__core=[LIST_CORE])
    stack = FakeStack()
    result, why = _build(steps, stack=stack, settings=LISTS)

    assert why is None and result.succeeded, result.stopped_reason
    chooser = _messages(steps, "variant_mode")[0]
    assert "- LIST:" in chooser and "PYTHON" not in chooser, "no Docker: Python isn't offered"
    core_message = _messages(steps, "maxima", "core")[0]
    assert ROWS_GIVEN in core_message and "row 1: a = 2, b = 1" in core_message
    assert not any("sv_rows: [" in m for m in _messages(steps, "writer")), "agents read the header, never the list"
    parsed = parse_author_fields(result.final_fields)
    assert "sv_rows: [\n  [2, 1],\n  [-3, 5],\n  [4, -7]\n];" in parsed.question_variables
    assert "Written by hand by the variants writer." in parsed.question_variables
    assert re.findall(r"<deployedseed>(\d+)</deployedseed>", result.final_xml) == ["1", "2", "3"]
    assert "the variants chooser chose LIST" in result.deviations
    assert "the Python sandbox couldn't run (Docker isn't running)" in result.deviations


def test_a_row_failing_a_condition_is_left_out_in_the_build(no_docker):
    report = "VCREPORT[[2, 1]#;#true#|#[-3, 5]#;#false#|#[4, -7]#;#true]VCREPORT"
    steps = Steps(variant_mode__choose=["MODE: LIST\nWHY: conditions."],
                  variant_writer__write=[LIST_REPLY, "KEEP"], maxima__core=[LIST_CORE])
    result, why = _build(steps, stack=ListStack(report), settings=LISTS)

    assert why is None and result.succeeded, result.stopped_reason
    more = _messages(steps, "variant_writer")[1]
    assert "left these out:\n- a = -3, b = 5: not: the leading coefficient isn't zero" in more
    assert more.startswith("Add variants, or keep those left.") and "Reply with exactly these sections" not in more
    assert "2 variants are left" in more and "`VARIANTS:` with only the rows to add" in more
    parsed = parse_author_fields(result.final_fields)
    assert "sv_rows: [\n  [2, 1],\n  [4, -7]\n];" in parsed.question_variables
    assert "Left out by code, as they failed a condition: a = -3, b = 5" in parsed.question_variables
    assert "left out by code, each with its reason: a = -3, b = 5" in result.deviations
    assert re.findall(r"<deployedseed>(\d+)</deployedseed>", result.final_xml) == ["1", "2"]


def test_a_core_that_draws_beside_the_list_goes_back_free(no_docker):
    steps = Steps(variant_mode__choose=["MODE: LIST\nWHY: conditions."],
                  variant_writer__write=[LIST_REPLY], maxima__core=[CORE, LIST_CORE])
    result, why = _build(steps, settings=LISTS)

    assert why is None and result.succeeded, result.stopped_reason
    retry = _messages(steps, "maxima", "core")[1]
    assert "QUESTIONVARIABLES draws nothing. Take out rand, rand_with_prohib" in retry


def test_the_text_authors_finding_on_the_values_goes_to_the_writer(no_docker):
    steps = Steps(variant_mode__choose=["MODE: LIST\nWHY: conditions."],
                  variant_writer__write=[LIST_REPLY, "KEEP: they differ enough."], maxima__core=[LIST_CORE],
                  writer__read=["FIX:\nvalues: variants 1 and 3 look alike"])
    result, why = _build(steps, settings=LISTS)

    assert why is None and result.succeeded, result.stopped_reason
    reread = _messages(steps, "variant_writer")[1]
    assert "variants 1 and 3 look alike" in reread and "YOUR VARIANTS SO FAR" in reread
    assert len(_messages(steps, "maxima", "core")) == 1, "the values are the writer's, not the Maxima author's"
    assert "The variants writer kept its variants (they differ enough.)" in result.deviations


@pytest.fixture
def sandbox(monkeypatch):
    """A sandbox that is there and gives 12 rows; what it was asked to run."""
    ran = []

    def run(code):
        ran.append(code)
        rows = [[str(a), str(b)] for a in (2, 3, -2) for b in (1, 5, 7, 9)]
        return SandboxRows(names=["a", "b"], rows=rows, seconds=1.2)
    monkeypatch.setattr(python_sandbox, "ready", lambda: (True, ""))
    monkeypatch.setattr(python_sandbox, "run_rows", run)
    return ran


def test_a_list_made_by_python_checks_and_deploys_every_row(sandbox):
    steps = Steps(variant_mode__choose=["MODE: PYTHON\nWHY: many variants."],
                  variant_writer__write=["CONDITIONS:\na # 0 | not zero\nPYTHON:\n"
                                         "rows = [{'a': a, 'b': b} for a in (2, 3, -2) for b in (1, 5, 7, 9)]"],
                  maxima__core=[LIST_CORE])
    stack = FakeStack()
    result, why = _build(steps, stack=stack, settings=LISTS)

    assert why is None and result.succeeded, result.stopped_reason
    assert len(sandbox) == 1
    assert "- PYTHON:" in _messages(steps, "variant_mode")[0]
    parsed = parse_author_fields(result.final_fields)
    assert "sv_rows: [\n  [2, 1]," in parsed.question_variables and "rows = [{" in parsed.question_variables
    assert re.findall(r"<deployedseed>(\d+)</deployedseed>", result.final_xml) == [str(k) for k in range(1, 13)]
    assert len(re.findall(r"<deployedseed>", stack.checked[-1])) == 12, "the finished question is checked on every row"
    assert any(len(re.findall(r"<deployedseed>", xml)) == 10 for xml in stack.checked[:-1]), \
        "during the build, the first ten rows"


def test_a_failing_python_is_a_free_retry(sandbox):
    good = "CONDITIONS:\n(none)\nPYTHON:\nrows = [{'a': 1}]"
    steps = Steps(variant_mode__choose=["MODE: PYTHON\nWHY: many."],
                  variant_writer__write=[good.replace("rows =", "import os\nrows ="), good], maxima__core=[LIST_CORE])
    result, why = _build(steps, settings=LISTS)

    assert why is None and result.succeeded
    assert "imports `os`" in _messages(steps, "variant_writer")[1]


def test_the_bench_can_set_the_way_for_a_run(no_docker):
    steps = Steps(variant_writer__write=[LIST_REPLY], maxima__core=[LIST_CORE])
    result, why = _build(steps, settings={**LISTS, "variant_mode": "list"})

    assert why is None and result.succeeded, result.stopped_reason
    assert not steps.asked("variant_mode") and "BY HAND" in _messages(steps, "variant_writer")[0]
    assert "The variants: LIST, set for this run (no chooser)." in result.deviations


def test_maxima_chosen_builds_as_before(no_docker):
    steps = Steps()
    result, why = _build(steps, settings=LISTS)

    assert why is None and result.succeeded
    assert len(steps.asked("variant_mode")) == 1 and not steps.asked("variant_writer")
    assert "sv_rows" not in result.final_fields and ROWS_GIVEN not in _messages(steps, "maxima", "core")[0]


def test_maxima_draws_that_never_come_together_switch_to_a_list(no_docker):
    failing = [StackApiCheckResult(passed=False, messages=["prt_ans1: the model answer scores 0 on seed 3."])] * 3
    steps = Steps(maxima__core=[CORE, CORE, CORE, LIST_CORE], variant_writer__write=[LIST_REPLY])
    result, why = _build(steps, stack=FakeStack(checks=failing), settings=LISTS)

    assert why is None and result.succeeded, result.stopped_reason
    assert len(steps.asked("variant_writer")) == 1 and "BY HAND" in _messages(steps, "variant_writer")[0]
    assert ROWS_GIVEN in _messages(steps, "maxima", "core")[-1]
    assert "so code had the variants made as a list (LIST)" in result.deviations
    assert "sv_rows: [" in result.final_fields


def test_the_tool_is_off_by_default():
    steps = Steps(maxima__core=[CORE])
    result, _why = _build(steps)
    assert not steps.asked("variant_mode") and "sv_rows" not in (result.final_fields or "")


# --- The real container (only with Docker, on request) -----------------------------------------------

@pytest.mark.skipif(os.environ.get("STACKER_DOCKER_TESTS") != "1", reason="runs Docker: set STACKER_DOCKER_TESTS=1")
def test_the_real_sandbox_makes_the_same_rows_twice():
    python_sandbox.forget()
    script = ("import random, sympy as sp\nrows = []\nwhile len(rows) < 5:\n"
              "    M = sp.Matrix(2, 2, [random.randint(-3, 3) for _ in range(4)])\n"
              "    if M.det() == 1 and all(r['M'] != M for r in rows):\n        rows.append({'M': M})\n")
    first, second = python_sandbox.run_rows(script), python_sandbox.run_rows(script)
    assert not first.error and first.rows == second.rows and len(first.rows) == 5
    assert "Read-only" in python_sandbox.run_rows("open('/x', 'w')\nrows = [{'a': 1}]").error
