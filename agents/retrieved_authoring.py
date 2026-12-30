"""
The build phase: Retriever -> Author <-> STACK-API, entirely in memory.

WHAT THIS DOES:
One call to build_question() takes a plan (and, for an edit, the question's
current fields) and returns a finished draft or an honest failure. Inside,
it is two agents and one bounded loop:

1. The Retriever (agents/retriever.py) reads the plan and picks which
   cheat-sheets this particular question's constructs need. Those sheets
   are pasted, verbatim, into the Author's message.
2. The Author writes the WHOLE question — content fields, every input's
   PRT, and the qtest cases proving them (see agents/author.py's YOUR
   SCOPE) — and the result is assembled and checked against the real
   STACK/Maxima engine (agents/authoring_loop.py).
3. On a failure, the Retriever runs AGAIN, in FIX mode: it now sees the
   fields that actually failed and the engine's own complaint, and
   re-picks sheets for THAT failure before the Author's next attempt.
   Michele's explicit call (2026-07-30) — a retry should change what the
   Author is reading, not only ask it to think again.

REPLACES agents/reviewed_authoring.py (2026-07-31 — see PROJECT_LOG.md,
"Retired the Reviewer; the Author owns the whole question"):
The old module ran Author, then a Reviewer that re-did the grading logic,
then Author again on an escalation, up to three whole rounds of that. What
the Reviewer genuinely caught that code cannot re-homes to people:
pedagogically-off goes to the user and Planner in the review conversation
that already follows every build; visual/rendering goes to the UI preview
and the user's own eyes. Its two hard-won qtest guardrails (an invalid
input cannot be qtested; a wrong-answer qtest must be wrong for every
draw) were migrated into the Author's own prompt rather than lost with it.

IN MEMORY, NOT VIA GITHUB — THE OTHER HALF OF THE CHANGE:
The old module was "stateless via GitHub": every hand-off between agents,
and every round within one, went through a real commit on the session's
branch, and each step re-read the question fresh from git. Nothing here
does. This function takes fields as an argument and returns fields; the
agents inside it talk to each other by passing values. Git enters exactly
once, one layer up, in agents/planned_authoring.py, which commits what
this returns. Michele's own framing for the change: **the log is a trace,
not a transport** — it exists so a person can read what happened, and
using it to move data between two steps that are already in the same
process bought a resumability that belongs at the session level anyway
(the Planner's branch, which survives the process; not a bounded retry
loop, which does not).

WHY THIS IS ITS OWN MODULE:
Same orchestration-modularity reasoning as agents/authoring_loop.py (see
README.md, "Design principles") — none of agents/author.py,
agents/retriever.py, agents/backend.py, or agents/stack_api_client.py need
to know anything about multi-agent sequencing. Only this file does, so
only this file would need to change if that sequencing were ever
reimplemented with a dedicated orchestration tool instead.
"""

import re
from dataclasses import dataclass, field
from typing import Optional

from agents.agent_settings import live_settings
from agents.answer_probes import answer_probes, unreached_routes
from agents.api_check_log import log_check
from agents.author import ASK_DOCS_OFFER
from agents.authoring_loop import MAX_ROUNDS, RoundFailure, propose_and_validate_question
from agents.backend import AgentBackend
from agents.docs_reader import ReferenceDesk
from agents.examples_catalog import load_catalog
from agents.plan_answer_tests import answer_test_notes, named_tests, without_entries
from agents.plan_reader import answer_tests_used, read_back
from agents.progress_log import emit
from agents.reference_cache import ReferenceCache
from agents.retriever import RetrieverResult, select_references
from agents.stack_api_client import StackApiClient

# What the Author is told to do when the caller doesn't say. A brand-new
# question needs no instruction beyond the plan itself; a revision without
# one is unusual (agents/planned_authoring.py passes Planner's own
# FEEDBACK_TO_AUTHOR on every REJECT round) but shouldn't be a crash.
_WRITE_INSTRUCTION = "Write this question, complete, from the plan above."
_REVISE_INSTRUCTION = "Revise the current draft so it matches the plan above."
# A build that starts from a question found in the library (2026-11-28, Michele: when not starting from scratch,
# "If they want to change more than half, they just rewrite. If they want to change less than half, they provide
# diffs"): the found question is the current draft, so the reply rule's half applies from the first round.
# Agent-facing wording: DRAFT for Michele.
START_FROM_INSTRUCTION = "The draft is {title} ({source}), found for this plan. Change it to match the plan: {differences}"
# The Author's job as the reference desk hears it (the docs_reader tool, agents/docs_reader.py): the whole
# question at once, where Small steps' jobs are one step each.
AUTHOR_JOB = ("Write the whole STACK question: the question text, the question variables, the inputs, the "
              "potential response trees with their feedback, the worked solution and the test cases.")


