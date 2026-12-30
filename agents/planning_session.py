"""
Interactive Planner chat session, stateless via GitHub.

WHAT THIS DOES:
Runs an actual back-and-forth conversation between the user and the
Planner agent (agents/planner.py) in the terminal — the user types a
message, Planner replies (streamed live, see agents/backend.py), repeat.
Planner itself decides when enough has been settled to present a full
draft plan for review (see agents/planner.py's "The final plan" section) —
the user can then approve that exact draft, ask for changes (in which case
the conversation continues and Planner presents an updated draft the same
way), or start early with whatever's been settled so far. Once a plan is
final, this returns it as plain text so a caller (see
agents/planned_authoring.py) can feed it straight into the existing
Retriever/Author/STACK-API build phase as the plan string.

STATELESS VIA GITHUB — WHAT THAT MEANS FOR PLANNER SPECIFICALLY:
Planner is now, like the Author, "just another agent using the
edit system" — no exception (see PROJECT_LOG.md, "Metadata +
stateless-via-GitHub redesign"). At the START of a conversation, this
fetches the question's current XML + metadata fresh from `session`'s
branch, and seeds the reference cache from it (including this session's
own history, so Planner already knows the latest context — Michele's own
framing: the agent that fetches the metadata already knows the latest
instructions to it, because the metadata is logged in order). The LIVE
conversation itself stays entirely in-process, turn by turn, exactly as
before (this is one continuous interactive session, not separate
cross-agent calls — same "intra-agent stays in-process" reasoning as
Author's own internal retry loop) — nothing is committed again
mid-conversation. Only once the conversation actually CONCLUDES (a plan is
finalized, or the user abandons) does this commit ONE metadata entry
recording the outcome — the XML itself is passed through unchanged, since
Planner never touches it directly (that's Author's job).

THE BRANCH CAN MOVE UNDER A CONVERSATION (2026-08-26): a person can now
edit the question by hand and commit it to the branch while talking to
Planner (ui/editor_panel.py's "Edit by hand" panel, agents/human_edit.py). Two
things went wrong with the read-once-at-the-start design the moment that
became possible, and one mechanism fixes both — _resync_with_branch(),
called before every user turn in both loops below:
  1. The closing commit re-wrote the XML this conversation had read at
     its start, so a human edit made mid-conversation was silently put
     back to the old version by "Planner: review decision reached", and
     the next build round started from the undone draft. Re-reading
     before each turn means the closing commit carries the branch's
     actual current XML (and metadata — the human's own entry survives
     too, instead of being overwritten by a stale copy).
  2. Planner had no way to know. It now gets a BRANCH UPDATE block
     (BRANCH_UPDATE_TEMPLATE) ahead of the user's own words on the first
     turn after the change: what changed, as a fields-view diff.
Done in the loop rather than by the UI prefixing the message, deliberately:
it then holds for a commit from anywhere — a terminal, GitHub's web
editor, any future UI — which is the stateless-via-GitHub principle
applied one turn at a time. The cost is one local `git show` per turn.

THE PLAN FILE MOVES THE SAME WAY (issue #6 part B, 2026-10-13): the plan
now lives in the question's plan file on the branch (agents/question_bank.py,
commit_plan/read_branch_plan), editable by hand in the web app from the
Planner's first draft. The Planner saves its drafts there (save_plan_draft,
which does not end the conversation), finalize_plan writes it in the commit
that locks it, and each save puts a `plan_saved` record on the log for the
page to follow (emit_plan_saved). Before every user turn, _resync_plan()
reads the file too: when it differs from what the Planner last saved or was
last told, a PLAN UPDATE block (PLAN_UPDATE_TEMPLATE) goes in front of the
user's words, after the BRANCH UPDATE block when both moved. The Planner's
own saves update what it "knows", so they never come back to it as news.
A Planner save or lock reads the file once more just before committing:
a hand save that landed mid-turn refuses it with what changed
(PLAN_CHANGED_MEANWHILE), so the Planner merges instead of overwriting.

WHY PLANNER'S OWN SIGNAL DECIDES APPROVAL, NOT A WORD LIST:
Two earlier versions of this loop tried to detect approval/rejection by
matching the user's raw text against a fixed set of trigger phrases. Both
failed in real use: Michele once combined an edit and approval in the same
message ("add X, and once that's in, I approve") that no phrase list
matched, and separately answered a review question with "seems good as
is" — plainly an approval to a human reader, but not an exact match either.
Planner, which actually understands what was said, correctly recognized
both as decisions and responded accordingly — the bug was that this loop
wasn't listening for that. His own framing: "if the planner understood
what I meant, the planner should trigger the closing of the conversation —
a set of words will always have a high risk of failure."

So neither loop below tries to interpret the user's own wording as
approval/rejection at all anymore. Planner recognizes a decision in
whatever words the user actually used, and signals it — since 2026-08-10 —
by calling a real tool (agents/planner.py's PLANNING_SIGNAL_TOOLS /
REVIEW_SIGNAL_TOOLS), whose schema-validated arguments land on a
PlannerTurnOutcome these loops read after every turn. The designed-signal
principle is unchanged from the marker era it replaces; what changed is
that the signal can no longer be half-matched, prefixed into invisibility,
or phrased in a way a regex misses — the bug class the text-marker
protocol produced more of than any other surface in this project (see
PROJECT_LOG.md, and agents/concierge.py's 2026-07-31 conversion, which
proved the pattern).

`start` (and its close synonyms) is kept as a plain word-matched override —
deliberately, since it means "move on with whatever's settled, right now,"
a blunt instruction rather than something needing interpretation.

`stop`/`abandon` used to be handled the same word-matched way, but Michele
overturned that on 2026-07-08: EVERY answer the user gives should be read
by the agent, in free language, never matched against a fixed phrase list
— matching breaks the conversation's flow the moment someone phrases it
differently (exactly the ABANDON_PHRASES bug this project already hit
once, see PROJECT_LOG.md). Planner itself recognizes abandon intent the
same way it recognizes approval — the abandon_session tool in planning,
the ABANDON decision value in review.

WHY THIS IS ITS OWN MODULE:
Same orchestration-modularity reasoning as agents/authoring_loop.py
and agents/retrieved_authoring.py — agents/planner.py only knows how to
answer ONE turn of conversation; only this file knows about looping that
into an actual back-and-forth session with a human.

COST/CONSENT NOTE:
Every reply in this loop is a real, billed call to the Planner backend.
Per Michele's own explicit decision (see PROJECT_LOG.md, "Planner design
agreed"), starting this session at all is the one go-ahead needed for the
whole conversation — no per-message confirmation happens here, since
asking before every single chat turn would defeat the point of a live
chat. What this function does NOT do is hand the finished plan onward to
the costlier Retriever/Author/STACK-API build phase — that is a separate,
explicit decision left entirely to the caller.
"""

import difflib
import os
import re
from typing import Optional

from agents.agent_notes import as_kept
from agents.backend import AgentBackend
from agents.planner import (
    EDITING_SESSION_CONTEXT_TEMPLATE, NEW_QUESTION_CONTEXT_TEMPLATE, NOTHING_ASKED_NOTE,
    ParsedPlannerDecision, PlanChangedMeanwhile, REVIEW_RESULT_INSTRUCTIONS_TEMPLATE,
    _current_description_block, _reconstructed_description_instructions,
    build_planning_signal_executor, build_review_signal_executor, plan_turn,
    split_additional_languages, split_reference_pointers,
)
from agents.human_edit import branch_identity, describe_branch_change
from agents.interface_decision import APPROVE_WITH_THE_BUTTON, check_decision, only_buttons_approve, parse_interface_decision
from agents.issue_context import fetch_issue_context_block
from agents.materials import names_line
from agents.navigation_request import QuestionSwitchRequested, describe_left_session, parse_navigation_request
from agents.question_bank import (
    EditingSession, commit_plan, commit_progress, open_pr_url_for_branch, read_branch_plan, read_question_plan,
    read_session_files, session_baseline_sequence,
)
from agents.progress_log import emit
from agents.session import current_session
from agents.question_banks import list_known_banks
from agents.question_metadata import MetadataEntry, append_entry, entries_since, latest_entry_body, next_sequence
from agents.reference_cache import ReferenceCache
from agents.search_choices import record as record_choice
from agents.similar_questions import SimilarQuestions, chosen_count as similar_count, parse_choice, where_from
from agents.batch import goes_on_alone
from agents.ui_bridge import first_message_on_its_way


def _issue_and_materials(issue_ref: str, bank_root) -> str:
    """
    What the Planner is given at the start, besides the reference: its issue
    and the parent's (with comments and images, agents/issue_context.py),
    then the names of the person's materials, so it checks them by default
    (Michele, 2026-10-23). Both are read once per conversation.
    """
    parts = (fetch_issue_context_block(issue_ref, bank_root=bank_root), names_line(bank_root))
    return "\n\n".join(p for p in parts if p)


