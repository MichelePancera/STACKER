"""
The Planner agent.

WHAT IT DOES:
Has an actual back-and-forth conversation with the user about a question
they want authored — clarifying scope, difficulty, structure, multi-part
breakdown, randomization, and feedback approach — before anything is built.
This is deliberately NOT a one-shot "generate a plan" call: STACK questions
involve a lot of authoring choices that are much easier to get right by
discussing them than by guessing from one line of topic text.

Content and role were co-authored with Michele section by section (see
PROJECT_LOG.md, 2026-07-06 entries on Planner design, and
reference/planner/planner_reference_source.md for the fuller source this
prompt is assembled from).

WHY IT SHARES REFERENCE MATERIAL WITH AUTHOR:
Planner needs to know what's realistic/feasible in STACK — the same
on-demand catalogue Author draws from — so its plans don't propose
something that doesn't fit STACK's actual authoring model. It can fetch
the same on-demand reference files Author can via the same tool, though
it's expected to need this rarely, since Planner's own knowledge is meant
to stay at the breadth level, not implementation depth (that's Author's
job).

WHAT IT PRODUCES:
Once the user gives an explicit approval signal (see
agents/planning_session.py), Planner is asked one more time to produce a
single, final plan as plain text — not STACK XML — in the GOAL/STRUCTURE/
RANDOMIZATION/ANSWER TESTS/FEEDBACK format below, with each section marked
non-negotiable or negotiable. That plan becomes the `plan` string handed to
the build phase (agents/retrieved_authoring.py) — read by the Retriever, to
work out which cheat-sheets the question needs, and by the Author, as the
thing to build. From the build phase's point of view a Planner-produced
plan is just a richer topic string, not a different kind of input.
"""

import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents.author import READ_REFERENCE_FILE_TOOL, _tool_executor
from agents.backend import AgentBackend, AgentResponse
from agents.definitions import agent_prompt
from agents.issue_context import READ_ISSUE_TOOL
from agents.materials import MATERIAL_TOOL_NAMES, READ_MATERIAL_TOOL, SEARCH_MATERIALS_TOOL, execute_material_tool
from agents.retriever import load_sheets
from agents.reporting import REPORT_PROBLEM, REPORT_PROBLEM_TOOL, execute_report_tool
from agents.instructions_tool import EDIT_INSTRUCTIONS, edit_instructions_tool, execute_edit_instructions
from agents.show_page_tool import SHOW_PAGE, execute_show_page, show_page_tool
from agents.app_docs import READ_APP_DOCS, READ_APP_DOCS_TOOL, execute as execute_read_app_docs
from agents import web_access
from agents.rules import REMEMBER_RULE, execute_rule_tool, remember_rule_tool, with_rules
from agents.session import current_session
from agents.own_tests import REFUSAL as OWN_TESTS_REFUSAL
from agents.review_checks import REVIEW_CHECK_TOOL_NAMES, REVIEW_CHECK_TOOLS, run_review_check
from agents.similar_questions import (SHOW_SIMILAR, SHOW_SIMILAR_TOOL, SIMILAR_QUESTIONS, SIMILAR_QUESTIONS_TOOL,
                                      START_FROM, START_FROM_TOOL, not_built_text)


# The Planner's system prompt is in definitions/agents/planner/, in parts (moved out
# of this file 2026-10-14, issue #13). Rewritten 2026-10-02 with Michele
# (cleanup review C7 + C8): one line per rule, no stories, his house rules
# from AUTHORING_RULES.md added. The short phrases tests/test_planner.py pins
# are each a rule learned live: keep them.


def build_cheat_sheet_list() -> str:
    """
    One sheet path per line, sorted (so grouped by folder) — the Planner's
    whole view of the cheat-sheet corpus.

    Read from the SAME corpus the Retriever's select_sheets enum is built
    from (agents/retriever.py's load_sheets) on purpose: Planner names sheets
    for the Retriever to act on, so a separately maintained list would let it
    name sheets that no longer resolve — which fails silently, as a
    suggestion nobody acts on.
    """
    return "\n".join(sorted(load_sheets()))


def build_planner_system_prompt(bank_root: Optional[str] = None) -> str:
    """
    Planner's full system prompt: the template plus the cheat-sheet list.

    One builder rather than .format() at each call site, because the two sites
    (the conversation turn and the final-description pass) must send a
    byte-identical prompt to share a prompt cache — and because a template
    placeholder added for one of them and forgotten at the other is a
    KeyError at runtime, in a live billed session, not at import.

    NAMES ONLY SINCE 2026-10-01 (cleanup review item C2). This prompt used to
    carry the full on-demand documentation menu (~2.2k tokens) and the whole
    cheat-sheet manifest with summaries and `covers` tags (~3.9k) — 57% of
    the prompt, on every Planner call, for a catalogue the logs show it
    consulting 24 times in its whole history (and naming a full doc in
    REFERENCE POINTERS 5 times, against 75 sheet names). The sheet names stay,
    because naming sheets is the job; the menu moved behind
    read_reference_file's `menu` path (agents/reference_loader.py), one
    lookup away for the rare plan that needs it.
    """
    # Then the person's and this bank's rules (agents/rules.py, issue #13).
    return with_rules(agent_prompt("planner", cheat_sheet_list=build_cheat_sheet_list()), bank_root)


EDITING_SESSION_CONTEXT_TEMPLATE = """\
The user wants to EDIT this existing question:

{existing_content}
{current_description_block}
Plan the change as you would a new question, but the plan describes the
change: what is modified and why. GOAL and STRUCTURE describe the edited
question, non-negotiable as always.
"""


NEW_QUESTION_CONTEXT_TEMPLATE = """\
A new question, to be saved as {relative_path} (a working name: don't mention it).
"""
# With nothing asked yet, neither before nor in a first message on its way.
NOTHING_ASKED_NOTE = "\n\nNothing is asked yet: greet the user and ask what the question should do."


def _current_description_block(current_description: str) -> str:
    """
    The optional block of EDITING_SESSION_CONTEXT_TEMPLATE carrying the
    question's last-approved description (agents/question_plan.py) — the
    "why it's built this way" that the raw XML alone doesn't carry (see
    FINAL_DESCRIPTION_INSTRUCTIONS_TEMPLATE's IMPLEMENTATION NOTES section).
    Without this, a session editing a question merged in an earlier,
    separate session would only ever see the XML, and would have to
    re-derive that reasoning from scratch. "" (a question predating this
    file, or whose only session so far was abandoned before merging) means
    nothing to add, same tolerant-of-missing pattern as
    agents/question_bank.py's read_question_plan().
    """
    if not current_description.strip():
        return ""
    return (
        "\nIts current, approved description — written the last time this "
        "question was merged, including the reasoning behind non-obvious "
        "choices:\n\n" + current_description.strip() + "\n"
    )


