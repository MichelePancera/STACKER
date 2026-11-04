"""
Record a real pipeline run once, then re-run it for free against the saved
responses.

WHY THIS FILE EXISTS:
The only way to check whether the *agents* behave correctly — does the
Concierge emit its decision block the way the parser expects, does a REJECT
route back to the right step, does Author's fields-format response parse —
is a live test: real, billed API calls, driven by a person (or Claude Code)
at a real terminal, gated on Michele's go-ahead each time. That is the right
tool for discovering NEW behaviour, but it is a very expensive way to catch
a REGRESSION: most of the bugs live tests have historically found (see
TODO.md / PROJECT_LOG.md — the Concierge prose-prefix bug, the Planner
all-five-fields miss, the ADDITIONAL LANGUAGES over-capture) were parsing or
orchestration bugs in OUR code, not in what the model said. Those don't need
a fresh model call to reproduce — they only need the model's real output fed
back through the code again.

That is what this file makes possible:

- Record ONCE. Wrap each real backend (agents/backend.py's AnthropicBackend)
  in a RecordingBackend that shares one Cassette. Run a normal (billed)
  sitting. Every model response is saved to the cassette file, in the exact
  global order the four agents were called.
- Replay FOR FREE, as many times as you like. Load the cassette and hand the
  pipeline ReplayBackends instead. Each generate() returns the next recorded
  response instead of calling a model — no API key, no cost, no waiting, no
  Docker. Change orchestration/parsing code, replay, and see immediately
  whether it still routes the same real responses correctly.

WHAT THIS CATCHES, AND WHAT IT DELIBERATELY CANNOT:
Replay freezes the model's output. So it catches regressions in OUR code
(parsing, routing, assembly, the diff mechanism) against real agent output,
run on every commit, for free. It CANNOT catch "I edited Author's prompt and
now the model emits a different shape" — the cassette still holds the OLD
output, so a prompt change is exactly the thing replay can't see. That is not
a flaw to fix here; it is the boundary between the *regression* job (this
file) and the *discovery* job (a live test). Re-record when a prompt changes.

WHY THIS SLOTS IN CLEANLY:
Everything in this project already talks to the AgentBackend interface
(agents/backend.py) rather than the Anthropic SDK directly. Both classes here
ARE AgentBackends, so they drop into any place a real backend goes —
run_planned_experiment.py's four backends, a single-agent probe, a test — with
no change to any agent or orchestration code. That clean seam is what makes
this a small, purely-additive file rather than a rewrite.

RECORDING WHOLE SITTINGS — ONE SHARED CASSETTE:
A sitting interleaves calls across all four agents (Concierge, then Planner
several times, then Retriever/Author rounds, back to Concierge...). To replay
that faithfully, the responses have to come back in the SAME global order
they were recorded — so all four RecordingBackends share ONE Cassette, and
all four ReplayBackends share one too. Example wiring:

    cassette = Cassette("experiments/cassettes/my_run.json")
    author_backend   = RecordingBackend(AnthropicBackend(agent_name="author"),   cassette)
    retriever_backend = RecordingBackend(AnthropicBackend(agent_name="retriever"), cassette)
    # ...planner, concierge the same... then run the pipeline as normal.

    # Later, for free:
    cassette = Cassette.load("experiments/cassettes/my_run.json")
    author_backend   = ReplayBackend(cassette)
    retriever_backend = ReplayBackend(cassette)
    # ...planner, concierge the same... then run the pipeline again.

A single-agent probe (record/replay just one Planner turn) is the same thing
with one backend and its own cassette — see tests/test_replay_backend.py.

DECISION SIGNALS ARE REPLAYED; NO OTHER TOOL IS (2026-10-07, web app phase 1
step 3). Until then replay ran no tool at all, so a replayed Planner could
never finalize a plan or submit a review: those decisions ARE tool calls,
whose executors set the PlannerTurnOutcome the session loop reads. Replay
now re-runs, through the caller's own tool_executor and in recorded order,
the recorded calls to decision-signal tools only — see ReplayBackend's
docstring for exactly which. Everything else (reference lookups, issue
writes) still never runs, which is what keeps a replay from re-creating
issues.

THE TRANSCRIPT IS EMITTED TOO. The real backend writes each call's records
to the session's log as it goes ("thinking", one "tool_call" per call, then
the reply as "message" or the caller's emit_event), and a front end draws
its chat from those records alone. A replay now writes the same records, so
a replayed sitting shows in the web app like a real one.
"""

