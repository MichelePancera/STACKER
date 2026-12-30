"""
Full Concierge <-> Planner <-> Retriever <-> Author <-> STACK-API pipeline.

WHAT THIS DOES:
The top-level orchestration for a whole sitting with this system, per the
design in PROJECT_LOG.md ("Metadata + stateless-via-GitHub redesign", and
"Narrowed scope back down for now; built the Concierge"). The Concierge is
the hub: the user starts there, goes off to work on a question, comes back,
and repeats for as long as they like — one sitting can cover several
questions.

Per question (see _run_one_question_session below):

1. An interactive Concierge conversation (agents/concierge_session.py)
   figures out whether the user wants a brand-new question or to work on
   an existing one — and, for an existing one, lands on a real branch
   (a fresh edit, or resuming an unfinished session).
2. An interactive Planner conversation (agents/planning_session.py) turns
   the user's idea into an approved plan, on that same branch.
3. The plan is sent to the build phase (agents/retrieved_authoring.py) —
   Retriever picks the references, Author writes the whole question, the
   STACK API checks it.
4. Whatever comes back — a passing draft, or a hard failure — goes back to
   a live Planner conversation with the user.
5. The user decides: approve (done — merge the PR), reject (with two
   independent choices: is the plan changing, and should the branch's
   current draft be kept as the next round's starting point, or reverted
   back to what it was before this session's own work began), or abandon
   the run entirely (close the PR, optionally delete the branch). This
   loop is deliberately NOT capped — unlike the bounded Author<->STACK-API
   loop inside one build, the user personally gates every single round here,
   so there is no silent-runaway-cost risk to guard against.
6. However that ended, the user lands back with the Concierge, which is
   told what happened (see describe_session_outcome below) so it can pick
   the conversation back up knowingly. Only the user saying they're
   finished ends the sitting.

WHY STEP 6 EXISTS (2026-07-16):
Michele's own ask: "I want the conversation not to be over with the
planner: I want to go back to the concierge." Before this, approving a
question — the SUCCESS case — terminated the whole program just as surely
as abandoning did, and working on a second question meant starting the
process over from scratch. The Concierge was already the natural home for
"what next?" (it's the one agent that knows the bank as a whole rather
than one question), so it became the hub rather than a one-shot gate.

THIS FILE IS WHERE GIT LIVES NOW (2026-07-31):
It used to be "stateless via GitHub, all the way through": every agent
below Concierge re-read the question fresh from `session`'s branch and
committed back what it produced, including between two steps running in
the same process, milliseconds apart. That is no longer true below this
layer. The build phase (agents/retrieved_authoring.py) takes fields as an
argument and returns fields; this file reads the branch before it, and
commits what came back after. Michele's own framing: **the log is a trace,
not a transport** — see that module's docstring for the whole reasoning,
and note what it buys here specifically, which is that a build phase can no
longer half-commit itself into a state nobody planned for.

Resumability didn't move with it: it lives exactly where it always
mattered, at the session level. The branch, the PR, the plan, and the
metadata log all survive the process; a bounded retry loop inside one
build never did.

WHY "KEEP DRAFT" VS. "START FRESH" NEEDED RETHINKING FOR THIS DESIGN:
An early version of this loop chose between two in-process Python values
(revise from the current draft, or reset to the original). Now that every
build round is committed to the branch as it finishes, there is no separate
"discarded" state sitting in memory to fall back to — "keep draft" is
simply what happens by default (the next round reads whatever's already on
the branch, as always). "Start fresh" instead means explicitly REVERTING
the file back to what it was before this session's own work began, as a new
commit — never rewriting or force-pushing history, just appending an
"undo," consistent with every other write in this system being
append-only/progressive.

WHY THIS IS ITS OWN MODULE:
Same orchestration-modularity reasoning as agents/authoring_loop.py
and agents/retrieved_authoring.py — none of the layers underneath need to
know anything about Concierge's or Planner's existence. Only this file
knows about wiring the whole session together.
"""

import functools
import html
import json
import os
import re
import traceback
from dataclasses import asdict, dataclass, field
from typing import Optional

from agents.agent_settings import live_settings
from agents.backend import AgentBackend
from agents.concierge import IssueActionSummary, ParsedConciergeDecision, ParsedIssueAction, ParsedIssueEdit
from agents.concierge_session import run_concierge_session
from agents.multilingual_pass import run_multilingual_finishing_phase
from agents.navigation_request import (
    NavigationRequest, QuestionSwitchRequested, describe_for_concierge, parse_navigation_request,
)
from agents.planner import (
    describe_final_question, parse_agent_settings_change, split_additional_languages, split_reference_pointers,
)
from agents.planning_session import PLAN_LOCKED_LABEL, emit_plan_saved, run_planning_session, run_review_conversation
from agents.progress_log import emit
from agents.question_bank import (
    EditingSession, _layout_for, _nest_new_question_path, with_existing_folder_case, close_pr, commit_progress, commit_review_mark, create_issue,
    create_new_question_stub, delete_branch, derive_question_title, discarded_on_failure, edit_issue,
    list_unfinished_sessions, merge_pr, push_and_open_pr, question_file_exists, questions_changed_on_branch, read_branch_plan,
    read_session_files,
    reserve_editing_session_for_edit, reserved_new_question_path, resume_editing_session, start_editing_session,
)
from agents.interface_decision import only_buttons_approve
from agents.qtest_confirm import apply_confirmed_expectations
from agents.run_context import current_run, set_run_question, use_run
from agents.question_banks import resolve_bank, resolve_bank_path
from agents.question_metadata import (
    MetadataEntry, append_entry, latest_entry_recommended_files, new_metadata_file, next_sequence,
)
from agents.question_plan import new_plan_file
from agents.build_blocks import _author_tools, author_steps_off, build as build_with_block, choose as choose_block
from agents.retrieved_authoring import build_question, summarize_build_result
from agents.agent_notes import begin_round, close_notes, review_notes_text
from agents import students
from agents.session import current_session
from agents.students import as_records, findings_text, keep_entry, kept_findings, replay_kept, run_students
from agents.session_draft import commit_build_result, read_current_draft
from agents.settings_command import describe_current
from agents.stack_api_client import StackApiClient


@dataclass
class PlannedPipelineResult:
    """
    The outcome of ONE question's session — not the whole sitting, which
    may cover several (see SessionLoopResult below).

    stopped_reason is one of: "approved" (the user accepted a result),
    "stopped_after_stub_creation" (the user only wanted a new question
    reserved/created, not planned/built yet — see Concierge's
    STOP_AFTER_CREATION field), "abandoned_during_planning",
    "abandoned_after_review", "paused" (the user chose to stop for now
    without abandoning — branch/PR left open exactly as committed,
    resumable later, see ParsedPlannerDecision's PAUSE),
    "left_for_navigation" (PAUSE's exact semantics, reached through the
    interface's own controls rather than a Planner decision — see
    `navigation` below), "invalid_save_path"/"save_path_collision"
    (Concierge proposed a bad path — shouldn't normally happen, since it
    validates and confirms itself, but checked again here rather than
    trusted blindly).
    """
    succeeded: bool
    final_xml: Optional[str]
    final_plan: Optional[str]
    stopped_reason: str
    rounds_used: int
    # Every AgentResponse from this question's own session — every Planner
    # chat turn, plus every Retriever/Author call from every build round —
    # so a caller can sum up real cost/token usage per question, the same
    # way BuildResult.responses is used for the build phase itself.
    # The Concierge's own turns are NOT here: it's the hub between
    # questions, not part of any one of them, so its calls live on
    # SessionLoopResult instead.
    all_responses: list = field(default_factory=list)
    # Which question this session worked on (relative to questions/), for
    # a caller that wants to tag logged usage with it (see
    # agents/pipeline_usage_log.py).
    relative_path: Optional[str] = None
    # Set only with stopped_reason "left_for_navigation" (2026-09-09): the
    # interface's own request that ended this session — where the user
    # went next. The hub loop routes on it (see run_planned_pipeline).
    navigation: Optional[NavigationRequest] = None


@dataclass
class SessionLoopResult:
    """
    A whole sitting: every question the user worked on, in order, plus the
    Concierge hub conversation that strung them together.

    Replaced a bare PlannedPipelineResult as run_planned_pipeline()'s
    return type on 2026-07-16, when the Concierge became a hub the user
    returns to (see module docstring) — "the" result stopped being a
    coherent idea once one run could finish three questions and abandon a
    fourth. Deliberately keeps each session's own result intact rather than
    flattening them into summary counters: agents/pipeline_runner.py needs
    the per-question detail to attribute cost to the right question in
    agents/pipeline_usage_log.py, which is the whole point of that log's
    relative_path column.

    `sessions` is empty when the user arrived and left without working on
    anything — the case that used to be "abandoned_during_concierge".
    """
    sessions: list = field(default_factory=list)
    # Every Concierge turn across the whole sitting, from every return trip
    # — attributable to no single question, so tracked separately from each
    # session's own all_responses.
    concierge_responses: list = field(default_factory=list)

    @property
    def all_responses(self) -> list:
        """Every billed call from the entire sitting, for a caller that just wants the total."""
        calls = list(self.concierge_responses)
        for session in self.sessions:
            calls.extend(session.all_responses)
        return calls


_SAFE_PATH_SEGMENT = re.compile(r"^[A-Za-z0-9_-]+$")
# A category's folder may also hold spaces and any letter ("linear equations", "U01 - Spazi Vettoriali",
# "Proporzionalità"), as the folders of banks imported from Moodle already do (Michele, 2026-12-04: "category
# names should be able to contain spaces"). Never a space at either end (Windows drops it), and never
# a character a file system or Moodle's category path refuses (/ \ : * ? " < > |). The file name stays strict.
_SAFE_FOLDER_SEGMENT = re.compile(r"[\w\- ]+")   # used with fullmatch, and no space at either end

# What the Concierge is told happened while the user was away, keyed by
# PlannedPipelineResult.stopped_reason — see describe_session_outcome().
_SESSION_OUTCOME_TEMPLATES = {
    "approved": (
        "The user approved the finished question '{path}', and it has been merged into "
        "the question bank's main branch. That one is done."
    ),
    "stopped_after_stub_creation": (
        "'{path}' was created and reserved as an empty question, exactly as the user "
        "asked — nothing has been planned or built into it yet. Its session is still "
        "open, so it can be picked up again any time."
    ),
    "abandoned_during_planning": (
        "The user abandoned the session for '{path}' while it was still being planned. "
        "No question was built."
    ),
    "abandoned_after_review": (
        "The user abandoned the session for '{path}' after reviewing a build. Whatever "
        "had been built was discarded."
    ),
    "paused": (
        "The user paused the session for '{path}'. Everything built so far is committed "
        "and its session is still open, so it can be resumed later exactly where it "
        "left off."
    ),
    "invalid_save_path": (
        "The session never started: the path proposed for the new question ('{path}') "
        "wasn't a valid question-bank path."
    ),
    "save_path_collision": (
        "The session never started: '{path}' already exists in the question bank, so a "
        "new question couldn't be created there."
    ),
    "edit_target_missing": (
        "The session never started: '{path}' isn't in the question bank's main branch, so "
        "there was nothing to edit. This usually means the question only exists on an "
        "unfinished session's branch — its work was never merged. Check "
        "`list_unfinished_sessions`: if there's an open session for it, the two things that "
        "actually work are resuming that session, or creating the question fresh as a NEW "
        "one at that path. Explain this to the user and let them choose — don't offer a "
        "fresh edit of it again, that's exactly what just failed."
    ),
    "bank_not_found": (
        "The session for '{path}' never started: the bank name given doesn't match any "
        "actually configured question bank. The configured banks are listed in your own "
        "instructions — use one of those names exactly, confirm the right one with the "
        "user, and try again."
    ),
    "resume_target_unreadable": (
        "The session for '{path}' never started: even after correcting the path against "
        "what's really on its branch, no question file there could actually be read. Call "
        "`list_unfinished_sessions` again to see what's really there before retrying."
    ),
}