def _reconstructed_description_instructions() -> str:
    """
    Used in place of _current_description_block() when there's no recorded
    description but there IS real existing content — an old question that
    predates this system, or was never merged through it. Tells Planner to
    open the conversation with its own reconstruction of what the question
    currently does, so the user has something concrete to react to instead
    of a blank slate. Deliberately never saved by Planner itself — it only
    becomes the question's real recorded description once a round is
    actually approved and describe_final_question() runs, same as any
    other edit (see PROJECT_LOG.md / TODO.md for the design discussion).
    """
    return (
        "\nThis question has no recorded description — it predates this "
        "system, or was never merged through it. Before discussing any "
        "change, open by presenting your own read of what this question "
        "currently does, in the same shape as a normal description (GOAL, "
        "DESCRIPTION, STRUCTURE, RANDOMIZATION, ANSWER TESTS, FEEDBACK, "
        "IMPLEMENTATION NOTES, KEYWORDS). State what you can read directly off the "
        "XML plainly; hedge anything you're inferring rather than reading "
        "directly (e.g. \"appears designed to...\"); if you genuinely "
        "can't tell why something is there, say so plainly rather than "
        "guessing confidently. Note anything in the XML that strikes you "
        "as unusual, fragile, or interesting under IMPLEMENTATION NOTES — "
        "leave it empty if nothing stands out, same as normal. This "
        "reconstruction is a proposal for the user to confirm or correct, "
        "not a settled fact — do not save or treat it as final.\n"
    )


_REFERENCE_POINTERS_HEADER = re.compile(r"\n?REFERENCE POINTERS[^:\n]*:\s*", re.IGNORECASE)


def split_reference_pointers(plan_text: str) -> tuple:
    """
    Split Planner's optional REFERENCE POINTERS section (see "## The final
    plan" above) off the end of a finalized plan, returning
    (clean_plan_text, recommended_paths). Mirrors the DEVIATIONS-splitting
    convention agents/question_editor.py's parse_proposed_change() already
    uses for Author's output — a trailing, mechanically-parsed section
    that's meaningful to the pipeline (see agents/reference_cache.py) but
    isn't part of the plan itself, so it's stripped before plan_text is
    persisted or used as the build phase's plan. Returns (plan_text, [])
    unchanged if the section isn't present at all.

    ONLY THE TEXT UP TO THE NEXT BLANK LINE counts as pointer lines — NOT
    everything to the end of the message, same fix and same reasoning as
    split_additional_languages()'s (agents/planner.py, 2026-07-13): this
    section is supposed to be followed immediately by ADDITIONAL
    LANGUAGES, not free text, but that's an instruction to Planner, not
    something this parser enforced — a stray sentence between the two
    sections would otherwise get swallowed as a bogus "recommended file."
    """
    match = _REFERENCE_POINTERS_HEADER.search(plan_text)
    if not match:
        return plan_text.strip(), []

    clean_plan = plan_text[: match.start()].strip()
    tail = plan_text[match.end():]
    boundary = _PARAGRAPH_BREAK.search(tail)
    pointer_section = tail[: boundary.start()] if boundary else tail
    paths = []
    for line in pointer_section.splitlines():
        line = line.strip()
        if line.startswith("-"):
            line = line[1:].strip()
        if not line or line.lower() in ("(none)", "none"):
            continue
        # Allow an optional " — reason" suffix after the path (Planner was
        # only asked for bare paths, but tolerate it rather than choke on
        # a harmless extra note).
        path = line.split(" — ")[0].strip()
        if path:
            paths.append(path)
    return clean_plan, paths


_ADDITIONAL_LANGUAGES_HEADER = re.compile(r"\n?ADDITIONAL LANGUAGES[^:\n]*:\s*", re.IGNORECASE)


def parse_language_list(raw: str) -> list:
    """
    Parse a comma/newline/bullet-separated list of language names (e.g.
    "Italian" or "- Italian\n- French"), tolerating "(none)"/"none"/blank
    as "no languages". Shared by split_additional_languages() below and
    agents/multilingual_pass.py's own REJECT-with-changed-languages
    handling, so both read the same free-form text the same way.
    """
    raw = raw.strip()
    if not raw or raw.lower() in ("(none)", "none"):
        return []
    languages = []
    for chunk in re.split(r"[,\n]", raw):
        chunk = chunk.strip()
        if chunk.startswith("-"):
            chunk = chunk[1:].strip()
        if chunk and chunk.lower() not in ("(none)", "none"):
            languages.append(chunk)
    return languages


_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


def split_additional_languages(plan_text: str) -> tuple:
    """
    Split Planner's optional ADDITIONAL LANGUAGES section (see "## The
    final plan" above) off the end of a finalized plan, returning
    (clean_plan_text, languages) — mirrors split_reference_pointers()
    below in every way except what it parses.

    ALWAYS CALL THIS BEFORE split_reference_pointers(): ADDITIONAL
    LANGUAGES is deliberately the very LAST line of a plan (after
    REFERENCE POINTERS, if present) — split_reference_pointers() assumes
    everything from its own header to the end of the text is a pointer
    line, so this function has to strip its own section off the tail
    FIRST, or that assumption breaks.

    This is a marker for the ORCHESTRATION layer
    (agents/planned_authoring.py), not something Author acts on during the
    base build — the base Retriever/Author/STACK-API phase always targets a
    single language regardless of what's here; these languages are only
    read afterward, once the base question is approved, to trigger a
    separate translation finishing pass (see agents/multilingual_pass.py).
    Returns (plan_text, []) unchanged if the section isn't present, or is
    present but says "(none)".

    ONLY THE TEXT UP TO THE NEXT BLANK LINE counts as the language list —
    NOT everything to the end of the message. Confirmed live, 2026-07-13:
    Planner is told this section is always last, but that's an
    instruction, not something enforced here — it still routinely adds a
    trailing check-in question afterward ("Does this look right to you,
    or anything to adjust?"), and treating that whole tail as the
    language list caused a real live run to open a multilingual pass
    targeting that question text as if it were a language name. A blank
    line is a reliable boundary in practice (a model transitioning from a
    structured field back to prose almost always leaves one), whereas a
    genuine multi-line language list (see parse_language_list()'s own
    bullet-list example) never has blank lines between its own entries.
    """
    match = _ADDITIONAL_LANGUAGES_HEADER.search(plan_text)
    if not match:
        return plan_text.strip(), []
    clean_plan = plan_text[: match.start()].strip()
    tail = plan_text[match.end():]
    boundary = _PARAGRAPH_BREAK.search(tail)
    language_section = tail[: boundary.start()] if boundary else tail
    return clean_plan, parse_language_list(language_section)


# The Planner's own round limit (finding 1 of the live batch test, 2026-10-22): it had
# none and got the backends' default of 3, set when tools were reference lookups; a
# review needs show_question, try_answer, judge_findings and its decision, each step
# after the one before. As the orchestrator's.
MAX_TOOL_ROUNDS = 12