@dataclass
class PlanningSelection:
    """
    The Retriever's PLANNING-mode pick, together with the exact input it
    was made from — so the next build round can reuse it while that input
    is unchanged (2026-10-01, cleanup review item C4).

    WHY REUSING IT IS SAFE: in planning mode the Retriever sees only two
    things, the plan and the sheets the Planner suggested — never the
    review's feedback to the Author, which goes to the Author alone. So
    when a REJECT keeps the plan as it was, the next round's Retriever call
    would be the same request made again: ~12 s and a call's cost for an
    answer it already gave. A changed plan, or changed suggestions, makes
    a fresh call as before. FIX-mode picks (after a failed STACK check) are
    never reused: each one answers a specific failure.
    """
    plan: str
    suggested: list
    result: RetrieverResult


@dataclass
class BuildResult:
    """
    The outcome of one build phase — not just the final draft.

    `final_fields` is the real source of truth; `final_xml` is the
    assembled artifact matching it (see agents/authoring_loop.py's module
    docstring). Both are None only on a run that never produced anything at
    all — the Author's very first response failing to parse, for instance.

    stopped_reason is one of: "passed", "author_failed" (the bounded loop
    ran out without a draft the engine accepted), "stuck_error" (the same
    engine error twice running — see agents/authoring_loop.py), "api_unreachable",
    "author_disabled" (the Author is switched off, so the current draft was
    used as-is; it still passed the free local check), or
    "disabled_check_failed" (switched off, and the current draft does NOT
    pass that check — reported rather than called ready).

    `responses` holds every AgentResponse from every call made anywhere in
    this phase, Retriever and Author alike, so a caller can total real
    cost/token usage the same way agents/pricing.py is used everywhere else.
    `selected_references` is every cheat-sheet path the Retriever chose,
    across every attempt, in order and without repeats — a trace of what
    the Author was actually reading, which is the first thing worth knowing
    when a build goes wrong for a reason a sheet should have covered.

    `round_failures` is WHY each failed round failed, in the engine's own
    words (see agents/authoring_loop.py's RoundFailure). Before 2026-08-10
    this dataclass had no such field at all, so the STACK API's complaint
    never left the authoring loop and the Planner reviewed failures blind —
    see that class's docstring for the live evidence.
    """
    succeeded: bool
    final_xml: Optional[str]
    final_fields: Optional[str] = None
    stopped_reason: str = ""
    rounds_used: int = 0
    responses: list = field(default_factory=list)
    selected_references: list = field(default_factory=list)
    deviations: str = ""
    round_failures: list = field(default_factory=list)
    # QtestObservation from the last checked round (2026-08-13, the qtest
    # severity split): mismatches on sub-full-marks cases that did NOT block
    # the build; the Planner review must resolve each as "intended" or
    # "bug" — see agents/stack_api_client.py's QtestObservation.
    observations: list = field(default_factory=list)
    # This round's planning-mode pick, for the next round to reuse when its
    # plan is unchanged (see PlanningSelection). None when no Retriever ran
    # (the Author switched off).
    planning_selection: Optional[PlanningSelection] = None
    # Other answers graded by the engine, and the routes nothing reaches
    # (agents/answer_probes.py, 2026-10-20 evening): "" when not run.
    probes: str = ""
    # What passed but the person should look at (2026-11-26; agents/authoring_loop.py's EngineChecked.warnings):
    # a clumsy display, a route with marks no test case reaches, variants left out. Each line says what and where.
    warnings: list = field(default_factory=list)
    # The house rules the pipeline switched off for this build (issue #66 part A): said to the Planner, so the
    # review knows what was not checked.
    steps_off: list = field(default_factory=list)
    # A build started from a found question (2026-11-28): how much of it changed, 0 to 1, measured by code
    # (agents/plan_origin.py's changed_share), and so whether the question is a variant of it or a new one.
    changed_from_origin: Optional[float] = None
    variant_or_new: str = ""
    # The exam a Finest build gave its question (agents/finest.py), in words for the review; "" for a build without
    # one. With it the practice students don't try the question again.
    exam: str = ""


# Above the checks that ran as the person's own code (agent-facing wording: DRAFT for Michele, 2026-11-26).
MY_CODE_HEADING = ("RUN AS THE PERSON'S OWN CODE, not ours (their copy passed sample drafts, not our tests; if a "
                   "result looks wrong, say it may come from their copy):")

# Above the steps switched off (agent-facing wording: DRAFT for Michele, 2026-11-26).
STEPS_OFF_HEADING = "NOT CHECKED: this pipeline switches these checks off, so the build didn't look for them:"

