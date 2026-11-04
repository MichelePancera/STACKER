"""
A navigation request from the interface: "go to this question in this
bank, talking to this agent" — the message the dev UI's own controls
(ui/navigation_row.py's bank/question dropdowns and its Concierge<->Planner switch)
send instead of a typed chat line, and the one format every interactive
loop in the pipeline recognises.

WHY THIS TRAVELS THROUGH input(), NOT A SECOND CHANNEL (2026-09-09):
every interactive loop in this project already reads the user through
exactly one channel — the builtin input(), bridged by agents/ui_bridge.py
for the UI and agents/turn_bridge.py for the live-test skill. A selection
made in a dropdown is, to the pipeline, just another thing the user said,
so it rides the same channel as a machine-written message the loops can
tell apart deterministically (parse_navigation_request below). The
alternative considered was a second queue on the bridge polled by every
loop alongside input(); rejected because it would make every loop
two-channel, would need the bridge to know about orchestration (which it
deliberately doesn't — see its own docstring), and would still have to be
serialised against the turn structure, which input() already is. Nothing
about the terminal entry points changes: they never produce this message,
and a person could even paste one at a real terminal harmlessly.

WHAT THE TWO SIDES DO WITH IT:
- The Concierge loop (agents/concierge_session.py): a request addressed to
  the Planner is handed straight back to the router
  (agents/planned_authoring.py's run_planned_pipeline) without any billed
  call, so the user lands in a Planner session on the question's open
  branch with no Concierge turn in between. A request addressed to the
  Concierge becomes that turn's message, in the system's own voice
  (describe_for_concierge) — the same "reported by the system itself
  rather than by the user" framing as agents/concierge.py's
  SESSION_OUTCOME_CONTEXT_TEMPLATE, which is what lets the agent act on it
  without asking the user to confirm what they just clicked.
- The Planner loops (agents/planning_session.py, and the build-round pause
  in agents/planned_authoring.py): any request ends the current question
  session with the PAUSE semantics that already exist — one metadata entry
  on the branch, branch and review request left open, nothing reverted,
  nothing closed — by raising QuestionSwitchRequested, which the question
  session catches at one place. The Planner agent gets no billed farewell
  turn: it is stateless by design, and the metadata entry is what the next
  Planner reads when the branch is resumed, so that is where "the Planner
  is told" lands. Deterministic on purpose — relying on the model to call a
  tool in response to a system message would make leaving a session
  model-dependent, and this project keeps every such decision out of the
  model's hands.

A QUESTION PICK IS NO LONGER A NAVIGATION REQUEST (Michele, 2026-09-29):
it only fills the preview, and the agent learns what the user is looking
at from one line ui/app.py adds to their next chat message. Two steps got
there the same day. Until then a pick always went to the Planner ("go work
on it", 2026-09-09), so selecting a question just to look at it launched a
billed Planner session that read and summarised it unasked; the first fix
addressed the pick to whoever the user was talking to. But a pick
addressed to the Planner on a question with no open session still sent the
Concierge off to file an issue and open a branch and PR, unasked — one bank
had four issues and three PRs from just looking. Now only the switch sends
a request. When a request IS addressed to the Planner, the router sends
it straight to the Planner when the question has exactly one open session,
and to the Concierge first — with the reason — when it has none (an issue and a branch have to exist, and the Concierge
is the one agent with the tools and the rules for that; the code path that
would branch off main with no issue attached stays unused, because it
would create exactly the orphan branch the Concierge's own world model
says never exists) or several. With none, the Concierge now PROPOSES the
issue and branch and creates nothing until the user says yes (see
describe_for_concierge) — choosing the Planner is not asking for them.
"""

import json
from dataclasses import dataclass
from typing import Optional


# What a navigation request looks like on the wire: this marker, then one
# JSON object. Chosen to be unmistakable as something a person typed, and
# trivially machine-checkable — no regex over prose, no word list (the bug
# class this project has hit more than any other, see
# agents/planning_session.py's docstring on why Planner's own signal
# replaced phrase matching).
NAVIGATION_MARKER = "[[interface-navigation]]"

AGENTS = ("concierge", "planner")


@dataclass
class NavigationRequest:
    """
    `agent` is who the user wants to talk to next. `relative_path` is the
    selected question (relative to questions/), or "" when the user only
    switched to the Concierge with nothing selected — a request addressed
    to the Planner always names a question, since a Planner session is
    about one.
    """
    bank_name: str
    relative_path: str
    agent: str

    def __post_init__(self):
        if self.agent not in AGENTS:
            raise ValueError(f"agent must be one of {AGENTS}, not {self.agent!r}")
        if self.agent == "planner" and not self.relative_path:
            raise ValueError("a request addressed to the Planner has to name a question")

    def describe_target(self) -> str:
        """Where this request goes, for logs and metadata: "planning 'a/b.xml' in 'bank'" / "the Concierge"."""
        if self.agent == "planner":
            return f"planning '{self.relative_path}' in the bank '{self.bank_name}'"
        return "the Guide"