def _already_fetched(issue_context_block: str, reference_cache: ReferenceCache, similar: str = "") -> str:
    """
    Combine the (Planner-only, forced) issue-context block with the shared
    reference-cache preamble into one string for plan_turn()'s
    already_fetched= parameter. See agents/issue_context.py's module
    docstring for why Planner specifically gets this injected rather than
    offered as a tool — this is the one place in the codebase that does
    that injection, since agents/reference_cache.py's own preamble() stays
    shared, unchanged behavior for the Author.

    This used to take a `topic` too — whatever message Planner was responding
    to that turn, passed as a stand-in retrieval query, since unlike the
    Author a live conversation has no stable topic string. Removed 2026-08-10
    along with the RAG that was its only reader (see PROJECT_LOG.md). The open
    question it carried — what Planner's "topic" even is — goes with it, and
    would need answering again by anything that reintroduces retrieval here.

    `similar`: the similar questions found so far (agents/similar_questions.py), last, so the turns after
    a search still have them; the block changes only when a search finds something new.
    """
    parts = [p for p in (issue_context_block, reference_cache.preamble(), similar) if p]
    return "\n\n".join(parts)

# What the user can type, during the INITIAL planning conversation only, to
# stop discussing and move on with whatever's been settled so far — distinct
# from ABANDON (which sends nothing anywhere) and from ordinary approval
# (which Planner itself recognizes and signals, see module docstring).
# Starting asks Planner to assemble its own best-effort plan from the
# conversation so far, filling any undiscussed negotiable sections with its
# own judgment, and send that onward without a review round-trip — the user
# is explicitly choosing not to review it first. (Named "start", not
# "dismiss" — Michele's own preference.)
# What Build it sends (agents/app_service.py's build_it) and its typed synonyms: one set for both loops.
from agents.small_planning_session import START_PHRASES, run_small_planning_session, small_planner_applies  # noqa: E402

# Printed at the start of a planning conversation, before Planner has made any
# call (the opening call, or, in a web app sitting, the first message's turn
# that carries the opening: see run_planning_session) — same reasoning as
# agents/concierge_session.py's describe_concierge_intro().
PLANNER_INTRO_TEXT = (
    "Describe the question you want. Planner will present a full draft plan early "
    "and refine it with you (streamed live as it writes) — once "
    "you've seen a draft you're happy with, just say so in your own words and "
    "Planner will recognize it and finalize. Type 'start' to move on with whatever's "
    "been settled so far without reviewing a final draft, or 'stop' to abandon this "
    "session entirely."
)

# THE TEXT-MARKER PROTOCOL THAT USED TO LIVE HERE WAS RETIRED 2026-08-10.
# CONFIRMED_MARKER, ABANDON_MARKER, the DECISION-block regex
# (looks_like_planner_decision / strip_planner_decision) and the trailing
# AGENT_SETTINGS_CHANGE line-split all assumed Planner signals by writing
# prose that a parser then fishes structure out of — the surface behind
# more live bugs than any other in this project (the all-five-fields miss,
# the prose-prefix miss, the CONFIRMED line reused where nothing parses
# it; see PROJECT_LOG.md). Planner now signals the way the Concierge has
# since 2026-07-31: real tool calls (agents/planner.py's
# PLANNING_SIGNAL_TOOLS / REVIEW_SIGNAL_TOOLS), whose arguments arrive
# schema-validated and whose effect lands on a PlannerTurnOutcome this
# module reads after each turn. A reply's text is now only ever
# conversation.



# What the user is told when a turn ends on a decision with nothing written
# alongside the tool call. Since 2026-10-01 a decision ends the Planner's
# turn on the spot (plan_turn's stop_when): the extra request that used to
# ask the model for a closing sentence re-sent the whole conversation just
# to produce one of these. A model that does write a line alongside its
# call (often in the user's own language) is shown that instead.
PLAN_LOCKED_ACKNOWLEDGEMENT = "Plan locked in — the build is starting."

# The locked plan's metadata entry is labelled so a resumed session can find
# it: before 2026-10-09 a crash after approval sent the user through the
# whole planning conversation again (four of six parallel live runs).
PLAN_LOCKED_LABEL = "plan locked"
RESUMED_PLAN_NOTE = (
    "\n\nThis session was interrupted after the user approved this plan:\n\n{plan}\n\n"
    "Say so in one line. If the user wants to carry on with it, call finalize_plan with it "
    "unchanged; don't re-ask what it already settles."
)
# A plan saved on the branch but never locked (save_plan_draft, or the
# user's own hand edits): a Planner reopened on the question starts from it
# instead of from nothing, and its next save does not silently drop what
# the user wrote. Compact wording, Michele's standing approval (2026-10-13).
RESUMED_DRAFT_NOTE = (
    "\n\nSaved draft plan (the user may have edited it):\n\n{plan}\n\n"
    "Continue from it; don't re-ask what it settles."
)
# The language the Concierge heard the user write in, stated on the Planner's
# first message: in the round of 2026-10-12 the Planner opened in English to
# an Italian teacher, because the first thing it read (the issue) was English.
# Automatic loops are capped (Michele, 2026-11-01): build rounds the Planner starts on its own, in a
# row, before the person says anything; the next waits for the person (run_review_conversation).
# One since 2026-12-30 (two before): the first version that worked was there in a minute, and two more rounds nobody had
# asked for took four and made it worse (T20); the person was never asked.
MAX_ROUNDS_ALONE = 1
ROUNDS_ALONE_LINE = ("It was already put right once by itself, so now it waits for you: add it to your bank as it is, "
                     "change it by hand, or say what to put right.")
ROUNDS_ALONE_FAILED_LINE = "It was already tried again once by itself, so now it waits for you: say what to change, or to try again."
ROUNDS_ALONE_NOTE = ("[From the app] Your retry wasn't sent: {n} ran already without the person. "
                     "Decide with them now.")
USER_LANGUAGE_NOTE ="\n\nThe user writes in {language}: reply in {language}."
# What the person asked the Concierge for, in their words (start_new_question's `request`).
# DRAFT wording for Michele (2026-11-09).
USER_REQUEST_NOTE = ("\n\nWhat the user asked for, in their own words:\n{request}\n"
                     "Start from this; ask only about what it leaves open.")
# The person asked for the finished question, or a batch that goes on by itself (agents/batch.py's go_on):
# nobody is there to answer. Michele, 2026-12-28: described in full, a question still opened on "is that the
# right topic?".
GO_ON_NOTE = ("\n\nThe user asked for the finished question, not for a plan to agree. Settle everything yourself, say in "
              "the plan what you assumed, and save it in this reply with save_plan_draft and ready_to_build. Ask "
              "nothing and don't use show_similar: take what helps from what similar_questions finds. In the chat, "
              "one or two lines on what you are making.")
ABANDONED_ACKNOWLEDGEMENT = "Abandoned — nothing further happens on this question."
REVIEW_DECISION_ACKNOWLEDGEMENTS = {
    "APPROVE": "Approved — merging it now.",
    "REJECT": "Sent back to the Author — the next build round is starting.",
    "PAUSE": "Paused — the branch and PR stay open, so you can pick this up later.",
    "ABANDON": ABANDONED_ACKNOWLEDGEMENT,
}


# A REVIEW REPLY THAT SAYS "MERGED" WITH NO DECISION RECORDED (log 2026-10-13
# and 1 Oct): the Planner wrote "Merging as-is", then "the question is
# merged", without calling submit_review_decision; nothing was merged, and it
# submitted as soon as it was told. So the code tells it, once, at no cost
# unless the claim is made. The phrases are claims of a done merge, in English
# and Italian; a negation just before ("not merged", "non è unito") is no claim.
_MERGE_CLAIM = re.compile(
    r"\b(?:merging (?:it|this|the draft|now|as[- ]is)"
    r"|(?:is|has been|it's|now|i've|i have) (?:now )?(?:merged|added to (?:the|your) bank)"
    r"|(?:ho fatto|faccio) (?:il )?merge|merge (?:fatto|eseguito)"
    r"|(?:è|e') (?:stat[oa] )?(?:unit[oa]|mergiat[oa]|aggiunt[oa] (?:al(?:la)?|nel(?:la)?) (?:banca|bank)))",
    re.IGNORECASE,
)
_NEGATION_BEFORE = re.compile(r"\b(?:not|n't|never|nothing|non|niente|nulla)\W+(?:\w+\W+){0,2}$", re.IGNORECASE)
MERGE_CLAIM_NUDGE = (
    "Your reply says the question is merged, but you recorded no decision, so nothing was merged. "
    "If the user agreed, call submit_review_decision now; if not, tell them in one line it isn't merged yet."
)
MERGE_CLAIM_NUDGE_BUTTONS = (
    "Your reply says the question is merged, but nothing was: on this page only the user's Add to bank "
    "button adds it. Tell them so in one line."
)
MERGE_CLAIM_NOTE = "[Nothing was merged: no decision was recorded. Say what you decided, or use the buttons.]"


