"""
Agent backend interface.

WHY THIS FILE EXISTS:
Michele wants this whole project to stay as "model-agnostic" as possible —
meaning we should be able to swap which AI company/model powers our agents
(Claude, GPT, an open model, etc.) without rewriting every agent.

To make that possible, every agent in this project talks to an
"AgentBackend" — a general, simple shape ("give me a system prompt and a
message, give me back the model's reply, plus how much it used") — instead
of talking to Anthropic's API directly.

Right now there is only one real backend (AnthropicBackend, below). Because
every agent only ever calls the general AgentBackend shape, adding a second
backend later (for example, an OpenAIBackend) should only require adding one
new file like this one — not changing any agent code that uses it.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, Optional
import base64
import os
import random
import re
import sys
import time

from dotenv import load_dotenv
import anthropic
import httpx

from agents import model_registry
from agents.agent_notes import take_notes
from agents.agent_settings import live_settings, require_known_agent
from agents.live_thinking import clear_live_thinking, update_live_answer, update_live_thinking
from agents.progress_log import emit
from agents.run_control import RunStopped, check_stop, sleep_unless_stopped
from agents.session import current_session

# Windows' console defaults to an old encoding (cp1252) that can't display
# a lot of ordinary math notation Claude actually writes (subscripts like
# x_0, √, etc.) — printing one of these crashes the whole run with a
# UnicodeEncodeError, wasting an already-completed, already-billed API
# call (confirmed: this happened for real once, mid-run). Switching stdout
# to UTF-8 fixes this at the source rather than patching every print call.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _strip_markdown_code_fence(text: str) -> str:
    """
    Models often wrap code/XML output in a markdown fence
    (```xml ... ``` or ``` ... ```), even when told not to add any
    explanation. That's not "explanation" text, so an instruction alone
    isn't reliable — this extracts the fenced content if present, so
    callers always get clean content starting with the real first
    character.

    This used to only strip a fence sitting at the very start of the
    response. That missed a real case found while testing with Haiku:
    explanatory prose *before* the fence ("Now I understand the issue...
    ```xml <the actual answer> ```") — the whole response, prose and fence
    markers included, was left untouched, and got rejected as not-XML by
    the STACK API. Now it looks for a fenced block anywhere in the
    response and uses the LAST one, in case the model reasons in prose
    first and gives the real answer in a fence afterward. If there's no
    fence at all — true for most responses, including the Reviewer's plain
    VERDICT/FINDINGS text — it's returned untouched, since there's nothing
    to strip.
    """
    stripped = text.strip()
    fence_matches = re.findall(r"```(?:\w*)\s*\n(.*?)```", stripped, re.DOTALL)
    if fence_matches:
        return fence_matches[-1].strip()
    return stripped


def _finalize_response_text(text: str, strip_code_fence: bool) -> str:
    """
    The text that actually lands on AgentResponse.text — either passed
    through _strip_markdown_code_fence() (the default, unchanged behavior),
    or just whitespace-stripped, never touching an embedded fence.

    WHY THIS EXISTS, AND WHICH CALLS TURN IT OFF:
    _strip_markdown_code_fence() assumes the ENTIRE response is one answer,
    possibly preceded by throwaway prose, and keeps only the LAST fenced
    block it finds anywhere — discarding everything else. That's exactly
    right for a single-answer reply whose payload arrives fenced (the
    Author's XML era is where it comes from). It is WRONG everywhere else:
    for a multi-section structured document, where content both BEFORE and
    AFTER an embedded fence is real, load-bearing content rather than
    disposable prose — the Retriever's `SELECTED:` list
    (agents/retriever.py) passes strip_code_fence=False for that reason —
    and for CONVERSATIONAL turns, whose decisions travel as tool calls and
    whose text is chat a human reads: quoting a line of code in a fence
    mid-explanation must not delete the explanation. CONFIRMED LIVE
    (2026-09-02): a Planner review reply quoting a buggy Maxima line in a
    fence reached the user as just that line, twice — the question it was
    asking ("shall I reject with this fix?") was silently discarded, and
    the sitting stalled on an invisible question. concierge_turn
    (agents/concierge.py) and plan_turn (agents/planner.py) pass
    strip_code_fence=False since that day.

    CONFIRMED REAL, LIVE (2026-07-21, DeepSeek V4 Pro), on the since-retired
    Reviewer, which is why this parameter exists at all: it fenced only one
    JSON section of a five-section structured reply, and "keep only the last
    fence" silently discarded everything around it — verdict, findings and
    all. The orchestration layer read the resulting empty sections as
    "nothing to fix" and committed a draft with still-broken placeholder
    PRTs as if they had been approved. See PROJECT_LOG.md. The lesson
    outlived the agent: an embedded fence must never be allowed to destroy
    the structured response around it.
    """
    if strip_code_fence:
        return _strip_markdown_code_fence(text)
    return text.strip()


def _apply_cache_control_to_last_message(messages: list, cache_control: dict) -> None:
    """
    Mark the last message's last content block as a cache breakpoint, so a
    growing multi-turn `conversation_history` (see generate()'s own
    docstring) gets the same caching benefit _build_system_param() already
    gives the system prompt, instead of being resent as fresh, uncached
    input on every single turn.

    WHY THIS MATTERS: confirmed live, 2026-07-20 — a long chained Concierge
    session (30 calls, creating 18 issues) cost $1.30, and the per-call log
    showed why: only the system prompt was ever cached, so every turn's
    growing history was reprocessed from scratch — 505K fresh input tokens
    across the run against only 352K cache reads, with fresh input tokens
    climbing turn over turn (1K -> 73K) as the history grew. Anthropic's
    prefix-cache matching doesn't require every earlier breakpoint to be
    re-marked to get a hit — marking only the newest tail, each turn, is
    the standard "conversational caching" pattern and is enough for each
    turn to reuse everything cached by the turn before it.

    Mutates in place (`messages` is this call's own local list — see
    generate() — never the caller's `conversation_history`) rather than
    returning a new list, since every other message in the list is left
    untouched.
    """
    if not messages:
        return
    last = messages[-1]
    content = last["content"]
    if isinstance(content, str):
        last["content"] = [{"type": "text", "text": content, "cache_control": cache_control}]
    elif isinstance(content, list) and content:
        last_block = dict(content[-1])
        last_block["cache_control"] = cache_control
        last["content"] = content[:-1] + [last_block]


# The breakpoint a tool round puts on its newest message, so the NEXT round of
# the same call reads everything before it from cache (2026-10-01, cleanup
# review item C3). Always the 5-minute tier, whatever the session's cache
# setting: the next round is seconds away, and a 1-hour write costs 2x input
# where a 5-minute one costs 1.25x — at 2x, re-sending the tool results
# uncached was usually the CHEAPER option. Anthropic requires 1-hour
# breakpoints to come before 5-minute ones, which holds by construction:
# this one is always the last in the request.
_IN_TURN_CACHE_CONTROL = {"type": "ephemeral"}


def _remove_cache_control(message: dict) -> None:
    """Drop the breakpoint _apply_cache_control_to_last_message put on `message` (this call's own copy, never the caller's)."""
    content = message.get("content")
    if isinstance(content, list) and content and "cache_control" in content[-1]:
        last_block = dict(content[-1])
        del last_block["cache_control"]
        message["content"] = content[:-1] + [last_block]


def _move_in_turn_cache_marker(messages: list, previous_index: Optional[int]) -> int:
    """
    Put the in-turn breakpoint on the newest message (the tool results just
    appended), taking it off the one the previous round marked, and return
    its index for the next round. ONE moving breakpoint rather than one per
    round: Anthropic allows four per request, and the system prompt, its
    tail and the conversation's own marker can already hold three.

    WHY THIS EXISTS: the conversation marker is set once, before the tool
    loop, on the user's message. So each extra tool round re-sent every
    earlier tool result as fresh input — the Concierge worst of all, whose
    tool results can carry a whole question's XML (up to ~28k tokens).
    """
    if previous_index is not None:
        _remove_cache_control(messages[previous_index])
    _apply_cache_control_to_last_message(messages, dict(_IN_TURN_CACHE_CONTROL))
    return len(messages) - 1


def _build_system_param(system_prompt: str, system_prompt_tail: Optional[str], cache_control: dict) -> list:
    """
    Build the API's `system` parameter as a list of one or two independently
    cached blocks — pulled out as its own pure function (no API call
    involved) so this construction can be unit-tested directly, the same
    "separate the deterministic part from what only a live call can
    exercise" split this project already uses elsewhere (e.g.
    agents/question_assembler.py).

    A SECOND block, matching Anthropic's own per-block cache_control support
    (added 2026-07-19), is what lets two different roles share one large,
    expensive, byte-identical cached prefix (`system_prompt`) while each
    still appending a smaller, genuinely different tail (`system_prompt_tail`;
    no agent uses this today — the Author's prompt went back to one block
    when the Reviewer it shared a prefix with was retired, 2026-07-31 — but
    the capability is general and costs nothing to keep)
    — one role's real scope vs. another's
    scope, for instance — without the tail's difference ever invalidating
    the shared prefix's own cache entry, since the two blocks are cached
    independently. Omitting `system_prompt_tail` reproduces the exact
    single-block shape this always used to build.
    """
    system_param = [{
        "type": "text",
        "text": system_prompt,
        "cache_control": cache_control,
    }]
    if system_prompt_tail:
        system_param.append({
            "type": "text",
            "text": system_prompt_tail,
            "cache_control": cache_control,
        })
    return system_param


# Exceptions that mean "try again shortly," not "something is wrong with
# this request": a rate limit (429), the API reporting itself overloaded
# (529, folded by the SDK into the >=500 InternalServerError group), or a
# dropped connection. Anything else (a bad request, a refusal, hitting
# max_tokens) is a real problem this project should keep failing loudly on.
_ANTHROPIC_RETRYABLE_ERRORS = (
    anthropic.RateLimitError,
    anthropic.APIConnectionError,
    anthropic.InternalServerError,
    httpx.TransportError,
)


class EmptyFinalReplyError(ValueError):
    """
    The API returned a syntactically valid final reply that contains no
    usable text at all — for Anthropic, stop_reason "end_turn" with no text
    block in the content; for the OpenAI-compatible backend, finish_reason
    "stop" with an empty message. Confirmed live 2026-08-13: three identical
    Retriever crashes in one sitting, each killing a whole build session
    (see PROJECT_LOG.md).

    Why its own class, not a bare ValueError: this failure happens AFTER the
    call was billed — the HTTP request succeeded and tokens were charged —
    but it used to escape as a plain exception carrying nothing, so the
    exact calls that trigger crashes were the ones whose cost no log ever
    recorded. This class carries what was billed (`billed_usage`, plus the
    model/ttl needed to price it), so agents/backend_router.py can journal
    the real cost before the crash boundary sees the error. Subclasses
    ValueError so any existing `except ValueError` handling keeps working.

    Both backends raise it only after their own one free re-ask (see each
    generate()'s empty-final retry) has also come back empty, so by the time
    a caller sees this, `billed_usage` covers every attempt this call made.

    The Retriever case that motivated all of this turned out not to be a
    blip at all (2026-08-24: a fourth identical crash, with the re-ask coming
    back empty too, one second later). Its whole output is the select_sheets
    tool call, and the loop was sending the tool result back and asking it
    to say something more. That agent now declares select_sheets a terminal
    tool (see generate()'s `terminal_tools`), so the closing reply is never
    requested — this error remains for the conversational agents, where an
    empty reply really is a failure.
    """

    def __init__(self, message: str, *, agent_label: str = "", model: str = "",
                 usage: Optional[dict] = None, cache_ttl: Optional[str] = None):
        super().__init__(message)
        self.agent_label = agent_label
        self.billed_model = model
        self.billed_usage = dict(usage or {})
        self.billed_cache_ttl = cache_ttl


class ResponseCutOffError(RuntimeError):
    """
    The model hit the max_tokens ceiling mid-answer — the reply is truncated
    and must not be used (saving it would mean a broken, half-written XML
    file), so the backends fail loudly instead.

    Why its own class, not the bare RuntimeError it used to be: same story as
    EmptyFinalReplyError above, replayed on a different failure (confirmed
    live 2026-09-01 — the Author burned five minutes and a full 32K-token
    output budget on a six-scenario Venn question, crashed, and NO cost
    record existed anywhere, because a bare RuntimeError carries no usage for
    agents/backend_router.py to journal). This class carries the same
    billed_* attributes journal_failed_call() reads, so the exact calls that
    crash — the most expensive ones — stop being the only calls that are
    invisible in every cost record. Subclasses RuntimeError so the existing
    `except RuntimeError` sites and the crash boundary keep behaving as
    before.

    Both backends raise it (Anthropic's stop_reason "max_tokens", the
    OpenAI-compatible finish_reason "length") so neither provider is better
    protected than the other — the asymmetry this project's model-agnostic
    goal forbids.
    """
    def __init__(self, message: str, *, agent_label: str = "", model: str = "",
                 usage: Optional[dict] = None, cache_ttl: Optional[str] = None):
        super().__init__(message)
        self.agent_label = agent_label
        self.billed_model = model
        self.billed_usage = dict(usage or {})
        self.billed_cache_ttl = cache_ttl


class ModelDeclined(ResponseCutOffError):
    """
    The provider's safety checks stopped the reply (Anthropic's stop_reason "refusal"), which can happen by mistake: a
    harmless request to factorise a number was declined on 2026-12-30. Billed like any reply, so journalled like the
    errors above; agents/run_status.py says it in words a person can act on.
    """


# A connection dropped while a reply is streaming in surfaces as httpx's own
# error, not the SDK's APIConnectionError (live 2026-10-09: four of six
# parallel runs crashed on "WinError 10054"). Both SDKs sit on httpx, so both
# backends retry it; the retry restarts that one API call from scratch.
#
# The default retry schedule retry_with_backoff() below uses when a caller
# doesn't override it. Named rather than inlined so a test (or a future call
# site) can reason about the same numbers this module actually runs with.
DEFAULT_MAX_RETRY_ATTEMPTS = 6
DEFAULT_BASE_DELAY_SECONDS = 2.0
DEFAULT_MAX_DELAY_SECONDS = 60.0


def backoff_delay_seconds(
    attempt: int,
    base_delay_seconds: float = DEFAULT_BASE_DELAY_SECONDS,
    max_delay_seconds: float = DEFAULT_MAX_DELAY_SECONDS,
) -> float:
    """
    The pre-jitter delay before retry attempt `attempt` (1-indexed) —
    doubling each time, capped at max_delay_seconds. Pulled out as its own
    pure function (no sleep, no randomness) so the schedule itself is
    directly unit-testable, the same "separate the deterministic part from
    what only a live call can exercise" split this file already uses for
    _build_system_param above.
    """
    return min(max_delay_seconds, base_delay_seconds * (2 ** (attempt - 1)))


def retry_with_backoff(
    attempt_call: Callable[[], object],
    retryable_errors: tuple,
    agent_label: str,
    max_attempts: int = DEFAULT_MAX_RETRY_ATTEMPTS,
    base_delay_seconds: float = DEFAULT_BASE_DELAY_SECONDS,
    max_delay_seconds: float = DEFAULT_MAX_DELAY_SECONDS,
):
    """
    Call attempt_call() up to max_attempts times, retrying with exponential
    backoff (plus jitter) whenever it raises one of `retryable_errors`. Any
    other exception — or a retryable one on the LAST attempt — is raised
    exactly as it came, so this never turns a real failure into a silent
    retry-until-timeout.

    WHY THIS EXISTS: confirmed 2026-07-23 (see PROJECT_LOG.md) — neither
    AnthropicBackend nor OpenAICompatibleBackend wrapped its real API call
    in anything beyond the provider SDK's own small default retry budget.
    That's fine for one person's one run, but several live tests running in
    parallel all share the ONE Anthropic (or DeepSeek) account's rate
    limit — a burst of simultaneous calls can exhaust that default budget on
    an ordinary, transient 429/529, which would otherwise crash whichever
    live test hit it first instead of just slowing it down.

    SHARED BY BOTH BACKENDS, NOT COPIED PER BACKEND: Claude calls getting
    retried while DeepSeek calls don't would quietly make one provider more
    reliable than the other — exactly the asymmetry this project's
    model-agnostic goal (see this file's own module docstring) exists to
    avoid. Each backend passes its own provider's exception classes as
    `retryable_errors`; this loop doesn't need to know which provider it's
    protecting.

    JITTERED (a random extra 0-25% added to each delay) so that several
    parallel live tests hitting the same rate limit at the same moment don't
    all retry in lockstep and collide again on their next attempt together.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            return attempt_call()
        except retryable_errors as e:
            if attempt == max_attempts:
                raise
            delay = backoff_delay_seconds(attempt, base_delay_seconds, max_delay_seconds)
            delay += random.uniform(0, delay * 0.25)
            emit(
                agent_label, "retry",
                f"Transient error ({e.__class__.__name__}) — retrying in {delay:.1f}s "
                f"(attempt {attempt}/{max_attempts}).",
            )
            # A wait of up to a minute that the UI's Stop button cuts short (agents/run_control.py).
            sleep_unless_stopped(delay)


@dataclass
class AgentResponse:
    """
    Everything we care about from one call to a model: not just the text it
    wrote, but how much it cost, so every experiment can be tracked.

    If the agent used a tool one or more times to look something up before
    giving its final answer, every token count here is the SUM across every
    round-trip that happened inside this one call — not just the last one.

    cache_creation_input_tokens and cache_read_input_tokens are broken out
    separately from input_tokens because they're priced differently (see
    agents/pricing.py) — lumping them into input_tokens would understate
    cost for cache writes and overstate it for cache reads.

    cache_ttl records which cache freshness this call actually ran with
    ("5m" or "1h" — see agents/agent_settings.py's CACHE_TTLS) — needed
    because a cache WRITE is priced differently per TTL (see
    agents/pricing.py's CACHE_WRITE_MULTIPLIER_BY_TTL), and Michele can
    switch this mid-session, so a cost report summing many calls must know
    which TTL priced which one — same reasoning as this dataclass's own
    `model` field, just for the cache dial instead of the model dial.
    """
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    # Real wall-clock seconds this ONE generate() call took, start to finish
    # — every internal tool-round round-trip included, since those are each
    # a separate real request too (see this file's own tool-round loop).
    # Added 2026-07-22 (see PROJECT_LOG.md): before this, the only timing
    # anywhere in the project was one total for a whole sitting
    # (agents/pipeline_runner.py's run_and_report), so every claim about
    # which agent/call was "slow" was inferred from token counts, never
    # actually measured. Set by RoutingBackend.generate() (agents/
    # backend_router.py), the one place every real call passes through
    # regardless of provider, so neither concrete backend needs its own
    # copy of the timing logic. 0.0 for a ReplayBackend response (see
    # agents/replay_backend.py) — replay makes no real call, so there is
    # nothing to time; a recorded response's ORIGINAL duration_seconds
    # (from when it was really called) rides along in the cassette instead.
    duration_seconds: float = 0.0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_ttl: str = "5m"
    # How many of cache_creation_input_tokens were written at the 5-minute
    # tier even though cache_ttl says "1h" — the in-turn breakpoint always
    # is (see _IN_TURN_CACHE_CONTROL above). agents/pricing.py's
    # response_cost_usd prices the two parts separately. 0 for every
    # provider without Anthropic-style breakpoints.
    cache_creation_5m_input_tokens: int = 0
    # What the provider says it charged for the whole call, in dollars, when it says so (OpenRouter's usage.cost):
    # agents/pricing.py takes it in place of its own estimate. None when any round of the call didn't say.
    charged_usd: Optional[float] = None
    # Every reference file the agent asked for along the way, in order,
    # e.g. ["stack-docs/Authoring/Answer_Tests/Cases/AlgEquiv.md"].
    # Empty if it never used the tool.
    tool_calls: Optional[list] = None
    # Same tool calls, structured rather than formatted for display:
    # [{"name": "read_reference_file", "input": {"path": "..."}}, ...].
    # Deliberately generic — this file has no idea what any particular tool
    # means, so it just records name+input for whatever was called. A
    # caller that DOES know a tool's shape (e.g. agents/author.py, which
    # defines read_reference_file) can pull structured data back out of
    # this, e.g. to feed already-fetched files forward to the next agent
    # call without a redundant re-fetch (see agents/reference_cache.py).
    tool_calls_detail: Optional[list] = None
    # True if the agent still wanted to look something up when it ran out
    # of allowed rounds, and had to give its best answer without it. Worth
    # checking when this is True — the output may be less complete/accurate
    # than a normal run.
    hit_tool_round_limit: bool = False
    # Author-specific: set by agents/author.py after splitting a
    # "DEVIATIONS:" section out of the raw response text (only present when
    # working from a Planner plan and Author had to deviate from part of
    # it). Empty for every other agent and for a plain topic with no plan.
    deviations: str = ""
    # Who made this call ("concierge", "planner", "retriever", "author") —
    # the same string passed as generate()'s own agent_label argument,
    # carried onto the response itself so a caller collecting many
    # responses across a whole session (see agents/planned_authoring.py)
    # can still tell them apart later, e.g. for per-agent cost logging
    # (agents/pipeline_usage_log.py) without having to separately track
    # which list each response came from.
    agent_label: str = ""
    # The notes this call read (agents/agent_notes.py), as the agent read
    # them, "" for none: a conversation keeps them in its history with the
    # turn's message (agents/planning_session.py), so they are read once and
    # stay in place (session 5, 2026-10-22).
    notes_read: str = ""


def stopped_usage(usage_so_far: dict, partial: dict) -> dict:
    """
    What a call cut short by Stop was billed for (log 2026-10-22, session 5):
    the rounds it finished, plus the round it was in. That round's input is
    what the provider reported when it began (Anthropic's message_start), or
    an estimate from the request's length; its output is estimated from what
    had streamed in, about four characters a token: a lower bound, since a
    model's hidden thinking is billed too.
    """
    usage = {key: int(value or 0) for key, value in usage_so_far.items()}
    for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
        usage[key] = usage.get(key, 0) + int(partial.get(key) or 0)
    usage["output_tokens"] = usage.get("output_tokens", 0) + int(partial.get("output_chars") or 0) // 4
    return usage


def mark_stopped(stop: BaseException, agent_label: str, model: str, usage: dict, cache_ttl: str) -> None:
    """
    Put what the stopped call was billed for on the RunStopped itself, in the
    billed_* attributes agents/pipeline_usage_log.py's journal_failed_call
    reads, so agents/backend_router.py journals it: one row, its agent named
    "<agent> (stopped)". Nothing when nothing was billed (a Stop before the
    first request).
    """
    if not any(usage.get(key) for key in ("input_tokens", "output_tokens", "cache_creation_input_tokens",
                                          "cache_read_input_tokens")):
        return
    stop.agent_label = f"{agent_label} (stopped)"
    stop.billed_model = model
    stop.billed_usage = usage
    stop.billed_cache_ttl = cache_ttl


@dataclass(frozen=True)
class ImageInput:
    """
    Or, to a Claude model only (reads_pdf below), some pages of a PDF.

    One image sent with a user message: its bytes and its media type
    ("image/png" or "image/jpeg", the two every image-reading model in
    agents/model_registry.py takes). Only the image reader sends these
    (agents/attachments.py, plan decision 41): the agents themselves are
    text-only. Each backend turns it into its own provider's content block.
    """
    data: bytes
    media_type: str


class AgentBackend(ABC):
    """
    The general shape every model backend must follow.

    Any backend (Claude, GPT, an open model...) must be able to do this one
    thing: given a system prompt (the agent's role/instructions) and a user
    message (the actual task), return an AgentResponse — the model's text
    reply plus its token usage.

    A backend may optionally support tools: giving the model a list of
    actions it can request (`tools`), and a function that actually performs
    a requested action and returns its result as text (`tool_executor`).
    This file only handles the back-and-forth of asking for and returning
    tool results — it has no idea what any particular tool actually does.
    """

    @abstractmethod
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
        images: Optional[list] = None,
    ) -> AgentResponse:
        """
        Send a prompt to the model and return its reply and usage.

        strip_code_fence controls whether the response text is passed
        through _finalize_response_text() (see agents/backend.py) — True
        (the default) keeps only the LAST markdown-fenced block found
        anywhere in the response, which is correct for a normal
        single-answer reply. Pass False for a response that is itself a
        multi-section structured document where an embedded fence
        (e.g. a JSON snippet inside a larger VERDICT:/SELF_FIXED:/...
        block) must not swallow the content around it — see
        agents/retriever.py's select_references().

        max_tool_rounds caps how many times the agent can call a tool before
        giving a final answer (each backend picks its own sensible default
        when this is None). If the cap is reached, a backend should give the
        model one last chance to answer without any tool available (flagging
        that this happened via hit_tool_round_limit) rather than silently
        stopping or looping forever.

        agent_label identifies who is making this call ("author",
        "retriever") purely for live progress events (see
        agents/progress_log.py) — it has no effect on the model call itself.

        conversation_history, if given, is a list of prior
        {"role": "user"|"assistant", "content": str} turns prepended before
        user_message — used for a genuine multi-turn conversation (see
        agents/planner.py, agents/planning_session.py), as opposed to the
        internal tool-use round-trips this method already handles on its
        own for a single call. The caller owns and grows this list across
        calls; this method never mutates it.

        system_prompt_tail, if given, is appended as its OWN separately
        cached block after system_prompt (see AnthropicBackend.generate()'s
        two-block construction, added 2026-07-19) — for a caller that wants
        a large shared prefix cached identically across two different roles
        while still appending a smaller, role-specific
        tail that differs between them. Omitting it is exactly the previous
        single-block behavior, unchanged.

        emit_event, default "message", is the event tag this call's final
        reply is logged under (see agents/progress_log.py's emit() and
        ui/chat_panel.py's _render_transcript). Every ordinary chat turn wants the
        default — event=="message" is what makes ui/app.py show it as a
        real chat bubble. Pass something else for a one-shot, non-
        conversational call whose text is meant for a git commit or a log,
        not the user's chat transcript — see agents/planner.py's
        describe_final_question(), added 2026-07-24 after a live session
        showed its "final description" write (a full GOAL/DESCRIPTION/...
        block, same shape as a real plan) rendering as a second, redundant
        plan message right after the user had already said "done, merge".
        The reply is still fully recorded in progress_log.jsonl either
        way — this only changes how the UI renders that one record.

        terminal_tools, if given, names the tools whose call COMPLETES this
        generate() — the agent's whole output is the tool call itself (a
        decision, a selection), not a text reply written afterwards. When
        the model calls one, the backend runs tool_executor as usual (so
        the caller's executor still records the outcome) and returns right
        there, with whatever text accompanied the call (often none) as the
        response text — it does NOT send the tool result back and ask the
        model for a closing reply. Added 2026-08-24 for
        agents/retriever.py's select_sheets: asking a tool-only agent to
        say something after its decision was recorded gave it nothing to
        say, and a model that (reasonably) answered with an empty message
        crashed the whole build session four times over two sittings — see
        EmptyFinalReplyError. Conversational agents whose signal tools are
        followed by a real reply to the user (Planner's "plan locked in,
        build underway") leave this unset.

        stop_when, if given, is the CONDITIONAL version of terminal_tools
        (2026-10-01, cleanup review item C5): checked after each round's
        tools have run, and when it returns True the call ends exactly as a
        terminal tool would — no closing reply requested. For the
        conversational agents' decision tools (the Planner's finalize_plan
        and submit_review_decision, the Concierge's start_work_on_question
        and finish_session), whose executor can REFUSE a call (an APPROVE
        missing a qtest verdict, a bank that doesn't exist): a refused call
        records nothing, stop_when stays False, and the model sees the
        refusal and carries on, which terminal_tools cannot express. The
        caller passes its outcome's own check, e.g. PlannerTurnOutcome.
        decided. The closing sentence this skips cost a whole extra request
        per decision — the Concierge's "A presto." took 21 s on 1 Oct.

        images, if given, is a list of ImageInput sent with user_message, in
        this one turn only. Only the image reader passes it (plan decision
        41, 2026-10-12: an attached image becomes text once, and every agent
        stays text-only); the caller checks the model reads images
        (agents/backend_router.py refuses one that doesn't).
        """
        raise NotImplementedError


PDF = "application/pdf"


def reads_pdf(agent: str) -> bool:
    """Whether this agent's model takes a PDF's pages as they are: Claude's do, called through the app itself."""
    from agents import client_models
    from agents.agent_settings import live_settings
    return (client_models.current_hub() is None
            and model_registry.provider(live_settings().get(agent).model) == model_registry.ANTHROPIC)


def _anthropic_user_content(user_message: str, images: Optional[list]):
    """
    This turn's user content: the plain text, or, with images, Anthropic's
    image blocks (base64) followed by the text, the order Anthropic's docs
    recommend (images before the question about them).
    """
    if not images:
        return user_message
    # A few pages of a PDF (agents/document_run.py) go as they are: the model sees formulas and scans, not only their text.
    blocks = [
        {"type": "document" if image.media_type == PDF else "image", "source": {"type": "base64", "media_type": image.media_type,
                                     "data": base64.b64encode(image.data).decode("ascii")}}
        for image in images
    ]
    return blocks + [{"type": "text", "text": user_message}]


def _takes_thinking_and_effort(model: str) -> bool:
    """
    Whether a call to this Claude model may carry adaptive thinking and an
    effort level. The registry decides: a model with effort levels takes both
    (Haiku 5.5 does), one without takes neither (Haiku 4.5 sends a 400). An
    id the registry doesn't know, such as the dated claude-haiku-4-5-20251001,
    falls back to the old name check.
    """
    if model in model_registry.known_ids():
        return bool(model_registry.effort_levels(model))
    return "haiku" not in model.lower()


# What the model reads when the round limit stops its tools. The old words, "the limit
# for additional reference lookups", dated from when tools were lookups; a Planner whose
# decision was declined with them wrote that it had approved (live batch test, 2026-10-22).
DECLINED_AT_LIMIT = (
    "You have used every tool round this turn allows, so this tool call was not run. "
    "Do not request another tool call — it will be ignored. Give your best, complete "
    "final answer now, using only the information you already have."
)
# For a call that ends on a decision (stop_when: the Planner's submit_review_decision,
# the Concierge's finish_session, a student's report), its last round's tools RUN: a
# decision declined as a lookup is lost (finding 1 of the live batch test, 2026-10-22:
# the Planner's approval refused at its limit of 3). If that round decided nothing,
# this follows the results, and the model answers once more with tools off.
LAST_ROUND_NOTE = (
    "That was the last tool round this turn allows. Do not request another tool call. "
    "If a decision you sent was refused, say so plainly: it was not recorded."
)


class AnthropicBackend(AgentBackend):
    """
    Calls Claude directly through Anthropic's API (not the Claude Code CLI —
    see PROJECT_LOG.md for why: the direct API has far lower token overhead
    per call, and it's the natural path toward staying model-agnostic).
    """

    # Safety cap: stop asking for more tool calls after this many rounds,
    # so a confused agent can't loop forever and rack up cost. Can be
    # overridden per-call via generate()'s max_tool_rounds argument — e.g.
    # to grant a specific run more rounds after being told why it needs
    # them, without loosening the default for every future run.
    MAX_TOOL_ROUNDS = 3

    # Used only by a backend built with no agent_name and no explicit
    # model/effort — i.e. "just give me something sensible". This is NOT
    # where the pipeline's models are set: every real entry point names an
    # agent instead, so changing these two lines would not change what a
    # run does. agents/agent_settings.py is that place.
    FALLBACK_MODEL = "claude-sonnet-5"
    FALLBACK_EFFORT = "medium"

    def __init__(
        self,
        agent_name: Optional[str] = None,
        model: Optional[str] = None,
        effort: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        """
        agent_name ("author", "retriever", "planner", "concierge") is the
        normal way to build one of these: the backend then looks its model
        and effort up by name, fresh at the start of every turn, so a
        change made mid-run (a UI slider, the terminal's /effort command)
        reaches it without anything being rebuilt. See
        agents/agent_settings.py.

        model/effort pin a value explicitly and ignore the live settings —
        for a one-off experiment that shouldn't be at the mercy of a
        slider, e.g. AnthropicBackend(agent_name="planner",
        model="claude-haiku-4-5") to try a cheaper Planner while still
        following whatever effort the run is using. An explicitly passed
        argument always wins over the live setting.

        api_key says whose account this backend's calls are billed to. It is
        resolved in three steps, first answer wins: this argument, then the
        current session's key (agents/session.py), then — when both are None,
        which is every terminal run — whatever ANTHROPIC_API_KEY the
        environment or .env provides, exactly as before.

        WHY THIS ARGUMENT EXISTS AT ALL WHEN .env ALREADY WORKS: .env is one
        key per *process*. That is right for one person on their own machine,
        and impossible for a web service where each user brings their own key
        — two users' keys cannot both be "the" environment variable of one
        running process. Passing the key in is what makes per-user billing
        possible later; it changes nothing today.
        """
        # Load ANTHROPIC_API_KEY from the .env file in the project root, so
        # the real key never has to be typed into code or committed to git.
        # Still done unconditionally: it is what fills in the None case
        # below, and it is the only path any current entry point uses.
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        load_dotenv(os.path.join(project_root, ".env"))

        resolved_key = api_key if api_key is not None else current_session().api_key
        # Passing api_key=None is exactly the same as passing nothing at all:
        # the Anthropic client falls back to reading ANTHROPIC_API_KEY from
        # the environment itself. So the no-session, no-argument case behaves
        # precisely as it did before this argument existed.
        self.client = anthropic.Anthropic(api_key=resolved_key)
        if agent_name is not None:
            require_known_agent(agent_name)  # fail now, not on the first billed call
        self.agent_name = agent_name
        self.pinned_model = model
        self.pinned_effort = effort

    def _resolve_for_turn(self) -> tuple:
        """
        The model and effort to use for ONE turn, decided at the moment that
        turn starts.

        WHY THIS IS A METHOD CALLED PER TURN, NOT TWO ATTRIBUTES SET ONCE:
        these used to be fixed in __init__, which meant the only way to
        change an agent's effort was to build a new backend — impossible
        once a run is underway, since the pipeline was handed its four
        backends before it started. Reading them here instead is what lets
        Michele move a slider (or type /effort) mid-run and have it take
        effect.

        WHY THE CALLER SNAPSHOTS THIS INSTEAD OF RE-READING IT:
        generate() calls this once and holds the result for the whole turn,
        deliberately. A single turn can make several API calls of its own
        (each reference lookup is another round — see the loop at the bottom
        of generate()), and those rounds are one continuous piece of
        reasoning: letting a slider move change the effort *between* them
        would produce a turn that thought hard about the question and then
        skimmed the reference it just fetched. So a change mid-turn is
        picked up by the agent's NEXT turn, and never by the one already
        running — which is exactly the behaviour Michele asked for.

        The settings it reads belong to the session this turn is running in
        (agents/agent_settings.py's live_settings), so one user's slider
        moves only their own agents.
        """
        if self.agent_name is None:
            return (
                self.pinned_model or self.FALLBACK_MODEL,
                self.pinned_effort or self.FALLBACK_EFFORT,
            )
        live = live_settings().get(self.agent_name)
        return (self.pinned_model or live.model, self.pinned_effort or live.effort)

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
        images: Optional[list] = None,
    ) -> AgentResponse:
        if max_tool_rounds is None:
            max_tool_rounds = self.MAX_TOOL_ROUNDS

        # Tool names that end the call outright — executed, then returned
        # from without asking the model for a closing reply; see the
        # abstract generate() docstring. Normalised once here; None means
        # "no such tool", which is every caller except the Retriever today.
        # `stop_when` is the conditional sibling (same docstring).
        terminal = frozenset(terminal_tools or ())

        # THE snapshot for this turn — read once, here, and used by every
        # API call this turn makes (including each reference-lookup round).
        # See _resolve_for_turn()'s docstring for why it's read at the top
        # of a turn rather than per call.
        model, effort = self._resolve_for_turn()

        # Same "snapshot once per turn" reasoning as model/effort above, but
        # this dial isn't per-agent (see agents/agent_settings.py's
        # set_cache_ttl) — every agent shares one session-wide cache
        # freshness setting, so there's no agent_name-based resolution to do.
        cache_ttl = live_settings().cache_ttl()

        # Wrapping the system prompt this way (instead of a plain string)
        # lets Anthropic cache it — cheap to reuse across many calls, as
        # long as the text doesn't change. Very short system prompts just
        # silently don't get cached; no harm either way. Only the 1-hour
        # option needs an explicit "ttl" — omitting it is the API's own
        # 5-minute default, and sending "ttl": "5m" explicitly is equally
        # valid but this keeps the common case's payload identical to what
        # it always was.
        cache_control = {"type": "ephemeral"}
        if cache_ttl == "1h":
            cache_control["ttl"] = "1h"
        system_param = _build_system_param(system_prompt, system_prompt_tail, cache_control)

        # Prior turns of a real multi-turn conversation (see
        # agents/planning_session.py) come first, if given; this call's own
        # internal tool-use round-trips (below) are appended after and are
        # never persisted back into conversation_history by this method —
        # the caller decides what, if anything, to carry into the next turn.
        messages = list(conversation_history) if conversation_history else []
        # The person's notes for this agent, if any, at the end of its message
        # (agents/agent_notes.py): the start of a call is one of its steps. A
        # conversation keeps the notes it read in its history, so it isn't given
        # them again (repeat_read); every note read goes on the response.
        notes_read = []
        start_notes = take_notes(agent_label, start_of_call=True, repeat_read=conversation_history is None)
        if start_notes:
            user_message = f"{user_message}\n\n{start_notes}"
            notes_read.append(start_notes)
        messages.append({"role": "user", "content": _anthropic_user_content(user_message, images)})
        # Cache everything up through this turn's message, so the NEXT
        # turn's (larger) history can read most of itself from cache
        # instead of paying full price again — see
        # _apply_cache_control_to_last_message()'s docstring.
        #
        # ONLY FOR A CONVERSATION (2026-10-01, cleanup review item C3): a
        # caller passing a history — even an empty one, on a conversation's
        # first turn — will send this message again next turn. A one-shot
        # call (conversation_history=None: the Author, the Retriever) never
        # will, so marking its message just paid the write premium (2x input
        # at the 1-hour setting) on ~10-20k tokens per Author call for a
        # read that never came. A one-shot call that does go round a tool
        # loop still caches for its own later rounds — see
        # _move_in_turn_cache_marker below.
        if conversation_history is not None:
            _apply_cache_control_to_last_message(messages, cache_control)
        in_turn_marker_index = None

        # Running totals, added to by _call_model() below — using a plain
        # dict (instead of separate variables) so the nested function can
        # update them without needing a `nonlocal` line per field.
        usage_so_far = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
            # The part of the writes above made at the 5-minute tier — the
            # in-turn breakpoint always is (see _IN_TURN_CACHE_CONTROL), so a
            # call at the 1-hour setting can write at both prices and
            # agents/pricing.py needs the split to price it honestly.
            "cache_creation_5m_input_tokens": 0,
        }
        tool_calls_made = []
        tool_calls_detail_made = []
        # The round in flight, for a Stop that cuts it short (stopped_usage):
        # the input the provider reported as it began, and what has streamed in.
        partial = {}

        # ANSI codes for visually distinguishing live-streamed thinking from
        # the actual answer — dim/greyed-out for thinking, normal for the
        # answer, so it's obvious at a glance which is which (not just by
        # reading the label). Most modern terminals (Windows Terminal,
        # PowerShell 7+) render these; a terminal that doesn't understand
        # them just shows nothing extra, since RESET always follows DIM.
        _DIM = "\033[2m"
        _RESET = "\033[0m"
        display_label = agent_label.capitalize()

        def call_model(allow_tools: bool):
            """
            Make one API call. Streams thinking and the final answer live,
            token-by-token, as the model actually generates them — Michele
            asked for this explicitly (previously nothing printed until the
            entire response was already complete, which gave no sense that
            anything was happening during a long call). Thinking is dimmed
            and separately labeled; the answer prints in the agent's own
            "Name: " style. Also adds usage to the running totals.

            A transient rate-limit/overload/connection error retries the
            whole attempt automatically (see retry_with_backoff below)
            instead of failing this call outright.
            """
            create_kwargs = {
                "model": model,
                # This model does some internal "thinking" before writing
                # its actual answer, and that thinking also counts against
                # max_tokens — so we give it a generous budget: enough room
                # to think AND to write a full, multi-part STACK question.
                # (16000 was too small for complex multi-case questions, and
                # 32000 was too small for a six-scenario Venn question with an
                # inline SVG diagram — both got cut off mid-answer; see
                # PROJECT_LOG.md. 64000 is the ceiling every model this
                # project offers accepts: Haiku 4.5 — the retriever — maxes
                # out at exactly 64K output, so going higher would 400 on it,
                # while Sonnet 5 would allow 128K. We already stream, which
                # is what the API requires at this size.)
                "max_tokens": 64000,
                "system": system_param,
                "messages": messages,
            }
            # "adaptive" thinking and output_config.effort are both newer
            # (Claude 4.6+) features — Haiku 4.5 rejects them outright with a
            # 400 error ("adaptive thinking is not supported on this model",
            # confirmed by an actual failed call). Only add them for models
            # whose registry entry has effort levels. Until 2026-10-19 this
            # checked for "haiku" in the name, which would have silently
            # dropped the effort of Haiku 5.5, which does take one.
            if _takes_thinking_and_effort(model):
                # The model always thinks before answering, whether we ask
                # for it or not — this just makes a readable summary of that
                # thinking visible, instead of invisible by default, so
                # Michele can see real progress while a run is in flight
                # rather than silence until the final XML appears. Doesn't
                # change what the model does or its cost, just what we see.
                create_kwargs["thinking"] = {"type": "adaptive", "display": "summarized"}
                # Lower effort = less thinking, terser output, lower cost,
                # at some quality cost — see agents/agent_settings.py for
                # what each agent runs at and why.
                create_kwargs["output_config"] = {"effort": effort}
            if tools:
                # The same tools on every round, the last one too: a thinking block is only valid in the conversation
                # it was written in, tools included, and Sonnet 5.6 answers a 400 when they change (a Planner's review
                # that used all its rounds, 2026-12-30). tool_choice is not part of what is compared.
                create_kwargs["tools"] = tools
                if not allow_tools:
                    create_kwargs["tool_choice"] = {"type": "none"}

            # Anthropic requires streaming for requests that could take
            # longer than 10 minutes at this max_tokens size. Iterating the
            # raw events (instead of only calling get_final_message() at the
            # end) is what actually lets us print thinking/text as it's
            # generated — get_final_message() still works afterward, since
            # the stream manager keeps assembling the full message as we go
            # whether or not we've also iterated its events ourselves.
            def attempt():
                current_block_type = None
                thinking_parts, answer_parts = [], []
                # When the thinking began and ended, for the "Thought for N s" a
                # front end shows once it folds (web app phase 1 step 3).
                thinking_began = thinking_ended = None

                check_stop()  # the UI's Stop button: no new call once it's pressed (agents/run_control.py)
                partial.clear()
                with self.client.messages.stream(**create_kwargs) as stream:
                    for event in stream:
                        # ...nor another piece of this one: leaving the `with`
                        # closes the stream, so the rest is never generated.
                        check_stop()
                        if event.type == "message_start":
                            started = getattr(getattr(event, "message", None), "usage", None)
                            if started is not None:
                                partial["input_tokens"] = getattr(started, "input_tokens", 0) or 0
                                partial["cache_creation_input_tokens"] = getattr(started, "cache_creation_input_tokens", 0) or 0
                                partial["cache_read_input_tokens"] = getattr(started, "cache_read_input_tokens", 0) or 0
                        elif event.type == "content_block_delta":
                            piece = (getattr(event.delta, "thinking", None) or getattr(event.delta, "text", None)
                                     or getattr(event.delta, "partial_json", None) or "")
                            if isinstance(piece, str):
                                partial["output_chars"] = partial.get("output_chars", 0) + len(piece)
                        if event.type == "content_block_start":
                            current_block_type = event.content_block.type
                            if current_block_type == "thinking":
                                print(f"\n{_DIM}[{display_label} thinking] ", end="", flush=True)
                            elif current_block_type == "text":
                                print(f"\n{display_label}: ", end="", flush=True)
                            # tool_use: no live print here — the outer loop already
                            # reports completed tool calls once the arguments are
                            # fully assembled (see the tool_call emit() below).
                        elif event.type == "content_block_delta":
                            if event.delta.type == "thinking_delta":
                                print(event.delta.thinking, end="", flush=True)
                                thinking_parts.append(event.delta.thinking)
                                if thinking_began is None:
                                    thinking_began = time.monotonic()
                                # The terminal just showed this token live; the
                                # UI can't see anything until the complete
                                # "thinking" record lands in the log below —
                                # minutes away on a long Author call. This
                                # (throttled internally) is what lets the UI
                                # show the same live view — see
                                # agents/live_thinking.py.
                                update_live_thinking(agent_label, "".join(thinking_parts))
                            elif event.delta.type == "text_delta":
                                print(event.delta.text, end="", flush=True)
                                answer_parts.append(event.delta.text)
                                update_live_answer("".join(answer_parts))
                        elif event.type == "content_block_stop":
                            if current_block_type == "thinking":
                                print(_RESET, end="", flush=True)
                                thinking_ended = time.monotonic()
                            if current_block_type in ("thinking", "text"):
                                print()
                            current_block_type = None

                    response = stream.get_final_message()

                usage_so_far["input_tokens"] += response.usage.input_tokens
                usage_so_far["output_tokens"] += response.usage.output_tokens
                usage_so_far["cache_creation_input_tokens"] += response.usage.cache_creation_input_tokens or 0
                usage_so_far["cache_read_input_tokens"] += response.usage.cache_read_input_tokens or 0
                cache_creation = getattr(response.usage, "cache_creation", None)
                usage_so_far["cache_creation_5m_input_tokens"] += (
                    getattr(cache_creation, "ephemeral_5m_input_tokens", 0) or 0
                ) if cache_creation is not None else 0
                partial.clear()  # in usage_so_far now

                full_thinking = "".join(thinking_parts)
                # Cleared BEFORE the durable emit below, deliberately — see
                # clear_live_thinking's own docstring for the ordering. Also
                # unconditional: a retried attempt may have left its thinking
                # in flight even when THIS attempt produced none.
                clear_live_thinking()
                if full_thinking:
                    # Already streamed live above (console=False here) — this
                    # just records the complete text in the structured JSONL
                    # log (agents/progress_log.py) for the same reasons every
                    # other event is logged there.
                    seconds = (round(thinking_ended - thinking_began)
                               if thinking_began is not None and thinking_ended is not None else None)
                    emit(agent_label, "thinking", full_thinking, console=False, seconds=seconds)

                return response

            # A transient error retries this whole attempt from scratch
            # (fresh thinking_parts, fresh prints) rather than resuming
            # mid-stream — see retry_with_backoff's own docstring for why.
            # In practice a 429/529 surfaces at connect time, before any
            # content has streamed, so a retry's own "Name: " output starts
            # clean; a rare mid-stream drop would print a second, complete
            # attempt's output after the first's partial one — visually odd
            # but never silently wrong, since retry_with_backoff itself
            # logs which attempt is happening.
            return retry_with_backoff(attempt, _ANTHROPIC_RETRYABLE_ERRORS, agent_label)

        def build_response(text: str, hit_limit: bool) -> AgentResponse:
            """Package up the running totals into the AgentResponse callers expect."""
            stripped_text = _finalize_response_text(text, strip_code_fence)
            # Already streamed live to the terminal above (console=False here) —
            # this just records the complete reply in the structured JSONL log
            # (agents/progress_log.py), same reasoning as the "thinking" emit()
            # call earlier in this function. This is what makes progress_log.jsonl
            # a full, replayable chat transcript (used by ui/app.py), not just
            # milestone/thinking/tool-call events.
            emit(agent_label, emit_event, stripped_text, console=False, hit_limit=hit_limit)
            return AgentResponse(
                text=stripped_text,
                # This turn's snapshot, not a live lookup: the cost this
                # response reports has to be priced against the model that
                # actually produced it (see agents/pricing.py), which a
                # later change must not rewrite.
                model=model,
                input_tokens=usage_so_far["input_tokens"],
                output_tokens=usage_so_far["output_tokens"],
                cache_creation_input_tokens=usage_so_far["cache_creation_input_tokens"],
                cache_read_input_tokens=usage_so_far["cache_read_input_tokens"],
                cache_creation_5m_input_tokens=usage_so_far["cache_creation_5m_input_tokens"],
                # This turn's snapshot, same reasoning as `model` above: what
                # actually priced this call, not whatever the live setting
                # has since moved to.
                cache_ttl=cache_ttl,
                tool_calls=tool_calls_made,
                tool_calls_detail=tool_calls_detail_made,
                hit_tool_round_limit=hit_limit,
                agent_label=agent_label,
                notes_read="\n\n".join(notes_read),
            )

        def extract_text_or_raise(response) -> str:
            """Handle a response that should be a final answer (stop_reason isn't tool_use)."""
            if response.stop_reason == "max_tokens":
                # The model was cut off mid-answer — it ran out of room
                # before finishing, so whatever text exists is INCOMPLETE,
                # not a real final answer. Treating this as "done" would
                # silently save a broken, truncated XML file. Fail loudly
                # instead, so the real fix (a bigger max_tokens budget) gets
                # made rather than bad output going unnoticed. The usage
                # rides along so the router can journal what this already-
                # billed call cost (see ResponseCutOffError's docstring).
                raise ResponseCutOffError(
                    "The model's response was cut off (hit the max_tokens "
                    "limit) before finishing. The output would be incomplete "
                    "— increase max_tokens rather than using this result.",
                    agent_label=agent_label, model=model,
                    usage=usage_so_far, cache_ttl=cache_ttl,
                )
            if response.stop_reason == "end_turn":
                # ALL text blocks joined, never just the first: with
                # interleaved thinking a final reply legally arrives as
                # several text blocks with thinking between them. CONFIRMED
                # LIVE (2026-09-02): a Planner review reply opened with a
                # one-line code quote as its first text block, and returning
                # only that block dropped the actual question the Planner
                # was asking the user — twice in one sitting. ""-join
                # matches both the console stream above (which prints every
                # text delta contiguously) and the tool-terminal path's
                # text_alongside join below.
                text_blocks = [block.text for block in response.content if block.type == "text"]
                if text_blocks:
                    return "".join(text_blocks)
                raise EmptyFinalReplyError(
                    "No text block found in the model's reply.",
                    agent_label=agent_label, model=model,
                    usage=usage_so_far, cache_ttl=cache_ttl,
                )
            # Some other stop reason we don't specifically handle yet
            # (e.g. "refusal") — better to surface it clearly than to
            # guess at what it means.
            if response.stop_reason == "refusal":
                raise ModelDeclined("The model declined to answer (stop_reason 'refusal').", agent_label=agent_label,
                                    model=model, usage=usage_so_far, cache_ttl=cache_ttl)
            raise RuntimeError(f"Unexpected stop_reason from the model: '{response.stop_reason}'.")

        def is_empty_final(candidate) -> bool:
            """A final-looking reply with no text block at all — the EmptyFinalReplyError shape, checked BEFORE extraction so it can be retried."""
            return (
                candidate.stop_reason == "end_turn"
                and not any(block.type == "text" for block in candidate.content)
            )

        # ONE free re-ask for a final reply with no text at all (2026-08-13,
        # see EmptyFinalReplyError above). This failure arrives on a
        # successful HTTP response, so retry_with_backoff's transient-error
        # protection never sees it — three identical live crashes proved the
        # gap. The re-ask repeats the same conversation (nothing was
        # appended for the empty reply), its tokens land in usage_so_far
        # like any attempt's, and it is bounded at one per generate() call:
        # a backend returning empty replies systematically must still fail
        # loudly, not loop. Shared between the ordinary final path and the
        # tools-disabled last-round path, since either can be the turn that
        # comes back empty.
        # NOTE (2026-08-24): the Retriever — where all four live empty
        # replies happened — no longer reaches this path at all: its
        # select_sheets is a terminal tool (see `terminal` above), so the
        # call ends at the decision instead of asking for a closing reply
        # the model had no reason to write. The re-ask stays for the agents
        # whose reply IS the product.
        empty_final_retried = False

        # A Stop cuts the call short: what it was billed for so far goes on the
        # RunStopped, and agents/backend_router.py journals it (session 5, 2026-10-22).
        try:
            for round_index in range(max_tool_rounds):
                response = call_model(allow_tools=True)

                if response.stop_reason != "tool_use":
                    if is_empty_final(response) and not empty_final_retried:
                        empty_final_retried = True
                        emit(
                            agent_label, "retry",
                            "The model's final reply contained no text at all — re-asking once "
                            "(a second empty reply fails the call for real).",
                        )
                        response = call_model(allow_tools=True)
                    # The re-ask may legitimately decide to use tools after all —
                    # then it falls through to the normal tool handling below
                    # instead of being forced into extraction.
                    if response.stop_reason != "tool_use":
                        return build_response(extract_text_or_raise(response), hit_limit=False)

                requested = [f"{b.name}({b.input})" for b in response.content if b.type == "tool_use"]
                # A terminal tool completes the call (see the abstract generate()
                # docstring): it is executed below like any other, and then the
                # call returns — no tool result is sent back, no closing reply is
                # asked for. Checked BEFORE the round limit on purpose: a decision
                # arriving on the last allowed round is still a decision, not a
                # lookup to decline.
                terminal_requested = any(
                    b.type == "tool_use" and b.name in terminal for b in response.content
                )

                # A call that ends on a decision (stop_when) runs its last round's tools
                # instead: the decision may be among them (see LAST_ROUND_NOTE).
                if round_index == max_tool_rounds - 1 and not terminal_requested and stop_when is None:
                    # Last allowed round for tool use, and the agent still wants
                    # one. Rather than executing it (wasted, since we're about
                    # to stop anyway) or just erroring out, tell the model
                    # plainly that it's out of lookups and give it one final,
                    # tools-disabled chance to produce its best complete answer
                    # with whatever it has already learned. Flag this clearly —
                    # both here in the terminal and on the returned response —
                    # since a "best effort under constraint" answer may be less
                    # complete than a normal one.
                    emit(
                        agent_label, "tool_round_limit",
                        f"round limit reached — already fetched: {tool_calls_made or '(nothing yet)'}. "
                        f"Wanted: {requested}. Asking it to finish with what it has instead.",
                        tool_calls_made=list(tool_calls_made), requested=requested,
                    )
                    messages.append({"role": "assistant", "content": response.content})
                    decline_message = DECLINED_AT_LIMIT
                    messages.append({
                        "role": "user",
                        "content": [
                            {"type": "tool_result", "tool_use_id": b.id, "content": decline_message}
                            for b in response.content if b.type == "tool_use"
                        ],
                    })
                    final_response = call_model(allow_tools=False)
                    if is_empty_final(final_response) and not empty_final_retried:
                        empty_final_retried = True
                        emit(
                            agent_label, "retry",
                            "The model's final reply contained no text at all — re-asking once "
                            "(a second empty reply fails the call for real).",
                        )
                        final_response = call_model(allow_tools=False)
                    return build_response(extract_text_or_raise(final_response), hit_limit=True)

                # Otherwise: run every requested tool call (there can be more
                # than one in a single turn), send all the results back
                # together in one message, and loop again.
                messages.append({"role": "assistant", "content": response.content})

                tool_results = []
                for block in response.content:
                    if block.type == "tool_use":
                        description = f"{block.name}({block.input})"
                        tool_calls_made.append(description)
                        tool_calls_detail_made.append({"name": block.name, "input": block.input})
                        emit(agent_label, "tool_call", description, tool_name=block.name, tool_input=block.input)
                        result_text = tool_executor(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result_text,
                        })
                messages.append({"role": "user", "content": tool_results})

                if terminal_requested or (stop_when is not None and stop_when()):
                    # The decision has been recorded by the executor; the model's
                    # job is done. Any text it wrote alongside the call is the
                    # reply — usually nothing, which is fine: ui/app.py skips an
                    # empty message, and the tool_call event emitted above
                    # already carries the decision into the transcript.
                    text_alongside = "".join(
                        b.text for b in response.content if b.type == "text"
                    )
                    return build_response(text_alongside, hit_limit=False)

                if round_index == max_tool_rounds - 1:
                    # The last round of a call that ends on a decision ran its tools and
                    # decided nothing (a lookup, or a decision the executor refused): one
                    # final answer, tools off, with those results in view.
                    emit(
                        agent_label, "tool_round_limit",
                        f"round limit reached after: {tool_calls_made}. Asking it to finish without tools.",
                        tool_calls_made=list(tool_calls_made), requested=requested,
                    )
                    tool_results.append({"type": "text", "text": LAST_ROUND_NOTE})
                    final_response = call_model(allow_tools=False)
                    if is_empty_final(final_response) and not empty_final_retried:
                        empty_final_retried = True
                        emit(
                            agent_label, "retry",
                            "The model's final reply contained no text at all — re-asking once "
                            "(a second empty reply fails the call for real).",
                        )
                        final_response = call_model(allow_tools=False)
                    return build_response(extract_text_or_raise(final_response), hit_limit=True)

                # Another round follows. A note sent while it worked is read now,
                # after its tool results, in the same message (agents/agent_notes.py);
                # not before the return above, where the model would never see it.
                notes = take_notes(agent_label, start_of_call=False)
                if notes:
                    tool_results.append({"type": "text", "text": notes})
                    notes_read.append(notes)
                # Let it read this one's tool results
                # from cache rather than as fresh input (see
                # _move_in_turn_cache_marker).
                in_turn_marker_index = _move_in_turn_cache_marker(messages, in_turn_marker_index)
        except RunStopped as stop:
            mark_stopped(stop, agent_label, model, stopped_usage(usage_so_far, partial), cache_ttl)
            raise