# In front of a failed change's summary when an earlier version stands (agent-facing wording: DRAFT for Michele, 2026-12-30).
WORKING_VERSION_STANDS = ("This change did not work. The version before it, which passed STACK's checks, is back on the branch and on "
                          "the user's page, and can be added as it is. What follows is about the change that failed.")


def describe_session_outcome(result: PlannedPipelineResult) -> str:
    """
    One plain sentence about how a question's session ended, for the
    Concierge to be told when the user lands back with it (see
    agents/concierge.py's SESSION_OUTCOME_CONTEXT_TEMPLATE).

    WHY THE CONCIERGE HAS TO BE TOLD AT ALL: it never sees the Planner,
    or Author conversations — the whole point of this project's
    agent separation. Without this it would be picking the conversation
    back up with no idea whether the user just merged something or just
    threw it away, which reads as either amnesia or indifference.

    An unrecognized stopped_reason still produces something honest rather
    than raising: a new one is a plausible future addition, and it should
    degrade to a vaguer sentence, not crash a live session.
    """
    path = result.relative_path or "(unknown)"
    if result.stopped_reason == "left_for_navigation" and result.navigation is not None:
        # Not a fixed template: what the Concierge needs to hear depends on
        # where the interface sent the user next (and the router may yet
        # override this with the reason a direct Planner jump could not be
        # made — see run_planned_pipeline).
        return describe_for_concierge(result.navigation, left_path=path)
    template = _SESSION_OUTCOME_TEMPLATES.get(result.stopped_reason)
    if template is None:
        return f"The session for '{path}' ended: {result.stopped_reason}."
    return template.format(path=path)


# What the user is greeted with on landing back at the Concierge after a
# ROUTINE outcome — one where the Concierge has nothing to explain or fix,
# only "what next?" to ask (2026-10-01, cleanup review item C5: the billed
# call that used to write this took ~13 s on Grok). Every other outcome (a
# path that wasn't valid, a bank not found, a crash, an interface jump) has
# no entry here and still gets the Concierge's real opening call.
_SESSION_GREETINGS = {
    "approved": "{path} is merged into the bank's main branch. What next — another question, "
                "more work on this one, or done for now?",
    "paused": "{path} is paused: everything so far is committed and its session stays open, "
              "so you can pick it up later. What next?",
    "abandoned_during_planning": "{path} was abandoned during planning — nothing was built. What next?",
    "abandoned_after_review": "{path} was abandoned, and what had been built was discarded. What next?",
    "stopped_after_stub_creation": "{path} is reserved as an empty question; its session stays open "
                                   "for later. What next?",
}


def describe_session_greeting(result: PlannedPipelineResult) -> Optional[str]:
    """
    The fixed welcome-back line for a routine outcome, or None when the
    Concierge should make its real opening call instead (see
    _SESSION_GREETINGS). Paired with describe_session_outcome(), whose
    report still reaches the Concierge — with the user's next message.
    """
    template = _SESSION_GREETINGS.get(result.stopped_reason)
    if template is None:
        return None
    return template.format(path=result.relative_path or "(unknown)")


def _validate_save_path(path: str) -> Optional[str]:
    """
    Check that `path` actually looks like a question-bank file path — a
    second check even though Concierge already validates/confirms this
    itself in conversation, rather than trusting an agent's structured
    output blindly (see PROJECT_LOG.md, "First full new-question live
    run" for why a bad path getting through even once is worth guarding
    against twice). Returns None if `path` looks valid, otherwise a
    specific, human-readable reason.
    """
    normalized = path.replace("\\", "/").strip("/")
    if not normalized.lower().endswith(".xml"):
        return "must end with '.xml' — STACK question files are always XML."
    if normalized == "questions" or normalized.lower().startswith("questions/"):
        return (
            "must not start with 'questions/' — every path is already relative to the "
            "bank's questions/ folder (that's what list_question_files() itself returns), "
            "so a leading 'questions/' segment nests the file one folder too deep."
        )
    segments = normalized.split("/")
    for folder in segments[:-1]:
        if not _SAFE_FOLDER_SEGMENT.fullmatch(folder) or folder != folder.strip():
            return (
                f"'{folder}' isn't a valid category name — use letters, numbers, spaces, "
                f"underscores and hyphens, with no space at either end (e.g. 'linear algebra')."
            )
    filename_without_extension = segments[-1][: -len(".xml")]
    if not _SAFE_PATH_SEGMENT.match(filename_without_extension):
        return (
            f"'{segments[-1]}' isn't a valid filename — use only letters, numbers, "
            f"underscores, and hyphens before '.xml' (e.g. 'two_lines_intersecting.xml')."
        )
    return None


def _resolve_resumed_relative_path(given: str, relative_paths: list) -> str:
    """
    Correct Concierge's typed RELATIVE_PATH against what's really on a
    resumed branch — but safely.

    A branch forked from `main` carries every question in the whole
    bank (nothing is ever deleted from a branch), so `relative_paths`
    (from resume_editing_session()) is NOT "the one file this session
    is about" the way UnfinishedSession's own docstring assumes ("almost
    always exactly one") — that was only ever true while the bank held
    a single question. CONFIRMED LIVE 2026-07-24, the same day as the
    original RELATIVE_PATH fix this replaces: blindly taking
    relative_paths[0] as ground truth picked an unrelated question
    (U3.08) instead of the one actually being resumed (U07.01), purely
    because U3.08 happened to sort first in the branch's full file
    list — Planner then spent a real, billed round (~$5, one outsized
    cache-write call) analyzing entirely the wrong question before the
    mistake was caught.

    Only correct when EXACTLY ONE file on the branch shares `given`'s
    own basename, as an exact match or as a suffix (covering the
    original bug's shape: Concierge writing "U07.01.xml" as a shorthand
    for the real, long descriptive filename) — anything else (no match,
    or more than one) is left alone, so a genuinely wrong or ambiguous
    guess surfaces as read_session_files()'s own RuntimeError (caught
    just below, degrading to resume_target_unreadable) rather than
    silently building against the wrong question.
    """
    if not relative_paths or given in relative_paths:
        return given
    given_stem = os.path.splitext(os.path.basename(given))[0]
    candidates = [
        path for path in relative_paths
        if os.path.splitext(os.path.basename(path))[0].endswith(given_stem)
    ]
    return candidates[0] if len(candidates) == 1 else given


def _parse_issue_number(text: str) -> Optional[int]:
    """"#46" or "46" -> 46; None if it isn't a real number. Shared by _execute_issue_action() below."""
    stripped = text.lstrip("#").strip()
    return int(stripped) if stripped.isdigit() else None


class BranchSkipped(ValueError):
    """A branch reserve_branch_for_issue() won't create, and why: "'path': the reason"."""


def reserve_branch_for_issue(bank, issue_number: int, mode: str, path: str, closes_on_merge: bool) -> tuple:
    """
    One draft for issue `issue_number`: a branch and a draft PR whose body
    says "Closes #N." or "Part of #N.", made now. `mode` "NEW" makes the
    empty stub at `path` (nested into its own folder where the bank's layout
    has one); "EDIT" reserves the existing question at `path`. `bank` is a
    resolved BankInfo. Returns (branch name, the path actually used).

    Raises BranchSkipped for a path that can't be used (invalid, already in
    the bank, no such question), RuntimeError/OSError when git or GitHub fails.

    Shared since 2026-10-12 by the Concierge's create_or_use_issue
    (_execute_issue_action below) and the web app's "Start working on this"
    (agents/bank_requests.py), so a draft started by hand and one started by
    the Concierge are the same thing.
    """
    if mode == "NEW":
        validation_error = _validate_save_path(path)
        if validation_error:
            raise BranchSkipped(f"'{path}': invalid path ({validation_error})")
        # Never nested for a bank whose layout doesn't support it
        # (see BankLayout.supports_folder_per_question) — same
        # reasoning as run_one_question_pipeline's NEW branch.
        nested_path = _nest_new_question_path(path) if _layout_for(bank.layout).supports_folder_per_question else path
        nested_path = with_existing_folder_case(nested_path, bank_root=bank.path, layout=bank.layout)
        if question_file_exists(nested_path, bank_root=bank.path, layout=bank.layout):
            raise BranchSkipped(f"'{nested_path}': already exists in the question bank")
        # Reserved against the drafts in progress too; a taken name gets "_2"
        # (see reserved_new_question_path; log 2026-10-22, end of day).
        with reserved_new_question_path(nested_path, bank_root=bank.path, layout=bank.layout) as free_path:
            session = create_new_question_stub(
                free_path, issue_ref=f"#{issue_number}", closes_on_merge=closes_on_merge, bank_root=bank.path,
                layout=bank.layout,
            )
        path_used = free_path
        title = f"New question: {path_used}"
    else:
        if not question_file_exists(path, bank_root=bank.path, layout=bank.layout):
            raise BranchSkipped(f"'{path}': no such question exists")
        session, path_used = reserve_editing_session_for_edit(
            path, f"#{issue_number}", f"Reserved as part of issue #{issue_number}.",
            closes_on_merge=closes_on_merge, bank_root=bank.path, layout=bank.layout,
        )
        # path_used may differ from `path`: reserve_editing_session_for_edit()
        # auto-migrates a still-flat/imported question to the folder-per-question
        # convention the first time anyone edits it (see its own docstring) — the
        # PR/title and every downstream read must use the path it actually landed
        # at, not the flat one Concierge/the caller originally proposed.
        title = f"Edit: {path_used}"
    with discarded_on_failure(session):
        push_and_open_pr(session, path_used, title=title, body="")
    return session.branch_name, path_used