def plan_turn(
    backend: AgentBackend, conversation_history: list, user_message: str, already_fetched: str = "",
    bank_root: Optional[str] = None,
    signal_executor: Optional[Callable] = None,
    stop_when: Optional[Callable[[], bool]] = None,
) -> AgentResponse:
    """
    Send one message to Planner, given the conversation so far, and return
    Planner's reply. `conversation_history` is a list of
    {"role": "user"|"assistant", "content": str} dicts — the caller (see
    agents/planning_session.py) owns and grows this list across turns; this
    function does not mutate it.

    `already_fetched` — see agents/author.py's write_question() docstring;
    Planner participates in the same shared cache as the Author (see
    agents/reference_cache.py) — including across its OWN earlier turns in
    this conversation, since conversation_history only ever preserves each
    turn's final text, not files a tool fetched along the way. As of
    2026-07-18, `already_fetched` also carries this question's OWN linked
    GitHub issue (plus its immediate parent's), forced in directly by the
    caller (see agents/planning_session.py's _already_fetched()) — Planner
    still gets READ_ISSUE_TOOL too, for anything beyond that one issue and
    its parent (a sibling sub-issue, a grandparent), which isn't forced
    into every call for cost reasons (see agents/issue_context.py).

    IT GOES IN THE SYSTEM PROMPT'S TAIL BLOCK, NOT THE USER MESSAGE
    (2026-08-10). It used to be prepended to each turn's user message —
    which broke prompt caching for the whole conversation, every turn,
    measured on the 08-01 sittings: the API was sent `already_fetched +
    message` as the turn, but the caller's conversation_history stored only
    the plain message, so every later turn replayed a history that didn't
    byte-match what was actually sent, and the entire conversation was
    re-written to cache each call (14.5k tokens/call written where an
    incremental conversation writes ~1-2k; the Concierge, which has no such
    prepend, showed the healthy 5.2x read:write the same day the Planner
    showed 1.8x). As a system block it is sent once per call before the
    conversation, byte-stable across turns (so it cache-reads), re-sent
    fresh only when its content actually changes (a new fetch mid-
    conversation — 3 times in 28 calls, live), and the messages the model
    sees are now exactly the messages the history replays.

    `bank_root` — see agents/author.py's _tool_executor() docstring; needed
    here specifically because a live run (2026-07-20) showed the forced
    issue context above and this on-demand tool can otherwise disagree —
    the forced context was already bank-scoped, but a read_issue tool call
    without this defaulted to the wrong bank and returned an unrelated
    issue under the same number.

    `signal_executor` handles the signal tools (finalize_plan,
    abandon_session, submit_review_decision). Every turn sends ALL of them —
    PLANNER_TOOLS, the same list in every phase — and the executor of the
    phase in progress refuses the ones that don't belong to it; see
    PLANNER_TOOLS for why the list itself must never vary.

    `stop_when` (normally the phase outcome's `decided`) ends the turn the
    moment a decision has been recorded, without asking the model for a
    closing sentence afterwards: that second request re-sent the whole
    conversation just to produce a line like "Plan locked in, the build is
    starting" (2026-10-01). Text the model wrote alongside the call is still
    the reply; agents/planning_session.py supplies a fixed line when there
    is none. A signal call the executor REFUSED (an APPROVE missing a qtest
    verdict, say) records nothing, so the turn carries on and the model sees
    the refusal, exactly as before.
    """
    system_prompt = build_planner_system_prompt(bank_root)
    return backend.generate(
        system_prompt=system_prompt,
        system_prompt_tail=already_fetched or None,
        user_message=user_message,
        tools=PLANNER_TOOLS,
        tool_executor=_planner_executor(bank_root, signal_executor),
        conversation_history=conversation_history,
        agent_label="planner",
        stop_when=stop_when,
        max_tool_rounds=MAX_TOOL_ROUNDS,
        # Planner turns are chat the user reads — the plan and the review
        # decision both travel as tool calls (finalize_plan /
        # submit_review_decision), never as a fenced payload — so an
        # embedded code fence must not swallow the prose around it.
        # CONFIRMED LIVE (2026-09-02): a review reply quoting a buggy
        # Maxima line in a fence reached the user as just that line, twice;
        # the question it was asking was silently discarded and the sitting
        # stalled. See _finalize_response_text in agents/backend.py.
        strip_code_fence=False,
    )


# THE REVIEW'S INSTRUCTIONS ARE A PART OF THE PLANNER'S OWN (2026-10-20,
# evening): definitions/agents/planner/7_review.md, in its system prompt, so
# the Planner knows from the start that reviewing is its job, and the text is
# on the Agents page with every other part (it lived here, out of reach of the
# rules layers, issue #13). Each review turn brings only the result.
REVIEW_RESULT_INSTRUCTIONS_TEMPLATE = """\
The approved plan was built. Result:

{result_summary}

Review it as your instructions' Review part says.
"""


MULTILINGUAL_REVIEW_INSTRUCTIONS_TEMPLATE = """\
This is the translation pass only: the question itself was approved earlier
in this session. Result:

{result_summary}

Tell the user in a sentence or two that the translations are done (or what
went wrong) and ask whether to merge. Don't reopen the maths or the
pedagogy: this round is only about whether the translations are complete
and correct.

- APPROVE: merge the translated result. Only after a passing pass; if it
  failed, REJECT, however the user's words sound.
- ABANDON, not REJECT: drop the translations and merge the question as
  approved, single-language.
- plan_changed/revised_plan: the user changed WHICH languages; revised_plan
  is only the new comma-separated list.
- Leave final_description out.

As soon as the user's message gives the decision, call
submit_review_decision in that same reply; never restate it and ask for
confirmation first.
"""


@dataclass
class ParsedPlannerDecision:
    """
    The user's decision about a build result, as recorded by Planner's
    submit_review_decision tool call — see build_review_signal_executor()
    below and agents/planning_session.py's run_review_conversation(). This
    is the user's actual decision (Planner only advises, see
    REVIEW_RESULT_INSTRUCTIONS_TEMPLATE above) restated in a form
    agents/planned_authoring.py can act on deterministically.

    UNTIL 2026-08-10 THIS WAS PARSED OUT OF PLANNER'S OWN TEXT — a
    DECISION:/PLAN_CHANGED:/... block matched by regex — and that surface
    produced more live bugs than any other in the project (the
    all-five-fields miss, the prose-prefix miss, the CONFIRMED-line reused
    where nothing parses it — see PROJECT_LOG.md). The Concierge's
    2026-07-31 tool conversion is the precedent: a decision that arrives as
    a schema-validated tool call cannot be half-matched, prefixed into
    invisibility, or phrased in a way the regex misses, and the prompt
    prose that taught the format is simply deleted.

    decision is "APPROVE", "REJECT", "PAUSE", or "ABANDON". PAUSE differs
    from ABANDON: it leaves the branch/PR open exactly as committed,
    resumable later (see agents/planned_authoring.py) — ABANDON closes the
    PR and either reverts this session's commits or deletes the branch
    outright.

    agent_settings_change is the RAW text (e.g. "author=off" or
    "author=off") — see parse_agent_settings_change() below for
    turning it into actual (agent_name, enabled) pairs. Added 2026-07-19:
    before this, Planner's own prompt told it these were "commands the USER
    runs, never something you trigger yourself" — true at the time, but it
    meant a user agreeing IN CONVERSATION to Planner's own suggestion (e.g.
    "disable Author for this round") never actually took effect unless they
    separately typed the raw `/agent` command too. Confirmed live, PR #40:
    Planner's DECISION block claimed "Author disabled this round" while the
    live-settings snapshot still showed it on, and Author ran anyway.
    """
    decision: str          # "APPROVE", "REJECT", "PAUSE", or "ABANDON"
    plan_changed: bool
    keep_draft: bool
    revised_plan: str      # "" if plan_changed is False
    feedback_to_author: str  # "" if decision is "APPROVE"
    agent_settings_change: str = ""  # "" if nothing was actually agreed this round
    # (testcase, prt_name) -> "intended" | "bug", one per qtest observation
    # the build result listed (2026-08-13, the qtest severity split).
    # Validated against the actual observation list in
    # build_review_signal_executor below — required in full for
    # APPROVE/REJECT, optional for PAUSE/ABANDON (those are exits, not
    # resolutions). "intended" outcomes are written back into the draft's
    # <expected> blocks before merging (agents/qtest_confirm.py); "bug"
    # observations are appended to the Author's feedback on a REJECT.
    qtest_verdicts: dict = field(default_factory=dict)
    # APPROVE only: the merged question's description, written in the
    # approving call itself (2026-10-01) — "" means the caller falls back to
    # the separate describe_final_question() call.
    final_description: str = ""
    # Taken in the review's opening turn, before the person said anything (agents/planning_session.py):
    # the outer loop counts these retries in a row and caps them (MAX_ROUNDS_ALONE).
    decided_alone: bool = False
    # APPROVE only: the person adds it although some of its own tests fail (agents/own_tests.py);
    # the question's log says so.
    add_anyway: bool = False


