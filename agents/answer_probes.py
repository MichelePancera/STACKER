"""
Other answers, graded by STACK's engine, for the review (2026-10-20,
evening; PROJECT_LOG.md of that day).

WHY. The Planner reviews a draft by reading it, and asserts how the grading
behaves without trying it: that day one claimed a factored wrong answer
would fall silent on a node it never reaches (FacForm also checks
equivalence), and none could say whether a correct answer written another
way keeps its marks, which for an exam is the costliest failure there is
(a correct answer marked wrong). The engine can say, so it does: each
algebraic or numerical input's model answer is submitted expanded,
factored and simplified, and so is 0, and the summary lists what each
scored, with the note of the branch it ended on. Then the routes of each
PRT that neither a test case nor one of these answers reaches: a mistake
branch nothing reaches is a branch nobody has seen work.

HOW. One /test call, on one seed: the question's own test cases replaced by
one case per answer tried, the probed input set to it and every other
algebraic or numerical input to its model answer (so a PRT reading several
inputs still runs). The cases expect score 0, and the real score is read
off each outcome, as in agents/syntax_hint_check.py. An engine error leaves
the section out: this is an aid for the reviewer, never a reason to fail
a build.
"""
from typing import Optional
from xml.sax.saxutils import escape

from agents.question_model import parse_question_xml
from agents.syntax_hint_check import _QTEST_BLOCK, _reads

# Test case numbers well clear of the question's own and of the hint check's.
_FIRST_CASE = 9101
_PROBED_TYPES = {"algebraic", "numerical", "units"}
# What is tried on each input, as (how the summary names it, the CAS recipe
# on the model answer). Qtest values run with simplification off, so each
# recipe is wrapped in ev(..., simp) to actually compute.
_FORMS = (
    ("the model answer expanded", "ev(expand({tans}), simp)"),
    ("the model answer factored", "ev(factor({tans}), simp)"),
    ("the model answer simplified", "ev(fullratsimp({tans}), simp)"),
    ("0", "0"),
)


def _answer_note(prt: str, node, branch: str) -> str:
    """The note a route ends with: the node's own, or STACK's '<prt>-<node+1>-<T|F>'."""
    own = node.trueanswernote if branch == "T" else node.falseanswernote
    return own or f"{prt}-{node.name + 1}-{branch}"


def _probes(xml: str) -> tuple:
    """(cases, other inputs' model answers): one case per (input, form) worth trying."""
    model = parse_question_xml(xml)
    probed = [item for item in model.inputs if item.type in _PROBED_TYPES and item.tans.strip()]
    cases = []
    for item in probed:
        prts = [
            prt.name for prt in model.prts
            if _reads(prt.feedback_variables, item.name)
            or any(_reads(node.sans, item.name) or _reads(node.tans, item.name) for node in prt.nodes)
        ]
        if not prts:
            continue
        for label, recipe in _FORMS:
            cases.append((item.name, label, recipe.format(tans=item.tans.strip()), prts))
    others = {item.name: item.tans.strip() for item in probed}
    return cases, others


def _xml_with_probes(xml: str, cases: list, others: dict) -> str:
    """The question on its first seed, its test cases replaced by the probes."""
    from agents.stack_api_client import _DEPLOYED_SEED, _xml_with_seeds, ensure_deployed_seed, explicit_specificfeedback
    xml = ensure_deployed_seed(explicit_specificfeedback(xml))
    seeds = _DEPLOYED_SEED.findall(xml)
    xml = _xml_with_seeds(xml, seeds[:1])
    blocks = []
    for number, (name, _label, recipe, prts) in enumerate(cases, start=_FIRST_CASE):
        inputs = [(name, recipe)] + [(other, tans) for other, tans in others.items() if other != name]
        testinputs = "".join(
            f"\n  <testinput>\n    <name>{input_name}</name>\n    <value>{escape('CT:{#' + value + '#}')}</value>\n  </testinput>"
            for input_name, value in inputs
        )
        expected = "".join(
            f"\n  <expected>\n    <name>{prt}</name>\n    <expectedscore>0</expectedscore>"
            f"\n    <expectedpenalty>0</expectedpenalty>\n    <expectedanswernote></expectedanswernote>\n  </expected>"
            for prt in prts
        )
        blocks.append(f"<qtest>\n  <testcase>{number}</testcase>{testinputs}{expected}\n</qtest>")
    return _QTEST_BLOCK.sub("", xml).replace("</question>", "\n".join(blocks) + "\n</question>", 1)