def _execute_issue_action(parsed: ParsedIssueAction) -> str:
    """
    Do what Concierge's `create_or_use_issue` tool asked for, for real:
    create (or resolve) the issue, then eagerly create every declared
    branch — see PROJECT_LOG.md, 2026-07-18, for the full design. Passed
    into run_concierge_session() as its execute_issue_action callback (see
    that module's docstring for why the actual git write has to live here,
    not in agents/concierge_session.py itself, and why that stayed true
    when the transport became a tool call on 2026-07-31).

    Returns a plain-text summary (on success an IssueActionSummary, which
    also carries the branches created) — never raises — so one bad branch (an
    invalid path, a question that doesn't actually exist for an EDIT)
    doesn't lose the whole batch or crash the Concierge conversation; it's
    reported back to Concierge as a SKIPPED/FAILED line, and the good
    ones still get created. Same reasoning covers `parsed.bank_name`
    (2026-07-19, see agents/question_banks.py) — a name that doesn't match
    a real configured bank is reported as an error string, never trusted
    far enough to reach a real git/GitHub call.

    CLOSES vs. PART OF: a CREATE_NEW issue with EXACTLY ONE declared
    branch always gets "Closes #N" — putting that keyword on more than one
    PR would auto-close the issue the moment the FIRST of them merges,
    while the others are still outstanding, so more than one branch always
    gets "Part of #N" instead regardless of anything else.

    USE_EXISTING is different: branches may already exist against this
    issue from an earlier round, so "this round's count" alone can't tell
    us whether this is really the last one needed — Concierge's own
    `create_or_use_issue` call now carries an explicit closes_on_merge
    judgment for exactly this case (added 2026-07-23; see ParsedIssueAction's
    own docstring), so a USE_EXISTING issue with exactly one branch closes
    when Concierge says so, "Part of #N" (closing left as an explicit,
    separate action later) otherwise — the same conservative "Part of"
    default as before this field existed, for multiple branches or when
    Concierge didn't say yes. CONFIRMED LIVE 2026-07-23: before this field
    existed, EVERY USE_EXISTING issue this project has ever made this way
    (every one of the five Tier-A sub-issues under issue #1, at the time)
    stayed open forever after its one branch merged, with nothing to ever
    close it automatically, because CREATE_NEW was the only case that ever
    got "Closes #N" at all. This function only DECIDES `closes_on_merge`
    and records it (via create_new_question_stub/
    reserve_editing_session_for_edit, in the question's own metadata) —
    it no longer builds the "Closes #N."/"Part of #N." text itself;
    push_and_open_pr() derives and (re-)appends that on every call it
    ever makes for this branch, so a later caller that updates the PR
    body for an unrelated reason (a build result, a plan) can't
    accidentally wipe it out — see that function's own docstring for the
    real bug (2026-07-19) this replaced.
    """
    try:
        bank = resolve_bank(parsed.bank_name)
    except ValueError as e:
        return f"Error: {e} — nothing was created."
    bank_root = bank.path

    if parsed.action == "CREATE_NEW":
        if not parsed.issue_title or not parsed.issue_title.strip():
            return (
                "Error: issue_title was empty for a CREATE_NEW action — nothing was created. "
                "If the issue already exists (e.g. a retry after a branch failed), call this "
                "again with action USE_EXISTING and the real issue_number instead of CREATE_NEW."
            )
        parent = _parse_issue_number(parsed.issue_parent) if parsed.issue_parent else None
        try:
            issue_number = create_issue(parsed.issue_title, parsed.issue_body, parent=parent, bank_root=bank_root)
        except RuntimeError as e:
            return f"Error: couldn't create the issue ({e}) — nothing was created."
        header = f"Issue #{issue_number} created: '{parsed.issue_title}'" + (
            f" (sub-issue of #{parent})." if parent else "."
        )
    else:
        issue_number = _parse_issue_number(parsed.issue_number)
        if issue_number is None:
            return f"Error: ISSUE_NUMBER ('{parsed.issue_number}') isn't a valid issue number — nothing was created."
        header = f"Using existing issue #{issue_number}."

    closes_on_merge = len(parsed.branches) == 1 and (
        parsed.action == "CREATE_NEW" or (parsed.action == "USE_EXISTING" and parsed.closes_on_merge)
    )

    lines = [header]
    reserved = []  # (branch, path) per branch created — the executor's start_now reads it (IssueActionSummary)
    for mode, path in parsed.branches:
        try:
            branch_name, path_used = reserve_branch_for_issue(bank, issue_number, mode, path, closes_on_merge)
            lines.append(f"- {mode} '{path_used}' — branch {branch_name} created and reserved")
            reserved.append((branch_name, path_used))
        except BranchSkipped as e:
            lines.append(f"- SKIPPED {e}")
        except (RuntimeError, OSError) as e:
            # OSError alongside RuntimeError since 2026-07-22: a bad-but-
            # syntactically-valid path (e.g. a redundant leading
            # "questions/" segment slipping past _validate_save_path) can
            # fail as a raw filesystem error inside commit_progress's own
            # open() rather than a RuntimeError — that crashed the whole
            # pipeline process instead of degrading to a FAILED line here,
            # same as every other branch failure.
            lines.append(f"- FAILED '{path}': {e}")

    return IssueActionSummary("\n".join(lines), reserved=reserved, issue_number=issue_number)


def _execute_issue_edit(parsed: ParsedIssueEdit) -> str:
    """
    Do what Concierge's `edit_issue` tool asked for, for real: apply
    whichever of title/body/state/parent/comment the user actually asked to
    change to an issue that already exists (see agents/question_bank.py's
    edit_issue()). Passed into run_concierge_session() as its
    execute_issue_edit callback (same "the actual repo write has to live
    here, not in agents/concierge_session.py itself" reasoning as
    _execute_issue_action above).

    Returns a plain-text summary — never raises — so a bad issue number or
    a failed repo command is reported back to Concierge as an error line
    rather than crashing the conversation, same as _execute_issue_action.
    """
    try:
        bank_root = resolve_bank_path(parsed.bank_name)
    except ValueError as e:
        return f"Error: {e} — nothing was changed."

    issue_number = _parse_issue_number(parsed.issue_number)
    if issue_number is None:
        return f"Error: '{parsed.issue_number}' isn't a valid issue number — nothing was changed."

    parent_number = None
    if parsed.new_parent:
        parent_number = _parse_issue_number(parsed.new_parent)
        if parent_number is None:
            return f"Error: parent '{parsed.new_parent}' isn't a valid issue number — nothing was changed."

    changes = []
    if parsed.title:
        changes.append(f"title -> '{parsed.title}'")
    if parsed.body:
        changes.append("body updated")
    if parent_number is not None:
        changes.append(f"parent -> #{parent_number}")
    elif parsed.remove_parent:
        changes.append("parent removed")
    if parsed.comment:
        changes.append("comment added")
    if parsed.assign:
        changes.append(f"assigned {', '.join(parsed.assign)}")
    if parsed.unassign:
        changes.append(f"unassigned {', '.join(parsed.unassign)}")
    if parsed.state == "CLOSED":
        changes.append(f"closed{f' ({parsed.close_reason})' if parsed.close_reason else ''}")
    elif parsed.state == "OPEN":
        changes.append("reopened")

    if not changes:
        return f"Error: the edit for #{issue_number} named no actual change — nothing was changed."

    try:
        if any((parsed.title, parsed.body, parent_number is not None, parsed.remove_parent, parsed.state,
                parsed.comment)):
            edit_issue(
                issue_number, bank_root=bank_root,
                title=parsed.title or None, body=parsed.body or None,
                parent=parent_number, remove_parent=parsed.remove_parent,
                state=parsed.state or None, close_reason=parsed.close_reason or None,
                comment=parsed.comment or None,
            )
        if parsed.assign or parsed.unassign:
            # The issue and its open drafts, so every list says who is on them (issue #39).
            from agents.bank_requests import assign_work
            from agents.question_banks import resolve_bank
            assign_work(resolve_bank(parsed.bank_name), issue_number, add=parsed.assign, remove=parsed.unassign)
    except RuntimeError as e:
        return f"Error editing #{issue_number}: {e}"

    return f"Issue #{issue_number} updated: {', '.join(changes)}."


def _defect_text(finding: dict) -> str:
    """One confirmed student finding, for the Author: what was submitted, what STACK did, why it's wrong."""
    answers = json.dumps(finding.get("answers") or {}, ensure_ascii=False)
    return (f"- {finding.get('number')}, variant {finding.get('variant')}: submitted {answers}; "
            f"STACK: {finding.get('engine') or finding.get('what_happened')}; wrong because: {finding.get('why_wrong')}")


def _apply_agent_settings_change(raw: str) -> list:
    """
    Apply a raw AGENT_SETTINGS_CHANGE value (see agents/planner.py's
    parse_agent_settings_change()) to the live settings, right now — shared
    by both places this project's Planner can produce one: the plan-
    confirmation moment (agents/planning_session.py's run_planning_session)
    and every round's own review conversation (run_review_conversation).
    Returns only the (agent_name, enabled) pairs that were REAL changes —
    live_settings().set_enabled() returns False for a no-op (the agent was
    already in that state) — which is exactly what
    _confirm_before_build_round() below needs to decide whether its pause
    has anything worth showing; a Planner suggestion that changed nothing
    real shouldn't earn a pause any more than no suggestion at all.

    A malformed agent name or an attempt to disable a non-togglable agent
    (Planner/Concierge) is reported via its own progress-log event rather
    than silently dropped or allowed to raise past this call and crash an
    otherwise-valid round.
    """
    changed = []
    for agent_name, enabled in parse_agent_settings_change(raw):
        try:
            if live_settings().set_enabled(agent_name, enabled):
                changed.append((agent_name, enabled))
        except ValueError as e:
            emit("pipeline", "agent_settings_change_rejected", str(e))
    return changed


def _start_from_origin(session: EditingSession, relative_path: str, metadata: str, plan_text: str) -> dict:
    """
    What a new question's first build starts from when its plan began as a similar question's (the Planner's
    start_from, agents/plan_origin.py; Michele, 2026-11-26), as build_question's keywords:
    - the plan locked UNCHANGED: the origin's question as it is (`existing_xml`, `existing_fields`, `as_is`
      naming where it is from), checked first, the Author called only if a check fails;
    - the plan CHANGED: the origin's question proposed whole (`start_from`), with what changed in the plan;
      the desk searches again as always, so another question can still win.
    {} when there is no origin, or its question isn't on this machine (the build then writes from the plan).
    """
    from agents.docs_reader import WholeChoice
    from agents.plan_origin import ORIGIN_LABEL, latest_origin, origin_question, unchanged, what_changed
    if ORIGIN_LABEL not in (metadata or ""):
        return {}   # no plan here started from a similar question: nothing to read from git
    from agents.question_bank import session_baseline_sequence
    from agents.question_fields_bridge import render_fields_view
    from agents.question_metadata import entries_since
    from agents.question_model import parse_question_xml
    origin = latest_origin(entries_since(metadata, session_baseline_sequence(session, relative_path)))
    if origin is None:
        return {}
    xml = origin_question(origin, _question_name(session, relative_path))
    if not xml.strip():
        emit("pipeline", "origin_missing",
             f"The plan was started from {origin.title} ({origin.where}), but its question isn't here: "
             f"the Author writes it from the plan.")
        return {}
    if unchanged(origin, plan_text):
        emit("pipeline", "origin_as_is", f"The plan is {origin.title}'s, unchanged: building it as it is.")
        return {"existing_xml": xml, "existing_fields": render_fields_view(parse_question_xml(xml)),
                "as_is": origin.where}
    emit("pipeline", "origin_changed", f"The plan was started from {origin.title} and changed: the Author "
         f"is given that question to start from, with what changed.")
    return {"start_from": WholeChoice(
        key=origin.title, reason="the plan was started from this question",
        differences=what_changed(origin, plan_text), text=render_fields_view(parse_question_xml(xml)),
        source=origin.where)}


