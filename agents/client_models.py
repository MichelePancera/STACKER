"""
The person's own model, through their own CLI (Claude Code, or any MCP
client): a backend that makes no model call itself, but hands each of
STACKER's calls to the model the person is already working with (Michele,
2026-11-25: "make the cli have as much of our stacker as possible").

WHY A BACKEND. Every model call in STACKER goes through one interface,
AgentBackend.generate (agents/backend.py), and every agent gets its backend
from agents/backend_router.py. When that one place hands the call to the
person's CLI instead of a provider's API, the whole app runs unchanged: the
Guide, the Planner with every tool it has, the build on whichever pipeline
is chosen, the students, the review with its marks and findings, and the
bank (branch, plan file, PR, merge, description, review mark). Nothing is
copied, so nothing drifts from the app: the CLI is one more front end
(agents/cli_sitting.py), as the web app's pages are. Other option
considered: rebuilding each step for the CLI (agents/conductor.py, the
first piece, 2026-11-25), which copies the app's bookkeeping and drifts.

HOW A CALL TRAVELS. generate() runs on one of the pipeline's threads. It
opens a Call and waits. The person's CLI asks for it through the MCP server
(agents/mcp_server.py), which asks this hub. Who does a call:
- an agent the person talks to (the Guide, the Planner, the Coordinator):
  the main conversation, as that agent;
- any other agent (the Author, the docs desk, the students): a subagent of
  the plugin, which fetches its call with `step` (its instructions never
  pass through the main conversation);
- a batch's Planners (agents/batch.py), which talk with the Coordinator, not
  with the person: a subagent each turn (`stacker:planner`), given its
  conversation so far (use_hub's talks_in_main=False);
- a call made while another call's tool runs (the Author's ask_docs asks the
  docs desk; a material is read by the image reader): whoever waits for that
  tool does it first, inside the call it is already doing. (Claude Code's docs
  were read on 2026-11-25 as letting a subagent start another one; Ben's kit
  says it can't. Either way this keeps working, since STACKER hands out every
  call itself.)
The CLI uses the call's tools with `use_tool` and ends it with `reply`. Each tool
runs HERE, on the call's own thread, through the caller's own executor: the
same tool as in the app, with the run's session, Stop and notes.

WHAT IT KEEPS FROM THE REAL BACKENDS: the transcript records (one
"tool_call" per tool, then the reply under the caller's event), the
person's notes (at the start of a call and after each tool), the tool-round
limit, the end of a call on a terminal tool or once stop_when says the
decision is recorded, and Stop.

WHAT IT CAN'T: images (refused, as for a model that reads none), streaming
and the thinking in flight, token counts and cost (the person's
subscription pays; their CLI shows its own usage), and the model chosen per
agent in Settings (each subagent of the plugin has its own).

A CALL'S ID IS ITS KEY. "c7-3f9a2b": the number for reading, the rest random,
so a subagent reaches only the call whose id it was given (a blind student
can't fetch the AI author's call, with the question in it). The blindness is
the server's, not only the students' instructions.

A SERVER THAT NEVER BILLS. The MCP server calls set_client_only() for its
whole process: a call that reaches agents/backend_router.py with no hub (a
thread that lost its context, say) raises NoClientModel instead of calling a
provider, so the person's API key is never used behind their back.

THE MAIN CONVERSATION READS EACH THING ONCE. A Planner's instructions are
long and the same on every turn; its conversation grows by one exchange a
turn. The main conversation already holds what it was given, so a call
there carries only what is new: the instructions, the reference block and
the tools when they changed, the turns it hasn't seen. `step` with full=True
gives everything again (after the CLI compacted its context, say). A
subagent starts empty, so it always gets everything.
"""

import contextlib
import contextvars
import hashlib
import json
import queue
import secrets
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents.backend import AgentResponse, _finalize_response_text

# AgentResponse.model for a call the person's CLI did: no provider, no price.
CLIENT_MODEL = "your-cli"

# The agents the person talks to: their calls are the main conversation's own.
CONVERSATIONAL = ("concierge", "planner", "orchestrator")

# The plugin's subagent for each agent (tools/build_plugin.py makes them); any other agent: the helper.
SUBAGENTS = {
    "author": "stacker:author",
    "docs_finder": "stacker:docs-finder",
    "docs_reader": "stacker:docs-reader",
    "breaker": "stacker:breaker",
    "student": "stacker:student",
    "planner": "stacker:planner",  # a batch's Planner only: the person's own Planner is the main conversation's
}
HELPER = "stacker:helper"