FINAL_DESCRIPTION_INSTRUCTIONS_TEMPLATE = """\
The question was approved. Write its description for someone editing it
months from now, with no memory of this conversation.

The plan:
{plan_text}

What was built, with any deviations:
{result_summary}

Use the plan's sections (GOAL, STRUCTURE, RANDOMIZATION, ANSWER TESTS,
FEEDBACK) for the question as it now is: deviations folded in, no
negotiability tags. Add DESCRIPTION: right after GOAL (what a student sees:
what it asks, how many parts, what each input expects) and IMPLEMENTATION
NOTES: after FEEDBACK. Notes hold only what the XML and the sections don't
show, especially where the Author deviated or the engine raised something:
the reason for a non-obvious choice, a handled edge case, a concrete detail
only if it is load-bearing; each point brief. Nothing to add: "Nothing
notable beyond the above.", no padding. Respond with ONLY the description.
"""


def describe_final_question(
    backend: AgentBackend, plan_text: str, result_summary: str, bank_root: Optional[str] = None,
) -> AgentResponse:
    """
    One-shot (non-conversational) call asking Planner to turn the plan
    plus what the Author actually produced into a current, accurate
    description of the finished question. This becomes the content of a
    question's third per-question file (agents/question_plan.py) once a
    session is approved and merged (see agents/planned_authoring.py).

    Unlike plan_turn()/the review conversation, this is not a chat turn —
    no conversation_history, since it's a single, self-contained
    summarizing task with nothing left to negotiate: the user has already
    approved the result by the time this is called.

    A FALLBACK SINCE 2026-10-01 (cleanup review item C5). The description
    is normally written in the approving call itself — submit_review_
    decision's final_description — by the Planner that just reviewed the
    draft, with the whole session history in its context. This separate
    call cost the user a further 15-20 s of waiting after "merge it", and
    re-sent every round's full draft XML to do it. It now runs only when an
    APPROVE arrives without a description (see agents/planned_authoring.py).

    `bank_root` — see agents/author.py's _tool_executor() docstring.
    """
    system_prompt = build_planner_system_prompt(bank_root)
    user_message = FINAL_DESCRIPTION_INSTRUCTIONS_TEMPLATE.format(
        plan_text=plan_text, result_summary=result_summary,
    )
    return backend.generate(
        system_prompt=system_prompt,
        user_message=user_message,
        # The same list as every other Planner call, signal tools included
        # (refused here), so this call reads the conversation's cached
        # prompt instead of re-writing it — see PLANNER_TOOLS.
        tools=PLANNER_TOOLS,
        tool_executor=_planner_executor(bank_root, None),
        agent_label="planner",
        # NOT event="message" — this text goes into the question's plan
        # file (see agents/planned_authoring.py's caller), not the user's
        # chat. CONFIRMED LIVE (2026-07-24): with the default event, this
        # call's full GOAL/DESCRIPTION/... reply rendered as a second,
        # near-identical plan bubble in the UI right after the user had
        # already said "done, merge" — reading as Planner re-litigating an
        # already-approved plan rather than the internal record-keeping
        # write it actually is. See agents/backend.py's generate()
        # docstring for what emit_event changes (rendering only, still
        # fully logged either way).
        emit_event="final_description",
    )


class PlanChangedMeanwhile(ValueError):
    """
    A Planner save refused because the user saved the plan by hand since the
    Planner last knew it (agents/planning_session.py checks just before
    committing). Its text is the tool result the Planner reads: what changed,
    and to merge and save again. Without the check the Planner's save would
    silently overwrite the hand save (second review of 2026-10-13).
    """


@dataclass
class PlannerTurnOutcome:
    """
    What a turn's signal-tool calls decided, read by
    agents/planning_session.py once the turn is over — the exact mechanism
    agents/concierge.py's ConciergeTurnOutcome established: a tool executor
    returns a string to the MODEL, and the tools that END a conversation
    also need to tell the SESSION LOOP so, which they do by setting a field
    here. All fields stay unset on an ordinary conversational turn.

    `finalized_plan`/`agent_settings_change` are set by finalize_plan,
    `abandoned` by abandon_session (both planning-conversation tools);
    `review_decision` by submit_review_decision (the review conversation's
    one tool).
    """
    finalized_plan: Optional[str] = None
    agent_settings_change: str = ""
    abandoned: bool = False
    review_decision: Optional[ParsedPlannerDecision] = None

    def decided(self) -> bool:
        """True once a signal tool has recorded something that ends the conversation — plan_turn's stop_when."""
        return self.finalized_plan is not None or self.abandoned or self.review_decision is not None


# The one optional argument both terminal tools share. The rule it carries
# used to be a prompt paragraph plus a text line the loop regex-split off
# the CONFIRMED marker; the schema description IS the minimal statement of
# it now.
_AGENT_SETTINGS_CHANGE_PROPERTY = {
    "type": "string",
    "description": (
        'Only if the user, in THIS conversation, just agreed to turn the Author on or off '
        'for the next round: "author=off" or "author=on". Omit otherwise — never a standing '
        'preference from earlier, never your own decision.'
    ),
}