def _plan_edited_by_hand(session: EditingSession, relative_path: str, plan_text: str,
                         additional_languages: list) -> tuple:
    """
    The plan the next build round follows: (plan_text, additional_languages).
    The plan file on the branch wins when the person edited it by hand since
    the plan was locked (issue #6 part B, review of 2026-10-13): the round
    used to build from the copy held here, so an edit made during the
    review or at the build pause reached the Planner but never the AI
    author. Its languages are read from it the same way; its reference
    pointers are left as recorded (they live in the metadata entry the
    Author's references are read from), so a hand edit can't drop them.

    The adopted plan is also recorded as a new "plan locked" entry,
    committed on the branch (second review of 2026-10-13): the review
    Planner is seeded with the session's history, whose last "plan locked"
    entry was still the old plan, and its own resync started from the file,
    so it judged the next draft against a plan the user had already
    changed and never heard of the change. The entry keeps the last locked
    entry's reference files; a resume reads it like any other.
    """
    on_branch = read_branch_plan(session, relative_path)
    if not on_branch.strip():
        return plan_text, additional_languages
    without_languages, languages = split_additional_languages(on_branch)
    clean, _pointers = split_reference_pointers(without_languages)
    if clean.strip() == (plan_text or "").strip():
        return plan_text, additional_languages
    emit("pipeline", "plan_from_file", "The build follows the plan as edited by hand.")
    xml, metadata, _ = read_session_files(session, relative_path)
    metadata = append_entry(metadata, MetadataEntry(
        sequence=next_sequence(metadata), agent="planner", round_label=PLAN_LOCKED_LABEL, body=clean,
        recommended_files=latest_entry_recommended_files(metadata, "planner", PLAN_LOCKED_LABEL),
    ))
    commit_progress(session, relative_path, xml, "Plan edited by hand: the build follows it",
                    metadata_content=metadata)
    return clean, languages


def _confirm_before_build_round(round_number: int, changed_settings: list) -> None:
    """
    A real "You:" prompt between a plan/decision being settled and the next
    build round actually starting — but ONLY when there's actually something
    to react to. Added 2026-07-18 after a live test (PR #35, see
    PROJECT_LOG.md/TODO.md) found Planner suggesting the Author be
    turned off right as a plan was confirmed or a REJECT was decided, with
    the pipeline going straight from that signal into the very round the
    suggestion was about — a user who agreed to act on it ("I'll toggle
    Author off myself now") had already missed the window by the time the
    round started.

    REDESIGNED 2026-07-19, Michele's own call, from an unconditional pause
    every round to this targeted one: the original version fired even when
    nothing had been suggested at all, which was real, needless friction —
    one keypress per round, every round, for a scenario (Planner actually
    suggesting a settings change) that's the exception, not the rule.
    That design was deliberate at the time because reliably detecting "did
    Planner just suggest something" would have needed a second detection
    mechanism alongside prose-sniffing — but agents/planner.py's own
    structured AGENT_SETTINGS_CHANGE field (added the same day, then only
    wired into the review conversation; now also wired into plan
    confirmation — see run_planning_session's own docstring) already IS
    that detector, so reusing it costs nothing new. `changed_settings` is
    the caller's own record of what was actually just applied (see
    _apply_agent_settings_change above) — empty on the ordinary path where
    Planner suggested nothing, which is when this now does nothing at all:
    no print, no emit, no input(), straight into the round, matching the
    conversation's own natural flow instead of interrupting it by default.

    When there IS something to show: shows what was just applied plus the
    same full per-agent settings table `/effort`/`/model`/`/agent` show
    (agents/settings_command.py's describe_current()) — context for
    anything else worth adjusting too — and waits at a real input() prompt.
    A settings command typed here is caught and applied by that file's
    input() wrapper before it ever reaches this function (same mechanism as
    every other prompt in this pipeline); anything else typed is simply
    discarded, since this prompt was never a conversation turn with any
    agent. Fires at the top of every round, not just the first — a REJECT
    loop-back is exactly as much "a build round about to start" as the
    first one.

    CONFIRMED REAL, LIVE (2026-07-19): the original unconditional version
    reached its settings table via a bare print(), invisible to ui/app.py —
    which only ever renders what's been emit()-ed to progress_log.jsonl. A
    run driven through the UI hit the resulting input() block (bridged
    exactly as intended — see agents/ui_bridge.py) with nothing in the
    browser saying a reply was expected: the transcript just went quiet
    right after Planner's "plan is final" message, indistinguishable from
    the pipeline having died. Using emit() instead of print() is what makes
    ui/chat_panel.py's _render_transcript able to show this pause at all when it
    does fire (see its own "build_round_pause" handling).

    WORDING, REVISITED 2026-07-24: this is still a real gate (a defense
    against Planner MISJUDGING that the user agreed to a toggle, not pure
    ceremony — see agents/planner.py's AGENT_SETTINGS_CHANGE contract,
    which this is the code-level backstop for), but a live session showed
    the ORIGINAL wording ("Just applied: author=off.") reading like a
    second yes/no right on the heels of the user having just said so to
    Planner a moment earlier — confusing enough that they typed "go on"
    twice, unsure the first one had landed. The message now frames this
    explicitly as a continuation of what was just agreed, not a fresh ask.
    """
    if not changed_settings:
        return
    change_summary = ", ".join(f"{agent}={'on' if enabled else 'off'}" for agent, enabled in changed_settings)
    emit(
        "pipeline", "build_round_pause",
        f"Continuing with {change_summary}, as just agreed — build round {round_number} starts next.\n\n{describe_current()}",
        header=True, round=round_number,
    )
    answer = input("Press Enter to continue (or change a setting above first): ")
    # The one thing typed here that is NOT discarded: the interface's own
    # navigation request (agents/navigation_request.py). This prompt is a
    # real input() the UI's controls can land on, and reading a request
    # as "continue" would start the very build round the user just walked
    # away from. Nothing to commit on the branch here — the plan or review
    # decision that led to this pause was committed by the loop that
    # produced it — and no Planner conversation is in flight to carry.
    request = parse_navigation_request(answer)
    if request is not None:
        print(f"\n[Leaving before the build round — switching to {request.describe_target()}.]\n")
        raise QuestionSwitchRequested(request)


# What to do with the draft of a question given up.
DELETE, PUT_BACK, KEEP = "delete", "put back", "keep"


def _ask_give_up() -> str:
    """
    What becomes of the draft when the Planner has understood that the person
    gives the question up: DELETE, PUT_BACK (as it was before this session) or
    KEEP. A fixed question, not another agent call.

    KEEP (2026-12-29) is the way out of a misunderstanding: until then both
    answers threw this session's work away. It is also what any answer that
    isn't one of the other two means, since it is the one that loses nothing.
    """
    answer = input(
        "\nGive this question up? Yes: delete its draft. No: put the draft back as it was before this "
        "conversation. Keep: leave everything as it is, to go on later. (yes/no): "
    ).strip().lower().rstrip(".")
    if answer in ("yes", "y", "delete the draft"):
        return DELETE
    return PUT_BACK if answer in ("no", "n", "put it back as it was") else KEEP


def _handle_abandon(
    session: Optional[EditingSession], relative_path: str, original_content: str, said: str = "Run abandoned.",
) -> bool:
    """
    True when the person kept the draft after all: nothing is touched, and the
    caller ends the session as PAUSE does. Otherwise:

    Close the session's PR without merging, then either delete the branch
    outright (the user's explicit choice) or discard only THIS session's
    own commits by reverting the XML back to `original_content` — what it
    looked like at the moment this session started (empty, for a brand-new
    question; whatever was already on the branch, for a resumed one) — as a
    new commit, never rewriting history, same append-only "undo" convention
    as the REJECT "start fresh" path below. Reverting the XML is enough now
    that it's the single source of truth (2026-07-26 — the old companion
    fields file is gone; see agents/question_fields_bridge.py).

    WHY THIS MATTERS FOR A RESUMED SESSION SPECIFICALLY:
    Before this, "keep the branch" left THIS session's own commits sitting
    on it untouched, and "delete the branch" threw away EVERYTHING,
    including any earlier, still-good work from a previous session that
    had already been resumed here — there was no way to discard just this
    session's own contribution while preserving what came before it.
    Reverting to `original_content` (the same baseline
    run_planned_pipeline() already captures for REJECT's "start fresh")
    fixes that: the branch keeps whatever was there before, and only this
    session's own additions are undone. For a brand-new session (nothing
    existed before), this simply reverts to the empty stub — equivalent
    in effect to discarding everything, just via the same uniform
    mechanism rather than a special case.

    ORDER MATTERS HERE: the "keep, but revert" branch's commit_progress()
    call runs BEFORE close_pr()/delete_branch(), not after — both of those
    unconditionally tear down this session's worktree (see
    agents/question_bank.py's close_pr()/delete_branch()/_remove_worktree()
    docstrings), and commit_progress() needs that same worktree to still
    exist to do its `git checkout`. Closing the PR first used to run
    unconditionally before this decision, which crashed with a
    NotADirectoryError the moment "keep, revert" ran against an
    already-removed worktree — confirmed live 2026-07-23. Doing the
    worktree-dependent revert commit first, and only tearing the worktree
    down afterward, fixes that while keeping the exact same end state.
    """
    if session is None:
        emit("pipeline", "abandoned", said)
        return False
    choice = _ask_give_up()
    if choice == KEEP:
        emit("pipeline", "paused", "Kept after all: branch and PR left open, resumable later.")
        return True
    emit("pipeline", "abandoned", said)  # only now: until the answer, nothing was given up
    should_delete = choice == DELETE
    if not should_delete:
        _, metadata, _ = read_session_files(session, relative_path)
        metadata = append_entry(metadata, MetadataEntry(
            sequence=next_sequence(metadata), agent="user",
            body="Run abandoned — reverted to the content this session started from, "
                 "discarding only this session's own commits.",
        ))
        commit_progress(
            session, relative_path, original_content,
            "Reverted to pre-session content (abandoned)", metadata_content=metadata,
        )
    if session.pr_url is not None:
        close_pr(session)
        emit("pipeline", "pr_closed", "PR closed without merging (run abandoned).")
    if should_delete:
        delete_branch(session)
        emit("pipeline", "branch_deleted", "Branch deleted, per your choice.")
    else:
        emit("pipeline", "branch_kept", "Branch left in place, reverted to its pre-session content.")
    return False


# What the Guide is told when its hand-over couldn't start the Planner (the one road, issue #46).
HAND_OVER_REFUSED = "The question wasn't handed over; tell the person why, in plain words:"


