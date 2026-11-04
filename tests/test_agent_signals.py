"""
The structured blocks agents use to signal decisions to their
orchestration loops — Planner's DECISION:/CONFIRMED, the Author's
diff-or-rewrite.

WHY THIS FILE IS THE MOST VALUABLE ONE HERE:
Every confirmed live bug in this project's history that wasn't a git or
prompt problem was one of these parsers being slightly wrong, and each was
found by a real run going wrong rather than by anyone reading the code:

- Planner approved a plan but omitted the REVISED_PLAN line; the
  all-five-fields check missed the decision, the loop asked for more input,
  and the user's "exit" closed the PR that had just been approved (first
  live run).
- ADDITIONAL LANGUAGES captured everything to the end of the message, so a
  trailing check-in question became a "language" (2026-07-13).
- Hiding any message containing a decision block would have deleted real
  Planner prose, including a 4,000-char diagnosis of a genuine build bug
  (2026-07-16).

Each test below pins one of those. They're cheap to run and they're the
difference between "we fixed that once" and "it can't come back".

CONCIERGE USED TO BE HERE TOO, AND ISN'T ANYMORE (2026-07-31):
Its four decisions became typed tool calls, so there is no Concierge block
left to parse. The three live bugs those tests pinned are worth recording
even though the tests are gone, because they are the case FOR the
conversion rather than casualties of it: a proposal ("here's the plan:
**MODE: EDIT**, ... ready?") parsed as a final decision before the user
replied, with the path capture swallowing the rest of the message
(2026-07-14); a real, complete decision rejected because one sentence of
ordinary prose preceded it (2026-07-17); and a chained second block
silently never executed, leaving the run waiting on a human who was never
asked (2026-07-19). None of the three is expressible now — a tool call is
either made or it isn't. They were deleted rather than adapted because no
version of the current design could make them right; what replaced them
lives in tests/test_concierge.py and tests/test_concierge_session.py.
"""

from agents.planner import split_additional_languages, split_reference_pointers
from agents.retriever import partition_sheet_paths
from agents.planner import (
    build_planning_signal_executor, build_review_signal_executor,
)
from agents.question_editor import human_readable_part_of_change, parse_proposed_change


# --- Planner: decisions arrive as tool calls (since 2026-08-10) -------------
#
# The text-marker protocol these tests used to cover (DECISION blocks,
# CONFIRMED/ABANDON marker lines, the trailing settings split) produced more
# live parsing bugs than any other surface in the project. What replaced it
# is deterministic code fed by schema-validated tool input; what's worth
# pinning now is that the executors turn tool input into exactly the shapes
# the session loops and agents/planned_authoring.py act on.

def test_finalize_plan_lands_the_plan_and_settings_on_the_outcome():
    executor, outcome = build_planning_signal_executor()
    reply = executor("finalize_plan", {"plan": "GOAL: x\nSTRUCTURE: y", "agent_settings_change": "author=off"})
    assert outcome.finalized_plan == "GOAL: x\nSTRUCTURE: y"
    assert outcome.agent_settings_change == "author=off"
    assert "over" in reply, "the model must be told the conversation is ending"


def test_finalize_plan_without_the_plan_text_is_refused_not_recorded():
    """An empty plan argument would hand the build phase nothing — the model gets an error to react to, the loop sees no outcome."""
    executor, outcome = build_planning_signal_executor()
    reply = executor("finalize_plan", {"plan": "   "})
    assert outcome.finalized_plan is None
    assert "Error" in reply


def test_abandon_session_sets_the_outcome():
    executor, outcome = build_planning_signal_executor()
    executor("abandon_session", {})
    assert outcome.abandoned is True
    assert outcome.finalized_plan is None


def test_a_review_decision_arrives_as_a_parsed_decision():
    executor, outcome = build_review_signal_executor()
    executor("submit_review_decision", {
        "decision": "REJECT", "keep_draft": True, "feedback_to_author": "fix the tolerance",
    })
    d = outcome.review_decision
    assert d.decision == "REJECT"
    assert d.keep_draft is True
    assert d.feedback_to_author == "fix the tolerance"
    assert d.plan_changed is False


def test_pause_forces_keep_draft_in_code_not_just_in_the_schema_description():
    """'There is no start fresh for a paused session' used to be a prompt rule; a prompt rule can be violated, this line of code cannot."""
    executor, outcome = build_review_signal_executor()
    executor("submit_review_decision", {"decision": "PAUSE", "keep_draft": False})
    assert outcome.review_decision.keep_draft is True


def test_an_invalid_decision_value_is_refused_not_guessed():
    """The old parser resolved anything unrecognized to REJECT — a silent guess. The executor refuses instead, and the model retries."""
    executor, outcome = build_review_signal_executor()
    reply = executor("submit_review_decision", {"decision": "MAYBE", "keep_draft": True})
    assert outcome.review_decision is None
    assert "Error" in reply