# Above the warnings in the Planner's summary (agent-facing wording: DRAFT for Michele, 2026-11-26).
WARNINGS_HEADING = ("PASSED, WITH THINGS TO LOOK AT (they don't block the build; tell the person what each is "
                    "and where, and fix the ones they want fixed):")


def summarize_build_result(build_result: BuildResult, plan: str = "", notes: str = "", students: str = "") -> str:
    """
    Turn one BuildResult into a human-readable summary for Planner and the
    user to review together — the draft itself, whether it passed, and any
    deviations the Author reported from the plan. Shared by
    agents/planned_authoring.py (the base build) and
    agents/multilingual_pass.py (the translation finishing pass), which
    both hand a BuildResult to a Planner review conversation the same way,
    so this formatting belongs next to the dataclass it describes rather
    than duplicated in either orchestration layer.

    Shows the ASSEMBLED XML, not the fields text — that's what a human (or
    Planner) actually judges: the real, previewable Moodle output, not the
    intermediate representation nothing downstream ever sees rendered.

    ON A FAILURE IT ALSO SHOWS WHY, ROUND BY ROUND (2026-08-10):
    The engine's own complaint for every failed round, immediately after the
    headline — verdict, then reason, then the evidence (the draft). Two
    judgements worth stating, since neither is forced:

    - EVERY round, not just the last. The reason a person needs is often the
      sequence: three different errors means the Author was making progress
      and ran out of budget, while the same error three times means the
      fault is somewhere its rewrites can't reach. One round's text can't
      tell those apart. It is affordable because it is bounded — at most
      MAX_ROUNDS entries, and measured against every real failure this
      project has logged (119 of them) the worst was ~2,800 characters,
      well under the draft XML sitting in this same summary.
    - Only on a FAILURE. A build that passed on round 3 also has two failed
      rounds recorded, and they are deliberately NOT shown: the Planner is
      being asked to review a draft that works, and listing problems the
      Author already solved invites re-litigating them. Those rounds are
      still in the progress log for anyone debugging the loop itself.

    `plan`: the approved plan. The answer tests it names are set next to the
    node tests as a fact line (review bench, 2026-10-20: Sonnet kept saying
    AlgEquiv "matches the plan" where the plan named Diff, 0 times in 6).

    `notes`: the round's notes, sent to the Author or the Planner while the
    build ran (agents/agent_notes.py's review_notes_text), shown last; ""
    adds nothing.

    `students`: what the two students found (agents/students.py's
    findings_text), shown just before the notes; "" adds nothing.
    """
    lines = []
    if build_result.succeeded:
        lines.append(f"Build SUCCEEDED ({build_result.stopped_reason}).")
    else:
        lines.append(
            f"Build FAILED ({build_result.stopped_reason}) — the Author could not reach a "
            f"draft the STACK API accepts within its own bounded loop."
        )
        if build_result.round_failures:
            lines.append(
                "\nWhat actually went wrong, in the engine's own words (not a paraphrase) — "
                "read this before diagnosing the draft below:"
            )
            for failure in build_result.round_failures:
                # round_number 0 means no authoring round ran at all — the
                # Author was switched off, so what failed is the draft that
                # was already on the branch (see _check_existing_draft).
                label = (
                    f"Round {failure.round_number} of {build_result.rounds_used or failure.round_number} failed:"
                    if failure.round_number
                    else "The draft already on the branch failed this check:"
                )
                lines.append(f"\n{label}\n{failure.text}")

    # Qtest observations (2026-08-13, the qtest severity split): shown on
    # success AND failure — unlike solved round_failures, these are not
    # already-handled history but OPEN questions the review exists to
    # answer, so hiding them on a passing build would hide exactly the
    # thing the reviewer must resolve. Numbered so the Planner's
    # qtest_verdicts can reference them unambiguously.
    if build_result.observations:
        lines.append(
            f"\nQtest observations — {len(build_result.observations)} mismatch(es) on test "
            f"cases expecting less than full marks. These did NOT block the build: a "
            f"wrong-answer case disagreeing with the grading indicts the TEST or the "
            f"GRADING, and which one is a judgment call, not an engine fact. The review "
            f"decision must resolve each one (see qtest_verdicts): 'intended' adopts the "
            f"engine's observed outcome as the test's expectation; 'bug' means the grading "
            f"is wrong and sends the case back to the Author."
        )
        for observation in build_result.observations:
            lines.append(f"- {observation.describe()}")

    if build_result.final_xml:
        routes = _score_routes_text(build_result.final_xml)
        if routes:
            lines.append(
                "\nScores, every way each PRT can end (check each node's test against the plan, and "
                "each score against what its node recognises: a mistake or a wrong form scores "
                f"less than 1):\n{routes}"
            )
            planned = named_tests(plan)
            if planned:
                lines.append(f"  The plan names these answer tests: {', '.join(planned)}.")
                # Said by code (review bench, 2026-10-20: with the line above, Sonnet still called AlgEquiv
                # "as the plan says" where the plan named Diff, 3 times in 3).
                used = answer_tests_used(build_result.final_xml)
                unused = [name for name in planned if name not in used]
                unnamed = [name for name in used if name not in planned]
                if used and unused:
                    lines.append(f"  Named by the plan, used by no node: {', '.join(unused)}.")
                if used and unnamed:
                    lines.append(f"  Used by a node, not named by the plan: {', '.join(unnamed)}.")
        read = read_back(build_result.final_xml)
        if read:
            lines.append("\nThe draft read back as a plan, by code (set it beside the plan's STRUCTURE, ANSWER "
                         f"TESTS and FEEDBACK):\n{read}")
        if build_result.probes:
            lines.append(f"\n{build_result.probes}")
        shown = _student_sees_text(build_result.final_xml)
        if shown:
            lines.append(
                "\nWhat the student sees before answering, besides the question text (check none of "
                f"it gives an answer away):\n{shown}"
            )
        lines.append(f"\nDraft XML:\n{build_result.final_xml}")

    if build_result.deviations:
        lines.append(f"\nDeviations the Author reported from the plan:\n{build_result.deviations}")

    from agents import my_code
    mine = my_code.in_use()
    if mine:
        from agents.pipeline_steps import steps_off_words as titles
        lines.append(f"\n{MY_CODE_HEADING} {titles(mine)}.")

    if build_result.steps_off:
        from agents.pipeline_steps import steps_off_words
        lines.append(f"\n{STEPS_OFF_HEADING} {steps_off_words(build_result.steps_off)}.")

    if build_result.succeeded and build_result.warnings:
        lines.append(f"\n{WARNINGS_HEADING}\n" + "\n".join(f"- {line}" for line in build_result.warnings))

    if build_result.exam:
        lines.append(f"\n{build_result.exam}")

    if students:
        lines.append(f"\n{students}")

    if notes:
        lines.append(f"\n{notes}")

    return "\n".join(lines)