def run_planned_pipeline(
    author_backend: AgentBackend,
    retriever_backend: Optional[AgentBackend] = None,
    planner_backend: Optional[AgentBackend] = None,
    concierge_backend: Optional[AgentBackend] = None,
    stack_api_client: Optional[StackApiClient] = None,
) -> SessionLoopResult:
    """
    Run a whole sitting, as described in this module's docstring: the user
    talks to the Concierge, goes off to work on a question, lands back with
    the Concierge, and repeats until they say they're finished.

    retriever_backend/planner_backend/concierge_backend each default to
    author_backend if not given, matching the per-agent configurability
    already used in agents/retrieved_authoring.py.
    """
    if retriever_backend is None:
        retriever_backend = author_backend
    if planner_backend is None:
        planner_backend = author_backend
    if concierge_backend is None:
        concierge_backend = author_backend
    if stack_api_client is None:
        stack_api_client = StackApiClient()

    loop_result = SessionLoopResult()
    conversation_history = []
    posted_sources = {}  # which attachments each issue already carries, across every Concierge stretch
    outcome_note = None  # None on the user's first arrival; what just happened, on every return trip
    greeting = None  # set with outcome_note when that outcome is routine: shown instead of a billed opening call
    # A navigation request from the interface (agents/navigation_request.py)
    # not yet acted on, and the question whose session it interrupted, if
    # any. Since 2026-09-09 this loop is also the ROUTER for those: a
    # request addressed to the Planner goes straight to a question session
    # when the question has one open branch, with no Concierge turn spent;
    # anything else goes through the Concierge, told exactly why.
    pending = None
    left_path = None

    while True:
        if pending is not None and pending.agent == "planner":
            decision, why_not = resolve_navigation(pending)
            if decision is None:
                # Can't jump directly: the Concierge is the one agent with
                # the tools and rules to fix that (file the issue, reserve
                # the branch, or ask which open session). It gets the
                # request as a system report, with the reason.
                emit("pipeline", "navigation", f"Can't go straight to the Planner on '{pending.relative_path}': {why_not}. Going through the Guide.")
                outcome_note = describe_for_concierge(pending, left_path=left_path, fallback_reason=why_not)
                greeting = None
                pending = None
                continue
            emit(
                "pipeline", "navigation",
                f"Going straight to the Planner on '{decision.relative_path}' (branch {decision.resume_branch}), "
                f"as selected in the interface.",
            )
            pending = None
        else:
            # === Concierge: what next? (new-vs-edit, land on a branch) ===
            concierge_result = run_concierge_session(
                concierge_backend, conversation_history=conversation_history, outcome_note=outcome_note,
                execute_issue_action=_execute_issue_action, execute_issue_edit=_execute_issue_edit,
                greeting=greeting, posted_sources=posted_sources,
            )
            loop_result.concierge_responses.extend(concierge_result.responses)
            conversation_history = concierge_result.conversation_history

            if concierge_result.navigation is not None:
                # The interface asked for the Planner while the Concierge
                # was listening — no turn was spent; route it above.
                pending = concierge_result.navigation
                left_path = None
                outcome_note = None
                greeting = None
                continue

            if concierge_result.batch is not None:
                # A request with several questions, handed to the orchestrator
                # (agents/orchestrator.py, session 5): the talk about the batch
                # runs here, in this sitting; the batch's Planners run apart, and
                # the person comes back to the Concierge with a note.
                from agents.orchestrator import hand_over
                outcome_note, orchestrator_responses, pending = hand_over(concierge_result.batch)
                loop_result.concierge_responses.extend(orchestrator_responses)
                greeting, left_path = None, None
                if pending is not None and pending.agent == "concierge":
                    pending = None  # back to the Concierge is where the loop goes anyway
                continue

            if concierge_result.decision is None:
                # The user is finished entirely — not with one question, with
                # the sitting. Nothing to clean up: any question session that
                # ran already settled its own branch/PR on its own way out.
                if loop_result.sessions:
                    emit("pipeline", "done", f"Finished — {len(loop_result.sessions)} question session(s) this sitting.")
                else:
                    # Not "abandoned ... before any decision": the Concierge may have saved a quiz,
                    # moved questions or filed an issue on its own (live test 2026-10-30).
                    emit("pipeline", "abandoned", "Sitting ended with no question session.")
                return loop_result
            decision = concierge_result.decision

        # THE ONE ROAD (issue #46, agents/work.py): in the app, the question's Planner starts in a
        # sitting of its own in this conversation, followed like every other question, and this
        # sitting (the Guide's) ends. With no app around it (the dev UI, the command line) the
        # Planner runs below, in this sitting, as before.
        from agents.work import AlreadyWorking, question_starter
        starter = question_starter()
        if starter is not None:
            try:
                starter(decision)
            except AlreadyWorking as held:
                outcome_note, greeting = f"{HAND_OVER_REFUSED} {held}", None
                continue
            except Exception as e:  # GitHub, the run host: nothing was started, and the Guide says so
                emit("pipeline", "hand_over_failed", f"Couldn't hand {decision.relative_path} over: {e}\n"
                                                     f"{traceback.format_exc()}")
                outcome_note, greeting = f"{HAND_OVER_REFUSED} {e}. Nothing was started.", None
                continue
            emit("pipeline", "handed_to_planner", f"Handed {decision.relative_path} to the Planner, in a sitting of its own.",
                 console=False, relative_path=decision.relative_path, branch_name=decision.resume_branch)
            return loop_result

        # THE CRASH BOUNDARY (2026-08-10). On 2026-08-01 two whole sittings
        # died to single unguarded failures inside one question's session —
        # an invented branch name, then a GitHub 503 on push — with a live
        # Concierge conversation and a deliberately-resumable branch both
        # thrown away by the process exiting (crashes 1 and 2, PROJECT_LOG).
        # A failure inside ONE question is not a failure of the SITTING: the
        # user lands back at the Concierge with the truth and decides what
        # to do — resume the branch, try another question, or quit. Only
        # Exception is caught, so Ctrl+C still exits; the traceback goes to
        # the progress log for whoever debugs it. The crashed session's own
        # per-call costs are already safe in the journal, which records at
        # call time for exactly this scenario (see
        # agents/pipeline_usage_log.py's journal_call).
        try:
            session_result = _run_one_question_session(
                decision, author_backend, retriever_backend, planner_backend, stack_api_client,
            )
        except Exception as e:
            emit("pipeline", "session_crashed",
                 f"The session on {decision.relative_path} crashed: {e}\n"
                 f"{traceback.format_exc()}")
            outcome_note = (
                f"The work on {decision.relative_path} stopped on an unexpected "
                f"error, NOT on anyone's decision: {e}. Whatever was committed before the error "
                f"is still on the question's branch, so the question can be resumed. Tell the "
                f"user what happened, honestly, and ask what they would like to do next."
            )
            greeting = None
            continue
        loop_result.sessions.append(session_result)
        outcome_note = describe_session_outcome(session_result)
        greeting = describe_session_greeting(session_result)
        # A session the interface ended carries where the user went next;
        # the top of the loop routes it (and, for a direct Planner jump,
        # never shows the Concierge the outcome note computed just above —
        # unless the jump can't be made, in which case it is rebuilt with
        # the reason and the left question both).
        pending = session_result.navigation
        left_path = session_result.relative_path if pending is not None else None


def resolve_navigation(request: NavigationRequest) -> tuple:
    """
    Turn the interface's "go plan this question" request into the same
    ParsedConciergeDecision the Concierge's start_work_on_question tool
    would have produced — or say why that can't be done here:
    (decision, "") on success, (None, reason) otherwise.

    ONLY AN EXISTING OPEN SESSION QUALIFIES, DELIBERATELY. The EDIT code
    path that branches off main with no resume_branch still exists in
    _run_one_question_session, and using it would make every jump instant
    — but it creates a branch belonging to no issue, the one thing the
    Concierge's own world model says never exists (agents/concierge.py:
    "branches and review requests always belong to an issue"). So a
    question with no open session, or with several, goes to the Concierge
    with the reason, and it sorts that out in a turn or two. Michele's
    call, 2026-09-09.

    The reason strings are written to be dropped straight into
    describe_for_concierge's sentence ("..., but {reason}, so it comes to
    you first").
    """
    try:
        bank = resolve_bank(request.bank_name)
    except ValueError as e:
        return None, f"the bank name isn't one of the configured banks ({e})"
    bank_root, layout = bank.path, bank.layout
    matching = [
        session for session in list_unfinished_sessions(bank_root=bank_root, layout=layout)
        if request.relative_path in questions_changed_on_branch(session.branch_name, bank_root=bank_root, layout=layout)
    ]
    if not matching:
        return None, "it has no open session yet"
    if len(matching) > 1:
        branches = ", ".join(session.branch_name for session in matching)
        return None, f"it has {len(matching)} open sessions ({branches}) and one has to be chosen"
    return ParsedConciergeDecision(
        mode="EDIT", bank_name=request.bank_name, relative_path=request.relative_path,
        resume_branch=matching[0].branch_name,
    ), ""


def _run_one_question_session(
    decision: ParsedConciergeDecision,
    author_backend: AgentBackend,
    retriever_backend: AgentBackend,
    planner_backend: AgentBackend,
    stack_api_client: StackApiClient,
) -> PlannedPipelineResult:
    """
    One question's session as its own run (agents/run_context.py): every call
    it makes is journalled with this run's id and question, which a batch's
    spending cap and per-question cost read (log 2026-10-22, end of day).

    A session started inside a run already named keeps that run's id: a
    batch's question (agents/batch.py) names its run before its Planner
    starts, so the batch knows which journal rows are that question's.
    """
    outer = current_run()
    with use_run(decision.save_path or decision.relative_path or "", run_id=outer.run_id if outer else None):
        try:
            return _question_session(decision, author_backend, retriever_backend, planner_backend, stack_api_client)
        finally:
            # A note belongs to its question: the next one's agents never read it (agents/agent_notes.py).
            close_notes()