def test_abandon_is_a_review_decision_value_not_a_separate_path():
    executor, outcome = build_review_signal_executor()
    executor("submit_review_decision", {"decision": "ABANDON", "keep_draft": False})
    assert outcome.review_decision.decision == "ABANDON"


def test_additional_languages_stops_at_the_section_end():
    """
    Confirmed real bug, 2026-07-13: this captured to the end of the
    message, so a trailing check-in question became a "language".
    """
    plan = (
        "GOAL: something\n\nADDITIONAL LANGUAGES: Italian, French\n\n"
        "Does that all look right to you?"
    )
    _rest, languages = split_additional_languages(plan)
    assert languages == ["Italian", "French"]


def test_additional_languages_none_means_no_languages():
    _rest, languages = split_additional_languages("GOAL: x\n\nADDITIONAL LANGUAGES: (none)")
    assert languages == []


def test_reference_pointers_are_split_off_the_plan_text():
    plan = "GOAL: x\nSTRUCTURE: y\n\nREFERENCE POINTERS:\n- stack-docs/CAS/Numerical_rounding.md\n"
    clean, recommended = split_reference_pointers(plan)
    assert "REFERENCE POINTERS" not in clean
    assert "stack-docs/CAS/Numerical_rounding.md" in recommended


def test_reference_pointers_carry_both_cheat_sheets_and_on_demand_docs():
    """
    Since 2026-07-31 Planner names cheat-sheets here as well as full docs, in
    one list — the split by kind happens downstream, by resolving each path
    against the real sheet corpus (agents/retriever.py's
    partition_sheet_paths). This parser stays deliberately dumb about kind:
    its job is only to lift the section off the plan.
    """
    plan = (
        "GOAL: x\n\nREFERENCE POINTERS:\n"
        "- Authoring/Answer_Tests/Grading_recipes.md\n"
        "- stack-docs/Specialist_tools/JSXGraph/Binding.md — needs to persist across submission\n"
    )
    _clean, recommended = split_reference_pointers(plan)
    assert recommended == [
        "Authoring/Answer_Tests/Grading_recipes.md",
        "stack-docs/Specialist_tools/JSXGraph/Binding.md",
    ]

    sheets, on_demand = partition_sheet_paths(recommended)
    assert sheets == ["Authoring/Answer_Tests/Grading_recipes.md"]
    assert on_demand == ["stack-docs/Specialist_tools/JSXGraph/Binding.md"]


# --- Planner — plan-confirmation's AGENT_SETTINGS_CHANGE (2026-07-19) -------
#
# Same field, same purpose as the review conversation's own (see
# agents/planner.py's ParsedPlannerDecision), now also reachable right after
# CONFIRMED_MARKER — see agents/planning_session.py's run_planning_session()
# and agents/planned_authoring.py's targeted build-round pause, which is
# what this whole field exists to feed.

# --- Author ----------------------------------------------------------------

def test_a_full_rewrite_is_recognized_as_fields():
    change = parse_proposed_change("QUESTIONTEXT:\n<p>hi</p>\n\nQUESTIONVARIABLES:\nta1: 2;\n")
    assert change.format == "full"
    assert change.full_fields.startswith("QUESTIONTEXT:")


def test_a_diff_is_parsed_into_edits():
    change = parse_proposed_change('[{"old_string": "a", "new_string": "b"}]')
    assert change.format == "diff"
    assert len(change.edits) == 1
    assert change.edits[0].old_string == "a"


def test_a_diff_labelled_with_the_formats_name_is_still_a_diff():
    """Live 2026-10-02: the Author wrote "DIFF: [...]", which read as a broken fields block and cost a round."""
    change = parse_proposed_change('DIFF: [{"old_string": "a", "new_string": "b"}]')
    assert change.format == "diff"
    assert change.edits[0].new_string == "b"
    assert parse_proposed_change("FULL:\nQUESTIONTEXT:\n<p>hi</p>\n").full_fields.startswith("QUESTIONTEXT:")


def test_author_deviations_survive_but_the_payload_does_not():
    """
    Confirmed real, 2026-07-16: 6 of 40 Author replies carry a DEVIATIONS
    note flagging departures from the plan, several non-negotiable. Hiding
    Author wholesale (the obvious fix for the XML walls) would have
    deleted exactly those warnings.
    """
    reply = (
        '[{"old_string": "a", "new_string": "b"}]\n\n'
        "DEVIATIONS:\n- From STRUCTURE (non-negotiable): used a radio, not a dropdown."
    )
    visible = human_readable_part_of_change(reply)
    assert "non-negotiable" in visible
    assert "old_string" not in visible


def test_a_plain_diff_with_no_deviations_shows_nothing():
    assert human_readable_part_of_change('[{"old_string": "a", "new_string": "b"}]') == ""


def test_a_plain_rewrite_with_no_deviations_shows_nothing():
    assert human_readable_part_of_change("QUESTIONTEXT:\n<p>hi</p>\n") == ""