def _score_routes_text(xml: str) -> str:
    """
    Each PRT's routes and the score each ends with, one line each, for the
    review (2026-10-20). A full-marks mistake branch is easy to miss in the
    XML and plain in a list: "node 0 false → node 1 true (Forgot h0): 1".
    Planners caught it 3 times out of 5 reading the XML. Empty when the XML
    doesn't read as a question (the review still gets the XML itself).
    """
    from agents.prt_qtest_format import describe_score_routes
    from agents.question_model import parse_question_xml
    from agents.question_views import spec_from_prt_model
    try:
        return "\n".join(describe_score_routes(spec_from_prt_model(prt)) for prt in parse_question_xml(xml).prts)
    except Exception:  # noqa: BLE001 - an aid for the reviewer, never a reason to fail the review
        return ""


# A Parsons block in the question variables: ["key", "text shown"], the text
# a Maxima string (so `\\(` in the file is `\(` on screen).
_PARSONS_BLOCK = re.compile(r'\[\s*"((?:[^"\\]|\\.)*)"\s*,\s*"((?:[^"\\]|\\.)*)"\s*\]')


def _student_sees_text(xml: str) -> str:
    """
    What the student sees before answering that the question text alone
    doesn't show, one line each, for the review (live test of 2026-10-20,
    afternoon): each input's syntax hint (a box that opens already filled
    in, or with a placeholder), and the text of each Parsons block. That day
    a merged question opened with `(n+1)^2`, the answer, in its box, and two
    had (a)'s answer in a block; one line of ~300 in the XML, no reviewer saw
    the first. Empty when there is nothing of the kind, or the XML doesn't
    read as a question.
    """
    from agents.question_model import parse_question_xml
    try:
        model = parse_question_xml(xml)
    except Exception:  # noqa: BLE001 - an aid for the reviewer, never a reason to fail the review
        return ""
    lines = []
    for item in model.inputs:
        options = {option.tag: option.content for option in item.options}
        hint = (options.get("syntaxhint") or "").strip()
        if hint:
            how = ("shows the placeholder" if (options.get("syntaxattribute") or "0").strip() == "1"
                   else "opens already filled in with")
            lines.append(f"  {item.name} ({item.type}): the box {how} {hint}")
    if any(item.type == "parsons" for item in model.inputs) and model.question_variables:
        blocks = [
            f"    {key}: {text.replace(chr(92) * 2, chr(92))}"  # chr(92) is a backslash: \\( shows as \(
            for key, text in _PARSONS_BLOCK.findall(model.question_variables.content)
        ]
        if blocks:
            lines.append("  Parsons blocks, all shown from the start:")
            lines.extend(blocks)
    return "\n".join(lines)


