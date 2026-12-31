"""
Interactive Concierge chat session.

WHAT THIS DOES:
Runs the back-and-forth between the user and the Concierge agent
(agents/concierge.py) — the entry point to every sitting, and the place
the user lands back at once a question's work is done. The user can ask
about the banks freely; when they and Concierge settle on which reserved
branch to work on, Concierge calls its `start_work_on_question` tool and
this loop returns that decision to its caller.

WHY THIS RETURNS ITS CONVERSATION HISTORY (AND TAKES ONE BACK):
Michele's own ask (2026-07-16): finishing with a question shouldn't end
everything — the user should land back with Concierge and keep going. So
agents/planned_authoring.py calls this repeatedly with Concierge as the hub
between questions, handing the history back each time so it's genuinely the
SAME conversation resuming rather than a new assistant with amnesia asking
"what would you like to do?" seconds after the user merged something. The
alternative considered was a fresh Concierge per question, which is less
code but loses everything the user already said — including which questions
they'd looked at and rejected this sitting.

`outcome_note` is how the returning conversation learns what happened while
it was away (see agents/concierge.py's SESSION_OUTCOME_CONTEXT_TEMPLATE):
Concierge is stateless about the build itself, so without being told it
could only guess. It triggers a real opening call, so the user gets an
informed greeting the moment they land back rather than silence until they
type.

HOW MUCH SIMPLER THIS GOT (2026-07-31):
Until Concierge's decisions became tool calls, this file also had to be a
protocol interpreter. It sniffed each reply for three different text blocks,
executed whichever it found, fed the outcome back in as a synthetic user
turn, then re-checked the new reply for another block — with its own cap to
stop that chain running away — and carefully kept raw blocks out of the
history so the agent wouldn't be shown its own machine output as if it had
said it to the user. Every one of those mechanisms existed to work around
the transport. A tool result already goes back to the model within the same
turn, so all of it is gone: this loop now just relays messages and checks,
after each turn, whether a tool decided the stretch is over.

WHY NO GIT READS/WRITES HAPPEN HERE:
There is no session or branch yet at the point Concierge runs — working out
which one (or that a new one is needed) is the whole point. The caller
(agents/planned_authoring.py) owns every real write, and Concierge's own
action tools call back into it rather than doing the work themselves.

COST/CONSENT NOTE:
Every reply in this loop is a real, billed call, same session-level consent
as agents/planning_session.py — starting this session at all is the
go-ahead for its own turns.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents.attachments import sources_in
from agents.backend import AgentBackend
from agents.concierge import (
    ParsedConciergeDecision, RETURN_REPORT_TEMPLATE, SESSION_OUTCOME_CONTEXT_TEMPLATE, build_tool_executor,
    concierge_turn,
)
from agents.navigation_request import NavigationRequest, describe_for_concierge, parse_navigation_request
from agents.progress_log import emit
from agents.question_banks import list_known_banks

# What the user sees when a turn ended on a handoff or a goodbye with no words
# of the Concierge's own alongside the tool call. Since 2026-10-01 such a turn
# ends at the decision (concierge_turn's stop_when) instead of spending one
# more request on a closing sentence. Also written into the history as the
# Concierge's reply: it is what the user saw, and Claude's API rejects an
# empty assistant message when the history is replayed on their return.
HANDED_OVER = "over to the Planner."
HANDOFF_ACKNOWLEDGEMENT = "Starting work on {path} — " + HANDED_OVER
BATCH_ACKNOWLEDGEMENT = "Issue #{issue} goes to the Coordinator, as a batch."
GOODBYE_ACKNOWLEDGEMENT = "Done for now — see you next time."


def _say(text: str) -> None:
    """Show a fixed line as the Concierge's own message, in the terminal and the UI alike."""
    print(f"\nConcierge: {text}")
    emit("concierge", "message", text, console=False)


# Only looked at something, or said goodbye: at the next turn that it did is not worth a line.
_LOOKS = ("read_", "survey_", "view_", "show_", "search_", "list_", "look_", "find_", "finish_session")
_DID = "\n\n[What you did with your tools to answer this, written by the app: "


