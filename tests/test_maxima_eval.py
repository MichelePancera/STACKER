"""
The maxima_eval code tool (agents/maxima_eval.py, 2026-11-05): the Maxima author's `EVAL:` lines, run on
the engine. Pinned here: how the lines are read, the question code builds for each, how a value or an
error is read back from the render, and that an engine out of reach never stops the build. The engine is
a fake with canned renders: no network, no model.
"""

import re

from agents.code_tools import CODE_TOOLS
from agents.maxima_eval import (EVAL_VARIANTS, MAX_EVAL_LINES, VALUE_NAME, eval_xml, parse_evals, run_evals,
                                strip_evals)


class CannedEngine:
    """Renders an EVAL question from canned answers: `answer(code, seed)` gives (value, error)."""

    def __init__(self, answer):
        self.answer = answer
        self.rendered = []

    def render(self, xml):
        self.rendered.append(xml)
        code = re.search(r"<questionvariables><text><!\[CDATA\[(.*?)\]\]></text>", xml, re.S).group(1)
        seed = re.search(r"<deployedseed>(\d+)</deployedseed>", xml).group(1)
        value, error = self.answer(code, int(seed))
        if error:
            return None, error
        return {"questionrender": f"<p>EVALVALUE[{value}]EVALVALUE</p>"}, None


def test_eval_lines_are_read_one_per_line_and_taken_out_of_the_reply():
    reply = "EVAL: a: rand(5)+2; factor(x^2-a^2)\n  EVAL: `inpart([1,2,3], 4)`\nQUESTIONVARIABLES:\na: 1;\nEVAL:   \n"
    assert parse_evals(reply) == ["a: rand(5)+2; factor(x^2-a^2)", "inpart([1,2,3], 4)"]
    assert "EVAL" not in strip_evals(reply) and "QUESTIONVARIABLES:\na: 1;" in strip_evals(reply)
    assert parse_evals("QUESTIONVARIABLES:\nb: 2;") == []


def test_the_question_runs_the_build_s_variables_then_the_snippet_and_shows_the_last_value():
    xml = eval_xml("b: rand(4)+1;", 'a: b+1; s: "x;y"; [a, s]', seeds=(1, 2))
    code = re.search(r"<questionvariables><text><!\[CDATA\[(.*?)\]\]></text>", xml, re.S).group(1)
    assert code == f'b: rand(4)+1;\na: b+1;\ns: "x;y";\n{VALUE_NAME}: ([a, s]);', "a `;` in a string splits nothing"
    assert f"EVALVALUE[{{#{VALUE_NAME}#}}]EVALVALUE" in xml
    assert re.findall(r"<deployedseed>(\d+)</deployedseed>", xml) == ["1", "2"]
    assert eval_xml("", "f(x) := x^2; f(3)").count("<questionvariables>") == 1
    # A `]]>` in the code can't end the CDATA early.
    assert "]]]]><![CDATA[>" in eval_xml("", 'a: "]]>"')


def test_values_are_read_on_each_variant_and_errors_said_trimmed():
    def answer(code, seed):
        if "inpart" in code:
            return None, ("inpart: fell off the end.\nThe field \"Question variables\" generated the following error: "
                          "inpart: fell off the end.")
        if "rand" in code:
            return f"(x-{seed + 1})*(x+{seed + 1})", None
        return "[1,&quot;a&lt;b&quot;]", None
    engine = CannedEngine(answer)
    shown = run_evals(engine, ["a: rand(5)+2; factor(x^2-a^2)", "inpart([1,2,3], 4)", '[1, "a<b"]'])

    assert shown.startswith(f"EVAL RESULTS (the local STACK engine, on {EVAL_VARIANTS} variants):")
    assert ("EVAL: a: rand(5)+2; factor(x^2-a^2)\n  variant 1: (x-2)*(x+2)\n  variant 2: (x-3)*(x+3)\n"
            "  variant 3: (x-4)*(x+4)") in shown
    assert "EVAL: inpart([1,2,3], 4)\n  every variant (nothing random): error: inpart: fell off the end.\n" in shown, \
        "the engine's message said once, and one render when nothing is random"
    assert 'every variant (nothing random): [1,"a<b"]' in shown, "the value as Maxima wrote it, HTML unescaped"
    assert shown.endswith("Now reply in the format asked.")
    assert len(engine.rendered) == EVAL_VARIANTS + 2

    long = run_evals(CannedEngine(lambda code, seed: (None, "x" * 2000)), ["1/0"])
    assert len(long.splitlines()[2]) < 400, "a long error is trimmed"


def test_a_value_the_same_on_every_variant_is_said_once():
    shown = run_evals(CannedEngine(lambda code, seed: ("sin(x)", None)), ["sin(x)"], code_before="a: rand(3);")
    assert "  all 3 variants: sin(x)" in shown and "variant 1" not in shown
    assert "unevaluated" not in shown, "a function STACK knows may rightly stay as it is"


def test_a_call_returned_as_written_is_flagged():
    shown = run_evals(CannedEngine(lambda code, seed: ("to_string(x)", None)), ["to_string( x )"])
    assert "to_string(x) (Maxima returned it unevaluated: is the function name right?)" in shown