def _check_existing_draft(
    stack_api_client: StackApiClient, plan: str, existing_xml: str, existing_fields: str,
) -> BuildResult:
    """
    The Author is switched off, so nothing in this phase is going to write
    anything — but the branch's current draft can still be checked, for
    free, before anyone calls it ready.

    CONFIRMED LIVE (2026-07-24, U3.08), and the reason this path exists at
    all: a draft carrying a genuinely broken `[[feedback:prt1]]` tag (the
    real PRT was named `prt_ans1`, so the reference resolved to nothing)
    sailed through as "ready as-is" and got pushed to the PR; the only
    reason it didn't merge broken is that Planner happened to notice while
    reading the XML for its own review. This does NOT take away the user's
    final say — a failing check here still blocks nothing upstream
    (agents/planned_authoring.py's approve_without_passing_build backstop
    is what actually decides that) — it just makes a broken draft visible
    up front, using the one validation that costs nothing extra (no LLM
    call, just the local STACK API).
    """
    if not existing_xml.strip():
        emit("pipeline", "author_disabled", "Author disabled and there is no draft yet — nothing to do.")
        return BuildResult(
            succeeded=True, final_xml=existing_xml or None, final_fields=existing_fields or None,
            stopped_reason="author_disabled",
        )

    emit("stack_api", "checking",
         "Author disabled — checking the current draft against the STACK API before "
         "calling it ready (no LLM call, this is free)...")
    check_result = stack_api_client.check_question(existing_xml)
    log_check(plan, 0, check_result.passed, check_result.messages)

    if check_result.connection_error:
        emit("stack_api", "unreachable", f"UNREACHABLE: {check_result.connection_error}")
        return BuildResult(
            succeeded=False, final_xml=existing_xml, final_fields=existing_fields,
            stopped_reason="api_unreachable",
            round_failures=[RoundFailure(0, f"UNREACHABLE: {check_result.connection_error}")],
        )
    if not check_result.passed:
        emit("stack_api", "check_failed", f"FAILED: {'; '.join(check_result.messages)}")
        emit("pipeline", "stopped",
             "Author disabled, but the current draft does NOT pass the STACK API check — "
             "reporting this rather than calling it ready.")
        return BuildResult(
            succeeded=False, final_xml=existing_xml, final_fields=existing_fields,
            stopped_reason="disabled_check_failed",
            observations=check_result.observations,
            # Round 0: nothing was authored this session, so the failure
            # belongs to the draft that was already there. Carried for the
            # same reason as a real round's — this path exists precisely
            # because a broken draft once reached a PR unnoticed, and
            # "it failed" without "here is what the engine said" is what
            # made the Planner guess the last two times.
            round_failures=[RoundFailure(0, "\n".join(check_result.messages))],
        )

    emit("stack_api", "check_passed", f"PASSED: {'; '.join(check_result.messages)}")
    emit("pipeline", "done", "Author disabled — the current draft is used as-is.")
    return BuildResult(
        succeeded=True, final_xml=existing_xml, final_fields=existing_fields,
        stopped_reason="author_disabled",
        observations=check_result.observations,
    )


# 2026-11-26 (the open bank): a question built as it is, from a plan the Planner took unchanged, that fails a
# check goes to the Author with only the check to fix (agent-facing wording: DRAFT for Michele).
AS_IS_FIX_INSTRUCTION = ("This question was taken as it is, from {where}, for a plan the person approved unchanged, "
                         "and a check failed:\n{failure}\nFix only what the check names; keep the rest as it is.")