# Who does a call.
MAIN, SUB, NESTED = "main", "sub", "nested"
# Where a call is: opened, a subagent told to start for it, its step fetched, over.
OPEN, ANNOUNCED, TAKEN, DONE = "open", "announced", "taken", "done"

# A CLI model calls one tool per step, where an API model may send several in one round: the
# round limit a caller sets (agents/planner.py's 12, say) counts this many tool calls per round.
TOOLS_PER_ROUND = 2

# The hub of the sitting this thread belongs to, and the call whose tool is running on it.
_HUB: contextvars.ContextVar = contextvars.ContextVar("client_hub", default=None)
_RUNNING_TOOL: contextvars.ContextVar = contextvars.ContextVar("client_tool_of", default=None)
# Whether the agents the person talks to are the main conversation's here (False: a batch's Planner).
_TALKS_IN_MAIN: contextvars.ContextVar = contextvars.ContextVar("client_talks_in_main", default=True)
# Set once by the MCP server: in this process, no call may ever reach a provider.
_CLIENT_ONLY = threading.Event()

# The words telling the person's model how to do a call. DRAFT (Claude, 2026-11-25), Michele to read.
HOW_MAIN = ("Do this call as that agent: its instructions are yours for this call. Use its tools with `use_tool` "
            "(this call, the tool's name, its input). Write your reply to the message in the agent's own words: "
            "show it to the person, and hand the same text in with `reply` (this call). When the answer is a "
            "decision tool (a plan locked in, a session ended), the call ends when you use it: `use_tool` says so.")
HOW_SUB = ("Use your tools with `use_tool` (this call, the tool's name, its input). End with `reply`: this call, and "
           "your whole reply as `text`. If `use_tool` or `reply` answers with another call to do first, do that one "
           "the same way, then carry on.")


class NoClientModel(RuntimeError):
    """A model call in a process where only the person's CLI may do them, with no CLI to give it to."""


class CallError(ValueError):
    """A request about a call that doesn't fit (no such call, one that ended), in words for the person's model."""


def current_hub():
    """The hub of the sitting this code runs in, None outside one."""
    return _HUB.get()


@contextlib.contextmanager
def use_hub(hub, talks_in_main: bool = True):
    """
    Every model call made inside (on this thread, and on threads that copy its
    context) goes to `hub`. `talks_in_main` False: the conversational agents'
    calls go to a subagent too (a batch's Planner, which talks with the
    Coordinator, not with the person).
    """
    token, talks = _HUB.set(hub), _TALKS_IN_MAIN.set(talks_in_main)
    try:
        yield hub
    finally:
        _TALKS_IN_MAIN.reset(talks)
        _HUB.reset(token)


def set_client_only() -> None:
    """From now on, in this process, a model call with no hub raises NoClientModel (see A SERVER THAT NEVER BILLS)."""
    _CLIENT_ONLY.set()


def client_only() -> bool:
    return _CLIENT_ONLY.is_set()


def _session_id() -> str:
    """The id of the session this code runs in (the sitting's), "" outside one."""
    try:
        from agents.session import current_session
        return str(getattr(current_session(), "session_id", "") or "")
    except Exception:  # noqa: BLE001 - no session: no sitting to name
        return ""


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode("utf-8")).hexdigest()


@dataclass
class ToolAnswer:
    """One tool call's answer: filled on the call's thread, read by whoever waits for it."""
    done: threading.Event = field(default_factory=threading.Event)
    text: str = ""
    ended: bool = False   # the tool ended its call (a terminal tool, or the decision recorded)


@dataclass
class Call:
    """One model call STACKER made, waiting for the person's CLI to do it."""
    id: str
    agent: str
    served_by: str              # MAIN, SUB or NESTED
    parent: Optional[str]       # NESTED: the call whose tool made this one
    system_prompt: str
    tail: str
    history: list
    message: str
    tools: list
    max_tool_calls: Optional[int]
    session: str = ""           # the session (agents/session.py) of the sitting that made it
    state: str = OPEN
    inbox: queue.Queue = field(default_factory=queue.Queue)
    tool_calls: int = 0
    hit_limit: bool = False
    detail: list = field(default_factory=list)
    open_tool: Optional[ToolAnswer] = None

    @property
    def subagent(self) -> str:
        return SUBAGENTS.get(self.agent, HELPER)

    @property
    def title(self) -> str:
        from agents import agent_registry
        return agent_registry.title(self.agent)

    def tool_names(self) -> list:
        return [tool.get("name", "") for tool in self.tools or []]


