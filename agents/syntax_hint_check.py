"""
A syntax hint that is itself a correct answer (live test of 2026-10-20,
afternoon; PROJECT_LOG.md of that day).

An input's syntax hint is shown in its box before the student types: as the
box's text (syntaxattribute 0, STACK's default), or as a greyed placeholder
(1). That day a merged question opened with `(n+1)^2`, the answer, already in
its box: the student only had to press Check. Neither the qtests (which never
submit the hint) nor the Planner (one line in ~300 of XML) saw it.

So the build submits each hint as the student's answer, on the same seeds as
the qtests, and refuses the question when a PRT that reads that input gives
it full marks. One extra local /test call, only for a question with a hint.

How the hint is submitted: one test case per hinted input, the input set to
the hint as typed, the other inputs left blank. A PRT that reads only that
input runs; one that also needs another input doesn't, so a hint that is
right only together with another answer is not caught (rare, and never a
false refusal). The cases expect score 0, so a full-marks hint shows up as a
mismatch with its real score.
"""
import re
from xml.sax.saxutils import escape

from agents.question_model import parse_question_xml

# Test case numbers well clear of the question's own (the Author numbers from 1).
_FIRST_CASE = 9001
_QTEST_BLOCK = re.compile(r"\s*<qtest>.*?</qtest>", re.S)
_CASTEXT_VALUE = re.compile(r"\{[@#](.*?)[@#]\}", re.S)


def _reads(text: str, name: str) -> bool:
    """Does this Maxima text use the variable `name` (a whole word, not part of `ans10`)?"""
    return re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", text or "") is not None


def hinted_inputs(xml: str) -> list:
    """
    (input name, hint, PRT names that read the input) for each input whose
    syntax hint is not empty. [] when there is none, or the XML doesn't read.
    """
    try:
        model = parse_question_xml(xml)
    except Exception:  # noqa: BLE001 - nothing to check is not a failure of this check
        return []
    found = []
    for item in model.inputs:
        hint = next((option.content.strip() for option in item.options if option.tag == "syntaxhint"), "")
        if not hint:
            continue
        prts = [
            prt.name for prt in model.prts
            if _reads(prt.feedback_variables, item.name)
            or any(_reads(node.sans, item.name) or _reads(node.tans, item.name) for node in prt.nodes)
        ]
        if prts:
            found.append((item.name, hint, prts))
    return found


def as_test_value(hint: str) -> str:
    """
    The hint as a test input. A hint may be CASText (`{#ta#}`, `{#a#}*x^2`),
    which STACK evaluates before putting it in the box; a test input is
    already Maxima evaluated with the question variables, so `{#e#}` becomes
    `(e)`. Submitted as written, `{#...#}` was an invalid answer and a hint
    giving the answer away passed (TODO 2026-10-20; fixed 2026-10-22).
    """
    return _CASTEXT_VALUE.sub(lambda match: f"({match.group(1).strip()})", hint)


def latex_hint_problems(hinted: list) -> list:
    """
    Retry feedback for a hint with `{@...@}`. STACK puts its LaTeX source in
    the box, e.g. `\\({{\\left(n+1\\right)}^2}\\)` for `{@ta1@}` (checked on
    the STACK-API, 4.13, 2026-10-22), so the student starts from text that
    is no answer at all. `{#...#}` puts the plain value.
    """
    return [
        f"Input {name}: its syntax hint `{hint}` uses {{@...@}}, which puts LaTeX source into the "
        f"box. Use {{#...#}} for a value, or plain text."
        for name, hint, _prts in hinted if "{@" in hint
    ]


def xml_submitting_hints(xml: str, hinted: list) -> str:
    """The question with its own test cases replaced by one case per hinted input (see the module docstring)."""
    cases = []
    for number, (name, hint, prts) in enumerate(hinted, start=_FIRST_CASE):
        hint = as_test_value(hint)
        expected = "".join(
            f"\n  <expected>\n    <name>{prt}</name>\n    <expectedscore>0</expectedscore>"
            f"\n    <expectedpenalty>0</expectedpenalty>\n    <expectedanswernote></expectedanswernote>\n  </expected>"
            for prt in prts
        )
        cases.append(
            f"<qtest>\n  <testcase>{number}</testcase>\n  <description>syntax hint of {name}</description>"
            f"\n  <testinput>\n    <name>{name}</name>\n    <value>{escape(hint)}</value>\n  </testinput>"
            f"{expected}\n</qtest>"
        )
    without_own = _QTEST_BLOCK.sub("", xml)
    return without_own.replace("</question>", "\n".join(cases) + "\n</question>", 1)


def hint_problems(test_reply: dict, hinted: list) -> list:
    """
    Retry feedback, one line per hinted input that a PRT gives full marks on
    any seed ([] when none does). Reads the real score off each case's
    outcome, whatever the case expected.
    """
    by_case = {str(number): entry for number, entry in enumerate(hinted, start=_FIRST_CASE)}
    full_marks = {}  # input name -> (hint, PRT name)
    results = test_reply.get("results") or {}
    for seed_result in (results.values() if isinstance(results, dict) else results):
        outcomes = (seed_result or {}).get("outcomes") or {}
        for testcase, outcome in (outcomes.items() if isinstance(outcomes, dict) else []):
            entry = by_case.get(str(testcase))
            if entry is None:
                continue
            prt_outcomes = (outcome or {}).get("outcomes") or {}
            for prt_name, prt_outcome in (prt_outcomes.items() if isinstance(prt_outcomes, dict) else []):
                try:
                    score = float((prt_outcome or {}).get("score"))
                except (TypeError, ValueError):
                    continue  # the hint was invalid, or the PRT didn't run: not an answer
                if score >= 1 - 1e-9:
                    full_marks.setdefault(entry[0], (entry[1], prt_name))
    return [
        f"Input {name}: its syntax hint `{hint}` is itself a correct answer ({prt} gives it full marks), "
        f"and the student sees it in the box before answering. Leave SYNTAXHINT empty, or show only "
        f"the syntax with letters or numbers that are not the answer."
        for name, (hint, prt) in full_marks.items()
    ]