def _check_as_is(stack_api_client: StackApiClient, plan: str, xml: str, bank_root: Optional[str],
                 where: str, steps_off=()) -> tuple:
    """
    (BuildResult or None, what failed, the xml as checked) for a question taken as it is (2026-11-26): every
    check a passing Author round gets (check_with_engine: the bank's STACK version stamped, the answers worth
    trying tried on every variant and kept as test cases, then STACK's render and tests), with no Author call.
    A passing result when it passes, or one that stops on an unreachable engine; None and what failed
    otherwise, for the Author to fix.
    """
    from agents.authoring_loop import check_with_engine
    from agents.question_fields_bridge import render_fields_view
    from agents.question_model import parse_question_xml
    from agents.seed_choice import deploy_checked_seeds
    emit("pipeline", "as_is", f"The plan is the question's own ({where}): checking it as it is, no Author call...")
    engine = check_with_engine(xml, stack_api_client, bank_root, steps_off=steps_off)
    if engine.observation.problems:
        log_check(plan, 0, False, engine.observation.problems)
        return None, "\n".join(engine.observation.problems), engine.xml
    check = engine.check_result
    log_check(plan, 0, check.passed, check.messages)
    if check.connection_error:
        emit("stack_api", "unreachable", f"UNREACHABLE: {check.connection_error}")
        return BuildResult(succeeded=False, final_xml=engine.xml, stopped_reason="api_unreachable",
                           round_failures=[RoundFailure(0, f"UNREACHABLE: {check.connection_error}")]), "", engine.xml
    if not check.passed:
        return None, "\n".join(check.messages), engine.xml
    emit("stack_api", "check_passed", f"PASSED: {'; '.join(check.messages)}")
    tell_warnings(engine.warnings)
    final = deploy_checked_seeds(engine.xml, stack_api_client)
    unreached = unreached_routes(final, set())
    probes = (engine.observation.table or "") + (
        "\n\nRoutes no test case reaches (nobody has seen them work):\n" + "\n".join(unreached) if unreached else "")
    return BuildResult(
        succeeded=True, final_xml=final, final_fields=render_fields_view(parse_question_xml(final)),
        stopped_reason="passed", rounds_used=0, observations=check.observations, probes=probes,
        deviations=f"Built as it is, from {where}: no Author call.", warnings=list(engine.warnings),
    ), "", final


def tell_warnings(warnings: list) -> None:
    """What passed but should be looked at, as a record the build card shows (webapp/web/src/chat/transcript.ts)."""
    if warnings:
        emit("stack_api", "check_warnings", "Passed, with things to look at:\n" + "\n".join(warnings),
             warnings=list(warnings))