def test_a_timeout_is_said_plainly():
    engine = CannedEngine(lambda code, seed: (None, "The CAS timed out while evaluating the question variables."))
    shown = run_evals(engine, ["factor(x^1000-1)"])
    assert "the engine timed out: the computation took too long" in shown


def test_an_engine_out_of_reach_gives_one_plain_line_and_never_raises():
    gone = CannedEngine(lambda code, seed: (None, "Could not reach the STACK API at http://localhost:3080/render: refused"))
    shown = run_evals(gone, ["1+1", "2+2"])
    assert shown.startswith("EVAL RESULTS: the local STACK engine can't be reached now, so EVAL is unavailable.")
    assert len(gone.rendered) == 1, "it stops at the first sign"

    class Broken:
        def render(self, xml):
            raise RuntimeError("no engine")
    assert "unavailable" in run_evals(Broken(), ["1+1"])
    assert "unavailable" in run_evals(None, ["1+1"])
    slow = CannedEngine(lambda code, seed: (None, "Could not reach the STACK API at http://x/render: Read timed out."))
    assert "timed out" in run_evals(slow, ["1+1"]) and "unavailable" not in run_evals(slow, ["1+1"]), \
        "an engine that answers too slowly is reached: a timeout, not unavailable"


def test_a_host_that_is_down_is_unavailable_not_a_slow_computation():
    # Review of 2026-11-05: requests' connect timeout ends in "timed out" too, and was read as the CAS
    # timing out: the author told `1+1` was too slow, every line and variant waiting out the client.
    message = ("Could not reach the STACK API at http://10.255.255.1:3080/render: HTTPConnectionPool("
               "host='10.255.255.1', port=3080): Max retries exceeded with url: /render (Caused by "
               "ConnectTimeoutError(<urllib3.connection.HTTPConnection object>, 'Connection to 10.255.255.1 "
               "timed out. (connect timeout=2)'))")
    down = CannedEngine(lambda code, seed: (None, message))
    shown = run_evals(down, ["1+1", "a: rand(3); a"])
    assert "EVAL is unavailable" in shown and "too long" not in shown
    assert len(down.rendered) == 1, "it stops at the first sign"


def test_a_timeout_stops_the_line_s_other_variants():
    # Review of 2026-11-05: each CAS timeout costs the engine ~10 s, and the other draws time out too.
    engine = CannedEngine(lambda code, seed: (None, "CAS failed to return any data due to timeout."))
    shown = run_evals(engine, ["a: rand(3); block([i:0], while true do i:i+1, i)", "b: rand(3); b"])
    assert len(engine.rendered) == 2, "one render per line once the first variant times out"
    assert "  variant 1: the engine timed out" in shown and "variant 2" not in shown
    assert "(the other variants were not run)" in shown

    # A timeout on a later draw keeps the draws before it.
    late = CannedEngine(lambda code, seed: (None, "CAS failed to return any data due to timeout.") if seed == 2
                        else ("7", None))
    shown = run_evals(late, ["a: rand(9); a"])
    assert "  variant 1: 7\n  variant 2: the engine timed out" in shown and len(late.rendered) == 2


def test_an_error_names_the_author_s_code_without_html_or_the_wrapper():
    # Review of 2026-11-05: the engine's raw message for `[a, a+1` (as the local STACK-API gives it).
    raw = ('Error(s) in question-variables: You are closing <span class="stacksyntaxexample">(</span> before its '
           'contents are complete, in the expression: <span class="stacksyntaxexample">a:rand(2);\r\n'
           f'{VALUE_NAME}: ([a, a+1);</span>. (At about line 2 character 26.)')
    shown = run_evals(CannedEngine(lambda code, seed: (None, raw)), ["a:rand(2); [a, a+1"])
    variant = shown.splitlines()[2]
    assert "<span" not in variant and "&lt;" not in variant
    assert "a:rand(2); [a, a+1;" in variant and f"{VALUE_NAME}: (" not in variant.split(" (to show")[0]
    assert f"code ran your last statement as {VALUE_NAME}: (...)" in variant, "the wrapper explained, not hidden"
    plain = run_evals(CannedEngine(lambda code, seed: (None, "inpart: fell off the end.")), ["inpart([1], 2)"])
    assert "to show its value" not in plain, "no note when the wrapper isn't in the message"


def test_at_most_five_lines_are_run():
    engine = CannedEngine(lambda code, seed: ("1", None))
    shown = run_evals(engine, [f"{n}" for n in range(MAX_EVAL_LINES + 2)])
    assert shown.count("\nEVAL: ") == MAX_EVAL_LINES and len(engine.rendered) == MAX_EVAL_LINES
    assert f"(only the first {MAX_EVAL_LINES} EVAL lines were run)" in shown


def test_the_tool_is_for_small_steps_and_the_ai_author():
    """Every block of ours since 2026-11-29 (Michele: Small steps' tools, for any pipeline to turn on or not)."""
    tool = CODE_TOOLS["maxima_eval"]
    assert tool.module == "agents/maxima_eval.py" and tool.blocks == ("small_steps", "author", "finest")
