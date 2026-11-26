"""
No full marks for form alone (issue #29, Michele 2026-11-11).

WHY. Some answer tests look only at the form or the type of the student's
answer, never at whether it is right: LowestTerms, Expanded, SigFigsStrict,
SameType, AddConst, Validator (agents/answer_tests.py, FORM_ONLY_TESTS). If
such a test's true branch already ends with full marks, a WRONG answer written
in the right form scores 1. The Erasmus-CTM project found exactly this in a
published STACK question, AlgMap-2.5: LowestTerms before AlgEquiv, its true
branch worth 1, so 123/127 got full marks.

WHAT IT DOES. For each PRT, every way through the tree that ends with full
marks (agents/prt_qtest_format.score_routes) must pass the TRUE branch of at
least one node that looks at the student's answer with a test that compares
it with something (AlgEquiv, FacForm, NumRelative, ...). A false branch
doesn't count: "not equal to the common mistake" says nothing in the answer's
favour. A route whose score depends on a variable is skipped, as in
agents/silent_marks.py.

GATES ARE NOT JUDGEMENTS. A node whose SANS and TANS never mention an input
(directly or through a feedback variable built from one) asks about the
variant, not the answer: `applicable1: is(ncrit=1)`, full marks when the part
doesn't apply (the sweep of 2026-11-11 found it in the Test bank's
cubic_critical_points_classification). A route that never looks at the answer
is left alone, and a gate's true branch doesn't count as checking the answer.

A DEFAULT, NOT A RULE. A question may want form alone ("write ANY fraction
in lowest terms"). The Planner then writes `Form only: allowed` in the plan,
and this check is off for that question; in Small steps, an answer box that
counts as right whatever "has the property: ..." does the same. On an edit, only the PRTs the edit
changes are checked.

KNOWN LIMIT. A form check written with a comparing test, AlgEquiv(lowesttermsp(ans1), true)
as STACK's docs suggest, counts as a comparison: the check can't tell a
predicate from a value, and it never blocks a question it can't read.
"""

import re

from agents.answer_tests import form_only_test
from agents.author_fields import _TOP_LEVEL_KEYWORDS
from agents.prt_qtest_format import parse_prt_spec, score_routes
from agents.text_sections import iter_top_level_blocks

# The opt-out: our Planner writes `Form only: allowed` in the plan; Small steps' plan says it with an answer
# box whose "Counts as right" is "has the property: <in words>" (agents/plan_form.py's ACCEPT_MENU), where
# any answer with the property is right and there is no single model answer to compare with (2026-11-11).
FORM_ONLY_ALLOWED = re.compile(r"form only:\s*allowed|has the property:", re.IGNORECASE)


def _prt_blocks(fields: str) -> dict:
    """
    The PRT blocks of the fields, each ending where the next top-level block starts. Splitting at PRT
    headers alone (until 2026-11-26) gave the last PRT everything after it, the test cases included, so it
    never read and was skipped without a word: in the Author's usual order (PRTs, then QTESTs) the last
    PRT was never checked (found writing tests/test_pipeline_steps.py, issue #66).
    """
    try:
        return {label: body for label, body in iter_top_level_blocks(fields or "", _TOP_LEVEL_KEYWORDS)
                if label.split()[0] == "PRT"}
    except ValueError:
        return {}


_WORD = r"(?<![\w%]){}(?![\w])"
_ASSIGNMENT = re.compile(r"^\s*([A-Za-z_%]\w*)\s*:(?!=)\s*(.*)$", re.S)


def _input_names(fields: str) -> set:
    return set(re.findall(r"\[\[input:(\w+)\]\]", fields or "")) | set(re.findall(r"^INPUT (\w+):", fields or "", re.M))


def _mentions(text: str, names: set) -> bool:
    return any(re.search(_WORD.format(re.escape(name)), text or "") for name in names)


def _answer_names(inputs: set, feedbackvariables: str) -> set:
    """The inputs, and every feedback variable built from one (followed to the end of the chain)."""
    names = set(inputs)
    assignments = [m.groups() for m in (_ASSIGNMENT.match(part) for part in (feedbackvariables or "").split(";")) if m]
    grew = True
    while grew:
        grew = False
        for name, expression in assignments:
            if name not in names and _mentions(expression, names):
                names.add(name)
                grew = True
    return names


def form_only_mark_problems(candidate_fields: str, existing_fields: str = "", plan: str = "") -> list:
    """One line per PRT with a way to full marks that never checks the answer is right ([] when there is none)."""
    if FORM_ONLY_ALLOWED.search(plan or ""):
        return []
    unchanged = _prt_blocks(existing_fields)
    inputs = _input_names(candidate_fields)
    problems = []
    for label, body in _prt_blocks(candidate_fields).items():
        if unchanged.get(label, "").strip() == body.strip():
            continue
        try:
            spec = parse_prt_spec(label[len("PRT "):].strip(), body)
        except ValueError:
            continue  # the format check reports it
        names = _answer_names(inputs, spec.feedbackvariables)
        # With no input to be found, every node counts as looking at the answer: the check never goes quiet by mistake.
        looks = (lambda node: True) if not inputs else (lambda node: _mentions(node.sans, names) or _mentions(node.tans, names))
        unchecked, form_tests = [], []
        for route in score_routes(spec):
            if route.score is None or route.score < 1 - 1e-9:
                continue
            if not any(looks(node) for node, _branch in route.steps):
                continue  # only gates on the variant: not a judgement on the answer
            if any(branch == "T" and looks(node) and not form_only_test(node.test, node.testoptions)
                   for node, branch in route.steps):
                continue
            unchecked.append(" → ".join(f"node {node.name} {'true' if branch == 'T' else 'false'}"
                                        for node, branch in route.steps))
            form_tests += [node.test for node, branch in route.steps if branch == "T" and looks(node)
                           and form_only_test(node.test, node.testoptions) and node.test not in form_tests]
        if unchecked:
            why = (f"{', '.join(form_tests)} only looks at its form" if form_tests
                   else "it gets there through false branches only")
            problems.append(
                f"PRT {spec.name}: an answer ending {'; '.join(unchecked)} gets full marks, but no node on the way "
                f"checks it is right ({why}), so a wrong answer in the right form scores 1. "
                f"Check the value first (e.g. AlgEquiv against the model answer) and test the form on its true branch, "
                f"or make the form test's true branch lead on to the value test."
            )
    return problems