def _kept(message: str, response) -> str:
    """
    What the conversation's history keeps for one turn: the message, then the
    notes the call read (agents/agent_notes.py's A CONVERSATION KEEPS ITS
    NOTES), so a note to the Planner is read once and stays where it arrived.
    """
    return as_kept(message, getattr(response, "notes_read", "") or "")


# A full plan written out in a reply: its GOAL line and its last line, ADDITIONAL LANGUAGES, which every
# full plan restates (definitions/agents/planner/1_job.md). Both, so a passing mention of a goal isn't one.
_PLAN_GOAL_LINE = re.compile(r"^\W*(?:GOAL|OBIETTIVO)\b[^:\n]*:", re.M)
_PLAN_LAST_LINE = re.compile(r"^\W*ADDITIONAL LANGUAGES\b", re.M)
# A plan shown and not saved (2026-12-03, Michele's batch: Q2's Planner wrote its plan in the chat and never
# called save_plan_draft, so the batch page said "Planning" for six minutes and nothing told him it was
# ready; the page, the batch and Build it see only a saved plan). Asked once, after that turn.
UNSAVED_PLAN_NUDGE = (
    "Your reply shows a plan, but it isn't saved: the page and the batch see only a saved plan. "
    "Save it now with save_plan_draft, exactly as shown, and write nothing else."
)


def shows_a_plan(text: str) -> bool:
    """Does this reply write out a full plan (see _PLAN_GOAL_LINE)?"""
    return bool(_PLAN_GOAL_LINE.search(text or "") and _PLAN_LAST_LINE.search(text or ""))


def claims_a_merge(text: str) -> bool:
    """Does this reply say a merge happened (see _MERGE_CLAIM)?"""
    return any(
        not _NEGATION_BEFORE.search(text[:match.start()])
        for match in _MERGE_CLAIM.finditer(text or "")
    )


def _acknowledge(response, text: str) -> None:
    """
    Show `text` as the Planner's reply when the turn that just recorded a
    decision came back with no words of its own — otherwise the user would
    see nothing at all between their message and the build starting. The
    response's own (empty) text is left as it is: the conversation is over,
    so nothing replays it.
    """
    if response.text.strip():
        return
    print(f"\nPlanner: {text}")
    emit("planner", "message", text, console=False)


def _new_fetches(reference_cache: ReferenceCache, paths_before: list) -> list:
    """Which paths in `reference_cache` weren't there before this conversation — see agents/retrieved_authoring.py's twin."""
    return [path for path in reference_cache.paths if path not in paths_before]


# What Planner reads ahead of the user's own words on the first turn after
# the question on the branch changed by hand — see the module docstring's
# "THE BRANCH CAN MOVE UNDER A CONVERSATION". Framed as a fact about the
# question rather than as speech, and explicit that the edit is the new
# starting point: without that, a Planner mid-way through discussing the
# old text would naturally keep describing it, or offer to "fix" the edit.
BRANCH_UPDATE_TEMPLATE = """\
[BRANCH UPDATE — a fact about the question, not something the user said]
Since your previous turn, the question on this session's branch was changed
BY HAND: a human edit, committed outside this conversation (the user, in the
editing panel). That version is the current one now. Treat it as the starting
point for everything from here on — do not describe the question as it was
before, and do not propose undoing the edit unless the user asks. What
changed:
{change}
[END OF BRANCH UPDATE]

{user_message}"""


# What Planner reads ahead of the user's words on the first turn after the
# plan file changed by hand (see the module docstring's "THE PLAN FILE MOVES
# THE SAME WAY"). Wording approved by Michele (compact).
PLAN_UPDATE_TEMPLATE = (
    "[PLAN UPDATE: the user edited the plan by hand:\n{diff}\n"
    "This is now the plan; keep their changes word for word unless they ask otherwise, even if a message "
    "sent to you quotes the plan before them.]"
)


# The tool result of a Planner save refused because the user saved the plan by
# hand after this turn's resync (agents/planner.py's PlanChangedMeanwhile).
# Compact, in the approved style; {again}: "save again" for save_plan_draft,
# "call finalize_plan again" for the lock (that second wording: DRAFT, for
# Michele's review).
PLAN_CHANGED_MEANWHILE = "The user changed the plan meanwhile: merge their changes and {again}.\n{change}"
# What the Planner hears when the person chose on a similar question's card (2026-11-26; agent-facing wording: DRAFT
# for Michele). A change the person wants to the question must reach the plan: a plan left as found is built as
# the question is, so a change asked only in words would be lost.
CHOSE_START_FROM = ("[The user chose to start from “{title}” ({where}): it is saved as your draft, exactly as found. "
                    "Ask what they want changed; put every change, the question's too, in the plan with "
                    "save_plan_draft.]")
CHOSE_NONE = "[The user chose none of the similar questions shown: plan without them.]"


# The history keeps the Planner's words, not what it saved: at the teacher's next message it wrote the plan again from its own three-line
# summary, with other ranges and axes, and built one that contradicted itself (T50, 2026-12-30). DRAFT for Michele.
PLAN_AS_SAVED = "[THE PLAN AS SAVED, which the user sees. Change it with `edits`, and leave the rest as it is.\n{plan}\nEND OF THE PLAN]\n\n{message}"


def _with_branch_update(change: str, user_message: str, plan_change: str = "") -> str:
    """
    The message Planner actually receives this turn: the user's own words,
    preceded by a plan update when the plan file changed by hand, and by a
    branch update (first) when the question did.
    """
    if plan_change:
        user_message = PLAN_UPDATE_TEMPLATE.format(diff=plan_change) + "\n\n" + user_message
    if not change:
        return user_message
    return BRANCH_UPDATE_TEMPLATE.format(change=change, user_message=user_message)


# A heading line of a plan: "GOAL:" or "REFERENCE POINTERS (optional): ...".
# The same rule as the web app's planSections (webapp/web/src/chat/
# transcript.ts), so "a section" means the same thing to the Planner as to
# the person looking at the plan's boxes.
_PLAN_HEADING = re.compile(r"^\s*([A-Z][A-Z /&-]{2,40}?)\s*(?:\([^)]*\))?:\s*(.*)$")


def _plan_sections_by_heading(plan: str) -> Optional[tuple]:
    """
    ({heading: the section's text, heading line included}, [headings in
    order]) — or None when sections can't describe this text faithfully:
    no headings at all, text before the first one, or a heading used twice.
    """
    sections, order, current = {}, [], None
    for line in plan.splitlines():
        match = _PLAN_HEADING.match(line)
        if match:
            current = match.group(1).strip()
            if current in sections:
                return None
            sections[current] = [line]
            order.append(current)
        elif current is None:
            if line.strip():
                return None
        else:
            sections[current].append(line)
    if not order:
        return None
    return {head: "\n".join(lines).strip() for head, lines in sections.items()}, order


def describe_plan_change(before: str, after: str) -> str:
    """
    What changed in the plan, for PLAN_UPDATE_TEMPLATE's {diff}: each
    changed or added section as it reads now (heading included), and
    "HEADING: (removed)" for one that's gone — the Planner already has the
    old text in its conversation, so the new text is what it needs. When
    sections can't say it (a plan without headings, an emptied plan, only
    the order changed), a unified diff of the text instead.
    """
    before_parts = _plan_sections_by_heading(before) if before.strip() else ({}, [])
    after_parts = _plan_sections_by_heading(after)
    if before_parts is not None and after_parts is not None:
        (before_sections, before_order), (after_sections, after_order) = before_parts, after_parts
        changed = [after_sections[head] for head in after_order if before_sections.get(head) != after_sections[head]]
        removed = [f"{head}: (removed)" for head in before_order if head not in after_sections]
        if changed or removed:
            return "\n\n".join(changed + removed)
    return "\n".join(difflib.unified_diff(
        before.splitlines(), after.splitlines(), "the plan before", "the plan now", lineterm="", n=1,
    ))


def _resync_plan(session: EditingSession, relative_path: str, known_plan: str) -> tuple:
    """
    Re-read the plan file before a user turn: (plan, change). `change` is ""
    when the file holds what this conversation last saved or was last told
    (`known_plan`), otherwise describe_plan_change()'s account of the hand
    edit; `plan` is what the conversation knows from now on either way.
    The twin of _resync_with_branch() for the plan, kept apart from it so
    each stays one read with one answer.

    Like _resync_with_branch(), refreshes a missing session.pr_url: the
    hand save that moved the plan was a real commit, which opens the
    branch's PR when it had none, and this conversation's own next commit
    must not try to open a second one.
    """
    plan = read_branch_plan(session, relative_path)
    if plan.strip() == known_plan.strip():
        return known_plan, ""
    if session.pr_url is None:
        session.pr_url = open_pr_url_for_branch(session.branch_name, bank_root=session.bank_root)
    return plan, describe_plan_change(known_plan, plan)