def _what_it_did(calls: list) -> str:
    """
    A turn's calls that did something, for the history: it keeps the words of a conversation and not its tool calls, so a turn
    later the Guide read its own "the two new questions are being written", saw no call, and told the teacher it had made it up
    (tester T45, 2026-12-31: it had started them, and they were in the bank). "" when it only looked.
    """
    done = [f"{name}({json.dumps(given, ensure_ascii=False, default=str)[:200]}) -> {' '.join(str(result).split())[:200]}"
            for name, given, result in calls if not name.startswith(_LOOKS)]
    return f"{_DID}{'; '.join(done[-12:])}]" if done else ""


def _said_by_person(message: str) -> str:
    """`message` without what the app put in front of it (what is on their screen, the report of a return)."""
    message = message.partition(_DID)[0]
    message = re.sub(r"\A\s*\[SYSTEM REPORT.*?\[END OF REPORT\]", "", message, flags=re.S)
    return re.sub(r"\A\s*(?:\[Interface note:.*?\]\s*?(?:\n|\Z)\s*)+", "", message, flags=re.S).strip()


def _said_lately(history: list, message: str) -> str:
    """What the person said to come to this hand-over, `message` last: a question asked back ("Which category?") is answered "algebra,
    yes go ahead", and that alone was the Planner's request. Not what they said before an earlier hand-over, nor more than five messages."""
    said = [_said_by_person(message)]
    for earlier in reversed(history):
        content = earlier.get("content")
        if not isinstance(content, str) or len(said) == 5 or HANDED_OVER in content:
            break
        if earlier.get("role") == "user":
            said.append(_said_by_person(content))
            if content.lstrip().startswith("[SYSTEM REPORT"):
                break
    return "\n".join(filter(None, reversed(said)))


def _describe_available_banks() -> str:
    """
    A short clause naming every configured bank, for
    describe_concierge_intro()'s opening line. Degrades to a generic
    fallback rather than raising if nothing is configured — that's a real,
    actionable problem, but the sitting's first line isn't where to surface
    it; Concierge's own tools hit the same error the moment one is used.
    """
    try:
        banks = list_known_banks()
    except RuntimeError:
        return "a question bank"
    names = [b.name for b in banks]
    if len(names) == 1:
        return f"one question bank ({names[0]})"
    return f"{len(names)} question banks ({', '.join(names)})"


def describe_concierge_intro(interface_controls: bool = False) -> str:
    """
    Concierge's opening message — named so ui/app.py can show it as the
    first chat bubble too, since this session (unlike
    run_review_conversation's) makes no real agent call until the user
    sends something: without showing this somewhere, the UI just looks idle
    until you type. One source of truth rather than a second UI-only copy.

    A FUNCTION, NOT A CONSTANT (2026-07-19, Michele's own ask): the bank
    list can change between sittings without anything being restarted, so
    it's computed fresh per call rather than fixed at import time.

    `interface_controls` (2026-09-09): the dev UI has bank/question
    dropdowns and a Concierge<->Planner switch above the chat (see
    ui/navigation_row.py and agents/navigation_request.py); a
    terminal has none. One flag adding one sentence keeps the text in one
    place rather than a UI-only copy that would drift — and keeps the
    terminal's own intro byte-identical to before, so
    run_planned_experiment.py and run_live_test.py never mention controls
    they don't have.
    """
    intro = (
        f"You have {_describe_available_banks()} available. Ask about any of them — "
        f"what's in it, what's unfinished — or tell me what you want to work on: a new "
        f"question, or an existing one. Type 'stop' to abandon this session entirely."
    )
    if interface_controls:
        intro += (
            " You can also pick a bank and a question from the controls above this chat: "
            "picking a question only shows it in the preview (I hear which one with your next "
            "message, and nothing is started until you ask), and the switch below this chat moves "
            "the conversation between me and the Planner (straight to planning the selected "
            "question, through me first only if it has no open session yet). Asking me here "
            "still works for exploring or "
            "navigating the banks."
        )
    return intro