def build_question(
    author_backend: AgentBackend,
    plan: str,
    *,
    question_title: str,
    existing_fields: str = "",
    existing_xml: str = "",
    instruction: Optional[str] = None,
    retriever_backend: Optional[AgentBackend] = None,
    stack_api_client: Optional[StackApiClient] = None,
    reference_cache: Optional[ReferenceCache] = None,
    bank_root: Optional[str] = None,
    max_rounds: int = MAX_ROUNDS,
    previous_selection: Optional[PlanningSelection] = None,
    code_tools: tuple = (),
    docs_backends: Optional[dict] = None,
    as_is: str = "",
    start_from=None,
    steps_off: tuple = (),
) -> BuildResult:
    """
    Run the whole build phase described in this module's docstring and
    return what came out of it — never touching git, and never reading
    anything back from a log.

    `plan` is Planner's approved plan, used as the topic for both agents.
    `existing_fields`/`existing_xml` are the question's current state
    (both empty for a brand-new question); `question_title` is the
    question's own `<name>`, threaded straight through to the assembler
    (see agents/question_assembler.py's assemble_xml()).

    `instruction` is what the Author is being asked to do THIS round — on a
    Planner REJECT that is Planner's own FEEDBACK_TO_AUTHOR, which used to
    reach the Author only indirectly, by being committed to the metadata log
    for it to read back. It is passed as an argument now, for the same
    reason everything else here is (see the module docstring's "IN MEMORY").
    Defaults to a plain write/revise instruction when not given.

    `reference_cache` carries what this session already fetched by other
    means — the read_reference_file tool's own history, and any files
    Planner explicitly recommended (see agents/reference_cache.py). It is
    supplied by the caller, which is the layer that reads the metadata log;
    nothing in this phase reads a log itself. Omitted means a fresh, empty
    one, and the Retriever's own sheets are then the Author's only
    reference material beyond its system prompt.

    Whether the Author runs AT ALL is read from live_settings() at the point
    this starts, not passed as a parameter — the same session-scoped,
    live-changeable settings object model/effort already use, which is what
    makes a mid-session `/agent author off` (or the UI toggle) change what
    the NEXT round does without this function's caller knowing anything
    about it. Off means "use the current draft as-is", after the free check
    in _check_existing_draft() above.

    `previous_selection` is the last round's BuildResult.planning_selection:
    reused instead of calling the Retriever when this round's plan and the
    Planner's suggestions are exactly what it was made from (see
    PlanningSelection for why that is safe).
    """
    if stack_api_client is None:
        stack_api_client = StackApiClient()
    if retriever_backend is None:
        retriever_backend = author_backend
    start_from_base = start_from is not None and not existing_fields.strip() and bool((start_from.text or "").strip())
    if start_from_base:
        # The found question's fields are the draft the Author changes, so a small change is a diff of it.
        existing_fields = start_from.text.strip()
        if instruction is None:
            instruction = START_FROM_INSTRUCTION.format(title=start_from.key, source=start_from.source,
                                                        differences=start_from.differences or "what differs.")
    if instruction is None:
        instruction = _REVISE_INSTRUCTION if existing_fields.strip() else _WRITE_INSTRUCTION

    # `as_is` (2026-11-26): where the existing question comes from, when the plan was taken from it unchanged
    # (agents/plan_origin.py): checked as it is first; the Author only fixes what a check names.
    if as_is and existing_xml.strip():
        passed, failure, existing_xml = _check_as_is(stack_api_client, plan, existing_xml, bank_root, as_is,
                                                     steps_off)
        if passed is not None:
            passed.steps_off = list(steps_off)
            return passed
        instruction = AS_IS_FIX_INSTRUCTION.format(where=as_is, failure=failure)

    if not live_settings().get("author").enabled:
        return _check_existing_draft(stack_api_client, plan, existing_xml, existing_fields)

    emit("pipeline", "phase_start",
         "=== Build: Retriever picks the references, Author writes and self-validates "
         "against the STACK API ===", header=True)

    responses = []
    selected_references = []

    # Sheets Planner named in its REFERENCE POINTERS, if any — passed to the
    # Retriever as a hint it can still overrule (see agents/retriever.py's
    # select_references). Planner knows what the question is pedagogically for,
    # which the Retriever can only infer from the plan's wording.
    planner_suggested = reference_cache.suggested_sheets() if reference_cache else []

    def run_retriever(fields: Optional[str] = None, feedback: Optional[str] = None):
        """
        One Retriever call — PLANNING mode with no arguments (reason from
        the plan), FIX mode when given the fields that failed and why.
        Records its response and selections into this phase's own totals,
        which is why it's a closure rather than a module-level helper.
        """
        mode = "fix" if feedback else "planning"
        emit("retriever", "selecting", f"choosing reference cheat-sheets ({mode} mode)...")
        if planner_suggested and mode == "planning":
            emit("retriever", "planner_suggested",
                 f"planner suggested {len(planner_suggested)}: {', '.join(planner_suggested)}")
        result = select_references(
            retriever_backend, plan=plan, fields=fields, feedback=feedback,
            # Only in planning mode: once a build has actually failed, the
            # engine's own feedback is better evidence than a pointer written
            # before any code existed, and repeating it would pull the
            # selection back toward the plan and away from the failure.
            suggested=planner_suggested if mode == "planning" else None,
        )
        responses.append(result.response)
        for path in result.selected:
            if path not in selected_references:
                selected_references.append(path)
        if not result.signalled:
            # The model answered without ever calling select_sheets — the
            # Author still gets a build round, just with no sheets, so say
            # so honestly rather than letting it read as a deliberate "(none)".
            emit("retriever", "no_selection_signal",
                 "never called select_sheets — proceeding with no sheets this round")
        emit("retriever", "selected",
             f"selected {len(result.selected)} sheet(s): {', '.join(result.selected) or '(none)'}",
             selected=result.selected)
        return result

    # With the docs_reader tool on, the reference desk takes the Retriever's place (agents/docs_reader.py,
    # 2026-11-04: the same three moments as in Small steps, Michele: "perché non uguale nelle due
    # pipelines?"): quoted lines for the question before round 1 and for each failure after it, and the
    # Author's ask_docs for anything else; no whole sheet or page. `docs_backends` are for tests and the bench.
    # With the examples_reader tool, the same desk adds pieces of solved examples, with or without it
    # (agents/examples_catalog.py; the catalog built by tools/build_examples_catalog.py).
    desk = None
    docs_on = "docs_reader" in code_tools
    examples = load_catalog() if "examples_reader" in code_tools else {}
    if docs_on or examples:
        from agents.backend_router import build_backend
        finder, reader = ((docs_backends or {}).get(a) or build_backend(agent_name=a) for a in ("docs_finder", "docs_reader"))
        desk = ReferenceDesk(plan, finder, reader, suggested=planner_suggested, docs=docs_on, examples=examples or None,
                             whole_examples="whole_examples" in code_tools)
    same_plan = (previous_selection is not None and previous_selection.plan == plan
                 and previous_selection.suggested == planner_suggested)
    if docs_on:
        # The same plan is the same request: its lines are already read (13 s and five calls a round, 2026-12-30).
        # What this round is about, the Author asks for with ask_docs.
        initial = previous_selection.result if same_plan else \
            RetrieverResult(selected=[], reference_text=desk.for_job(AUTHOR_JOB), signalled=True)
        instruction = f"{instruction}\n\n{ASK_DOCS_OFFER}"
    elif same_plan:
        initial = previous_selection.result
        for path in initial.selected:
            if path not in selected_references:
                selected_references.append(path)
        emit("retriever", "reused",
             f"plan unchanged since the last round — reusing its {len(initial.selected)} sheet(s), "
             f"no Retriever call: {', '.join(initial.selected) or '(none)'}",
             selected=initial.selected)
    else:
        initial = run_retriever()

    # The answer tests the plan names: their sheet entries go in the task,
    # next to the plan, and out of the pasted sheets (agents/plan_answer_tests.py).
    test_notes, noted_tests = answer_test_notes(plan)
    if test_notes:
        instruction = f"{instruction}\n\n{test_notes}"

    def refresh_references(failed_fields: str, why_it_failed: str) -> str:
        """
        Re-choose the sheets for a retry, from what actually went wrong (with the desk: quote for it,
        from every shelf; the examples' shelf alone, besides the Retriever's sheets).
        """
        if docs_on:
            return desk.for_failure(AUTHOR_JOB, why_it_failed)
        chosen = without_entries(run_retriever(fields=failed_fields, feedback=why_it_failed).reference_text, noted_tests)
        return "\n\n".join(part for part in (chosen, desk.for_failure(AUTHOR_JOB, why_it_failed) if desk else "") if part)

    reference_text = (initial.reference_text if docs_on
                      else "\n\n".join(part for part in (without_entries(initial.reference_text, noted_tests),
                                                           desk.for_job(AUTHOR_JOB) if desk else "") if part))
    # `start_from` (a docs_reader.WholeChoice, 2026-11-26): the question the plan was started from, the plan
    # changed since; proposed whole, first, with what changed (agents/plan_origin.py). The desk's own finds follow.
    if start_from is not None and not start_from_base:
        from agents.docs_reader import PROPOSED_WHOLE, whole_block
        reference_text = f"{PROPOSED_WHOLE}\n{whole_block(start_from)}" + (f"\n\n{reference_text}" if reference_text else "")

    result = propose_and_validate_question(
        author_backend, plan, existing_fields, instruction, question_title, stack_api_client,
        max_rounds=max_rounds, existing_xml=existing_xml, bank_root=bank_root,
        reference_cache=reference_cache,
        reference_text=reference_text,
        refresh_references=refresh_references,
        code_tools=tuple(code_tools),
        ask_docs=desk.answer if docs_on else None,
        steps_off=tuple(steps_off),
    )
    responses.extend(response for response, _check in result.history)
    if desk is not None:
        # The desk's calls and the sheets it read count with the build's own.
        responses.extend(desk.responses)
        selected_references.extend(page for page in desk.pages if page not in selected_references)

    # "exhausted_rounds" is renamed on the way out: at this layer the
    # interesting fact is that the AUTHOR didn't get there, not which of the
    # loop's own budgets ran out. Everything else (api_unreachable,
    # stuck_error) already says something specific and passes through as-is.
    stopped_reason = "author_failed" if result.stopped_reason == "exhausted_rounds" else result.stopped_reason

    if not result.succeeded:
        emit("pipeline", "stopped",
             f"Author could not produce a draft that passes the STACK API ({stopped_reason}) — stopping.")
    else:
        tell_warnings(getattr(result, "warnings", []) or [])

    # Only for a draft that passed: the review's facts about other answers.
    # Since 2026-10-21 the build tries them itself, on every variant, and
    # keeps them as test cases (agents/qtest_observation.py): its table, then
    # the routes no test case reaches. answer_probes remains for a draft
    # nothing was tried on (an engine that couldn't answer).
    if result.succeeded and result.answers_tried:
        unreached = unreached_routes(result.final_xml, set())
        probes = result.answers_tried + (
            "\n\nRoutes no test case reaches (nobody has seen them work):\n" + "\n".join(unreached) if unreached else "")
    else:
        probes = answer_probes(stack_api_client, result.final_xml) if result.succeeded else ""

    return BuildResult(
        succeeded=result.succeeded,
        final_xml=result.final_xml,
        final_fields=result.final_fields,
        stopped_reason=stopped_reason,
        rounds_used=result.rounds_used,
        responses=responses,
        selected_references=selected_references,
        deviations=result.deviations,
        round_failures=result.round_failures,
        observations=result.observations,
        warnings=list(getattr(result, "warnings", []) or []),
        steps_off=list(steps_off),
        planning_selection=(PlanningSelection(plan=plan, suggested=list(planner_suggested), result=initial)
                            if desk is None or docs_on else None),
        probes=probes,
        **_origin_change(start_from, result.final_fields if result.succeeded else None),
    )


def _origin_change(start_from, final_fields) -> dict:
    """The share of the found question a build changed, and what that makes the built one; {} without either."""
    if start_from is None or not (start_from.text or "").strip() or not final_fields:
        return {}
    from agents.plan_origin import changed_share, variant_or_new
    share = changed_share(start_from.text, final_fields)
    emit("pipeline", "origin_change",
         f"About {round(share * 100)}% of {start_from.key} changed: {variant_or_new(share)} question.")
    return {"changed_from_origin": share, "variant_or_new": variant_or_new(share)}