# The quiet status line the chat shows for a plan_saved record (the web app's
# transcript renders it from the agent; these are the terminal's words).
PLAN_SAVED_MESSAGES = {"planner": "The Planner saved the plan.", "user": "You saved the plan."}


def _bank_name_for(bank_root: str) -> str:
    """
    The configured name of the bank whose clone is `bank_root` (agents/
    question_banks.py), or "" when none matches: a session knows its clone's
    folder, while the web app names banks. Best effort: a record without a
    bank name is still a correct record.
    """
    try:
        banks = list_known_banks()
    except RuntimeError:
        return ""
    target = os.path.normcase(os.path.abspath(bank_root))
    for bank in banks:
        if os.path.normcase(os.path.abspath(bank.path)) == target:
            return bank.name
    return ""


def emit_plan_saved(
    session: EditingSession, relative_path: str, plan: str, locked: bool, agent: str = "planner",
    ready_to_build: bool = False, name: str = "",
) -> None:
    """
    The `plan_saved` record, emitted every time the plan file is written on
    a branch, on the sitting that wrote it (emit() finds it): `agent`
    "planner" for save_plan_draft, finalize_plan and a review's revised
    plan, "user" for a hand save. `locked` is True for finalize_plan and a
    revised plan, False for a draft or a hand save. The web app's plan page
    follows these records to reload, and its chat shows one quiet line.
    `ready_to_build`: the Planner saved it as agreed and ready, and the Build
    it button says so (2026-10-23); only a draft can be. `name`: what the Planner
    calls a new question, for the page and the question itself (agents/batch.py).
    """
    emit(
        agent, "plan_saved", PLAN_SAVED_MESSAGES.get(agent, "The plan was saved."),
        bank_name=_bank_name_for(session.bank_root), relative_path=relative_path,
        branch_name=session.branch_name, plan=plan, locked=locked,
        ready_to_build=bool(ready_to_build and not locked), **({"name": name} if name else {}),
    )


def _resync_with_branch(session: EditingSession, relative_path: str, known_xml: str) -> tuple:
    """
    Re-read the branch before a user turn: (xml, metadata, change) —
    `change` is "" when the XML is what this conversation last saw,
    otherwise a description of what moved (agents/human_edit.py's
    describe_branch_change: a fields-view diff, or a raw-XML diff when the
    change isn't visible in the fields). Both loops below rebind their
    `xml`/`metadata` from this, so their closing commit carries the
    branch's real current state rather than the copy read at the start.

    Also refreshes a missing session.pr_url: a human commit from another
    process is a real commit_progress() call, which opens the branch's PR
    if it had none — this conversation's own closing commit would then try
    to open a second one and fail. Only looked up when the branch actually
    moved and the PR is unknown, so a normal turn stays one local git read.

    The `branch_resync` event carries the new XML like every other
    xml-carrying record (see ui/preview_panel.py), so a UI following
    the log shows the version Planner was just told about.
    """
    xml, metadata, _ = read_session_files(session, relative_path)
    if xml == known_xml:
        return xml, metadata, ""
    if session.pr_url is None:
        session.pr_url = open_pr_url_for_branch(session.branch_name, bank_root=session.bank_root)
    change = describe_branch_change(known_xml, xml)
    emit(
        "planner", "branch_resync",
        f"The question on the branch changed since the last turn ({relative_path}) — Planner is told this turn.",
        relative_path=relative_path, xml=xml, **branch_identity(session),
    )
    return xml, metadata, change


def _plan_readers():
    """
    (finder, reader) for similar_questions when the pipeline in use reads the documentation with the docs
    finder and readers (its docs_reader tool, agents/code_tools.py): the plans read the same way (2026-11-26).
    None otherwise: code's list alone. The backends are made on the first search, not when planning starts.
    """
    from agents import pipelines
    try:
        tools = pipelines.chosen().tools
    except pipelines.PipelineProblem:
        return None
    if "docs_reader" not in tools:
        return None
    made = {}

    def readers():
        if not made:
            from agents.backend_router import build_backend
            made["pair"] = (build_backend(agent_name="docs_finder"), build_backend(agent_name="docs_reader"))
        return made["pair"]
    return readers


def _pipeline_planning_small():
    """The pipeline in use when it plans with Small steps' Planner, else None (ours plans: also when the
    pipeline chosen can't be read, which the build says where the person sees it, agents/build_blocks.py)."""
    from agents import pipelines
    try:
        pipeline = pipelines.chosen()
    except pipelines.PipelineProblem:
        return None
    return pipeline if pipeline.plan_block == "small_planner" else None


def _pipeline_planning_with(plan_block: str):
    """The pipeline in use when it plans with `plan_block`, else None (also when it can't be read)."""
    from agents import pipelines
    try:
        pipeline = pipelines.chosen()
    except pipelines.PipelineProblem:
        return None
    return pipeline if pipeline.plan_block == plan_block else None


