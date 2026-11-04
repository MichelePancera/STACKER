"""
Multilingual finishing pass — adding translations to a STACK question
AFTER it is already fully built and approved in a single base language,
as its own separate, narrowly-scoped step, never folded into the main
Plan<->Build<->Review loop.

[[lang]] BLOCKS AND QTESTS (2026-07-26, cause found 2026-10-02):
The local STACK API ran no qtest for questions with Moodle multilang
[[lang code='…']]…[[/lang]] blocks: `isupgradeerror: true` ("…language tag
en/it is missing from … Specific feedback…") and an EMPTY results array.
The cause was not the blocks: with no <specificfeedback> in the XML the API
inserts `[[feedback:prt1]]`, our PRTs are `prt_ans1`, and that dangling tag
is untranslated text. check_question() now sends an explicit one
(agents/moodle_import_defaults.py's explicit_specificfeedback()). Any real
language gap this pass leaves (a feedback missing one language) still
blocks the tests, with STACK naming the field: that is the check working.

WHY THIS IS ITS OWN STEP, NOT PART OF THE MAIN BUILD (Michele's own
design, 2026-07-09 — see PROJECT_LOG.md):
Multilingual STACK questions only ever add translated TEXT (question
text, feedback) via the Moodle multilang filter / [[lang]] blocks — the
question's variables, PRTs, and answer tests never change because of it.
Carrying every language through the whole Author<->STACK-API
loop WHILE the actual math/structure is still being iterated on would mean
managing several parallel copies of text that keeps changing anyway.
Building the base question once, in one language, then adding translations
in a single dedicated pass once everything else is settled, means Author
only ever handles multiple languages for content that has already stopped
changing.

WHY THIS REUSES agents/retrieved_authoring.py'S EXISTING PHASE, NOT A NEW ONE:
build_question() already does exactly what a translation pass needs: the
Author revises the current draft against a `plan` string and the result is
re-verified against the real STACK API, within the same bounded retry
budget every other build round in this project uses. The only thing
specific to a translation pass is what that string SAYS (see
_build_translation_topic below): describe the task as translation-only,
with the mathematical content explicitly frozen. No change to the Author's
own prompt was needed for this to work.

WHY ABANDON HERE DOESN'T MEAN "DISCARD EVERYTHING" (unlike everywhere else):
Every other ABANDON in this project (see agents/planned_authoring.py's
_handle_abandon) means giving up on the whole session, reverting all the
way back to what existed before it started. Abandoning THIS phase means
something narrower and deliberately different: the base question was
already fully discussed and approved before this pass ever began, so
giving up on translations specifically should not throw that away — it
should simply merge the question as originally approved, single-language.
That is why this module's own outcome always carries a real, valid
final_xml (see MultilingualPhaseResult), and why ABANDON here is handled
entirely within this loop rather than bubbling up to
agents/planned_authoring.py's own abandon-handling.
"""

from dataclasses import asdict, dataclass

from agents.backend import AgentBackend
from agents.planner import MULTILINGUAL_REVIEW_INSTRUCTIONS_TEMPLATE, parse_language_list
from agents.planning_session import run_review_conversation
from agents.qtest_confirm import apply_confirmed_expectations
from agents.progress_log import emit
from agents.question_bank import (
    EditingSession, commit_progress, derive_question_title, push_and_open_pr, read_session_files,
)
from agents.question_metadata import MetadataEntry, append_entry, next_sequence
from agents.retrieved_authoring import build_question, summarize_build_result
from agents.agent_notes import review_notes_text
from agents.session_draft import commit_build_result, read_current_draft
from agents.stack_api_client import StackApiClient

# The one on-demand doc a translation pass always needs. Handed to Author
# directly as a Planner-style recommendation (see
# agents/question_metadata.py's MetadataEntry.recommended_files) rather
# than left for Author to discover via its own read_reference_file tool:
# unlike an ordinary build, this pass's whole purpose is already known in
# advance, so there is no reason to spend a tool round-trip finding out
# it's needed — same reasoning agents/planner.py's own REFERENCE POINTERS
# mechanism already applies to the base build.
MULTILINGUAL_REFERENCE_PATH = "stack-docs/Authoring/Languages.md"