PLANNING_SIGNAL_TOOLS = [
    {
        "name": "finalize_plan",
        "description": "Lock in the final plan the user just approved. Ends the planning conversation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "plan": {
                    "type": "string",
                    "description": (
                        "The complete final plan, exactly as approved — every section of the "
                        "GOAL/STRUCTURE/RANDOMIZATION/ANSWER TESTS/FEEDBACK format with its "
                        "negotiability tags, REFERENCE POINTERS, and the ADDITIONAL LANGUAGES "
                        "last line. This argument is the document the build phase receives: "
                        "anything not in it does not exist downstream."
                    ),
                },
                "agent_settings_change": _AGENT_SETTINGS_CHANGE_PROPERTY,
                # 2026-11-26: the draft locked as it was saved, not retyped, so code knows a plan the
                # person took from a similar question is unchanged (agents/planned_authoring.py).
                "as_saved": {"type": "boolean", "description": (
                    "True to lock the draft you saved last exactly as saved, when the user approved it "
                    "unchanged; then omit `plan`.")},
            },
        },
    },
    # Not a signal that ENDS anything (issue #6 part B, 2026-10-13): it saves
    # the plan to the question's plan file on the branch, so the person can
    # edit it by hand from the first draft, not only after Build it. Listed
    # with the signal tools because the planning session executes it (it is
    # the one holding the branch); the conversation carries on afterwards.
    # Wording approved by Michele.
    {
        "name": "save_plan_draft",
        # `edits` (2026-11-28, Michele: when not starting from scratch, rewrite when more than half changes, diffs
        # when less): the saved draft changed in place. Its wording: agreed minimal with Michele, 2026-11-29.
        "description": ("Save the plan for the user to edit, without locking it or building. Pass `plan` whole or, "
                        "when less than about half of it changes, `edits`."),
        "input_schema": {
            "type": "object",
            "properties": {
                "plan": {"type": "string"},
                "name": {"type": "string", "description": (
                    "A new question's name in the bank, a few plain words: Solve ax + b = c. Not in a batch.")},
                "edits": {"type": "array", "description": (
                    "Replacements in the saved draft, in order: each old_string copied exactly and found once. "
                    "Instead of `plan`."),
                          "items": {"type": "object", "properties": {"old_string": {"type": "string"},
                                                                     "new_string": {"type": "string"}},
                                    "required": ["old_string", "new_string"]}},
                # The Build it button changes look when this is set (Michele, 2026-10-23): the
                # Planner says the plan is ready; the person's press, or the orchestrator's, builds.
                "ready_to_build": {"type": "boolean", "description": (
                    "True when the user has agreed to this plan and nothing is left to ask: their "
                    "Build it button then shows the plan is ready.")},
            },
        },
    },
    {
        "name": "abandon_session",
        "description": "The user wants to stop working on this question entirely. Ends the conversation with nothing produced.",
        "input_schema": {"type": "object", "properties": {}},
    },
]

REVIEW_SIGNAL_TOOLS = [
    {
        "name": "submit_review_decision",
        "description": "Record the user's decision about the build result. Ends the review conversation.",
        "input_schema": {
            "type": "object",
            "properties": {
                "decision": {
                    "type": "string",
                    "enum": ["APPROVE", "REJECT", "PAUSE", "ABANDON"],
                    "description": (
                        "APPROVE: merge the current passing draft as-is. REJECT: retry now. "
                        "PAUSE: stop for now, branch and PR stay resumable. ABANDON: the user "
                        "gives up on this question entirely."
                    ),
                },
                "keep_draft": {
                    "type": "boolean",
                    "description": (
                        "true: the existing draft goes back to the Author as the starting point "
                        "to revise; false: the Author starts fresh. Always true for PAUSE."
                    ),
                },
                "plan_changed": {
                    "type": "boolean",
                    "description": "true only if the plan itself needs revising, even slightly.",
                },
                "revised_plan": {
                    "type": "string",
                    "description": (
                        "Only when plan_changed: the complete updated plan, same format and "
                        "negotiability tags as the original."
                    ),
                },
                "feedback_to_author": {
                    "type": "string",
                    "description": (
                        "Only for REJECT: specific feedback for the Author's next attempt. For a "
                        "value the input must refuse, ask for the input restriction first; a "
                        "qtest on it is optional (a rejected input, EXPECT NULL)."
                    ),
                },
                "qtest_verdicts": {
                    "type": "array",
                    "description": (
                        "One entry per 'Qtest observation' listed in the build result — required "
                        "in full for APPROVE and REJECT, optional for PAUSE/ABANDON. 'intended': "
                        "the engine's observed outcome is what the user wants; it becomes the "
                        "test's expectation before merging. 'bug': the grading is wrong; the "
                        "observation goes to the Author as feedback. An observation whose entered "
                        "value was INVALID can only be 'bug' — there is no outcome to adopt. "
                        "APPROVE requires every verdict to be 'intended': a confirmed grading bug "
                        "cannot merge as-is; if the user knowingly accepts the behavior anyway, "
                        "that acceptance IS 'intended'."
                    ),
                    "items": {
                        "type": "object",
                        "properties": {
                            "testcase": {
                                "type": "string",
                                "description": "The observation's test case number, exactly as listed.",
                            },
                            "prt": {
                                "type": "string",
                                "description": "The observation's PRT name, exactly as listed.",
                            },
                            "verdict": {"type": "string", "enum": ["intended", "bug"]},
                        },
                        "required": ["testcase", "prt", "verdict"],
                    },
                },
                "agent_settings_change": _AGENT_SETTINGS_CHANGE_PROPERTY,
                "add_anyway": {
                    "type": "boolean",
                    "description": "APPROVE only, and only when the user, told which of the question's own "
                                   "tests fail, still asks to add it.",
                },
                "final_description": {
                    "type": "string",
                    "description": (
                        "Only when APPROVING a build of the question (not a translation pass): the "
                        "description saved with the merged question, for someone editing it months "
                        "from now with no memory of this conversation. Use the plan's GOAL/STRUCTURE/"
                        "RANDOMIZATION/ANSWER TESTS/FEEDBACK sections, but describe the question AS "
                        "IT NOW IS — fold every real deviation from the plan, from any round, into "
                        "its section — with no negotiability tags. Add DESCRIPTION: right after GOAL "
                        "(what a student sees: how many parts, what kind of input each expects) and "
                        "IMPLEMENTATION NOTES: after FEEDBACK (only what a reader of the XML would not "
                        "otherwise know: the reason for a non-obvious choice, an edge case that had "
                        "to be handled — one or two sentences each, or 'Nothing notable beyond the "
                        "above.'). "
                        # The plan words are part of the plan (2026-11-29; agreed minimal with Michele, 2026-11-29): the search reads it.
                        "Then KEYWORDS: its topic's usual English names and its course or level, comma "
                        "separated. "
                        # Its score orders the search (Michele, 2026-11-30): agreed minimal, as the describer's scale.
                        "Last, QUALITY: a rough score, 1 to 5 (5: works and teaches its point; simple and "
                        "working is a 5), and why, in a few words."
                    ),
                },
            },
            "required": ["decision", "keep_draft"],
        },
    },
]

# EVERY Planner call sends this exact list, in this exact order — planning,
# review, the multilingual review, the final-description fallback alike
# (2026-10-01, cleanup review item C1). A prompt cache is keyed on the tools
# as well as the system prompt, and the tools come FIRST: when the list used
# to change between planning ([read tools] + finalize/abandon), review
# ([read tools] + submit_review_decision) and the final description ([read
# tools] alone), each phase change threw away the cached ~11k-token prompt
# and paid full price to re-read it (logged on Sonnet: a review opening
# wrote 23,425 tokens to cache and read 0). Which tool belongs to which
# phase is now the executors' job: each one refuses the other phase's tools
# with a pointer to the right one (see build_planning_signal_executor and
# build_review_signal_executor below).
# The user's own materials (agents/materials.py, 2026-10-12): to plan a question
# from their notes or exercise sheets, or change one to match them.
PLANNER_TOOLS = (
    [READ_REFERENCE_FILE_TOOL, READ_ISSUE_TOOL, READ_MATERIAL_TOOL, SEARCH_MATERIALS_TOOL, remember_rule_tool(),
     edit_instructions_tool(), show_page_tool(), READ_APP_DOCS_TOOL, REPORT_PROBLEM_TOOL,
     *web_access.TOOLS]
    # Similar questions from the plan library (agents/similar_questions.py, 2026-11-05): run by the planning
    # conversation, which holds what was found; a review refuses it.
    + [SIMILAR_QUESTIONS_TOOL, START_FROM_TOOL, SHOW_SIMILAR_TOOL]
    + PLANNING_SIGNAL_TOOLS + REVIEW_SIGNAL_TOOLS
    # try_answer and show_question (agents/review_checks.py, 2026-10-20 evening): offered in
    # every phase like the rest, so the list never varies; only a review runs them.
    + REVIEW_CHECK_TOOLS
)

