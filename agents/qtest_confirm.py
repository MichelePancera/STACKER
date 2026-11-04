"""
Adopting confirmed qtest observations into a draft's XML — the write-back
half of the qtest severity split (2026-08-13, see PROJECT_LOG.md).

When the STACK engine's outcome on a sub-full-marks test case differs from
what the test asserted, the mismatch no longer fails the build — it leaves
the check as a QtestObservation (agents/stack_api_client.py) and is resolved
at the Planner review. A verdict of "intended" means the engine's observed
outcome IS what the user wants: this module then rewrites that test case's
<expected> block so the expectation matches reality, before the question is
committed and merged. Without this step an approved question would carry
qtests that fail on every future run — the exact incoherence the split
exists to end.

Deliberately TEXT surgery on the XML, not an XML-parser round-trip: the
question documents carry CDATA blocks a generic parse/serialize cycle can
mangle (the same reason agents/question_fields_bridge.py splices text), and
the <expected> blocks being edited are plain values the assembler itself
wrote, so a targeted replace is exact. Anything NOT found raises ValueError
instead of skipping: the observations being applied came from testing this
very XML, so a miss means the document changed shape underneath us, and
silently skipping would be the silent-drop bug class this project has
already paid for twice (see PROJECT_LOG.md, SELF_FIX_DIFF entries).

The observed answer note is written as its TERMINAL element only ("prt1-1-F
| prt1-2-T" becomes "prt1-2-T"): the engine reports the full traversed path
but passes an expected note that appears WITHIN it (confirmed live
2026-08-10), and a path-shaped note would break the fields round-trip
machinery — the same reasoning, in the same direction, as
agents/prt_qtest_format.py's terminal-note rule.
"""

import re

from agents.stack_api_client import QtestObservation


def terminal_note(path_note: str) -> str:
    """
    The note the traversed path ENDED on — the only part a qtest expectation
    should assert (see module docstring).
    """
    parts = [part.strip() for part in str(path_note).split("|") if part.strip()]
    return parts[-1] if parts else ""


def _format_value(raw: str, what: str, observation: QtestObservation) -> str:
    """A score/penalty in the assembler's own 7-decimal style ("0.1" -> "0.1000000")."""
    try:
        return f"{float(str(raw).strip()):.7f}"
    except (TypeError, ValueError):
        raise ValueError(
            f"Cannot adopt test case {observation.testcase}, PRT '{observation.prt_name}': "
            f"its observed {what} ({raw!r}) is not a number."
        )


def _replace_tag(text: str, tag: str, value: str, observation: QtestObservation) -> str:
    pattern = re.compile(rf"<{tag}>.*?</{tag}>", re.DOTALL)
    if not pattern.search(text):
        raise ValueError(
            f"Test case {observation.testcase}'s <expected> block for PRT "
            f"'{observation.prt_name}' has no <{tag}> to rewrite."
        )
    return pattern.sub(f"<{tag}>{value}</{tag}>", text, count=1)


def _rewrite_expected_block(qtest_block: str, observation: QtestObservation) -> str:
    for match in re.finditer(r"<expected>.*?</expected>", qtest_block, re.DOTALL):
        expected_block = match.group(0)
        name_match = re.search(r"<name>\s*([^<]*?)\s*</name>", expected_block)
        if not name_match or name_match.group(1) != observation.prt_name:
            continue
        rewritten = expected_block
        rewritten = _replace_tag(
            rewritten, "expectedscore",
            _format_value(observation.observed_score, "score", observation), observation,
        )
        rewritten = _replace_tag(
            rewritten, "expectedpenalty",
            _format_value(observation.observed_penalty, "penalty", observation), observation,
        )
        rewritten = _replace_tag(
            rewritten, "expectedanswernote", terminal_note(observation.observed_note), observation,
        )
        return qtest_block[:match.start()] + rewritten + qtest_block[match.end():]
    raise ValueError(
        f"Test case {observation.testcase} has no <expected> block for PRT "
        f"'{observation.prt_name}' — cannot adopt its observed outcome."
    )


def _apply_one(xml: str, observation: QtestObservation) -> str:
    if observation.invalid or observation.observed_score is None:
        # The executor already refuses 'intended' on an invalid observation
        # (agents/planner.py); this guard keeps the invariant local too —
        # there is no outcome to adopt.
        raise ValueError(
            f"Test case {observation.testcase}, PRT '{observation.prt_name}': the entered "
            f"value was invalid, so there is no observed outcome to adopt."
        )
    for match in re.finditer(r"<qtest>.*?</qtest>", xml, re.DOTALL):
        qtest_block = match.group(0)
        case_match = re.search(r"<testcase>\s*([^<]*?)\s*</testcase>", qtest_block)
        if not case_match or case_match.group(1) != observation.testcase:
            continue
        return xml[:match.start()] + _rewrite_expected_block(qtest_block, observation) + xml[match.end():]
    raise ValueError(
        f"No <qtest> block with <testcase>{observation.testcase}</testcase> found — "
        f"cannot adopt its observed outcome."
    )


def apply_confirmed_expectations(xml: str, confirmed: list) -> str:
    """
    Rewrite each confirmed observation's <expected> values (score, penalty,
    terminal answer note) to what the engine actually reported. `confirmed`
    is the QtestObservations whose review verdict was "intended" — the
    caller (agents/planned_authoring.py / agents/multilingual_pass.py)
    filters by verdict; this function adopts unconditionally. Raises
    ValueError on anything it cannot locate (see module docstring for why
    that is never a silent skip).
    """
    for observation in confirmed:
        xml = _apply_one(xml, observation)
    return xml