def _probe_lines(reply: dict, cases: list) -> tuple:
    """(one line per distinct answer tried, every answer note the probes reached)."""
    from agents.stack_api_client import _as_dict, _observed_notes
    lines, reached, seen = [], set(), set()
    results = _as_dict(reply.get("results", {}))
    first_seed = next(iter(results.values()), {}) if results else {}
    outcomes = _as_dict((first_seed or {}).get("outcomes", {}))
    for number, (name, label, _recipe, _prts) in enumerate(cases, start=_FIRST_CASE):
        outcome = outcomes.get(str(number)) or outcomes.get(number)
        if not outcome:
            continue
        detail = _as_dict(outcome.get("inputs", {})).get(name, {})
        entered = str(detail.get("inputentered", "") or "").strip()
        if (name, entered) in seen:
            continue  # the same answer under another recipe (e.g. already expanded)
        seen.add((name, entered))
        if str(detail.get("inputstatus", "")).strip().lower() == "invalid":
            lines.append(f"  {name} = {entered or '?'} ({label}): invalid for the input")
            continue
        graded = []
        for prt_name, prt_outcome in _as_dict(outcome.get("outcomes", {})).items():
            notes = _observed_notes(prt_outcome or {})
            if notes:
                reached.add(notes[-1])
            score = (prt_outcome or {}).get("score")
            graded.append(f"{prt_name} {score if score is not None else 'did not run'}"
                          + (f" ({notes[-1]})" if notes else ""))
        lines.append(f"  {name} = {entered} ({label}): " + ", ".join(graded))
    return lines, reached


def unreached_routes(xml: str, reached_notes: set, only_scoring: bool = False) -> list:
    """
    Each PRT route whose final note no test case expects and no probe reached,
    one line each, in the score table's words. [] when the XML doesn't read.
    `only_scoring` keeps just the routes that give marks (a score above 0, or
    one that depends on a variable): see unseen_mark_problems below.
    """
    from agents.prt_qtest_format import score_routes
    from agents.question_views import spec_from_prt_model
    try:
        model = parse_question_xml(xml)
    except Exception:  # noqa: BLE001 - an aid for the reviewer
        return []
    expected = {expect.answer_note.strip() for case in model.qtests for expect in case.expected if expect.answer_note}
    lines = []
    for prt in model.prts:
        try:
            spec = spec_from_prt_model(prt)
        except Exception:  # noqa: BLE001
            continue
        for route in score_routes(spec):
            node, branch = route.steps[-1]
            note = _answer_note(spec.name, node, branch)
            if note in expected or note in reached_notes:
                continue
            if only_scoring and route.score is not None and route.score <= 1e-9:
                continue
            path = " → ".join(f"node {n.name} {'true' if b == 'T' else 'false'}" for n, b in route.steps)
            what = f" ({node.description})" if node.description else ""
            lines.append(f"  {spec.name}: {path}{what}")
    return lines


# The build's message when a route that gives marks has no test case.
UNSEEN_MARKS_MESSAGE = (
    "These routes give marks, but no test case reaches them, so nobody has seen them give the right "
    "marks:\n{routes}\nAdd a test case for each: answers that reach it, with the expected score. Work out "
    "those answers and the score from the question itself (what a student doing it would get), not from "
    "the PRT's own formula."
)


def unseen_mark_problems(xml: str, seen: frozenset = frozenset()) -> list:
    """
    A blocking check, run on a draft after the build has tried its own
    answers and kept them as test cases (agents/qtest_observation.py).

    WHY (live tests of 2026-11-09): both follow-through bugs of that day hid
    on a route that gives marks. In the first, the route "right for the
    student's own points" was reached by no test case and gave full marks to
    a negative area; the review listed it as unreached and the build passed
    anyway. A wrong answer that gets marks is caught only by a case that
    reaches the route and says what it should give.

    One problem naming every such route, or [] when there is none (or the
    XML doesn't read: the other checks report that). `seen`: answer notes the
    build saw reached on some variants only, in its table for the review
    (qtest_observation's Observation.seen): a route that depends on the draw
    can have no fixed test case (B80 on Haiku, 2026-11-24 night).
    """
    unseen = unreached_routes(xml, set(seen), only_scoring=True)
    return [UNSEEN_MARKS_MESSAGE.format(routes="\n".join(unseen))] if unseen else []


def answer_probes(stack_api_client, xml: Optional[str]) -> str:
    """The review summary's section on other answers and unreached routes ("" when there is nothing to say)."""
    if stack_api_client is None or not xml:
        return ""
    try:
        cases, others = _probes(xml)
    except Exception:  # noqa: BLE001 - an aid for the reviewer, never a reason to fail the build
        return ""
    lines, reached = [], set()
    if cases:
        try:
            reply, error = stack_api_client.test(_xml_with_probes(xml, cases, others))
            if error is None and reply and not reply.get("isupgradeerror"):
                lines, reached = _probe_lines(reply, cases)
        except Exception:  # noqa: BLE001 - an aid for the reviewer, never a reason to fail the build
            return ""
    unreached = unreached_routes(xml, reached) if (lines or not cases) else []
    parts = []
    if lines:
        parts.append(
            "Other answers, graded by STACK's engine on one variant (a correct answer written another way "
            "should keep its marks unless the plan asks for that form):\n" + "\n".join(lines)
        )
    if unreached:
        parts.append(
            "Routes no test case and none of these answers reach (nobody has seen them work):\n"
            + "\n".join(unreached)
        )
    return "\n\n".join(parts)