_SIGNAL_TOOL_NAMES = frozenset(tool["name"] for tool in PLANNING_SIGNAL_TOOLS + REVIEW_SIGNAL_TOOLS)


def _planner_executor(bank_root: Optional[str], signal_executor: Optional[Callable]) -> Callable:
    """
    The one executor behind PLANNER_TOOLS: signal tools go to the phase's own
    signal executor, the materials tools to agents/materials.py, everything
    else (the two reference read tools) to the ordinary one. With no signal executor (the one-shot final-description call),
    a signal tool is refused rather than half-handled.
    """
    base_executor = _tool_executor(bank_root)

    def executor(tool_name: str, tool_input: dict) -> str:
        if tool_name in _SIGNAL_TOOL_NAMES or tool_name in REVIEW_CHECK_TOOL_NAMES or tool_name in (SIMILAR_QUESTIONS,
                                                                                                    START_FROM, SHOW_SIMILAR):
            if signal_executor is None:
                return f"Error: {tool_name} isn't part of this task — just answer with the text asked for."
            return signal_executor(tool_name, tool_input)
        if tool_name in MATERIAL_TOOL_NAMES:
            return execute_material_tool(tool_name, tool_input, bank_root)
        if tool_name == REMEMBER_RULE:  # agents/rules.py: My rules, or this bank's
            return execute_rule_tool(tool_name, tool_input, bank_root, "planner")
        if tool_name == REPORT_PROBLEM:  # agents/reporting.py: to the project
            return execute_report_tool(tool_input, "planner")
        if tool_name == EDIT_INSTRUCTIONS:  # agents/instructions_tool.py: the person's own copy of a part or a page
            return execute_edit_instructions(tool_input, "planner")
        if tool_name == SHOW_PAGE:  # agents/show_page_tool.py: moves the screen, changes nothing
            return execute_show_page(tool_input, "planner")
        if tool_name == READ_APP_DOCS:  # agents/app_docs.py: the app's own documentation
            return execute_read_app_docs(tool_input)
        if tool_name in web_access.TOOL_NAMES:  # agents/web_access.py
            return web_access.execute(tool_name, tool_input, "planner")
        return base_executor(tool_name, tool_input)

    return executor


def build_planning_signal_executor(
    save_draft: Optional[Callable[[str], None]] = None,
    before_lock: Optional[Callable[[], None]] = None,
    similar=None,
    start_from: Optional[Callable] = None,
    saved_plan: Optional[Callable[[], str]] = None,
    show_similar: Optional[Callable[[list], None]] = None,
) -> tuple:
    """
    The planning conversation's signal tools: (executor, outcome). Same
    shape as agents/concierge.py's build_tool_executor — the executor's
    return value is what the MODEL reads; the outcome is what the session
    loop reads.

    `save_draft` is what save_plan_draft does with the plan: the planning
    session passes its own (agents/planning_session.py: commit the plan file
    on the branch, tell the page). This module knows nothing of git or
    branches, so without one the tool is refused rather than pretending to
    save. Unlike the other two tools it ends nothing: the outcome is left
    untouched and the turn carries on.

    `before_lock`, when given, runs before finalize_plan locks anything: it
    raises PlanChangedMeanwhile when the user saved the plan by hand since
    the Planner last knew it, and the lock is refused with that text, so the
    Planner merges and calls finalize_plan again. save_draft raises the same
    for the same reason; either way the Planner reads the exception's text.

    `similar` (agents/similar_questions.py's SimilarQuestions) runs similar_questions and searches again
    with the first saved draft; without one, the tool says there is nothing to show.

    `start_from(entry, plan)` (2026-11-26) is start_from's effect: the plan saved as the first draft, the
    entry kept on the branch as where it came from, its question shown (agents/planning_session.py).
    `saved_plan()` is the draft saved last, for finalize_plan's as_saved.
    `show_similar(ids)` (2026-11-26) puts those plans before the person as cards to choose from.
    save_plan_draft takes `edits` to the draft saved last in place of the whole plan (2026-11-28, edited_plan).
    """
    outcome = PlannerTurnOutcome()

    def _execute(tool_name: str, tool_input: dict) -> str:
        if tool_name == SIMILAR_QUESTIONS:
            return similar.ask(tool_input or {}) if similar is not None else not_built_text()
        if tool_name == SHOW_SIMILAR:
            if similar is None or show_similar is None:
                return "Error: there is nothing to show here; plan without them."
            try:
                shown = show_similar(list(tool_input.get("ids") or []))
            except (ValueError, RuntimeError, OSError) as error:
                return f"Error: {error}"
            # Agent-facing wording: DRAFT for Michele, 2026-11-26.
            return (f"Shown to the user as cards: {shown}. Each has its plan and its question; they choose to start "
                    f"from one, build one as it is, or none. Ask them which, briefly, and wait.")
        if tool_name == START_FROM:
            if similar is None or start_from is None:
                return "Error: there is nothing to start from here; plan without it."
            try:
                entry, plan = similar.start(tool_input.get("id", ""))
                start_from(entry, plan)
            except PlanChangedMeanwhile as error:
                return f"Not saved. {error}"
            except (ValueError, RuntimeError, OSError) as error:
                return f"Error: {error}"
            from agents.similar_questions import where_from
            # The draft is the plan as found, nothing changed: the bench of 2026-11-26 (O6) saw a Planner say
            # "cosine becomes sine", save nothing, lock as_saved, and the cosine question built as it was.
            return (f"Saved as your first draft, exactly as found, from {where_from(entry)}; its question is shown "
                    f"to the user. Tell them where it comes from, and what differs from what they asked. Any change "
                    f"you agree is in the plan only once you save it with save_plan_draft.")
        if tool_name == "save_plan_draft":
            plan = str(tool_input.get("plan", "") or "").strip()
            edits = tool_input.get("edits") or []
            before = saved_plan() if saved_plan is not None else ""
            if edits:   # they are the change, whatever stands in `plan` beside them
                edited, problem = edited_plan(before, edits)
                if problem and (not plan or stands_for_the_plan(plan, before)):
                    return f"Not saved. {problem}"
                plan = plan if problem else edited
            elif stands_for_the_plan(plan, before):
                return f"Not saved. {NOT_THE_PLAN}"
            if not plan:
                return "Error: save_plan_draft needs the whole plan as its `plan` argument, or `edits` to the saved draft."
            if save_draft is None:
                return "Error: the plan can't be saved from here; carry on with the conversation."
            # Written whole over a draft: what fell out of it is said back (agent-facing wording: DRAFT for Michele, 2026-12-30).
            dropped = left_out(saved_plan(), plan) if saved_plan is not None and not edits else []
            said = {"ready": True} if tool_input.get("ready_to_build") is True else {}
            if str(tool_input.get("name") or "").strip():
                said["name"] = " ".join(str(tool_input["name"]).split())[:80]
            try:
                save_draft(plan, **said)
            except PlanChangedMeanwhile as error:
                return f"Not saved. {error}"
            except (RuntimeError, OSError, ValueError) as error:
                # A failed push or a refused path must not end the Planner's
                # turn in a crash: it hears why, and can tell the user.
                return f"Error: the plan wasn't saved ({error}). Tell the user; carry on with the conversation."
            if dropped:
                return (f"{SAVED}\n\nThe draft before this one also said:\n"
                        + "\n".join(f"- {line}" for line in dropped)
                        + "\nPut back, with `edits`, each one the user didn't ask to change or drop.")
            # The plan is clear now: the library searched again with it, once (Michele, 2026-11-05).
            found = similar.with_plan(plan) if similar is not None else ""
            if found:
                return f"{SAVED}\n\nSearched again with this draft:\n" + found
            return SAVED
        if tool_name == "finalize_plan":
            plan = str(tool_input.get("plan", "") or "").strip()
            if plan and stands_for_the_plan(plan, saved_plan() if saved_plan is not None else ""):
                if tool_input.get("as_saved") is not True:
                    return f"Not locked. {NOT_THE_PLAN}"
                plan = ""
            if tool_input.get("as_saved") is True and not plan:
                plan = (saved_plan() if saved_plan is not None else "").strip()
                if not plan:
                    return "Error: no draft is saved yet: pass the complete plan as `plan`."
            if not plan:
                return "Error: finalize_plan needs the complete plan text as its `plan` argument."
            if before_lock is not None:
                try:
                    before_lock()
                except PlanChangedMeanwhile as error:
                    return f"Not locked. {error}"
            outcome.finalized_plan = plan
            outcome.agent_settings_change = str(tool_input.get("agent_settings_change", "") or "").strip()
            return (
                "Plan locked in — the build is starting. Tell the user briefly; this "
                "conversation is over."
            )
        if tool_name == "abandon_session":
            outcome.abandoned = True
            return "Abandoned. Tell the user briefly; nothing further happens on this question."
        if tool_name in REVIEW_CHECK_TOOL_NAMES:
            return (f"Error: {tool_name} is for reviewing a built draft, and nothing has been built yet "
                    f"— this is the planning conversation.")
        if tool_name == "submit_review_decision":
            # Offered in every phase so the tool list never varies (see
            # PLANNER_TOOLS); it just has nothing to act on yet.
            return (
                "Error: submit_review_decision is for reviewing a build result, and nothing has "
                "been built yet — this is the planning conversation. When the user approves the "
                "plan, call finalize_plan; if they give up on the question, call abandon_session."
            )
        return f"Error: unknown tool '{tool_name}'."

    return _execute, outcome