def run_planning_session(
    session: EditingSession, relative_path: str, backend: AgentBackend, user_language: str = "",
    request: str = "",
) -> tuple:
    """
    Run an interactive Planner chat in the terminal until Planner itself
    signals that the user has approved a presented plan, or the user starts
    early / abandons. Returns (plan_text, responses, additional_languages,
    agent_settings_change) — plan_text is None if the user abandons the
    session before any plan is settled. `responses` is every AgentResponse
    from every plan_turn() call made in this session (Planner's own
    conversational turns are real, billed calls too, and this project
    tracks cost for every one of them — see agents/pricing.py) — the caller
    is expected to fold these into its own total cost accounting, the same
    way agents/retrieved_authoring.py does for the build phase's own calls.
    `additional_languages` is the list of languages (possibly empty)
    Planner's ADDITIONAL LANGUAGES plan field named — see agents/planner.py's
    split_additional_languages() and agents/multilingual_pass.py, which is
    what actually acts on this list, once the base question built from
    `plan_text` is approved.

    `agent_settings_change` is the raw text from finalize_plan's own
    agent_settings_change argument (e.g. "author=off"), "" if there's
    nothing to report — same field, same parse_agent_settings_change()
    downstream, as the review conversation's own
    ParsedPlannerDecision.agent_settings_change (see agents/planner.py).
    Only ever populated when the user just confirmed this exact turn —
    "start early"/abandon endings never carry one, since there's no
    confirmation turn to attach it to.

    `session`/`relative_path` identify the branch and file this reads
    from — see agents/question_bank.py. Whether this is an editing
    conversation (existing content shown as opening context) or a brand-new
    one is decided by what's actually on the branch (an empty file means
    nothing to show), not by a caller-supplied flag — see
    agents/retrieved_authoring.py's matching design note.

    HOW THE CONVERSATION ENDS (since 2026-08-10): Planner calls
    finalize_plan or abandon_session (see agents/planner.py's
    PLANNING_SIGNAL_TOOLS) and this loop reads the PlannerTurnOutcome after
    each turn. The plan always arrives complete as the tool's own `plan`
    argument, which retired this loop's whole last_plan_draft fallback —
    there is no longer a "the confirming reply didn't contain the plan"
    case for it to rescue.

    `user_language` (from the Concierge's handoff; "" when unknown) adds
    USER_LANGUAGE_NOTE to the opening message only — the replies after it
    follow the user's own words.

    `request` (start_new_question's own words of the person, "" for any
    other handoff) adds USER_REQUEST_NOTE to the opening message, the same
    way. Until 2026-11-09 the Concierge collected it and nothing passed it
    on, so the Planner guessed the question from its file name and asked
    again what the person had already said (two live tests that day).
    """
    xml, metadata, _ = read_session_files(session, relative_path)
    baseline = session_baseline_sequence(session, relative_path)
    # Small steps' Planner (2026-11-09), when the pipeline in use plans with it and the question is new
    # with nothing planned yet (agents/small_planning_session.py): its own loop, the same ends.
    # Ben Davies's planner (agents/ben_pipeline.py), when the pipeline in use plans with it and nothing is
    # planned yet.
    from agents.ben_pipeline import ben_planner_applies, run_ben_planning_session
    ben = _pipeline_planning_with("ben_planner")
    if ben_planner_applies(ben, xml, read_branch_plan(session, relative_path),
                           latest_entry_body(entries_since(metadata, baseline), "planner", PLAN_LOCKED_LABEL)):
        return run_ben_planning_session(session, relative_path, ben, request=request)
    small = _pipeline_planning_small()
    if small is not None and small_planner_applies(
            small, xml, read_branch_plan(session, relative_path),
            latest_entry_body(entries_since(metadata, baseline), "planner", PLAN_LOCKED_LABEL)):
        return run_small_planning_session(session, relative_path, small, request=request)

    print("\n=== Planner session ===")
    print(PLANNER_INTRO_TEXT + "\n")

    reference_cache = ReferenceCache.from_metadata(metadata, session_history=entries_since(metadata, baseline))
    paths_before = list(reference_cache.paths)
    existing_content = xml if xml.strip() else None
    # Fetched once, live, at the start of the conversation — see
    # agents/issue_context.py's module docstring for why Planner alone
    # gets this forced into every turn rather than offered as a tool.
    issue_context_block = _issue_and_materials(reference_cache.issue_ref, session.bank_root)

    # Same "carry the XML into the structured log for a UI to render, and
    # stay unaware that any UI exists" separation as run_review_conversation's
    # own draft_ready emit below — see agents/progress_log.py. This one
    # covers the whole planning conversation, which had no such event at
    # all before: a UI's preview panel used to sit empty right through
    # planning an EXISTING question, even though its current version was
    # already fetched and being discussed (it was already going into the
    # opening message below as EDITING_SESSION_CONTEXT_TEMPLATE's
    # existing_content), and only lit up once a build round finished.
    #
    # WHY THIS FIRES UNCONDITIONALLY, EMPTY XML AND ALL:
    # A brand-new question has nothing to render — but by this point the
    # user may well have previewed some OTHER question via Concierge's own
    # preview_question tool a minute earlier. Emitting only when there's
    # content would leave that unrelated question on screen for the whole
    # planning conversation, which is worse than an honestly blank panel:
    # it would look like the thing being planned. The event says which
    # question planning is now about; empty xml says there's nothing to
    # show for it yet.
    #
    # console=False: unlike draft_ready ("a new draft just landed" is real
    # news to anyone watching a terminal), this event tells a terminal
    # watcher nothing they don't already know — run_planning_session has
    # just printed its own "=== Planner session ===" header for this exact
    # question. It's purely a signal for whoever renders the log.
    emit(
        "planner", "question_preview",
        f"Preview: {relative_path}, as it currently stands on this session's branch."
        if existing_content else
        f"Preview: {relative_path} is a brand-new question — nothing to render yet.",
        console=False, relative_path=relative_path, xml=xml, **branch_identity(session),
    )

    # The plan file as this conversation knows it: what the branch holds now,
    # then whatever the Planner saves or is told about a hand edit (see
    # _resync_plan). "" while there is no plan yet.
    known_plan = read_branch_plan(session, relative_path)
    alone = goes_on_alone()
    if alone:
        emit("pipeline", "goes_on", "You'll be shown the finished question: the plan isn't stopped at.", console=False)
    # How many times the Planner called save_plan_draft (or start_from) in this conversation.
    saves = {"n": 0}

    def _commit_outcome(body: str, message: str, recommended_files: list = None, round_label: str = "",
                        plan_content: Optional[str] = None) -> None:
        """Append one metadata entry recording how this conversation ended, and commit it — the
        one git write besides the Planner's own plan saves, since Planner never touches the XML itself.
        `xml`/`metadata` are whatever the last per-turn resync read off the branch (see
        _resync_with_branch), so a human edit committed mid-conversation is carried, not undone.
        `plan_content`: the plan file, written in the same commit (finalize_plan's locked plan)."""
        nonlocal metadata
        metadata = append_entry(metadata, MetadataEntry(
            sequence=next_sequence(metadata), agent="planner",
            body=body, fetched_files=_new_fetches(reference_cache, paths_before),
            recommended_files=recommended_files or [], round_label=round_label,
        ))
        commit_progress(session, relative_path, xml, message, metadata_content=metadata, plan_content=plan_content)

    def _check_plan_unchanged(again: str) -> None:
        """
        Raise PlanChangedMeanwhile when the plan file changed by hand since this conversation last
        knew it: a hand save landing after this turn's resync would otherwise be overwritten by the
        Planner's save (second review of 2026-10-13). The Planner reads the change in the tool
        result, so from here on it knows the file as it is: the next resync won't report it twice.
        """
        nonlocal known_plan
        on_branch = read_branch_plan(session, relative_path)
        if on_branch.strip() == known_plan.strip():
            return
        change = describe_plan_change(known_plan, on_branch)
        known_plan = on_branch
        raise PlanChangedMeanwhile(PLAN_CHANGED_MEANWHILE.format(again=again, change=change))

    # The plan on the page answers the person's last words: Build it builds that one, whether or not the Planner called it ready.
    agreed = {"ready": False}

    def _save_draft(plan: str, ready: bool = False, name: str = "") -> None:
        """save_plan_draft's effect (agents/planner.py): the plan file on the branch, one commit,
        and the record the page follows. Remembered as known, so the next turn's resync doesn't
        hand the Planner its own save back as the user's edit. Refused (PlanChangedMeanwhile) when
        the user saved the plan by hand meanwhile."""
        nonlocal known_plan
        saves["n"] += 1  # tried, refused or not: the Planner did call it (see _save_an_unsaved_plan)
        _check_plan_unchanged("save again")
        commit_plan(session, relative_path, plan, "Planner: plan draft saved")
        known_plan = plan
        agreed["ready"] = True
        emit_plan_saved(session, relative_path, plan, locked=False, ready_to_build=ready, name=name)

    def _finalize_plan(raw_text: str, message: str) -> tuple:
        """
        Turn Planner's raw final-plan text into (clean_plan, additional_languages)
        and commit the outcome — shared by both places below that can end this
        conversation with a real plan (the user typing 'start', or Planner
        recognizing approval). split_additional_languages() must run BEFORE
        split_reference_pointers() — see that function's own docstring for why
        (ADDITIONAL LANGUAGES is always the last line, after REFERENCE POINTERS).
        The additional-languages note appended to the committed body (not to
        clean_plan itself, which stays exactly what the build phase sees as
        `topic`) is purely for a human or later agent reading the metadata log —
        the actual language list travels onward as this function's own return
        value, read by agents/planned_authoring.py.
        """
        without_languages, additional_languages = split_additional_languages(raw_text)
        clean_plan, recommended_files = split_reference_pointers(without_languages)
        body = clean_plan
        if additional_languages:
            body += (
                f"\n\nAdditional languages requested: {', '.join(additional_languages)} — "
                f"to be added in a separate finishing pass once the base question is "
                f"approved, not part of this build."
            )
        # The plan file gets the plan whole, REFERENCE POINTERS and ADDITIONAL
        # LANGUAGES included: it is what the person edits and what a resumed
        # Planner hands back to finalize_plan, which expects the whole plan.
        # The "plan locked" entry stays as it was (a resume falls back to it).
        _commit_outcome(body, message, recommended_files=recommended_files, round_label=PLAN_LOCKED_LABEL,
                        plan_content=raw_text.rstrip() + "\n")
        emit_plan_saved(session, relative_path, raw_text, locked=True)
        return clean_plan, additional_languages

    conversation_history = []
    responses = []
    # Similar questions from the plan library, as many as the pipeline's plan block says (agents/pipelines.py).
    similar = SimilarQuestions(k=similar_count(), readers=_plan_readers(), question=relative_path)

    origin_kept = {"done": False}   # where this plan came from is in the log (start_from, or code below)

    def _start_from(entry, plan: str, how: str = "start_from") -> None:
        """start_from's effect (2026-11-26): the found plan saved as the first draft, where it came from
        kept in the log (agents/plan_origin.py), and its question shown to the person, not committed."""
        from agents.plan_origin import ORIGIN_LABEL, origin_from_entry, origin_question
        _save_draft(plan)
        # For the page: while the plan stays this one, Build it uses the found question as it is
        # (agents/planned_authoring.py's _start_from_origin), and its button says so (2026-12-03).
        emit("planner", "plan_origin", f"The plan is {entry.title}'s, from {where_from(entry)}.", console=False,
             plan=plan, title=entry.title)
        record_choice("chosen", question=relative_path, id=entry.id, how=how)
        origin = origin_from_entry(entry, plan)
        _commit_outcome(origin.body(), "Planner: started from a similar question", round_label=ORIGIN_LABEL)
        origin_kept["done"] = True
        # Under this question's own name: the page called itself "Where a parabola crosses the axis" while the plan was still a new one's (T50, 2026-12-30).
        from agents.planned_authoring import _question_name
        shown = origin_question(origin, _question_name(session, relative_path))
        if shown:
            emit("planner", "question_preview", f"Preview: {entry.title}, from {origin.where}.", console=False,
                 relative_path=relative_path, xml=shown, **branch_identity(session))

    def _planner_saves(plan: str, ready: bool = False, name: str = "") -> None:
        """
        save_plan_draft's effect, and, on a draft clearly taken from a plan a reader proposed whole though the
        Planner wrote it out by hand (SimilarQuestions.close_to; the open bank test, 2026-11-26: "adapted from
        Int_exp_1", no start_from), where it came from kept by code: the author then starts from that question,
        with what the plan changed (agents/planned_authoring.py). Once a conversation.
        """
        _save_draft(plan, ready, name)
        if origin_kept["done"]:
            return
        entry = similar.close_to(plan)
        if entry is not None:
            from agents.plan_origin import ORIGIN_LABEL, origin_from_entry
            from agents.similar_questions import plan_text_of
            origin = origin_from_entry(entry, plan_text_of(entry))
            _commit_outcome(origin.body() + "\n\n(Kept by code: the draft was taken from it.)",
                            "Planner: draft taken from a similar question", round_label=ORIGIN_LABEL)
            origin_kept["done"] = True

    def _show_similar(ids: list) -> str:
        """show_similar's effect (2026-11-26): the cards on the page, each with its plan and question."""
        from agents.plan_origin import origin_from_entry, origin_question
        cards = similar.candidates(ids, question_xml=lambda e: origin_question(origin_from_entry(e, ""), e.title))
        if not cards:
            raise ValueError("name at least one ID similar_questions wrote")
        emit("planner", "similar_shown", f"Similar questions to choose from: {', '.join(c['title'] for c in cards)}.",
             console=False, candidates=cards)
        record_choice("shown", question=relative_path, ids=[c["id"] for c in cards])
        return ", ".join(f"“{c['title']}”" for c in cards)

    signal_executor, outcome = build_planning_signal_executor(
        save_draft=_planner_saves, before_lock=lambda: _check_plan_unchanged("call finalize_plan again"),
        similar=similar, start_from=_start_from, saved_plan=lambda: known_plan,
        show_similar=None if alone else _show_similar,  # nobody is there to choose
    )

    def _turn(message):
        """One Planner turn with the signal tools attached — the outcome object above is where a finalize/abandon lands."""
        response = plan_turn(
            backend, conversation_history, message,
            already_fetched=_already_fetched(issue_context_block, reference_cache, similar.block()),
            bank_root=session.bank_root,
            signal_executor=signal_executor, stop_when=outcome.decided,
        )
        reference_cache.record(response)
        # The docs finder's and readers' calls for similar_questions, billed too (agents/pricing.py).
        responses.extend(similar.responses)
        similar.responses.clear()
        responses.append(response)
        return response

    def _save_an_unsaved_plan(response, saves_before: int) -> None:
        """
        A turn whose reply wrote out a full plan with no save_plan_draft call in it (see
        UNSAVED_PLAN_NUDGE): the Planner is asked once to save it, one more turn. Nothing when the turn
        saved, locked or abandoned.
        """
        if outcome.decided() or saves["n"] != saves_before or not shows_a_plan(response.text):
            return
        emit("planner", "unsaved_plan", "Showed a plan without saving it: asked once to save it.", console=False)
        follow_up = _turn(UNSAVED_PLAN_NUDGE)
        conversation_history.append({"role": "user", "content": _kept(UNSAVED_PLAN_NUDGE, follow_up)})
        conversation_history.append({"role": "assistant", "content": follow_up.text})

    def _ended():
        """(return_value or None) — checked after every turn, since approval can land on any of them, the opening included."""
        if outcome.abandoned:
            _acknowledge(responses[-1], ABANDONED_ACKNOWLEDGEMENT)
            print("\nSession abandoned — no plan produced.\n")
            _commit_outcome("Planning session abandoned before any plan was settled.", "Planner: session abandoned")
            return None, responses, [], ""
        if outcome.finalized_plan is not None:
            _acknowledge(responses[-1], PLAN_LOCKED_ACKNOWLEDGEMENT)
            print("\n[Plan locked in — finalizing.]\n")
            clean_plan, additional_languages = _finalize_plan(outcome.finalized_plan, "Planner: plan finalized")
            return clean_plan, responses, additional_languages, outcome.agent_settings_change
        return None

    # The question's description on main, when it has one: an EDIT branch
    # starts with that same file, which is not a plan of this session's.
    current_description = ""
    if existing_content is not None:
        # bank_root=session.bank_root, not the default: found 2026-08-26 by
        # the first test to run this EDIT path — without it the description
        # was read from .env's QUESTION_BANK_ROOT, i.e. the wrong bank for
        # any session not in the default one (silently "no description" →
        # an unneeded reconstruction call every time). layout=session.layout
        # for the same reason (2026-10-13): without it a gitsync bank's
        # description was looked for under questions/ instead of top/.
        current_description = read_question_plan(
            relative_path, bank_root=session.bank_root, layout=session.layout,
        )
        if current_description.strip():
            description_block = _current_description_block(current_description)
        else:
            # Real existing content, but no recorded description — an old
            # question that predates this system. Have Planner reconstruct
            # one from the XML itself, as its opening move, rather than
            # silently starting with nothing (see PROJECT_LOG.md /
            # TODO.md for the design discussion).
            description_block = _reconstructed_description_instructions()
        opening_message = EDITING_SESSION_CONTEXT_TEMPLATE.format(
            existing_content=existing_content,
            current_description_block=description_block,
        )
    else:
        # Brand-new question: no existing content to show, but Planner
        # should still know what Concierge and the user already resolved —
        # at minimum, the question's own path/name, which is the only
        # thing carried onto this branch so far (see PROJECT_LOG.md,
        # 2026-07-09: Planner previously started this case fully blank,
        # not even knowing the resolved path — confirmed live, not just in
        # theory). A real opening call, same as the EDIT branch above,
        # rather than silently pre-seeding conversation_history — keeps
        # this the one place a turn ever gets added to it, and gives the
        # user a real, topic-aware greeting the moment the Planner
        # conversation begins instead of silence until they type.
        opening_message = NEW_QUESTION_CONTEXT_TEMPLATE.format(relative_path=relative_path)
    # Resuming: the plan file on the branch is this session's plan when it
    # holds a real plan that isn't simply main's description (an EDIT branch
    # starts with that). It wins over the "plan locked" entry, being newer
    # whenever the user edited it by hand after the lock; the entry is the
    # fallback, e.g. for a branch locked before the plan file was written.
    session_plan = known_plan if known_plan.strip() and known_plan.strip() != current_description.strip() else ""
    locked_plan = latest_entry_body(entries_since(metadata, baseline), "planner", PLAN_LOCKED_LABEL)
    if locked_plan:
        opening_message += RESUMED_PLAN_NOTE.format(plan=session_plan or locked_plan)
    elif session_plan:
        opening_message += RESUMED_DRAFT_NOTE.format(plan=session_plan)
    if request.strip():
        opening_message += USER_REQUEST_NOTE.format(request=request.strip())
    if user_language.strip():
        opening_message += USER_LANGUAGE_NOTE.format(language=user_language.strip())
    if alone:
        opening_message += GO_ON_NOTE

    # A first message on its way (the web app's sittings: a New question's description, the Guide's
    # hand-over, a batch's brief): the opening rides on it, one call, as the orchestrator's does. Opening
    # first, the Planner greeted knowing only the file name, then answered again once the message came
    # (Michele's chat of 2026-11-30: "The path suggests a question about...", then the same question asked).
    pending_opening = [opening_message] if first_message_on_its_way() else []
    if not pending_opening and existing_content is None and not (request.strip() or locked_plan or session_plan):
        opening_message += NOTHING_ASKED_NOTE

    in_sight = {"plan": known_plan}   # the plan as the Planner last read it; the opening holds the one it starts from

    def _has_read() -> bool:
        now = known_plan.strip()   # or its reply wrote it out
        return not now or now == in_sight["plan"].strip() or any(now in str(turn["content"]) for turn in conversation_history)

    def _after_opening(message: str) -> str:
        """`message` with, in front of it, the opening when it waited for a first turn, and the saved plan when the Planner hasn't read that one."""
        if not _has_read():
            in_sight["plan"] = known_plan
            message = PLAN_AS_SAVED.format(plan=known_plan.strip(), message=message)
        return f"{pending_opening.pop()}\n\n{message}" if pending_opening else message

    if not pending_opening:
        saves_before = saves["n"]
        response = _turn(opening_message)
        # response.text already streamed live (see agents/backend.py).
        conversation_history.append({"role": "user", "content": _kept(opening_message, response)})
        conversation_history.append({"role": "assistant", "content": response.text})
        _save_an_unsaved_plan(response, saves_before)
        ended = _ended()
        if ended is not None:
            return ended

    while True:
        user_message = input("You: ").strip()
        if not user_message:
            continue
        # Before every turn, not just at the start — see the module
        # docstring's "THE BRANCH CAN MOVE UNDER A CONVERSATION" and
        # "THE PLAN FILE MOVES THE SAME WAY".
        xml, metadata, branch_change = _resync_with_branch(session, relative_path, xml)
        had_read = _has_read()
        known_plan, plan_change = _resync_plan(session, relative_path, known_plan)
        if had_read:   # what the person changed by hand is told below, as a change
            in_sight["plan"] = known_plan
        # The interface's own controls asked to go elsewhere (see
        # agents/navigation_request.py): leave with the branch exactly as
        # committed — the resync above means the closing entry carries any
        # hand edit too — and no further Planner call. Checked before
        # START_PHRASES: this is a machine-written message, never a word to
        # interpret.
        request = parse_navigation_request(user_message)
        if request is not None:
            print(f"\n[Leaving this session — switching to {request.describe_target()}.]\n")
            _commit_outcome(describe_left_session(request), "Planner: session left via the interface")
            raise QuestionSwitchRequested(request, responses)
        lowered = user_message.lower()

        # A similar question's card (2026-11-26; the page sends the button as a machine message): done by code,
        # then the Planner hears what the person chose. Build it as it is locks the found plan at once: the
        # question is then built as it is, every check and the students kept, and changed in the review if wanted.
        choice = parse_choice(user_message)
        if choice is not None:
            kind, plan_id = choice
            if kind == "none_of_these":
                record_choice("none", question=relative_path)
                told = CHOSE_NONE
            else:
                try:
                    entry, found_plan = similar.start(plan_id)
                    _start_from(entry, found_plan, how=kind)
                except (ValueError, PlanChangedMeanwhile) as error:
                    print(f"\n[That choice couldn't be made: {error}]\n")
                    continue
                if kind == "build_as_is":
                    print(f"\n[Building “{entry.title}” as it is.]\n")
                    clean_plan, additional_languages = _finalize_plan(found_plan, "Planner: plan finalized")
                    return clean_plan, responses, additional_languages, ""
                told = CHOSE_START_FROM.format(title=entry.title, where=where_from(entry))
            message_for_planner = _after_opening(_with_branch_update(branch_change, told, plan_change))
            saves_before = saves["n"]
            response = _turn(message_for_planner)
            conversation_history.append({"role": "user", "content": _kept(message_for_planner, response)})
            conversation_history.append({"role": "assistant", "content": response.text})
            _save_an_unsaved_plan(response, saves_before)
            ended = _ended()
            if ended is not None:
                return ended
            continue

        # Locked by code, word for word. Asked to lock it, the Planner wrote it out again, and a missing constant the
        # person had approved at 0 marks was built at 0.5 (tester T31, 2026-12-30); one the Planner hadn't called ready lost its ranges and hints the
        # same way (T20, that day). A plan not saved again since they last spoke still goes to the Planner. A hand edit since is in known_plan.
        if lowered in START_PHRASES and agreed["ready"] and known_plan.strip():
            print("\n[Plan locked in \u2014 finalizing.]\n")
            emit("planner", "message", PLAN_LOCKED_ACKNOWLEDGEMENT, console=False)
            clean_plan, additional_languages = _finalize_plan(known_plan, "Planner: plan finalized")
            return clean_plan, responses, additional_languages, ""

        if lowered in START_PHRASES:
            finalize_request = _after_opening(_with_branch_update(branch_change, (
                "The user wants to stop discussing now and move on with whatever has "
                "been settled so far, even if incomplete. Call finalize_plan NOW with "
                "the complete plan, using your own best judgment (marked negotiable) "
                "for anything not actually pinned down. If the draft you saved last already says "
                "it all, pass `as_saved: true` and no `plan`."
            ), plan_change))
            response = _turn(finalize_request)
            conversation_history.append({"role": "user", "content": _kept(finalize_request, response)})
            conversation_history.append({"role": "assistant", "content": response.text})
            ended = _ended()
            if ended is not None:
                return ended
            # The model answered without calling the tool — the user is
            # still in charge: say so and stay in the loop rather than
            # guessing a plan out of the reply's prose.
            print("\n[Planner didn't finalize — say 'start' again, or continue the conversation.]\n")
            continue

        # What Planner actually receives — and what the history replays to
        # it on later turns — is the user's words plus any branch and plan
        # update, so the two never disagree about what Planner was told.
        message_for_planner = _after_opening(_with_branch_update(branch_change, user_message, plan_change))
        agreed["ready"] = False  # what they say now may change it: ready again when the Planner saves it so
        saves_before = saves["n"]
        response = _turn(message_for_planner)
        # response.text already streamed live above — no post-hoc reprint.
        conversation_history.append({"role": "user", "content": _kept(message_for_planner, response)})
        conversation_history.append({"role": "assistant", "content": response.text})
        _save_an_unsaved_plan(response, saves_before)
        ended = _ended()
        if ended is not None:
            return ended