def _question_session(
    decision: ParsedConciergeDecision,
    author_backend: AgentBackend,
    retriever_backend: AgentBackend,
    planner_backend: AgentBackend,
    stack_api_client: StackApiClient,
) -> PlannedPipelineResult:
    """
    Everything that happens to ONE question once the Concierge has decided
    what the user wants: land on a branch, plan it, build/review it in
    rounds, and settle the branch/PR whichever way it ends (see this
    module's docstring, steps 1-5).

    Split out of run_planned_pipeline() on 2026-07-16, when the Concierge
    became a hub the user returns to rather than a one-shot gate — this is
    the part that repeats per question, and the loop above is the part that
    doesn't. Every exit below returns a real PlannedPipelineResult rather
    than ending the program, which is what makes "go back to the Concierge"
    work for abandonment and success alike.
    """
    all_responses = []

    # Every session belongs to exactly one bank, named by whoever produced
    # this `decision`: the Concierge's start_work_on_question tool (whose
    # bank argument is an enum of the configured names — see
    # agents/concierge.py's _bank_name_property; the explicit "confirm
    # which bank" ritual that used to precede a handoff was retired with
    # the 2026-07-31 prompt rewrite, the enum having removed what it
    # guarded), or, since 2026-09-09, the interface's own dropdown via
    # resolve_navigation(). A name that doesn't match a real configured
    # bank is exactly the kind of thing this file already refuses to trust
    # blindly (see _validate_save_path, question_file_exists below) —
    # resolved once, up front, since nothing past this point can proceed
    # without a real local path to work in.
    try:
        bank = resolve_bank(decision.bank_name)
    except ValueError as e:
        emit("pipeline", "stopped", f"The Guide named an unknown question bank: {e}")
        return PlannedPipelineResult(
            succeeded=False, final_xml=None, final_plan=None,
            stopped_reason="bank_not_found", rounds_used=0, all_responses=all_responses,
            relative_path=decision.save_path or decision.relative_path,
        )
    bank_root = bank.path

    if decision.mode == "NEW":
        validation_error = _validate_save_path(decision.save_path)
        if validation_error:
            emit("pipeline", "stopped", f"The Guide proposed an invalid path ('{decision.save_path}'): {validation_error}")
            return PlannedPipelineResult(
                succeeded=False, final_xml=None, final_plan=None,
                stopped_reason="invalid_save_path", rounds_used=0, all_responses=all_responses,
                relative_path=decision.save_path,
            )
        # Every brand-new question is nested into its own folder from here
        # on (see _nest_new_question_path()'s docstring for why this is
        # applied here in code rather than in Concierge's own path
        # wording, and why it's new-questions-only, no retroactive
        # migration) — the collision check below has to run against the
        # actual path about to be created, not the flat one Concierge
        # proposed. SKIPPED for a bank whose layout doesn't support it
        # (see BankLayout.supports_folder_per_question) — a gitsync bank's
        # questions stay flat, matching what gitsync's own manifest and
        # scripts expect.
        relative_path = (
            _nest_new_question_path(decision.save_path)
            if _layout_for(bank.layout).supports_folder_per_question
            else decision.save_path
        )
        relative_path = with_existing_folder_case(relative_path, bank_root=bank_root, layout=bank.layout)
        if question_file_exists(relative_path, bank_root=bank_root, layout=bank.layout):
            emit("pipeline", "stopped", f"'{relative_path}' already exists in the question bank.")
            return PlannedPipelineResult(
                succeeded=False, final_xml=None, final_plan=None,
                stopped_reason="save_path_collision", rounds_used=0, all_responses=all_responses,
                relative_path=relative_path,
            )
        # The path is reserved against the drafts in progress too, and the
        # draft made inside the lock, so a parallel run can't take the same
        # name (see reserved_new_question_path; log 2026-10-22, end of day).
        with reserved_new_question_path(relative_path, bank_root=bank_root, layout=bank.layout) as free_path:
            if free_path != relative_path:
                emit("pipeline", "path_renamed",
                     f"'{relative_path}' is already being written in another draft, so this question is saved as "
                     f"'{free_path}'.", requested=relative_path, path=free_path)
                relative_path = free_path
            set_run_question(relative_path)
            emit("pipeline", "phase_start", f"=== Starting a new-question session for {relative_path} ===", header=True)
            session, _ = start_editing_session(relative_path=None, bank_root=bank_root, layout=bank.layout)
            # start_editing_session(relative_path=None) only creates the
            # branch — it writes no file at all, since it has no path to write
            # one under. Every later step (Planner, the build phase) fetches
            # via read_session_files(), which needs something real to read —
            # so the empty stub pair has to actually be committed here, not
            # just implied. All THREE per-question files start here: the XML
            # stub, a fresh metadata log, and a fresh (empty) plan file (see
            # agents/question_plan.py) — so they always exist together from a
            # question's very first commit.
            original_content = ""
            commit_progress(
                session, relative_path, original_content, "Start new question (empty stub)",
                metadata_content=new_metadata_file(relative_path),
                plan_content=new_plan_file(relative_path),
            )
        if decision.stop_after_creation:
            # The user only wanted this question reserved/created, not
            # planned or built yet (see agents/concierge.py's
            # STOP_AFTER_CREATION field) — the stub, metadata, and plan
            # files are already committed and pushed (commit_progress()
            # pushes immediately), and the PR is already open, so there is
            # nothing left to do. This is a genuine, successful stopping
            # point, not an abandonment — the branch stays open exactly
            # like any other unfinished session, resumable later via
            # Concierge's own list_unfinished_sessions().
            emit("pipeline", "done", f"'{relative_path}' created and reserved — stopping here, as requested.")
            return PlannedPipelineResult(
                succeeded=True, final_xml=original_content, final_plan=None,
                stopped_reason="stopped_after_stub_creation", rounds_used=0,
                all_responses=all_responses, relative_path=relative_path,
            )
    else:
        relative_path = decision.relative_path
        if decision.resume_branch:
            emit("pipeline", "phase_start", f"=== Resuming session {decision.resume_branch} for {relative_path} ===", header=True)
            session, relative_paths = resume_editing_session(decision.resume_branch, bank_root=bank_root, layout=bank.layout)
            # See _resolve_resumed_relative_path()'s own docstring: Concierge's
            # typed RELATIVE_PATH is corrected against the branch's real file
            # list only when exactly one candidate unambiguously matches,
            # never by trusting the branch's full listing blindly.
            relative_path = _resolve_resumed_relative_path(relative_path, relative_paths)
        else:
            # A fresh EDIT branches off main, so the question has to actually
            # BE on main. Confirmed real crash, live (2026-07-16, see
            # PROJECT_LOG.md): a question whose only session never merged
            # exists ONLY on that unfinished branch, and Concierge's standard
            # "resume it, or start a fresh edit instead?" script offers the
            # fresh edit regardless — the user picked it, and
            # start_editing_session()'s read_question_file() raised
            # ValueError straight out of the pipeline, killing the whole run
            # with a bare stack trace.
            #
            # This is the same "never act on an agent's structured decision
            # without checking it against reality" rule the NEW branch above
            # has followed since the first live run (_validate_save_path,
            # question_file_exists) and the review loop follows for
            # APPROVE-without-a-passing-build. EDIT simply never got it.
            #
            # Returning a result rather than raising is what makes this
            # recoverable: the sitting loop hands the user back to Concierge
            # with an explanation (see _SESSION_OUTCOME_TEMPLATES), which can
            # then offer the two options that DO work — resume the branch, or
            # start over as a new question — instead of the program dying.
            if not question_file_exists(relative_path, bank_root=bank_root, layout=bank.layout):
                emit(
                    "pipeline", "stopped",
                    f"'{relative_path}' isn't in the question bank's main branch, so there's "
                    f"nothing to edit — it may only exist on an unfinished session's branch.",
                )
                return PlannedPipelineResult(
                    succeeded=False, final_xml=None, final_plan=None,
                    stopped_reason="edit_target_missing", rounds_used=0,
                    all_responses=all_responses, relative_path=relative_path,
                )
            emit("pipeline", "phase_start", f"=== Starting an editing session for {relative_path} ===", header=True)
            session, _ = start_editing_session(relative_path, bank_root=bank_root, layout=bank.layout)
        try:
            original_content, _, _ = read_session_files(session, relative_path)
        except RuntimeError as e:
            # Belt-and-suspenders alongside the relative_paths correction
            # above: even ground truth can still fail to read in some
            # edge case this function hasn't anticipated (e.g. a resume
            # branch with no committed question file at all). Degrading to
            # a result here, rather than letting read_session_files's bare
            # RuntimeError crash the whole pipeline, is the same recoverable
            # pattern as edit_target_missing/bank_not_found above.
            emit("pipeline", "stopped", f"Couldn't read '{relative_path}' from its session branch: {e}")
            return PlannedPipelineResult(
                succeeded=False, final_xml=None, final_plan=None,
                stopped_reason="resume_target_unreadable", rounds_used=0,
                all_responses=all_responses, relative_path=relative_path,
            )

    # === Planner, then the Plan<->Build<->Review loop ===
    # In a helper of its own (2026-09-09) so that ONE except clause covers
    # every prompt the interface's navigation controls can land on — the
    # planning conversation, each round's review conversation (including
    # the multilingual pass's own), and the build-round pause. See
    # agents/navigation_request.py for why leaving is an exception and why
    # it is deterministic. Leaving keeps PAUSE's semantics exactly: nothing
    # reverted, nothing closed, the branch and its PR resumable later.
    try:
        return _plan_build_and_review(
            decision, session, relative_path, original_content, all_responses,
            author_backend, retriever_backend, planner_backend, stack_api_client,
        )
    except QuestionSwitchRequested as left:
        # The interrupted conversation's own billed calls still count.
        all_responses.extend(left.responses)
        emit(
            "pipeline", "left",
            f"Left the session on {relative_path} via the interface — branch and PR stay open, "
            f"resumable later. Next: {left.request.describe_target()}.",
        )
        return PlannedPipelineResult(
            succeeded=False, final_xml=None, final_plan=None,
            stopped_reason="left_for_navigation", rounds_used=0,
            all_responses=all_responses, relative_path=relative_path, navigation=left.request,
        )


def _question_name(session: EditingSession, relative_path: str) -> str:
    """
    A new question's own name, as the XML's <name> holds it (escaped: assemble_xml writes it as given):
    its batch's title for it, else its file in words. A question that has a name keeps it
    (agents/question_fields_bridge.py's apply_fields_to_xml).
    """
    from agents.batch import title_of_draft
    title = title_of_draft(getattr(session, "branch_name", ""))
    return html.escape(title, quote=False) if title else derive_question_title(relative_path)


def _pr_title(session: EditingSession, relative_path: str) -> str:
    """
    "New question" until the question is on main, "Edit" after. Not from
    decision.mode: a new question started by the Concierge always arrives
    as a resumed branch, so every PR read "Edit:" (live 2026-10-09).
    """
    on_main = question_file_exists(relative_path, bank_root=session.bank_root, layout=session.layout)
    return f"{'Edit' if on_main else 'New question'}: {relative_path}"