def _build_translation_topic(languages: list) -> str:
    """
    The plan string handed to the build phase for one
    translation-pass round — see agents/retrieved_authoring.py's
    build_question(), which passes this same string to the Retriever as the
    plan to select references from, and to the Author as "Topic: ..." in
    agents/question_editor.py's UNIFIED_CHANGE_INSTRUCTIONS_TEMPLATE.
    Written to make the frozen-math/translation-only scope explicit, since
    it is the only thing telling either agent that this round is not about
    the mathematics (see module docstring).
    """
    language_list = ", ".join(languages)
    return (
        f"TRANSLATION PASS ONLY. This question's mathematical content — "
        f"question variables, PRTs, and answer tests — is already finished "
        f"and approved. Do NOT change any of it, and do NOT re-derive or "
        f"re-verify its correctness; that was already settled before this "
        f"pass started.\n\n"
        f"Your only job this round: add multilingual support for the "
        f"following additional language(s), alongside whatever language "
        f"the question is already written in: {language_list}. Wrap every "
        f"student-facing text field (question text, general feedback, "
        f"every node's true/false feedback, and anything else the student "
        f"actually reads) so it is available in both the existing language "
        f"and each additional language listed, using the Moodle multilang "
        f"filter / [[lang]] blocks — see the recommended reference "
        f"material below for the exact syntax."
    )


@dataclass
class MultilingualPhaseResult:
    """
    The outcome of the whole finishing phase — which, like the base
    Plan<->Build<->Review loop, may span several user-gated rounds (see
    agents/planned_authoring.py's module docstring for why that outer
    loop is deliberately uncapped: the user personally gates every round,
    so there is no silent-runaway-cost risk to guard against).

    final_xml/final_fields are always real content: either the
    successfully translated draft (the user approved it), or the original
    pre-pass draft (translations declined/abandoned) — never None, since
    there is always a valid, already-approved base question to fall back
    to (see module docstring's "WHY ABANDON HERE DOESN'T MEAN DISCARD
    EVERYTHING"). `translated` is False in exactly that fallback case.
    """
    final_xml: str
    final_fields: str
    translated: bool
    rounds_used: int
    all_responses: list


