"""
No silent loss of marks (Michele, 2026-10-22; one of the earlier project's lessons he
picked on 2026-10-19).

WHY. A student who loses marks should be told something: a hint on the
method, not the answer. 51 branches of the Linear Algebra batch scored less
than 1 with no feedback at all, found by hand; nothing checked it.

WHAT IT DOES. For each PRT, every way through the tree that ends with less
than full marks (agents/prt_qtest_format.score_routes) must pass a branch
with feedback text. A route whose score depends on a variable is skipped.
An answer test's own feedback (FacForm's "not factored") is not counted: it
says what is wrong with the form, not how to get there.

A DEFAULT, NOT A RULE. A person's rules or their instructions may want no
hints (an exam, a question that only marks). The Planner, which reads both,
then writes `Silent marks: allowed` in the plan's FEEDBACK, and this check
is off for that question. On an edit, only the PRTs the edit changes are
checked, so an old question is brought up to the rule part by part.
"""

import re

from agents.author_fields import _TOP_LEVEL_KEYWORDS
from agents.prt_qtest_format import parse_prt_spec, score_routes
from agents.text_sections import iter_top_level_blocks

SILENT_MARKS_ALLOWED = re.compile(r"silent marks:\s*allowed", re.IGNORECASE)
_TAG = re.compile(r"<[^>]+>")


def _says_something(feedback: str) -> bool:
    return bool(_TAG.sub("", feedback or "").replace("&nbsp;", "").strip())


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


def silent_mark_problems(candidate_fields: str, existing_fields: str = "", plan: str = "") -> list:
    """One line per PRT with a way to lose marks that tells the student nothing ([] when there is none)."""
    if SILENT_MARKS_ALLOWED.search(plan or ""):
        return []
    unchanged = _prt_blocks(existing_fields)
    problems = []
    for label, body in _prt_blocks(candidate_fields).items():
        if unchanged.get(label, "").strip() == body.strip():
            continue
        try:
            spec = parse_prt_spec(label[len("PRT "):].strip(), body)
        except ValueError:
            continue  # the format check reports it
        silent = []
        for route in score_routes(spec):
            if route.score is None or route.score >= 1 - 1e-9:
                continue
            if any(_says_something(node.truefeedback if branch == "T" else node.falsefeedback)
                   for node, branch in route.steps):
                continue
            steps = " → ".join(f"node {node.name} {'true' if branch == 'T' else 'false'}" for node, branch in route.steps)
            silent.append(f"{steps} ({route.score:g})")
        if silent:
            problems.append(
                f"PRT {spec.name}: an answer ending {'; '.join(silent)} loses marks and is told nothing. "
                f"Give a branch on each of these routes a short hint on the method (TRUEFEEDBACK/FALSEFEEDBACK), "
                f"not the answer."
            )
    return problems