@dataclass
class ConciergeSessionResult:
    """
    One stretch of Concierge conversation, from the user arriving to them
    either sending work off or calling it a day.

    `decision` is None when the user is finished entirely (Concierge's
    `finish_session` tool) — the caller's cue to stop looping, not just to
    skip one question.

    `responses` is every AgentResponse from every turn in this stretch.
    Returning these at all was a bug fix, not plumbing: before 2026-07-16
    they were discarded, so Concierge's real billed calls never reached the
    cost breakdown or agents/pipeline_usage_log.py. It mattered little when
    Concierge ran once per run; it matters now it's the hub between every
    question.

    `conversation_history` is this conversation so far, in the
    {"role", "content"} shape agents/backend.py wants — handed back so the
    caller can pass it into the next stretch and keep one continuous
    conversation.

    `navigation` (2026-09-09) is set instead of `decision` when the
    interface asked to go straight to the Planner on a question (see
    agents/navigation_request.py): this loop makes no git call by design,
    so resolving the question to its open branch is the caller's job — the
    router in agents/planned_authoring.py — and no Concierge turn is spent
    on it. `decision` is None in that case too, so a caller must check
    `navigation` before reading "no decision" as "the user is finished".
    """
    decision: Optional[ParsedConciergeDecision]
    responses: list = field(default_factory=list)
    conversation_history: list = field(default_factory=list)
    navigation: Optional[NavigationRequest] = None
    # A request handed to the orchestrator (session 5, 2026-10-22): agents/orchestrator.py's BatchHandoff,
    # which the router (agents/planned_authoring.py) hands on. `decision` is None then, too.
    batch: Optional[object] = None