import hashlib
import json
import os
import re
from dataclasses import asdict, fields as dataclass_fields
from typing import Callable, Optional

from agents.backend import AgentBackend, AgentResponse
from agents.live_thinking import clear_live_thinking, update_live_thinking
from agents.progress_log import emit
from agents.run_control import check_stop, sleep_unless_stopped

# The tools whose whole effect is to record a decision on the caller's
# outcome object, ending the conversation turn: the Planner's three
# (agents/planner.py's PLANNING_SIGNAL_TOOLS / REVIEW_SIGNAL_TOOLS) and the
# Concierge's two (agents/concierge.py). Their callers pass `stop_when`
# rather than `terminal_tools` (a refused call must let the model carry
# on), so a replay can't learn from the call itself which tools those are:
# this list is that knowledge. A tool belongs here only if its executor
# touches nothing outside the outcome object.
DECISION_SIGNAL_TOOLS = frozenset({
    "finalize_plan", "abandon_session", "submit_review_decision",
    "start_work_on_question", "finish_session",
})


class CassetteExhausted(RuntimeError):
    """
    Replay asked for another response but the cassette has none left.

    Almost always means the code now makes MORE model calls than the run that
    was recorded — e.g. an extra Author round was added, or a loop that used
    to stop now continues. Re-record, or fix the code that added the call.
    """


class CassetteMismatch(RuntimeError):
    """
    The next recorded response belongs to a different agent than the one now
    asking for it (e.g. the code called the Retriever where the recording called
    Author next). A strong sign the orchestration's call ORDER changed since
    the recording — which is exactly the kind of regression replay exists to
    catch. Off by default only via ReplayBackend(check_agent_label=False).
    """


def _request_fingerprint(
    system_prompt: str,
    system_prompt_tail: Optional[str],
    user_message: str,
    conversation_history: Optional[list],
) -> str:
    """
    A short, stable hash of everything that determines a model's reply: the
    system prompt (both blocks), this turn's message, and the prior turns.

    Stored alongside each recorded response purely as a DEBUGGING/AUDIT aid —
    it lets you tell, later, whether the request that would be made now still
    matches the one that produced a recorded response (a changed fingerprint
    means a prompt or history change, i.e. the recording is stale for that
    call). Replay does NOT check it by default, on purpose: a stale
    fingerprint after a prompt edit is expected, not a failure — see this
    module's docstring on the regression-vs-discovery boundary. Opt in with
    ReplayBackend(check_request=True) when you specifically want to be warned
    that a recording has gone stale.
    """
    hasher = hashlib.sha256()

    def feed(text: str) -> None:
        hasher.update(text.encode("utf-8"))
        hasher.update(b"\x00")  # separator, so "ab"+"c" can't collide with "a"+"bc"

    feed(system_prompt or "")
    feed(system_prompt_tail or "")
    feed(user_message or "")
    for turn in conversation_history or []:
        feed(turn.get("role", ""))
        content = turn.get("content", "")
        # A conversation turn's content is usually a plain string, but the
        # tool-use round-trips can make it a list of blocks — json.dumps
        # (sorted) gives a stable text form for either without this function
        # needing to know the difference.
        feed(content if isinstance(content, str) else json.dumps(content, sort_keys=True))

    return hasher.hexdigest()[:16]


def _response_from_dict(data: dict) -> AgentResponse:
    """
    Rebuild an AgentResponse from its saved dict form.

    Only keys that are still real AgentResponse fields are passed through, so
    an OLD cassette stays loadable after the dataclass gains a field (the new
    field takes its default) or loses one (the stale key is dropped) — the
    recording format shouldn't break just because agents/backend.py evolved.
    A field that is genuinely required and genuinely missing still raises, as
    it should.
    """
    known = {f.name for f in dataclass_fields(AgentResponse)}
    return AgentResponse(**{key: value for key, value in data.items() if key in known})