def run_review_conversation(
    session: EditingSession, relative_path: str, backend: AgentBackend, result_summary: str,
    instructions_template: str = REVIEW_RESULT_INSTRUCTIONS_TEMPLATE,
    observations: Optional[list] = None,
    build_passed: Optional[bool] = None,
    stack_api_client=None,
    rounds_alone: int = 0,
) -> tuple:
    """
    Run an interactive Planner chat about a build result — a fresh
    conversation, seeded with `result_summary` (what the Author/the
    STACK API actually produced, or how the build failed) — until Planner
    itself produces the structured decision (see module docstring) or the
    user abandons. Returns (decision, responses) — decision is the user's
    actual decision (see agents/planner.py's ParsedPlannerDecision),
    responses is every AgentResponse from this conversation (see
    run_planning_session's docstring note on why this is tracked and
    returned). Same session-level cost consent as run_planning_session
    above — starting this conversation is the go-ahead for its own turns.

    `session`/`relative_path` — see run_planning_session()'s docstring;
    read fresh here too, so this conversation starts already knowing
    everything fetched and decided anywhere earlier in this session
    (including whatever the build round just committed).

    `instructions_template` defaults to the normal build-result review
    instructions, but a caller can pass a different one — e.g.
    agents/multilingual_pass.py passes
    MULTILINGUAL_REVIEW_INSTRUCTIONS_TEMPLATE, so this same conversation
    loop works for the multilingual finishing pass's own, deliberately
    terser review, without duplicating any of the logic below. Whatever is
    passed must take the same single {result_summary} placeholder; the
    decision itself always arrives the same way — Planner's
    submit_review_decision tool call (see agents/planner.py's
    REVIEW_SIGNAL_TOOLS), landing on the PlannerTurnOutcome this loop
    checks after every turn. ABANDON is one of that tool's enum values, so
    there is no separate abandon path here at all.

    `observations` — the build result's QtestObservation list (2026-08-13,
    the qtest severity split), handed to the review executor so the
    submitted qtest_verdicts are validated against what was actually
    listed; omitted (e.g. by callers with nothing to resolve) means no
    verdicts are required or accepted.

    `build_passed` — whether this round's draft passed STACK's checks: an
    interface's Add to bank on a draft that didn't is refused here too
    (agents/interface_decision.py's check_decision).

    `stack_api_client` — the engine the review's try_answer and show_question
    ask (agents/review_checks.py); None and they say they can't run.
    """
    print("\n=== Planner review session ===")
    print(result_summary)
    print(
        "\nDiscuss the result with Planner. When you've decided to accept it or send it "
        "back, just say so in your own words and Planner will recognize your decision — "
        "or type 'stop' to abandon this run entirely.\n"
    )

    xml, metadata, _ = read_session_files(session, relative_path)
    baseline = session_baseline_sequence(session, relative_path)
    reference_cache = ReferenceCache.from_metadata(metadata, session_history=entries_since(metadata, baseline))
    paths_before = list(reference_cache.paths)
    issue_context_block = _issue_and_materials(reference_cache.issue_ref, session.bank_root)

    # Carries the draft XML into the structured log (never printed to the
    # console — a full XML dump there would be noise; console=True only
    # controls the short `message` line) so a UI reading progress_log.jsonl
    # can render a live STACK-API preview each time review is reached,
    # without this module needing to know a UI exists at all (see
    # agents/progress_log.py's own docstring on that separation). Fires
    # once per round here, on every Plan<->Build<->Review round and on the
    # multilingual finishing pass's own review call (see this function's
    # `instructions_template` parameter) — every point where there is a
    # real freshly-built draft on the branch worth previewing.
    if xml:
        emit(
            "planner", "draft_ready", "Draft ready for review.",
            relative_path=relative_path, xml=xml, **branch_identity(session),
        )

    def _commit_outcome(body: str, message: str, push: bool = True) -> None:
        nonlocal metadata
        metadata = append_entry(metadata, MetadataEntry(
            sequence=next_sequence(metadata), agent="planner", round_label="review",
            body=body, fetched_files=_new_fetches(reference_cache, paths_before),
        ))
        commit_progress(session, relative_path, xml, message, metadata_content=metadata, push=push)

    # The plan file as this review knows it — see run_planning_session's own.
    known_plan = read_branch_plan(session, relative_path)
    conversation_history = []
    responses = []
    # The build result's QtestObservations are the ground truth the
    # submitted qtest_verdicts are validated against, in the executor
    # itself — see agents/planner.py's build_review_signal_executor.
    # The draft as this conversation last read it (re-read each turn below), for
    # try_answer/show_question (agents/review_checks.py).
    # Its own tests, on the version Add to bank would put in (agents/own_tests.py): asked by the app's
    # button through the session, and by the Planner's own APPROVE where the button isn't the road.
    current_session().review_tests.open(lambda: xml, observations, stack_api_client)
    signal_executor, outcome = build_review_signal_executor(
        observations=observations, draft_xml=lambda: xml, stack_api_client=stack_api_client,
        tests_before_add=None if only_buttons_approve() else current_session().review_tests.failing,
    )

    def _turn(message):
        response = plan_turn(
            backend, conversation_history, message,
            already_fetched=_already_fetched(issue_context_block, reference_cache),
            bank_root=session.bank_root,
            signal_executor=signal_executor, stop_when=outcome.decided,
        )
        reference_cache.record(response)
        responses.append(response)
        return response

    button_note_shown = []  # the turns whose APPROVE was answered with APPROVE_WITH_THE_BUTTON
    # The description the Planner wrote with an APPROVE set aside for the button, and the draft it
    # described. Add to bank on that same draft uses it: without it, agents/planned_authoring.py
    # made a second, billed call to write the description again (12 s of Michele's 41 s Add to bank,
    # 2026-11-29). A draft changed since gets a fresh one.
    withheld_description = {}

    def _decided(interface_decision=None):
        """
        The submitted decision, committed to the metadata log in a form later
        agents and humans can read — or None while the conversation continues.
        `interface_decision`: one made with the interface's buttons
        (agents/interface_decision.py) instead of the Planner's tool call.
        """
        decision = interface_decision or outcome.review_decision
        if decision is None:
            return None
        if interface_decision is None and decision.decision == "APPROVE" and only_buttons_approve():
            # The web app's road: only the Add to bank button approves (agents/interface_decision.py).
            outcome.review_decision = None
            button_note_shown.append(len(responses))
            if decision.final_description:
                withheld_description.update(text=decision.final_description, xml=xml)
            print(f"\nPlanner: {APPROVE_WITH_THE_BUTTON}")
            emit("interface", "approve_with_the_button", APPROVE_WITH_THE_BUTTON, console=False)
            return None
        if interface_decision is not None:
            print(f"\nPlanner: {REVIEW_DECISION_ACKNOWLEDGEMENTS[decision.decision]}")
            emit("interface", "review_decision", REVIEW_DECISION_ACKNOWLEDGEMENTS[decision.decision],
                 console=False, decision=decision.decision)
        else:
            _acknowledge(responses[-1], REVIEW_DECISION_ACKNOWLEDGEMENTS[decision.decision])
        if decision.decision == "ABANDON":
            print("\nRun abandoned.\n")
            _commit_outcome("Run abandoned during the review conversation.", "Planner: review abandoned")
            return decision
        print("\n[Decision recorded — finalizing.]\n")
        body_lines = [f"Review decision: {decision.decision} (keep_draft={decision.keep_draft}, plan_changed={decision.plan_changed})"]
        if decision.qtest_verdicts:
            # Readable words, same reason the decision itself is committed:
            # later agents and humans read this as session history.
            verdict_text = "; ".join(
                f"test case {testcase} / PRT {prt}: {verdict}"
                for (testcase, prt), verdict in decision.qtest_verdicts.items()
            )
            body_lines.append(f"Qtest observation verdicts: {verdict_text}")
        if getattr(decision, "add_anyway", False):
            body_lines.append("Added anyway: the person chose to, told that some of its own tests fail.")
        if decision.feedback_to_author:
            body_lines.append(f"Feedback to Author: {decision.feedback_to_author}")
        if decision.revised_plan:
            body_lines.append(f"Revised plan:\n{decision.revised_plan}")
        if decision.agent_settings_change:
            body_lines.append(f"Agent settings change: {decision.agent_settings_change}")
        # An approval's record goes up with the merge's one push (2026-11-30): if the run stops before
        # it, the draft is as it was and the person adds it again.
        _commit_outcome("\n".join(body_lines), "Planner: review decision reached",
                        push=decision.decision != "APPROVE")
        return decision

    def _settle_a_merge_claim(response):
        """
        A reply that says "merged" with no decision recorded (see
        MERGE_CLAIM_NUDGE): the Planner is told once, and the decision it
        then records, if any, is returned. If it still claims a merge, the
        user is told plainly that nothing was merged.
        """
        if not claims_a_merge(response.text) or len(responses) in button_note_shown:
            return None  # no claim, or the user was just told the button decides
        nudge = MERGE_CLAIM_NUDGE_BUTTONS if only_buttons_approve() else MERGE_CLAIM_NUDGE
        emit("planner", "merge_claim_without_decision", "Said merged with no decision recorded: asked once.",
             console=False)
        follow_up = _turn(nudge)
        conversation_history.append({"role": "user", "content": _kept(nudge, follow_up)})
        conversation_history.append({"role": "assistant", "content": follow_up.text})
        decision = _decided()
        if decision is None and claims_a_merge(follow_up.text):
            print(f"\n{MERGE_CLAIM_NOTE}\n")
        return decision

    opening_message = instructions_template.format(result_summary=result_summary)
    response = _turn(opening_message)
    # response.text already streamed live (see agents/backend.py).
    conversation_history.append({"role": "user", "content": _kept(opening_message, response)})
    conversation_history.append({"role": "assistant", "content": response.text})
    # A loop with nobody in it is capped (Michele, 2026-11-01: "cap automatic loops"): a retry the
    # Planner sends on its own, before the person has said anything, after MAX_ROUNDS_ALONE such
    # rounds in a row, waits for the person instead. Its next turn hears why, with their words.
    held = ""
    retry = outcome.review_decision
    if retry is not None and retry.decision == "REJECT" and rounds_alone >= MAX_ROUNDS_ALONE:
        outcome.review_decision = None
        held = ROUNDS_ALONE_NOTE.format(n=rounds_alone)
        emit("interface", "rounds_alone_held", ROUNDS_ALONE_LINE if build_passed is not False else ROUNDS_ALONE_FAILED_LINE,
             console=False)
    decision = _decided() or _settle_a_merge_claim(response)
    if decision is not None:
        decision.decided_alone = True
        return decision, responses

    while True:
        user_message = input("You: ").strip()
        if not user_message:
            continue
        # Same per-turn resync as run_planning_session — see the module
        # docstring's "THE BRANCH CAN MOVE UNDER A CONVERSATION".
        xml, metadata, branch_change = _resync_with_branch(session, relative_path, xml)
        known_plan, plan_change = _resync_plan(session, relative_path, known_plan)
        # Same interface-driven exit as run_planning_session's loop: the
        # draft under review stays on the branch, the PR stays open —
        # PAUSE's semantics, without a Planner call to produce them.
        request = parse_navigation_request(user_message)
        if request is not None:
            print(f"\n[Leaving this review — switching to {request.describe_target()}.]\n")
            _commit_outcome(describe_left_session(request), "Planner: review left via the interface")
            raise QuestionSwitchRequested(request, responses)
        # A button the interface's server already checked (Add to bank, Keep
        # as draft, Discard): acted on here with no Planner call, after one
        # more check of the marks against what this build listed.
        pressed = parse_interface_decision(user_message)
        if pressed is not None:
            why_not = check_decision(pressed, observations, build_passed, findings=current_session().findings)
            if why_not:
                print(f"\n[Not done: {why_not}]\n")
                emit("interface", "decision_refused", f"Not done: {why_not}", console=False)
                continue
            decided = pressed.as_planner_decision()
            if decided.decision == "APPROVE" and withheld_description and withheld_description["xml"] == xml:
                decided.final_description = withheld_description["text"]
            return _decided(decided), responses
        message_for_planner = _with_branch_update(branch_change, user_message, plan_change)
        if held:
            message_for_planner, held = f"{held}\n\n{message_for_planner}", ""

        response = _turn(message_for_planner)
        # response.text already streamed live above — no post-hoc reprint.
        conversation_history.append({"role": "user", "content": _kept(message_for_planner, response)})
        conversation_history.append({"role": "assistant", "content": response.text})
        decision = _decided() or _settle_a_merge_claim(response)
        if decision is not None:
            return decision, responses