def format_navigation_request(request: NavigationRequest) -> str:
    """The wire form a UI puts on the input channel — see parse_navigation_request."""
    payload = {"bank_name": request.bank_name, "relative_path": request.relative_path, "agent": request.agent}
    return f"{NAVIGATION_MARKER} {json.dumps(payload)}"


def parse_navigation_request(text: str) -> Optional[NavigationRequest]:
    """
    The NavigationRequest a message carries, or None for anything a person
    might actually have typed. Deterministic: only the exact marker
    followed by valid JSON with the three expected fields parses; a message
    that merely mentions the marker mid-sentence, or carries malformed
    JSON, is treated as ordinary text rather than raising — the loops that
    call this are reading a chat channel, and a chat channel must never
    crash on its input.
    """
    if text is None:
        return None
    stripped = text.strip()
    if not stripped.startswith(NAVIGATION_MARKER):
        return None
    try:
        payload = json.loads(stripped[len(NAVIGATION_MARKER):])
        return NavigationRequest(
            bank_name=str(payload["bank_name"]),
            relative_path=str(payload.get("relative_path") or ""),
            agent=str(payload["agent"]),
        )
    except (ValueError, KeyError, TypeError):
        return None


class QuestionSwitchRequested(Exception):
    """
    Raised from inside a question session (a Planner loop, or the
    build-round pause) when a navigation request arrives at its prompt.
    Carries the request, plus every AgentResponse the interrupted
    conversation made — those are real, billed calls, and the cost
    accounting (agents/pipeline_runner.py) must still see them, exactly as
    it sees the responses of a conversation that ended normally.

    An exception rather than a new return value threaded through both
    Planner loops and the pause prompt: a request can arrive at any of
    those prompts, and every one of them has to end the session the same
    way, so one raise site per prompt and one catch site
    (agents/planned_authoring.py's _run_one_question_session) is the
    smallest honest shape.
    """

    def __init__(self, request: NavigationRequest, responses: Optional[list] = None):
        super().__init__(f"navigation requested: {request.describe_target()}")
        self.request = request
        self.responses = list(responses or [])


def describe_left_session(request: NavigationRequest) -> str:
    """The metadata entry a Planner loop commits to the branch on its way out — what the next Planner reads on resume."""
    return (
        f"Session left through the interface — the user switched to {request.describe_target()}. "
        f"Branch and review request left open, resumable exactly where this stopped."
    )


def describe_for_concierge(
    request: NavigationRequest, left_path: Optional[str] = None, fallback_reason: str = "",
) -> str:
    """
    The system's own account of a navigation request, as the Concierge's
    turn message. Three situations share it:

    - the user pressed the switch to the Concierge (agent="concierge"),
      possibly with a question selected, possibly from inside a Planner
      session (`left_path`);
    - the user picked a question meaning "go plan it", but the router
      could not take them straight to the Planner (`fallback_reason`: no
      open session, or several) — so it comes to the Concierge, which is
      told exactly why and what to do about it in as few turns as it can;
    - both at once (picked another question mid-Planner, and the jump
      could not be made directly).

    Written like SESSION_OUTCOME_CONTEXT_TEMPLATE (agents/concierge.py):
    reported by the system, explicit that the choice is the user's own, so
    no model re-asks for the confirmation the dropdown already gave
    (Michele, 2026-09-09: "don't make the Concierge ask me to confirm what
    I just selected").
    """
    parts = []
    if left_path:
        parts.append(
            f"The user left the session for '{left_path}' through the interface's own controls. "
            f"Everything committed so far stays on that branch with its review request open, so "
            f"it can be resumed later."
        )
    if fallback_reason:
        parts.append(
            f"They asked to go straight to planning '{request.relative_path}' in the bank "
            f"'{request.bank_name}', but {fallback_reason}, so it comes to you first."
        )
    elif request.relative_path:
        parts.append(
            f"They chose to talk to you, with the question '{request.relative_path}' in the bank "
            f"'{request.bank_name}' selected in the interface — that is the question they mean if "
            f"they refer to one."
        )
    else:
        parts.append("They chose to talk to you.")
    parts.append(
        "This is reported by the system itself, not typed by the user, so treat it as their "
        "explicit choice of question and agent and do not ask them to confirm it."
    )
    if fallback_reason:
        # 2026-09-29, Michele: "I don't want to create new branches/PRs
        # unless the user specifies it." Choosing the Planner is not asking
        # for an issue and a branch — until then this sentence told the
        # Concierge to reserve one, and it did, every time.
        parts.append(
            "If it has several open sessions, ask which one they mean, then hand off with "
            "start_work_on_question. If it has none, planning it needs an issue and a branch, "
            "and the user has not asked for those: propose them in a line (which issue, new or "
            "existing) and create nothing until they say yes. Keep your reply to a line or two."
        )
    else:
        parts.append("Acknowledge in a line and let them say what they want next.")
    return " ".join(parts)