class ClientHub:
    """
    One sitting's model calls, between the pipeline's threads (generate) and
    the MCP server's (take_for_main, step, tool, reply, wait_for). One
    condition guards everything; `version` moves on every change, so a waiter
    never misses one.
    """

    def __init__(self, poll_seconds: float = 0.5):
        self._calls: dict = {}
        self._count = 0
        self._changed = threading.Condition()
        self.version = 0
        # agent -> what the main conversation has seen of it: the digests of its instructions,
        # reference block and tools (with the call that gave them), and the turns it has read.
        self._seen: dict = {}
        self._poll = poll_seconds

    # --- the pipeline's side ------------------------------------------------------------

    def generate(self, system_prompt: str, user_message: str, tools: Optional[list] = None,
                 tool_executor: Optional[Callable] = None, max_tool_rounds: Optional[int] = None,
                 agent_label: str = "agent", conversation_history: Optional[list] = None,
                 system_prompt_tail: Optional[str] = None, strip_code_fence: bool = True,
                 emit_event: str = "message", terminal_tools: Optional[set] = None,
                 stop_when: Optional[Callable] = None, images: Optional[list] = None) -> AgentResponse:
        """AgentBackend.generate's contract, done by the person's CLI (see the module docstring)."""
        from agents.agent_notes import take_notes
        from agents.run_control import check_stop
        if images:
            raise ValueError("A model working through your CLI can't be sent images here.")
        check_stop()
        # The person's notes for this agent, at the end of its message, as the real backend adds them.
        notes_read = []
        start_notes = take_notes(agent_label, start_of_call=True, repeat_read=conversation_history is None)
        if start_notes:
            user_message = f"{user_message}\n\n{start_notes}"
            notes_read.append(start_notes)
        call = self._open(agent_label, system_prompt, system_prompt_tail or "", list(conversation_history or []),
                          user_message, list(tools or []), max_tool_rounds)
        try:
            while True:
                try:
                    event = call.inbox.get(timeout=self._poll)
                except queue.Empty:
                    check_stop()  # the person's Stop, while the CLI works on this call
                    continue
                if event[0] == "reply":
                    return self._finish(call, _finalize_response_text(event[1], strip_code_fence), emit_event,
                                        notes_read)
                _, name, tool_input, answer = event
                try:
                    result = self._run_tool(call, name, tool_input, tool_executor)
                except BaseException as problem:
                    # As in the real backend, a tool that raises ends the run; whoever waits hears why.
                    answer.text = f"That tool failed ({type(problem).__name__}: {problem}); the sitting stops here."
                    answer.ended = True
                    self._answered(call, answer)
                    raise
                ended = name in (terminal_tools or ()) or bool(stop_when is not None and stop_when())
                if not ended:
                    # A note sent while it worked is read now, after the tool's result, as the real backend does.
                    notes = take_notes(agent_label, start_of_call=False)
                    if notes:
                        result = f"{result}\n\n{notes}"
                        notes_read.append(notes)
                answer.text, answer.ended = result, ended
                if ended:
                    response = self._finish(call, "", emit_event, notes_read)
                    self._answered(call, answer)
                    return response
                self._answered(call, answer)
        finally:
            with self._changed:
                call.state = DONE
                self._bump()

    def _open(self, agent, system_prompt, tail, history, message, tools, max_tool_rounds) -> Call:
        with self._changed:
            self._count += 1
            parent = _RUNNING_TOOL.get()
            in_main = agent in CONVERSATIONAL and _TALKS_IN_MAIN.get()
            served_by = NESTED if parent else MAIN if in_main else SUB
            limit = max_tool_rounds * TOOLS_PER_ROUND if max_tool_rounds else None
            # Unguessable past its number: a subagent can fetch only the call it was given, so a blind
            # student can't read the AI author's call (the question's fields) by trying c1, c2, ...
            call = Call(id=f"c{self._count}-{secrets.token_hex(3)}", agent=agent, served_by=served_by, parent=parent,
                        system_prompt=system_prompt, tail=tail, history=history, message=message, tools=tools,
                        max_tool_calls=limit, session=_session_id())
            self._calls[call.id] = call
            self._bump()
            return call

    def _run_tool(self, call: Call, name: str, tool_input: dict, tool_executor: Optional[Callable]) -> str:
        from agents.progress_log import emit
        emit(call.agent, "tool_call", f"{name}({tool_input})", console=False, tool_name=name, tool_input=tool_input)
        call.detail.append({"name": name, "input": tool_input})
        if tool_executor is None:
            return f"Error: this call has no tools, so '{name}' can't run. Reply instead."
        token = _RUNNING_TOOL.set(call.id)  # a model call the tool makes is this call's to wait for
        try:
            return str(tool_executor(name, tool_input))
        finally:
            _RUNNING_TOOL.reset(token)

    def _finish(self, call: Call, text: str, emit_event: str, notes_read: list) -> AgentResponse:
        from agents.progress_log import emit
        # The reply on the transcript, as the real backend logs it: under the caller's event, empty text included.
        emit(call.agent, emit_event, text, console=False, hit_limit=call.hit_limit)
        with self._changed:
            if call.served_by == MAIN:
                seen = self._seen.setdefault(call.agent, {})
                seen["history"] = call.history + [{"role": "user", "content": call.message},
                                                  {"role": "assistant", "content": text}]
        return AgentResponse(
            text=text, model=CLIENT_MODEL, input_tokens=0, output_tokens=0, agent_label=call.agent,
            tool_calls=[f"{d['name']}({d['input']})" for d in call.detail] or None,
            tool_calls_detail=list(call.detail) or None, hit_tool_round_limit=call.hit_limit,
            notes_read="\n\n".join(notes_read),
        )

    def _answered(self, call: Call, answer: ToolAnswer) -> None:
        with self._changed:
            answer.done.set()
            self._bump()

    def _bump(self) -> None:
        """Something changed: wake every waiter. Called with the condition held."""
        self.version += 1
        self._changed.notify_all()

    # --- the CLI's side ------------------------------------------------------------------

    def call(self, call_id: str) -> Call:
        with self._changed:
            call = self._calls.get(call_id)
        if call is None:
            raise CallError(f"There is no call '{call_id}' in this sitting.")
        return call

    def busy(self, session: Optional[str] = None) -> bool:
        """Some call is open (of the sitting whose session is `session`, when given): there is work to finish."""
        with self._changed:
            return any(call.state != DONE and (session is None or call.session == session)
                       for call in self._calls.values())

    def take_for_main(self) -> Optional[tuple]:
        """
        What the main conversation should do now, None when nothing: ("call",
        [call]) for a call of its own (marked taken), or ("start", [calls])
        for the subagents to start (marked announced).
        """
        with self._changed:
            mine = [c for c in self._calls.values() if c.served_by == MAIN and c.state == OPEN]
            if mine:
                mine[0].state = TAKEN
                return "call", mine[:1]
            theirs = [c for c in self._calls.values() if c.served_by == SUB and c.state == OPEN]
            if theirs:
                for call in theirs:
                    call.state = ANNOUNCED
                return "start", theirs
        return None

    def take_for(self, call_id: str) -> Optional[tuple]:
        """
        What the one waiting on `call_id` (for its tool's answer) should do
        now: ("nested", [calls]) to do first (marked taken), ("answer",
        ToolAnswer) once the tool answered, None while it still runs.
        """
        with self._changed:
            call = self._calls.get(call_id)
            if call is None:
                raise CallError(f"There is no call '{call_id}' in this sitting.")
            nested = [c for c in self._calls.values() if c.parent == call_id and c.state == OPEN]
            if nested:
                for each in nested:
                    each.state = TAKEN
                return "nested", nested
            answer = call.open_tool
            if answer is not None and answer.done.is_set():
                call.open_tool = None
                return "answer", answer
        return None

    def wait_for(self, call_id: str, timeout: float) -> Optional[tuple]:
        """take_for(call_id), waiting up to `timeout` seconds for something to take; None when nothing came."""
        deadline = time.monotonic() + timeout
        while True:
            version = self.version
            taken = self.take_for(call_id)
            if taken is not None:
                return taken
            left = deadline - time.monotonic()
            if left <= 0:
                return None
            self.wait_for_change(version, min(left, self._poll))

    def wait_for_change(self, version: int, timeout: float) -> None:
        """Wait until something changes after `version` (the value read before looking), or `timeout`."""
        with self._changed:
            if self.version == version:
                self._changed.wait(timeout)

    def wait_done(self, call_id: str, timeout: float) -> bool:
        """Wait until the call is over (its reply taken in); False if it isn't within `timeout`."""
        deadline = time.monotonic() + timeout
        call = self.call(call_id)
        while call.state != DONE:
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            self.wait_for_change(self.version, min(left, self._poll))
        return True

    def tool(self, call_id: str, name: str, tool_input: dict) -> Optional[str]:
        """
        Run one of the call's tools: the request goes to the call's own thread.
        A string when the tool can't run (named wrongly, the limit reached),
        None when it was sent; then wait_for(call_id) gives what follows.
        """
        call = self._live(call_id)
        with self._changed:
            if call.open_tool is not None:
                raise CallError(f"Call {call_id}'s last tool is still running: `wait` for its answer first.")
            if name not in call.tool_names():
                return (f"Call {call_id} has no tool '{name}'. Its tools: {', '.join(call.tool_names()) or 'none'}. "
                        "Nothing ran.")
            if call.max_tool_calls is not None and call.tool_calls >= call.max_tool_calls:
                call.hit_limit = True
                return (f"No more tools for call {call_id}: it has used all {call.max_tool_calls}. Reply now with "
                        "what you have.")
            if call.state in (OPEN, ANNOUNCED):
                call.state = TAKEN
            call.tool_calls += 1
            call.open_tool = ToolAnswer()
            call.inbox.put(("tool", name, tool_input if isinstance(tool_input, dict) else {}, call.open_tool))
        return None

    def reply(self, call_id: str, text: str) -> None:
        """The call's whole reply: it ends the call."""
        call = self._live(call_id)
        with self._changed:
            if call.open_tool is not None:
                raise CallError(f"Call {call_id}'s tool is still running: `wait` for its answer before replying.")
            if not (text or "").strip():
                raise CallError("Write the reply first: it can't be empty. (A call whose answer is a decision "
                                "ends when you use that tool.)")
            call.state = TAKEN
            call.inbox.put(("reply", text))

    def _live(self, call_id: str) -> Call:
        call = self.call(call_id)
        if call.state == DONE:
            raise CallError(f"Call {call_id} is over; nothing more goes to it.")
        return call

    # --- a call, in words ----------------------------------------------------------------

    def step(self, call_id: str, full: bool = True) -> str:
        """
        The call as its doer reads it. `full` False (the main conversation's
        own calls): only what it hasn't seen yet (see THE MAIN CONVERSATION
        READS EACH THING ONCE).
        """
        call = self._live(call_id)
        with self._changed:
            if call.state in (OPEN, ANNOUNCED):
                call.state = TAKEN
            compact = not full and call.served_by == MAIN
            seen = self._seen.setdefault(call.agent, {}) if call.served_by == MAIN else {}
            parts = [f"CALL {call.id}: you are STACKER's {call.title} ({call.agent}) for this call."]
            parts.append(self._piece(seen, "prompt", call.system_prompt, compact, call.id,
                                     "=== YOUR INSTRUCTIONS ===", "Your instructions: the same as in call {at}."))
            if call.tail:
                parts.append(self._piece(seen, "tail", call.tail, compact, call.id,
                                         "=== ALREADY FETCHED FOR YOU ===",
                                         "What was already fetched for you: the same as in call {at}."))
            parts.append(self._history_text(seen, call.history, compact))
            parts.append(f"=== THE MESSAGE ===\n{call.message}")
            if call.tools:
                parts.append(self._piece(seen, "tools", _tools_text(call.tools), compact, call.id,
                                         "=== YOUR TOOLS ===", "Your tools: the same as in call {at}."))
            parts.append(HOW_MAIN if call.served_by == MAIN else HOW_SUB)
            if compact:
                parts.append("(If you no longer have something named as the same as before: `step` with this call "
                             "and full=true gives it all again.)")
        return "\n\n".join(part for part in parts if part)

    @staticmethod
    def _piece(seen: dict, key: str, text: str, compact: bool, call_id: str, header: str, same: str) -> str:
        digest = _digest(text)
        known = seen.get(key)
        if compact and known and known[0] == digest:
            return same.format(at=known[1])
        if seen is not None:
            seen[key] = (digest, call_id)
        return f"{header}\n{text}"

    @staticmethod
    def _history_text(seen: dict, history: list, compact: bool) -> str:
        known = seen.get("history") or []
        if compact and history[:len(known)] == known and known:
            new = history[len(known):]
            fresh_start = False
        elif compact and not history and known:
            new, fresh_start = [], True
        else:
            new, fresh_start = history, False
        if fresh_start:
            return "(A new conversation as this agent: the earlier one is over.)"
        if not new:
            return ""
        turns = "\n\n".join(f"[{turn.get('role', '?')}]\n{turn.get('content', '')}" for turn in new)
        return f"=== THE CONVERSATION SO FAR ===\n{turns}"


def _tools_text(tools: list) -> str:
    """Each tool as its doer needs it: the name, what it does, and its input's fields."""
    lines = []
    for tool in tools:
        schema = tool.get("input_schema") or tool.get("inputSchema") or {}
        lines.append(f"- {tool.get('name')}: {tool.get('description', '').strip()}\n"
                     f"  input: {json.dumps(schema, ensure_ascii=False)}")
    return "\n".join(lines)