def run_concierge_session(
    backend: AgentBackend,
    conversation_history: Optional[list] = None,
    outcome_note: Optional[str] = None,
    execute_issue_action: Optional[Callable] = None,
    execute_issue_edit: Optional[Callable] = None,
    greeting: Optional[str] = None,
    posted_sources: Optional[dict] = None,
) -> ConciergeSessionResult:
    """
    Run an interactive Concierge chat until it hands work off, or says the
    user is finished entirely.

    `conversation_history`/`outcome_note` are both None on first arrival and
    both set on every return trip — see the module docstring. This function
    does not mutate the list it's given; the extended conversation comes
    back on the result.

    `execute_issue_action`/`execute_issue_edit` are the orchestration
    layer's own writers (agents/planned_authoring.py owns both) — passed
    straight through to the tool executor, which calls them when Concierge
    uses `create_or_use_issue`/`edit_issue`. Unlike the handoff, neither
    ends the conversation: the outcome goes back to the model as that
    tool's own result and the sitting carries on, so a chain (file a
    tracking issue, then its first child; edit an issue, then declare a
    branch against it) is just several tool calls in one turn. A caller that
    passes neither can't reach those tools, which say so plainly.

    `greeting` (2026-10-01) is a fixed welcome-back line for a ROUTINE
    outcome (merged, paused, abandoned — see agents/planned_authoring.py's
    describe_session_greeting). Given with `outcome_note`, it is shown
    instead of making the opening call, which used to cost the user ~13 s
    on Grok to read "it's in main, what next?"; the note then reaches the
    Concierge with the user's next message (RETURN_REPORT_TEMPLATE). An
    outcome that needs the Concierge to explain or fix something comes with
    no greeting and gets the real opening call, as before.

    `posted_sources` is the sitting's record of which attachments each
    issue already carries (see build_tool_executor): the caller passes the
    same dict to every stretch, so none is posted to an issue twice.
    """
    print("\n=== Concierge session ===")

    conversation_history = list(conversation_history or [])
    responses = []

    # Built once for the whole stretch: `outcome` is the channel the two
    # session-ending tools use to reach this loop (a tool executor's return
    # value goes to the model, not to us), so it has to outlive a turn.
    tool_executor, outcome = build_tool_executor(execute_issue_action, execute_issue_edit, posted_sources)

    def _result() -> ConciergeSessionResult:
        return ConciergeSessionResult(
            decision=outcome.decision, responses=responses, conversation_history=conversation_history,
            batch=outcome.batch,
        )

    def _remember_sources(message: str) -> None:
        for source in sources_in(message):
            if source not in outcome.sources:
                outcome.sources.append(source)

    # Earlier stretches of this sitting count too: a photo sent before the
    # last Planner session can still be what the next issue is about.
    for earlier in conversation_history:
        if earlier.get("role") == "user" and isinstance(earlier.get("content"), str):
            _remember_sources(earlier["content"])

    def _turn(message: str):
        """One Concierge turn, recorded in the history; ends at a decision (see HANDOFF_ACKNOWLEDGEMENT)."""
        _remember_sources(message)
        calls = []

        def noted(name: str, given: dict) -> str:
            result = tool_executor(name, given)
            calls.append((name, given, result))
            return result

        response = concierge_turn(
            backend, conversation_history, message, tool_executor=noted, stop_when=outcome.decided,
        )
        responses.append(response)
        # response.text already streamed live (see agents/backend.py).
        reply = response.text
        if not reply.strip() and outcome.decision is not None:
            reply = HANDOFF_ACKNOWLEDGEMENT.format(path=outcome.decision.relative_path)
            _say(reply)
        elif not reply.strip() and outcome.batch is not None:
            reply = BATCH_ACKNOWLEDGEMENT.format(issue=outcome.batch.issue)
            _say(reply)
        elif not reply.strip() and outcome.finished:
            reply = GOODBYE_ACKNOWLEDGEMENT
            _say(reply)
        if outcome.decision is not None and outcome.decision.mode == "NEW" and not outcome.decision.request:
            # A small model leaves the request out of the hand-over: the Planner then asked what the question should be
            # about, of somebody who had just said it (T13, T21, 2026-12-29). Their own message is the request.
            outcome.decision.request = _said_lately(conversation_history, message)
        conversation_history.append({"role": "user", "content": message + _what_it_did(calls)})
        conversation_history.append({"role": "assistant", "content": reply})
        return response

    # The routine return's report, waiting for the user's next message.
    pending_report = None

    if outcome_note is not None and greeting is not None:
        _say(greeting)
        pending_report = (outcome_note, greeting)
    elif outcome_note is not None:
        # A real call, not a pre-seeded fake turn — it keeps this loop the
        # one place a turn is ever added to the history, and the user gets a
        # greeting reflecting what just happened instead of silence.
        opening_message = SESSION_OUTCOME_CONTEXT_TEMPLATE.format(outcome_summary=outcome_note)
        _turn(opening_message)
        if outcome.finished or outcome.decision is not None or outcome.batch is not None:
            return _result()
    else:
        print(describe_concierge_intro() + "\n")

    while True:
        user_message = input("You: ").strip()
        if not user_message:
            continue

        # A message the interface's own controls sent rather than the user
        # typing — see agents/navigation_request.py. Addressed to the
        # Planner: hand it back to the router unbilled, this loop has no
        # business (and no git) resolving a branch. Addressed to the
        # Concierge: it IS this turn's message, in the system's voice, so
        # the agent knows the choice is the user's own and doesn't re-ask.
        request = parse_navigation_request(user_message)
        if request is not None:
            if request.agent == "planner":
                print("\n[Going straight to the Planner, as selected in the interface.]\n")
                return ConciergeSessionResult(
                    decision=None, responses=responses, conversation_history=conversation_history,
                    navigation=request,
                )
            user_message = describe_for_concierge(request)

        if pending_report is not None:
            # The routine return's report rides on this first message, so
            # what the Concierge is told and what its history replays agree.
            note, shown_greeting = pending_report
            user_message = RETURN_REPORT_TEMPLATE.format(
                outcome_summary=note, greeting=shown_greeting, user_message=user_message,
            )
            pending_report = None

        _turn(user_message)

        # Unlike the old text blocks, what Concierge says here is ordinary
        # prose whatever it decided — the decision itself travelled as a
        # tool call — so the reply always belongs in the history above, and
        # there is nothing to strip out of it.
        if outcome.finished:
            print("\nSession ended.\n")
            return ConciergeSessionResult(
                decision=None, responses=responses, conversation_history=conversation_history,
            )
        if outcome.decision is not None or outcome.batch is not None:
            print("\n[Concierge is handing this off — finalizing.]\n")
            return _result()