# Said where the Planner decides how to write the next change: whole plans written again for a word lost what the person had
# agreed, and took 15 seconds each (T31, 2026-12-30). Agent-facing wording: DRAFT for Michele.
SAVED = ("Saved. The user can now edit it. From here on change it with `edits`, only where the user asks: "
         "everything else in it is agreed.")


# Agent-facing wording: DRAFT for Michele, 2026-12-31.
NOT_THE_PLAN = ("That stands for the plan, it isn't the plan. Pass `edits` for a change to the saved draft, "
                "or the whole plan as `plan`; finalize_plan takes the saved draft with `as_saved`.")


def stands_for_the_plan(plan: str, saved: str) -> bool:
    """
    Whether `plan` is a few words in place of the plan: "(saved draft; see edits)" beside good edits was saved as the plan, locked
    and built, and a question nobody had asked for was recommended for the bank (T36, 2026-12-31).
    """
    return len(saved.strip()) >= 200 and len(plan.strip()) < len(saved.strip()) / 5


def left_out(saved: str, plan: str, most: int = 8) -> list:
    """
    The sentences of the saved draft that nothing in the new one says: asked for one change, a small model wrote the plan out
    again from memory and the check of a missing constant was gone from it (T31, 2026-12-30). A sentence said in other
    words counts as kept: more than half of its words are in one sentence of the new plan, or in two side by side.
    """
    def sentences(text: str) -> list:
        parts = re.split(r"(?<=[.;:?!])\s+|\n+", text or "")
        return [p.strip(" -*•\t") for p in parts if len(_words_of(p)) >= 5]
    new = [_words_of(s) for s in sentences(plan)]
    new += [a | b for a, b in zip(new, new[1:])]
    gone = []
    for sentence in sentences(saved):
        words = _words_of(sentence)
        if max((len(words & other) / len(words) for other in new), default=0) <= 0.5:
            gone.append(sentence if len(sentence) <= 240 else sentence[:239] + "…")
    return gone[:most]


def _words_of(text: str) -> set:
    return {w for w in re.findall(r"[^\W_]+", text.lower()) if len(w) > 2 or w.isdigit()}


def edited_plan(saved: str, edits: list) -> tuple:
    """
    (the saved draft with `edits` applied, "") or ("", why not): save_plan_draft's `edits`, each an old_string
    found once in the draft and its new_string, applied in order by the same code that applies the Author's diffs
    (agents/edit_apply.py). Nothing is applied unless every edit is.
    """
    from agents.edit_apply import Edit, apply_edits, describe_apply_failures
    if not (saved or "").strip():
        return "", "No draft is saved yet: pass the whole plan as `plan`."
    try:
        parsed = [Edit(str(e["old_string"]), str(e["new_string"])) for e in edits]
    except (KeyError, TypeError):
        return "", "Each edit needs an old_string and a new_string."
    result = apply_edits(saved, parsed)
    if not result.succeeded:
        return "", (f"The edits didn't apply to the saved draft:\n{describe_apply_failures(result.failures, saved)}\n"
                    f"Fix them, or pass the whole plan as `plan`.")
    return result.resulting_text.strip(), ""