def run_multilingual_finishing_phase(
    session: EditingSession,
    relative_path: str,
    author_backend: AgentBackend,
    retriever_backend: AgentBackend,
    planner_backend: AgentBackend,
    stack_api_client: StackApiClient,
    base_xml: str,
    base_fields: str,
    languages: list,
    pr_title: str,
) -> MultilingualPhaseResult:
    """
    Run the multilingual finishing pass: the Author adds translations, the
    STACK API re-verifies the result, and the user reviews it with Planner — kept
    deliberately concise (see MULTILINGUAL_REVIEW_INSTRUCTIONS_TEMPLATE),
    since the question itself was already discussed and approved before
    this phase ever started. The user may APPROVE (merge the translated
    result), REJECT (retry — optionally changing which languages are being
    added, or discarding this attempt back to `base_xml`/`base_fields`), or
    ABANDON (give up on translations specifically — see module docstring
    for why this keeps the base content rather than losing the
    already-approved base question).

    `base_xml`/`base_fields` are the already-approved, pre-translation
    draft (assembled artifact and real source of truth — see
    agents/authoring_loop.py's module docstring) — what this returns
    if the user abandons, and what a "discard, start fresh" REJECT reverts
    to. `pr_title` should be the SAME title the base build already used
    (see agents/question_bank.py's push_and_open_pr — it overwrites the
    PR's title on every call), so this phase's PR updates don't silently
    rename the pull request the user has already been looking at.
    """
    all_responses = []
    current_xml = base_xml
    current_fields = base_fields
    current_languages = list(languages)
    round_number = 0

    while True:
        round_number += 1
        emit(
            "pipeline", "round_start",
            f"=== Multilingual finishing pass, round {round_number} (adding: {', '.join(current_languages)}) ===",
            header=True, round=round_number,
        )

        # Record the task and recommend Languages.md BEFORE calling the
        # build loop, so Author's very first call in this phase already
        # has both in its session history/preamble (see
        # agents/reference_cache.py) — no separate tool round-trip needed.
        _, metadata, _ = read_session_files(session, relative_path)
        metadata = append_entry(metadata, MetadataEntry(
            sequence=next_sequence(metadata), agent="planner",
            body=(
                f"Starting the multilingual finishing pass — adding: "
                f"{', '.join(current_languages)}. The question's math is "
                f"already approved and frozen; this only adds translations."
            ),
            recommended_files=[MULTILINGUAL_REFERENCE_PATH],
        ))
        commit_progress(
            session, relative_path, current_xml,
            f"Multilingual pass round {round_number}: starting ({', '.join(current_languages)})",
            metadata_content=metadata,
        )

        topic = _build_translation_topic(current_languages)
        branch_xml, metadata, branch_fields, reference_cache = read_current_draft(session, relative_path)
        build_result = build_question(
            author_backend, topic,
            question_title=derive_question_title(relative_path),
            existing_fields=branch_fields, existing_xml=branch_xml,
            retriever_backend=retriever_backend, stack_api_client=stack_api_client,
            reference_cache=reference_cache, bank_root=session.bank_root,
        )
        all_responses.extend(build_result.responses)
        commit_build_result(
            session, relative_path, metadata, build_result, f"multilingual round {round_number}",
        )
        if build_result.final_xml is not None:
            current_xml = build_result.final_xml
        if build_result.final_fields is not None:
            current_fields = build_result.final_fields

        if build_result.succeeded:
            push_and_open_pr(
                session, relative_path, title=pr_title,
                body=f"Automated multilingual finishing pass.\n\nLanguages added: {', '.join(current_languages)}",
            )

        result_summary = summarize_build_result(build_result, notes=review_notes_text())
        # The translations' review, as data for an interface, like a build round's
        # (agents/planned_authoring.py): the web app shows its card and buttons.
        emit(
            "pipeline", "review_ready",
            f"Translation round {round_number} {'passed' if build_result.succeeded else 'did not pass'} STACK's checks.",
            console=False, round=round_number, translation=True,
            build_passed=bool(build_result.succeeded and current_xml),
            observations=[asdict(observation) for observation in build_result.observations],
        )
        review_decision, review_responses = run_review_conversation(
            session, relative_path, planner_backend, result_summary,
            instructions_template=MULTILINGUAL_REVIEW_INSTRUCTIONS_TEMPLATE,
            observations=build_result.observations, build_passed=bool(build_result.succeeded and current_xml),
        )
        all_responses.extend(review_responses)

        if review_decision.decision == "APPROVE" and not build_result.succeeded:
            # Same defense-in-depth as agents/planned_authoring.py's own
            # base-build check — never trust an APPROVE label against a
            # round that never actually produced a passing draft.
            emit(
                "pipeline", "approve_without_passing_build",
                "Planner said APPROVE but this pass never passed the STACK API "
                "check — there is no real translated draft to approve. Treating "
                "this as a retry instead.",
            )
            review_decision.decision = "REJECT"

        if review_decision.decision == "ABANDON":
            emit(
                "pipeline", "multilingual_declined",
                "Translations declined — keeping the already-approved base question as final.",
            )
            return MultilingualPhaseResult(
                final_xml=base_xml, final_fields=base_fields, translated=False,
                rounds_used=round_number, all_responses=all_responses,
            )

        if review_decision.decision == "APPROVE":
            emit("pipeline", "multilingual_done", f"Translations approved after round {round_number}.")
            # Adopt any 'intended' qtest verdicts from THIS review (2026-08-13,
            # the qtest severity split) — in memory is enough here: the
            # returned final_xml becomes the caller's current_xml, which the
            # final-description commit persists right before the merge (see
            # agents/planned_authoring.py's APPROVE branch, where the base
            # build's own adoption is explained in full).
            intended = [
                observation for observation in build_result.observations
                if review_decision.qtest_verdicts.get(
                    (observation.testcase, observation.prt_name)) == "intended"
            ]
            if intended and current_xml:
                current_xml = apply_confirmed_expectations(current_xml, intended)
                emit("pipeline", "qtest_expectations_adopted",
                     f"Adopted {len(intended)} observed qtest outcome(s) as the tests' expectations.")
            return MultilingualPhaseResult(
                final_xml=current_xml, final_fields=current_fields, translated=True,
                rounds_used=round_number, all_responses=all_responses,
            )

        # REJECT: same two independent choices as the base Plan<->Build<->
        # Review loop (agents/planned_authoring.py) — which languages to
        # aim for next, and whether to keep or discard this attempt.
        if review_decision.plan_changed and review_decision.revised_plan:
            new_languages = parse_language_list(review_decision.revised_plan)
            if new_languages:
                current_languages = new_languages
        if not review_decision.keep_draft:
            _, metadata, _ = read_session_files(session, relative_path)
            metadata = append_entry(metadata, MetadataEntry(
                sequence=next_sequence(metadata), agent="user",
                body="User chose to discard this translation attempt — reverted to the pre-pass, already-approved draft.",
            ))
            commit_progress(
                session, relative_path, base_xml,
                "Reverted to pre-translation draft", metadata_content=metadata,
            )
            current_xml = base_xml
            current_fields = base_fields
