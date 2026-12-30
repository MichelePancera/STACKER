"""
agents/unknown_functions.py (2026-10-21): a function neither Maxima nor STACK
has is named before the STACK-API check, because Maxima itself never stops
on one (`setequal` cost 8 failed checks on 2026-09-02).
"""

import re

from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.authoring_loop import propose_and_validate_question
from agents.question_fields_bridge import apply_fields_to_xml
from agents.stack_api_client import StackApiCheckResult
from agents.unknown_functions import called_names, unknown_function_problems
from tests.conftest import FakeResponse


class _Engine:
    """Answers the fboundp probe as the engine would: every name is a function but the ones in `missing`."""

    def __init__(self, missing=()):
        self.missing = set(missing)
        self.asked = []
        self.checks = []

    def render(self, xml):
        names = re.findall(r"fboundp\('([A-Za-z_%][A-Za-z0-9_%]*)\)", xml)
        self.asked.append(names)
        answers = ",".join("false" if name in self.missing else "true" for name in names)
        return {"questionrender": f"<p>FBPROBE[{answers}]FBPROBE What is it?</p>"}, None

    def check_question(self, xml):
        self.checks.append(xml)
        return StackApiCheckResult(passed=True, messages=["ok"])


FIELDS = """QUESTIONVARIABLES:
proj(u, v, [sp]) := block(sp: first(sp), sp(v, u)/sp(u, u)*u);
f: lambda([t], t^2);
d: f(2) + proj(a, b, g);
ok: if setequal({1}, {1}) then 1 else 0;
u: stackunits(3, m);

PRT prt_ans1:
FEEDBACKVARIABLES:
s: subtract(setify(listify(ans1)), {x});
NODE 0:
TANS: ta1
"""


def test_only_calls_the_question_doesnt_define_and_stack_doesnt_list_go_to_the_engine():
    calls = called_names(FIELDS)
    # proj and f are defined here, sp is proj's parameter, stackunits and
    # setify are in STACK's map, `if` is a keyword.
    assert set(calls) == {"setequal", "subtract"}, calls
    assert calls["subtract"] == "PRT prt_ans1 FEEDBACKVARIABLES"


def test_a_name_the_engine_says_is_no_function_is_a_problem():
    xml = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "q")
    engine = _Engine(missing={"setequal"})
    problems = unknown_function_problems(FIELDS, xml, engine)
    assert engine.asked == [["setequal", "subtract"]]
    assert len(problems) == 1
    assert problems[0].startswith("`setequal(` in QUESTIONVARIABLES: neither Maxima nor STACK has a function setequal")


def test_no_engine_no_problem():
    """A draft that doesn't render, or a test double with no render, gets nothing from this check."""
    xml = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "q")
    assert unknown_function_problems(FIELDS, xml, object()) == []
    assert unknown_function_problems(FIELDS, xml, None) == []


def test_in_the_loop_an_unknown_function_costs_a_free_retry():
    with_setequal = FIELDS_FORMAT_EXAMPLE.replace("ta1: 2*a*x+b;", "ta1: 2*a*x+b;\nok: setequal({1}, {1});")
    engine = _Engine(missing={"setequal"})
    replies = [with_setequal, FIELDS_FORMAT_EXAMPLE]

    class Backend:
        calls = []

        def generate(self, **kwargs):
            self.calls.append(kwargs)
            return FakeResponse(text=replies.pop(0), agent_label="author")

    backend = Backend()
    result = propose_and_validate_question(backend, "topic", "", "write it", "Q", stack_api_client=engine)

    assert result.succeeded and result.rounds_used == 1
    assert len(engine.checks) == 1, "only the fixed draft reaches the STACK-API check"
    assert "neither Maxima nor STACK has a function setequal" in backend.calls[1]["user_message"]


def test_stacks_real_intervals_are_known():
    """They have a display and no definition, so the engine says "no function" (T50, 2026-12-30)."""
    fields = FIELDS + "\nQUESTIONVARIABLES:\nta: oo(1, inf);\ntb: %union(cc(1,2), oc(3,4), co(5,6));\ntc: notafunction(2);\n"
    assert {"oo", "cc", "oc", "co"}.isdisjoint(called_names(fields))