def _plan_build_and_review(
    decision: ParsedConciergeDecision,
    session: EditingSession,
    relative_path: str,
    original_content: str,
    all_responses: list,
    author_backend: AgentBackend,
    retriever_backend: AgentBackend,
    planner_backend: AgentBackend,
    stack_api_client: StackApiClient,
) -> PlannedPipelineResult:
    """
    Steps 2-5 of a question's session (module docstring): the Planner
    conversation, then build/review rounds until the branch is settled —
    merged, paused, or abandoned. Split out of _run_one_question_session
    on 2026-09-09 purely so its caller can wrap the whole stretch in one
    QuestionSwitchRequested handler; the body itself is unchanged from
    when it was inline. `all_responses` is the caller's own list, appended
    to in place, so an interrupted stretch still leaves every billed call
    where the cost accounting finds it.
    """
    # === Planner ===
    plan_text, planning_responses, additional_languages, agent_settings_change = run_planning_session(
        session, relative_path, planner_backend, user_language=decision.user_language,
        request=decision.request,
    )
    all_responses.extend(planning_responses)
    if plan_text is None:
        kept = _handle_abandon(session, relative_path, original_content,
                               "Planning session abandoned before any plan was approved.")
        return PlannedPipelineResult(
            succeeded=False, final_xml=None, final_plan=None,
            stopped_reason="paused" if kept else "abandoned_during_planning", rounds_used=0,
            all_responses=all_responses, relative_path=relative_path,
        )

    # === Plan<->Build<->Review loop ===
    pr_title = _pr_title(session, relative_path)  # can't change before the merge
    current_xml = None
    current_fields = None
    round_number = 0
    # Retries the Planner started on its own, in a row, before the person said anything: capped by the
    # review (agents/planning_session.py's MAX_ROUNDS_ALONE; "cap automatic loops", Michele, 2026-11-01).
    rounds_alone = 0
    # Every round's result_summary, kept for describe_final_question() at
    # the end — confirmed live 2026-07-24: result_summary itself is
    # reassigned fresh each iteration (round 2's summarize_build_result()
    # call below overwrites round 1's), so a deviation explained
    # in an EARLIER round (e.g. "this part of the plan is infeasible in
    # this pipeline") was gone by the time describe_final_question() ran,
    # which only ever saw the ORIGINAL plan_text (still asking for that
    # thing) and the LAST round's summary (silent on it, since it was
    # already settled). Planner then wrote a final description claiming
    # the plan's request had been fulfilled and "no deviations" — both
    # false, contradicted by its own explanation two rounds earlier. This
    # list is what makes the full history available to that final call.
    round_summaries = []
    # Whatever real (agent_name, enabled) changes are pending for the round
    # about to start — from the plan just confirmed above the first time
    # through, or from the previous round's own review conversation every
    # time after (see the loop body below). Empty on the ordinary path where
    # nothing was ever suggested, which is what lets _confirm_before_build_round
    # skip its pause entirely rather than firing unconditionally — see that
    # function's own docstring.
    pending_settings_change = _apply_agent_settings_change(agent_settings_change)
    # What the Author is asked to do this round. Empty the first time
    # through (the plan itself is the whole instruction); on a REJECT it
    # becomes Planner's own FEEDBACK_TO_AUTHOR, passed straight into the
    # next build rather than left for the Author to find in the log.
    feedback_to_author = ""
    # The last round's planning-mode sheet pick, reused when the next
    # round's plan is unchanged (see agents/retrieved_authoring.py's
    # PlanningSelection) — one Retriever call fewer per such round.
    previous_selection = None
    # The last version that passed STACK's checks, (xml, fields, observations): a change that doesn't work never takes it away.
    # Until 2026-12-30 a failed second round was committed over the first, and Add to bank refused both.
    working = None
    # Which block builds this question (agents/build_blocks.py): the pipeline in use, decided at its
    # first build round and kept for every later one. "author" (ours) unless another is chosen.
    block = None

    while True:
        round_number += 1
        emit(
            "pipeline", "round_start", f"=== Plan<->Build<->Review round {round_number} ===",
            header=True, round=round_number,
        )
        # The notes read before this round (the planning conversation's) are closed:
        # the review lists only this round's (agents/agent_notes.py).
        begin_round()
        _confirm_before_build_round(round_number, pending_settings_change)
        # Every round, the first included: an edit at the round-1 pause
        # counts too, and when the file agrees with the held plan this reads
        # one file and changes nothing.
        plan_text, additional_languages = _plan_edited_by_hand(
            session, relative_path, plan_text, additional_languages)

        # Read the branch, run the build entirely in memory, commit what
        # came back — the whole of this file's git involvement in a build
        # round (see the module docstring's "THIS FILE IS WHERE GIT LIVES
        # NOW"). `instruction` is Planner's own FEEDBACK_TO_AUTHOR from the
        # previous round's review, which used to reach the Author only
        # indirectly, by being committed to the log for it to read back.
        branch_xml, metadata, branch_fields, reference_cache = read_current_draft(session, relative_path)
        if block is None:
            block, block_settings = choose_block(new_question=not branch_fields.strip())
        # Ours goes to the AI author's build with the code tools its pipeline file turns on; another
        # pipeline's block goes through build_blocks. Until 2026-11-26 ours was called without them, so in
        # the app ours never had the tidy tools, the docs desk or the examples its file lists (the bench, which
        # passes them, measured the desk at 20 of 20): a regression test holds it now.
        build_call = functools.partial(build_question, code_tools=_author_tools(block_settings),
                                       steps_off=author_steps_off(block_settings)) \
            if block == "author" else functools.partial(build_with_block, block, settings=block_settings)
        # The first round of a new question whose plan the Planner started from a similar question
        # (agents/plan_origin.py): its question as it is, or proposed whole with what changed.
        start = _start_from_origin(session, relative_path, metadata, plan_text) \
            if round_number == 1 and block in ("author", "finest") and not branch_fields.strip() else {}
        build_result = build_call(
            author_backend, plan_text,
            question_title=_question_name(session, relative_path),
            existing_fields=start.get("existing_fields", branch_fields),
            existing_xml=start.get("existing_xml", branch_xml),
            instruction=feedback_to_author or None,
            retriever_backend=retriever_backend, stack_api_client=stack_api_client,
            reference_cache=reference_cache, bank_root=session.bank_root,
            previous_selection=previous_selection,
            **{key: start[key] for key in ("as_is", "start_from") if key in start},
        )
        all_responses.extend(build_result.responses)
        previous_selection = build_result.planning_selection or previous_selection
        metadata = commit_build_result(
            session, relative_path, metadata, build_result, f"build round {round_number}",
        )
        if build_result.final_xml is not None:
            current_xml = build_result.final_xml
        if build_result.final_fields is not None:
            current_fields = build_result.final_fields
        observations, stands = build_result.observations, False
        if build_result.succeeded and current_xml:
            working = (current_xml, current_fields, build_result.observations)
        elif working is not None:
            stands = True
            current_xml, current_fields, observations = working
            commit_progress(session, relative_path, current_xml, "The version that works put back: the change didn't pass",
                            metadata_content=metadata)
            emit("pipeline", "version_put_back", "That change didn't work in STACK, so your question is as it was before it.",
                 console=False)
        passed = bool(build_result.succeeded and current_xml) or stands

        if build_result.succeeded and current_xml:
            pr_url = push_and_open_pr(
                session, relative_path, title=pr_title, body=f"Plan:\n{plan_text}",
            )
            emit("pipeline", "pr_updated", f"PR updated: {pr_url}")

        # The students try a draft that passed (agents/students.py, session 3
        # of docs/batch_work_plan.md): blind, before the review, which judges
        # their findings. Findings confirmed in earlier reviews are re-run on
        # this draft, free. The board starts empty for every review.
        findings, replays, silent = [], [], []
        if build_result.succeeded and current_xml:
            # A Finest build's exam takes the students' place (agents/finest.py), not that of the person's own readers.
            findings, student_responses, silent = run_students(current_xml, stack_api_client, students.build_backends(),
                                                               only_readers=bool(build_result.exam))
            all_responses.extend(student_responses)
            replays = replay_kept(current_xml, stack_api_client, kept_findings(metadata))
        current_session().findings.open(round_number, as_records(findings))

        # The notes sent while the build ran go to the review too; reading
        # them here counts the Planner's own as read (agents/agent_notes.py).
        result_summary = summarize_build_result(build_result, plan_text, notes=review_notes_text(),
                                                students=findings_text(findings, replays, silent))
        if stands:
            result_summary = f"{WORKING_VERSION_STANDS}\n\n{result_summary}"
        round_summaries.append(f"Round {round_number}:\n{result_summary}")
        # What the review is about, as data for an interface (2026-10-07, web
        # app phase 1 step 3): whether the draft passed STACK's checks, and
        # the marks to confirm (each qtest observation, in the engine's own
        # numbers). The person confirms each mark; Add to bank needs them all.
        emit(
            "pipeline", "review_ready",
            f"Build round {round_number} {'passed' if build_result.succeeded else 'did not pass'} STACK's checks.",
            console=False, round=round_number, build_passed=passed,
            observations=[asdict(observation) for observation in observations],
            findings=as_records(findings),
        )
        review_decision, review_responses = run_review_conversation(
            session, relative_path, planner_backend, result_summary,
            observations=observations, build_passed=passed,
            stack_api_client=stack_api_client, rounds_alone=rounds_alone,
        )
        all_responses.extend(review_responses)
        alone = getattr(review_decision, "decided_alone", False) and review_decision.decision == "REJECT"
        rounds_alone = rounds_alone + 1 if alone else 0

        # Apply any real, user-agreed Author on/off change from
        # this round's conversation (see agents/planner.py's
        # ParsedPlannerDecision.agent_settings_change docstring for why this
        # is now a real effect rather than something only a separately-typed
        # /agent command could produce). Applied unconditionally here,
        # regardless of what review_decision.decision turns out to be below
        # — harmless on APPROVE/PAUSE/ABANDON (the session is ending either
        # way; `pending_settings_change` then simply goes unused), and
        # exactly what's needed before the next round starts on REJECT — see
        # this loop's own pending_settings_change comment above for how that
        # next round finds out about it.
        pending_settings_change = _apply_agent_settings_change(review_decision.agent_settings_change)

        # The findings the review confirmed as defects: kept in the question's
        # log, so every later build re-runs them (agents/students.py).
        defects = current_session().findings.defects()
        if defects and current_xml and review_decision.decision != "ABANDON":
            metadata = keep_entry(read_session_files(session, relative_path)[1], defects)
            commit_progress(session, relative_path, current_xml,
                            f"Review round {round_number}: students' findings confirmed",
                            metadata_content=metadata,
                            push=review_decision.decision != "APPROVE")  # an approval's goes with the merge

        if review_decision.decision == "APPROVE" and not passed:
            # Defense-in-depth against a confirmed real bug (first live run,
            # 2026-07-08): Planner answered APPROVE to a message that only
            # approved a course of action ("retry, with this specific fix"),
            # not an actual result — but this round's build never passed the
            # STACK API, so there was no real draft to approve. Trusting the
            # label as-is merged an empty stub into main. A prompt fix (see
            # REVIEW_RESULT_INSTRUCTIONS_TEMPLATE) tells Planner not to do
            # this, but this check is the actual backstop — same "verify
            # before acting on an agent's own structured decision" pattern as
            # _validate_save_path above, never trust blindly when a merge to
            # main is on the line.
            emit(
                "pipeline", "approve_without_passing_build",
                "Planner said APPROVE but this round's build never passed the STACK API "
                "check — there is no real draft to approve. Treating this as a retry "
                "instead of merging.",
            )
            review_decision.decision = "REJECT"

        if review_decision.decision == "ABANDON":
            kept = _handle_abandon(session, relative_path, original_content,
                                   f"Run abandoned after round {round_number}.")
            return PlannedPipelineResult(
                succeeded=False, final_xml=current_xml, final_plan=plan_text,
                stopped_reason="paused" if kept else "abandoned_after_review", rounds_used=round_number,
                all_responses=all_responses, relative_path=relative_path,
            )

        if review_decision.decision == "PAUSE":
            # Confirmed real bug, not hypothetical (see PROJECT_LOG.md,
            # 2026-07-09): before this branch existed, "stop for now, keep
            # what's there" had nowhere to go but REJECT, which this loop
            # always treats as "retry immediately," regardless of what
            # Planner's own FEEDBACK_TO_AUTHOR text said — so the user's
            # own decision to stop was silently overridden into another
            # build round. PAUSE, unlike ABANDON, does NOT close the PR or
            # touch the branch at all — everything stays exactly as
            # committed, resumable later the same way any other unfinished
            # session is (agents/concierge.py's list_unfinished_sessions).
            emit("pipeline", "paused", f"Session paused after round {round_number} — branch and PR left open, resumable later.")
            return PlannedPipelineResult(
                succeeded=False, final_xml=current_xml, final_plan=plan_text,
                stopped_reason="paused", rounds_used=round_number,
                all_responses=all_responses, relative_path=relative_path,
            )

        if review_decision.decision == "APPROVE":
            emit("pipeline", "done", f"User approved the result after round {round_number}.")

            # Adopt the review's 'intended' qtest verdicts FIRST (2026-08-13,
            # the qtest severity split): each confirmed observation's
            # observed outcome is written into its test's <expected> block,
            # and committed — so everything downstream of this approval (the
            # multilingual pass's own re-validation, which reads the BRANCH,
            # and the merged file itself) sees qtests that actually pass.
            # The review executor already guarantees every verdict on an
            # APPROVE is 'intended' (agents/planner.py), so this is all of
            # them. Skipping the adopt here would merge a question whose own
            # tests fail on every future run — the exact incoherence the
            # split exists to end.
            intended = [
                observation for observation in observations
                if review_decision.qtest_verdicts.get(
                    (observation.testcase, observation.prt_name)) == "intended"
            ]
            if intended and current_xml:
                current_xml = apply_confirmed_expectations(current_xml, intended)
                _, metadata, _ = read_session_files(session, relative_path)
                metadata = append_entry(metadata, MetadataEntry(
                    sequence=next_sequence(metadata), agent="planner",
                    body=(
                        "Adopted the review's 'intended' qtest verdicts: "
                        + "; ".join(
                            f"test case {observation.testcase} / PRT {observation.prt_name} now "
                            f"expects score {observation.observed_score}, penalty "
                            f"{observation.observed_penalty}, note "
                            f"{observation.observed_note.split('|')[-1].strip()!r}"
                            for observation in intended
                        )
                    ),
                ))
                commit_progress(
                    session, relative_path, current_xml,
                    "Planner: adopted observed qtest outcomes as expectations",
                    metadata_content=metadata, push=False,  # sent with the merge
                )
                emit("pipeline", "qtest_expectations_adopted",
                     f"Adopted {len(intended)} observed qtest outcome(s) as the tests' expectations.")

            # Multilingual finishing pass — see agents/multilingual_pass.py's
            # module docstring for why this happens HERE and not folded into
            # the build loop above: the base question (single language) is
            # now fully approved, which is exactly the point Michele's own
            # design calls for translations to start, never before. Only
            # runs if Planner's plan actually named additional language(s)
            # (see agents/planner.py's ADDITIONAL LANGUAGES field) and there
            # is a real approved draft to translate.
            if additional_languages and current_xml:
                emit("pipeline", "phase_start", "=== Multilingual finishing pass ===", header=True)
                # The build's notes are over: the translating Author reads only notes sent during the pass.
                close_notes()
                multilingual_result = run_multilingual_finishing_phase(
                    session, relative_path, author_backend, retriever_backend, planner_backend,
                    stack_api_client, current_xml, current_fields or "", additional_languages,
                    pr_title=pr_title,
                )
                all_responses.extend(multilingual_result.all_responses)
                current_xml = multilingual_result.final_xml
                current_fields = multilingual_result.final_fields
                if multilingual_result.translated:
                    round_summaries.append(
                        f"Multilingual finishing pass: added {', '.join(additional_languages)}."
                    )
                else:
                    round_summaries.append(
                        "Multilingual finishing pass: declined by the user — "
                        "question remains single-language."
                    )

            # Third per-question file: ask Planner to turn the plan plus
            # what actually got built into a current, accurate description
            # of the finished question (see agents/question_plan.py) —
            # written as its own commit, right before merging. Until now the
            # same file held the working plan (issue #6 part B: one file, two
            # names by stage); here it becomes the description on main.
            #
            # Guarded on current_xml being real content: approving after a
            # build that never produced anything (build_result.final_xml
            # stayed None — a pre-existing, unusual edge case, not
            # something this system is designed to make sensible) has
            # nothing coherent to describe or write; skip rather than
            # commit a bogus description or crash writing None to disk.
            if current_xml:
                # Normally written in the approving call itself (2026-10-01,
                # cleanup review item C5): the Planner that just reviewed the
                # draft, with every round's deviations in its session
                # history, puts it in submit_review_decision's
                # final_description — no separate call for the user to wait
                # through after "merge it". The old separate call is the
                # fallback, for an APPROVE that arrived without one.
                description_text = review_decision.final_description
                if not description_text:
                    full_result_summary = "\n\n".join(round_summaries)
                    description_response = describe_final_question(
                        planner_backend, plan_text, full_result_summary, bank_root=session.bank_root,
                    )
                    all_responses.append(description_response)
                    description_text = description_response.text
                elif additional_languages:
                    # The approving call came BEFORE the translation pass
                    # (above), so it cannot know how that went; the fallback
                    # path learned it from round_summaries. Said here, in
                    # code, rather than left out.
                    description_text += "\n\nTRANSLATIONS: " + (
                        f"{', '.join(additional_languages)} added in a separate pass after approval."
                        if multilingual_result.translated else
                        "requested, but declined by the user — the question is single-language."
                    )
                _, metadata, _ = read_session_files(session, relative_path)
                metadata = append_entry(metadata, MetadataEntry(
                    sequence=next_sequence(metadata), agent="planner",
                    body="Wrote the current-state plan description for the approved, merged question.",
                ))
                # Not pushed here: the merge below sends it with the review mark, in one push
                # (each push was ~2-3 s of Michele's 41 s Add to bank, 2026-11-29).
                commit_progress(
                    session, relative_path, current_xml,
                    "Planner: final description written", metadata_content=metadata,
                    plan_content=description_text, push=False,
                )
            else:
                emit("pipeline", "skipped", "No real draft to describe — skipping the final-description write.")
            if session.pr_url is not None:
                # The review approved this exact question: its mark goes in with the PR (agents/
                # question_review.py, issue #28). In the web app only the person's Add to bank button
                # approves (agents/interface_decision.py), so both reviewed it. Never stops the merge.
                # Committed only: the merge's one push sends it with the description and the decision.
                try:
                    commit_review_mark(session, relative_path,
                                       ["planner", "person"] if only_buttons_approve() else ["planner"],
                                       push=False)
                except (RuntimeError, ValueError, OSError) as exc:
                    emit("pipeline", "review_mark_skipped", f"The review mark wasn't written: {exc}", console=False)
                # The PR states the finished question, not the last round's change: set alongside the merge.
                left = merge_pr(session, title=pr_title if current_xml else None,
                                body=description_text if current_xml else None, relative_path=relative_path)
                emit("pipeline", "pr_merged", "PR merged into main.")
                if left:
                    emit("pipeline", "tidy_up_left", "Merged; part of the draft's tidy-up is left for later.",
                         console=False, tidy_up_errors=left)
            return PlannedPipelineResult(
                succeeded=True, final_xml=current_xml, final_plan=plan_text,
                stopped_reason="approved", rounds_used=round_number,
                all_responses=all_responses, relative_path=relative_path,
            )

        # REJECT: apply the user's two independent choices and loop back.
        feedback_to_author = review_decision.feedback_to_author
        # 'bug' qtest verdicts reach the Author deterministically, with the
        # engine's own numbers — never only as a paraphrase in Planner's
        # feedback text (2026-08-13, the qtest severity split; same
        # principle as carrying round_failures verbatim). 'intended'
        # verdicts on a REJECT are deliberately NOT written back into the
        # draft: the next round reassembles the XML from the Author's
        # fields, whose EXPECT lines would regenerate the old expectations
        # and silently clobber the adoption — so they simply resurface as
        # observations at the next review, where re-confirming costs one
        # tool-call field. Write-back happens on APPROVE only (above).
        bug_observations = [
            observation for observation in build_result.observations
            if review_decision.qtest_verdicts.get(
                (observation.testcase, observation.prt_name)) == "bug"
        ]
        if bug_observations:
            bug_lines = "\n".join(f"- {observation.describe()}" for observation in bug_observations)
            feedback_to_author = (
                (f"{feedback_to_author}\n\n" if feedback_to_author else "")
                + "Confirmed grading bugs, from the review's qtest verdicts — on each of these "
                  "cases the engine's ACTUAL outcome was judged wrong, so fix the grading (the "
                  "PRT), not the test's expectation:\n" + bug_lines
            )
        if defects:
            # Word for word, like the bug verdicts above: what the student
            # submitted, what STACK did, and why the review judged it wrong.
            feedback_to_author = (
                (f"{feedback_to_author}\n\n" if feedback_to_author else "")
                + "Confirmed in the review: what a student met on the draft. Fix the question so these "
                  "come out right:\n" + "\n".join(_defect_text(finding) for finding in defects)
            )
        if review_decision.plan_changed and review_decision.revised_plan:
            # REVISED_PLAN may carry its own ADDITIONAL LANGUAGES and/or
            # REFERENCE POINTERS lines (see agents/planner.py's "## The
            # final plan") — strip both the same way the initial planning
            # session does (languages first — see split_additional_languages()'s
            # own docstring for why the order matters), so `plan_text`/topic
            # stays clean, `additional_languages` reflects whatever this
            # revision now says (including the user dropping multilingual
            # entirely, if REVISED_PLAN says "(none)"), and reference
            # pointers are recorded structurally so the next round's Author
            # call actually gets them (run_review_conversation already
            # committed the raw decision block as free-text history, but
            # not as a machine-readable recommended_files list).
            without_languages, additional_languages = split_additional_languages(review_decision.revised_plan)
            plan_text, recommended_files = split_reference_pointers(without_languages)
            # Recorded as the locked plan, so a resume picks up the revision,
            # not the original (see planning_session.PLAN_LOCKED_LABEL). Re-fetch
            # fresh rather than trust current_xml, which may be None here (a
            # round that never produced a draft).
            fresh_xml, metadata, _ = read_session_files(session, relative_path)
            metadata = append_entry(metadata, MetadataEntry(
                sequence=next_sequence(metadata), agent="planner", round_label=PLAN_LOCKED_LABEL,
                body=plan_text, recommended_files=recommended_files,
            ))
            # The plan file gets the revision whole, in the same commit (issue
            # #6 part B): it is the plan the person sees and edits, and what a
            # resumed Planner starts from (planning_session's resume prefers it).
            revised_plan = review_decision.revised_plan
            commit_progress(
                session, relative_path, fresh_xml, "Planner: plan revised", metadata_content=metadata,
                plan_content=revised_plan.rstrip() + "\n",
            )
            emit_plan_saved(session, relative_path, revised_plan, locked=True)
        if not review_decision.keep_draft:
            # "Start fresh" — explicitly revert the file back to what it
            # was before this session's own work began, as a new commit
            # (see module docstring for why this replaced the old
            # in-process "discard" behavior).
            _, metadata, _ = read_session_files(session, relative_path)
            metadata = append_entry(metadata, MetadataEntry(
                sequence=next_sequence(metadata), agent="user",
                body="User chose to start fresh — reverted to the original content, discarding this session's draft so far.",
            ))
            commit_progress(
                session, relative_path, original_content, "Reverted to original (start fresh)",
                metadata_content=metadata,
            )
            current_xml = original_content or None