def build_review_signal_executor(
    observations: Optional[list] = None,
    draft_xml: Optional[Callable[[], Optional[str]]] = None,
    stack_api_client=None,
    tests_before_add: Optional[Callable[[dict], Optional[list]]] = None,
) -> tuple:
    """
    The review conversation's one signal tool: (executor, outcome). A
    submitted decision arrives already shaped as ParsedPlannerDecision —
    there is no text to parse, which is the point (see that class's
    docstring for the bug history this closes).

    keep_draft is FORCED true on PAUSE in code, not just requested in the
    schema description: "there is no 'start fresh' for a paused session"
    used to be a prompt rule, and a prompt rule the model can violate where
    a line of code cannot.

    `observations` is the build result's QtestObservation list (2026-08-13,
    the qtest severity split) — the ground truth qtest_verdicts is checked
    against, in code, the same way every other rule here graduated from
    prompt to executor: an APPROVE/REJECT that skips an observation, names
    one that doesn't exist, marks an INVALID-value observation "intended",
    or approves past a confirmed "bug" is refused back to the model rather
    than half-recorded. PAUSE/ABANDON don't require verdicts — they are
    exits, not resolutions, and demanding bookkeeping there would block the
    honest way out of a bad sitting.

    `draft_xml` (a function: the conversation re-reads the branch each turn)
    and `stack_api_client` serve try_answer and show_question
    (agents/review_checks.py); without them those two say they can't run.

    `tests_before_add(verdicts)`: the question's own tests that fail on the
    version an APPROVE would add, in words (agents/own_tests.py; None: STACK
    isn't answering). An APPROVE is refused while any fails, unless
    add_anyway; None where the app's Add to bank button approves instead.
    """
    outcome = PlannerTurnOutcome()
    observations_by_key = {
        (observation.testcase, observation.prt_name): observation
        for observation in (observations or [])
    }

    def _execute(tool_name: str, tool_input: dict) -> str:
        if tool_name in (SIMILAR_QUESTIONS, START_FROM, SHOW_SIMILAR):
            return f"Error: {tool_name} is for planning a question; this is the review of a build result."
        if tool_name == "save_plan_draft":
            # Same fixed tool list in every phase (see PLANNER_TOOLS). In a
            # review the plan changes through the decision itself, which is
            # what the build that follows reads.
            return ("Error: in a review, a changed plan goes in submit_review_decision "
                    "(plan_changed, the whole plan as revised_plan).")
        if tool_name in ("finalize_plan", "abandon_session"):
            # Offered in every phase so the tool list never varies (see
            # PLANNER_TOOLS); in a review, the one decision tool covers both.
            return (
                f"Error: {tool_name} belongs to the planning conversation, and this is the review "
                f"of a build result. Record the user's decision with submit_review_decision — "
                f"decision ABANDON if they give up on the question entirely, plan_changed with "
                f"revised_plan if the plan itself changed."
            )
        if tool_name in REVIEW_CHECK_TOOL_NAMES:
            return run_review_check(tool_name, tool_input, draft_xml, stack_api_client)
        if tool_name != "submit_review_decision":
            return f"Error: unknown tool '{tool_name}'."
        decision = str(tool_input.get("decision", "") or "").strip().upper()
        if decision not in ("APPROVE", "REJECT", "PAUSE", "ABANDON"):
            return "Error: decision must be APPROVE, REJECT, PAUSE or ABANDON."

        raw_verdicts = tool_input.get("qtest_verdicts") or []
        verdicts = {}
        for entry in raw_verdicts:
            if not isinstance(entry, dict):
                return "Error: each qtest_verdicts entry must be an object with testcase, prt and verdict."
            key = (str(entry.get("testcase", "") or "").strip(), str(entry.get("prt", "") or "").strip())
            verdict = str(entry.get("verdict", "") or "").strip().lower()
            if key not in observations_by_key:
                return (
                    f"Error: qtest_verdicts names test case {key[0]!r}, PRT {key[1]!r}, but the "
                    f"build result lists no such observation — use the numbers and names exactly "
                    f"as listed."
                )
            if verdict not in ("intended", "bug"):
                return "Error: each qtest verdict must be 'intended' or 'bug'."
            if verdict == "intended" and observations_by_key[key].invalid:
                return (
                    f"Error: test case {key[0]}'s entered value was INVALID for its input — there "
                    f"is no engine outcome to adopt, so it cannot be 'intended'. Mark it 'bug' "
                    f"(the test itself must be corrected or removed by the Author)."
                )
            verdicts[key] = verdict

        if decision == "APPROVE":
            # The students' findings (agents/finding_board.py): each judged, none a defect.
            problem = current_session().findings.approve_problem()
            if problem:
                return f"Error: {problem} Settle them with judge_findings and the user first."

        if decision in ("APPROVE", "REJECT"):
            missing = [key for key in observations_by_key if key not in verdicts]
            if missing:
                missing_text = ", ".join(f"test case {t} / PRT {p}" for t, p in missing)
                return (
                    f"Error: every qtest observation in the build result needs a verdict before "
                    f"{decision} — missing: {missing_text}. Resolve them with the user first "
                    f"(or PAUSE, which requires none)."
                )
            if decision == "APPROVE" and any(verdict == "bug" for verdict in verdicts.values()):
                return (
                    "Error: APPROVE cannot carry a 'bug' verdict — a confirmed grading bug must "
                    "not merge as-is. Either REJECT with the bug in feedback_to_author, or, if "
                    "the user knowingly accepts the observed behavior, that acceptance is "
                    "'intended', not 'bug'."
                )

        add_anyway = decision == "APPROVE" and bool(tool_input.get("add_anyway"))
        if decision == "APPROVE" and tests_before_add is not None and not add_anyway:
            # Its own tests, on the version that would go in (agents/own_tests.py, Michele 2026-11-02).
            failing = tests_before_add(verdicts)
            if failing is None:
                return ("Error: STACK isn't answering, so the question's own tests can't run before it goes "
                        "in. Tell the user; try again in a moment, or PAUSE.")
            if failing:
                return ("Error: not added. " + OWN_TESTS_REFUSAL + "\n- " + "\n- ".join(failing)
                        + "\nTell the user: fix them (REJECT, with these in feedback_to_author), keep it as a "
                          "draft (PAUSE), or, if they still want it in, APPROVE again with add_anyway.")

        outcome.review_decision = ParsedPlannerDecision(
            decision=decision,
            plan_changed=bool(tool_input.get("plan_changed")),
            keep_draft=bool(tool_input.get("keep_draft")) or decision == "PAUSE",
            revised_plan=str(tool_input.get("revised_plan", "") or "").strip(),
            feedback_to_author=str(tool_input.get("feedback_to_author", "") or "").strip(),
            agent_settings_change=str(tool_input.get("agent_settings_change", "") or "").strip(),
            qtest_verdicts=verdicts,
            add_anyway=add_anyway,
            # Kept only on an APPROVE: a description sent with any other
            # decision describes a question that isn't being merged.
            final_description=(
                str(tool_input.get("final_description", "") or "").strip() if decision == "APPROVE" else ""
            ),
        )
        return (
            "Decision recorded. Tell the user briefly what happens next; this conversation "
            "is over."
        )

    return _execute, outcome


def parse_agent_settings_change(raw: str) -> list:
    """
    Parse an AGENT_SETTINGS_CHANGE value ("author=off", or
    "author=off") into [(agent_name, enabled), ...] —
    deterministic, no AI involved. Applied
    best-effort by the caller (agents/planned_authoring.py), one change at a
    time, via the same agents/agent_settings.py's live_settings().set_enabled()
    the `/agent` command already uses — never raises here; an unparseable
    entry (missing "=", not "on"/"off") is silently skipped rather than
    failing the whole round over a malformed field, since this is advisory
    machinery layered on top of a conversation that already happened, not
    something that should be able to derail an otherwise-valid decision.
    """
    raw = raw.strip()
    if not raw:
        return []
    changes = []
    for part in raw.split(","):
        part = part.strip()
        if "=" not in part:
            continue
        agent_name, state = part.split("=", 1)
        agent_name = agent_name.strip().lower()
        state = state.strip().lower()
        if state not in ("on", "off"):
            continue
        changes.append((agent_name, state == "on"))
    return changes