class Cassette:
    """
    An ordered recording of the model responses from one sitting, shared by
    the several per-agent backends that sitting uses (see this module's
    docstring on why the order is global, not per-agent).

    The same object is used for both directions: RecordingBackend calls
    record() to append; ReplayBackend calls next_for_replay() to consume, in
    order. A cassette used for replay is created via Cassette.load().
    """

    def __init__(self, path: str, records: Optional[list] = None):
        self.path = path
        # The recorded calls, in global order. Each is a dict:
        #   {"call_index", "agent_label", "request_fingerprint",
        #    "user_message_preview", "response": {<AgentResponse fields>}}
        self.records = list(records) if records is not None else []
        # An entry may also carry "thinking": {"text": ..., "seconds": ...},
        # which a replay emits as the real backend's "thinking" record. A
        # hand-written cassette can set it; a recording does not capture it
        # yet, because AgentResponse has no field for the thinking text.
        # Where the next replay read will come from. Only meaningful when this
        # cassette is being replayed; recording never touches it.
        self._replay_cursor = 0

    @classmethod
    def load(cls, path: str) -> "Cassette":
        """Read a cassette written by a previous recording run, ready to replay."""
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return cls(path, records=data.get("records", []))

    def record(self, entry: dict) -> None:
        """
        Append one call and immediately write the whole cassette to disk.

        WHY WRITE EVERY CALL, not once at the end: a real sitting can crash
        mid-run — a model hitting max_tokens has genuinely crashed runs here
        before (see PROJECT_LOG.md). Flushing per call means the responses up
        to the crash are still captured and replayable, same append-as-you-go
        reasoning as this project's other logs. Sittings are tens of calls, so
        rewriting the (small) file each time costs nothing that matters.
        """
        self.records.append(entry)
        self._write()

    def next_for_replay(self, agent_label: str, check_agent_label: bool) -> dict:
        """Hand back the next recorded call, advancing the cursor. Raises if there is none, or if it's the wrong agent."""
        if self._replay_cursor >= len(self.records):
            raise CassetteExhausted(
                f"Replay wanted response #{self._replay_cursor} (for agent "
                f"'{agent_label}') but the cassette '{self.path}' holds only "
                f"{len(self.records)}. The code likely makes more model calls "
                f"than the recorded run did — re-record, or check what added a call."
            )
        entry = self.records[self._replay_cursor]
        self._replay_cursor += 1
        if check_agent_label and entry.get("agent_label") != agent_label:
            raise CassetteMismatch(
                f"Replay response #{entry.get('call_index')} was recorded for agent "
                f"'{entry.get('agent_label')}', but '{agent_label}' asked for it — "
                f"the call ORDER has changed since the recording. Re-record if that "
                f"change was intended, or pass check_agent_label=False to ignore order."
            )
        return entry

    def _write(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            # ensure_ascii=False keeps math notation (√, subscripts, em-dashes)
            # readable in the file, matching how this project treats its other
            # UTF-8 logs; indent=2 makes a cassette skimmable by eye.
            json.dump({"records": self.records}, f, indent=2, ensure_ascii=False)


class RecordingBackend(AgentBackend):
    """
    Wraps a REAL backend: makes the genuine (billed) model call, then saves the
    response to a shared Cassette before returning it untouched.

    Transparent by design — the pipeline gets back exactly the AgentResponse
    the real backend produced, so a recording run behaves identically to a
    normal run in every way except that a cassette is written on the side.
    """

    def __init__(self, delegate: AgentBackend, cassette: Cassette):
        self.delegate = delegate
        self.cassette = cassette

    def generate(
        self,
        system_prompt: str,
        user_message: str,
        tools: Optional[list] = None,
        tool_executor: Optional[Callable[[str, dict], str]] = None,
        max_tool_rounds: Optional[int] = None,
        agent_label: str = "agent",
        conversation_history: Optional[list] = None,
        system_prompt_tail: Optional[str] = None,
        strip_code_fence: bool = True,
        emit_event: str = "message",
        terminal_tools: Optional[set] = None,
        stop_when: Optional[Callable[[], bool]] = None,
    ) -> AgentResponse:
        response = self.delegate.generate(
            system_prompt=system_prompt,
            user_message=user_message,
            tools=tools,
            tool_executor=tool_executor,
            max_tool_rounds=max_tool_rounds,
            agent_label=agent_label,
            conversation_history=conversation_history,
            system_prompt_tail=system_prompt_tail,
            strip_code_fence=strip_code_fence,
            emit_event=emit_event,
            terminal_tools=terminal_tools,
            stop_when=stop_when,
        )
        self.cassette.record({
            "call_index": len(self.cassette.records),
            "agent_label": agent_label,
            "request_fingerprint": _request_fingerprint(
                system_prompt, system_prompt_tail, user_message, conversation_history,
            ),
            # A human-readable scrap of the actual task, so someone opening the
            # cassette can tell which call is which without decoding hashes.
            "user_message_preview": (user_message or "")[:120],
            # asdict gives a plain, JSON-serialisable dict of every field —
            # including tool_calls_detail and cache_ttl, which downstream code
            # and cost accounting read back off the replayed response.
            "response": asdict(response),
        })
        return response


class ReplayBackend(AgentBackend):
    """
    A backend that never calls a model: each generate() returns the next
    response recorded in the shared Cassette.

    WHICH TOOLS IT RUNS: only decision signals. A real generate() may call
    tool_executor several times internally (fetching reference docs, or, for
    Concierge, creating issues) before producing its final AgentResponse —
    and replay runs NONE of those: it returns the recorded final answer
    directly. That is the safe behaviour: replaying a sitting that once
    created real GitHub issues re-creates nothing, while the recorded
    response text (with the real issue numbers in it) still flows through
    the orchestration exactly as before. Anything the next agent needs from
    a lookup (e.g. which reference files were fetched, via
    agents/reference_cache.py) rides along on the recorded response's own
    tool_calls_detail, so it survives replay too.

    A decision, though, exists ONLY as a tool call: the Planner's
    finalize_plan or submit_review_decision, the Retriever's select_sheets.
    Their executors write the decision onto an outcome object the caller
    reads after the call, and skipping them would leave every replayed
    conversation undecided forever. So the recorded calls to these tools
    are run again, through the caller's own executor, in recorded order:
    - every tool the caller names in `terminal_tools` (the Retriever's
      select_sheets: the call IS the answer);
    - when the caller passes `stop_when` (the conversational agents, whose
      signal executors may refuse a call), the tools in DECISION_SIGNAL_TOOLS.
    Nothing else, ever: a read or a write tool stays a record of what
    happened, not something that happens again. A refused call is refused
    again exactly as it was live (it was recorded in its place in the
    sequence), so the outcome comes out the same.

    WHAT IT WRITES TO THE LOG: the same records the real backend writes —
    "thinking" (when the cassette entry carries thinking, with its
    `seconds`), one "tool_call" per recorded tool call, then the reply under
    the caller's emit_event — so a front end following the session's
    records shows a replayed call as it showed the real one. Never printed
    (console=False), so a replay stays silent unless `echo` is on.

    `pace_seconds` > 0 makes the replay watchable: the thinking appears bit
    by bit in the live-thinking slot (agents/live_thinking.py) and the call
    takes a moment, as a real one does, so a browser test sees the
    "thinking" and "working" states. 0 (the default) is instant, for tests.
    A Stop (agents/run_control.py) ends the wait, as on a real call.
    """

    def __init__(
        self,
        cassette: Cassette,
        check_agent_label: bool = True,
        check_request: bool = False,
        echo: bool = False,
        pace_seconds: float = 0.0,
    ):
        self.cassette = cassette
        self.check_agent_label = check_agent_label
        self.check_request = check_request
        # When True, print each replayed reply as "Name: <text>", so an
        # INTERACTIVE replay (e.g. run_planner_only.py --replay) looks like the
        # real thing on screen — the live AnthropicBackend streams its reply to
        # the terminal as it generates, and a silent replay would show the
        # user's prompts with no visible answers. Off by default, so
        # programmatic/test replay stays quiet. The text is already known here,
        # so it prints in one go rather than token by token.
        self.echo = echo
        self.pace_seconds = pace_seconds

    def generate(
        self,
        system_prompt: str,
        user_message: str,
        tools: Optional[list] = None,
        tool_executor: Optional[Callable[[str, dict], str]] = None,
        max_tool_rounds: Optional[int] = None,
        agent_label: str = "agent",
        conversation_history: Optional[list] = None,
        system_prompt_tail: Optional[str] = None,
        strip_code_fence: bool = True,
        emit_event: str = "message",
        terminal_tools: Optional[set] = None,
        stop_when: Optional[Callable[[], bool]] = None,
    ) -> AgentResponse:
        # strip_code_fence has no effect here: a replayed response's text was
        # already finalized at record time (RecordingBackend saves the real
        # backend's already-built AgentResponse verbatim).
        check_stop()  # the UI's Stop button: no new call once it's pressed, as on the real backend
        entry = self.cassette.next_for_replay(agent_label, self.check_agent_label)

        if self.check_request:
            # Opt-in staleness tripwire: warn loudly if the request that would
            # be sent NOW no longer matches the one that produced this recording
            # (a prompt or history change). Off by default — see
            # _request_fingerprint()'s docstring for why a mismatch here is
            # normal after an intentional prompt edit, not a bug.
            now = _request_fingerprint(system_prompt, system_prompt_tail, user_message, conversation_history)
            if now != entry.get("request_fingerprint"):
                raise CassetteMismatch(
                    f"Replay response #{entry.get('call_index')} (agent '{agent_label}') was "
                    f"recorded for a different request than the one being made now — the prompt "
                    f"or conversation history has changed since recording, so this cassette is "
                    f"stale for this call. Re-record, or drop check_request to replay anyway."
                )

        response = _response_from_dict(entry["response"])
        self._replay_thinking(agent_label, entry.get("thinking"))
        self._replay_tool_calls(response, agent_label, tool_executor, terminal_tools, stop_when)
        if self.pace_seconds > 0:
            sleep_unless_stopped(self.pace_seconds)
        # The reply, logged as the real backend logs it (agents/backend.py's
        # build_response): under the caller's event, empty text included.
        emit(agent_label, emit_event, response.text, console=False, hit_limit=response.hit_tool_round_limit)
        if self.echo:
            print(f"\n{(response.agent_label or 'agent').capitalize()}: {response.text}")
        return response

    def _replay_thinking(self, agent_label: str, thinking: Optional[dict]) -> None:
        """
        The entry's thinking, as the real backend shows it: in the live slot
        while it "streams" (only when paced), then cleared, then one durable
        "thinking" record carrying `seconds` (the "Thought for N s").
        """
        if not thinking or not str(thinking.get("text", "")).strip():
            return
        text = str(thinking["text"])
        if self.pace_seconds > 0:
            # A few words at a time, like the stream's thinking deltas; the
            # live slot throttles its own writes (agents/live_thinking.py).
            pieces = re.findall(r"\S+\s*", text)
            for end in range(4, len(pieces) + 4, 4):
                update_live_thinking(agent_label, "".join(pieces[:end]))
                sleep_unless_stopped(self.pace_seconds)
        clear_live_thinking()
        emit(agent_label, "thinking", text, console=False, seconds=thinking.get("seconds"))

    def _replay_tool_calls(
        self, response: AgentResponse, agent_label: str, tool_executor: Optional[Callable],
        terminal_tools: Optional[set], stop_when: Optional[Callable],
    ) -> None:
        """
        One "tool_call" record per recorded call, as the real backend logs
        them, and the decision signals among them run again through
        `tool_executor` (see the class docstring for which, and why only
        those).
        """
        replayed = set(terminal_tools or ())
        if stop_when is not None:
            replayed |= DECISION_SIGNAL_TOOLS
        for call in response.tool_calls_detail or []:
            name, tool_input = call.get("name", ""), call.get("input") or {}
            emit(agent_label, "tool_call", f"{name}({tool_input})", console=False,
                 tool_name=name, tool_input=tool_input)
            if name in replayed and tool_executor is not None:
                tool_executor(name, tool_input)
