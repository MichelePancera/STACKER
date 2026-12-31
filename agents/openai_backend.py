"""
A second real backend: any model that speaks the OpenAI ChatCompletions
shape — DeepSeek V4 Pro and xAI's Grok 4.6 today.

WHY THIS FILE EXISTS:
agents/backend.py's whole design is that every agent talks to the neutral
AgentBackend interface so a second provider can be added as one new file
(its own words: "adding a second backend later (for example, an
OpenAIBackend) should only require adding one new file like this one"). This
is that file. It implements the exact same generate() contract as
AnthropicBackend, so no agent, orchestration step, or cost log changes to use
it — agents/backend_router.py picks between this and AnthropicBackend per call
based on which model an agent is set to.

WHY THE OPENAI-COMPATIBLE ENDPOINT, NOT DEEPSEEK'S ANTHROPIC-COMPAT SHIM:
DeepSeek offers both. The OpenAI shape is DeepSeek's native, first-class API,
and — more importantly for this project's model-agnostic goal — it's the de
facto industry standard: the same adapter written here works for essentially
any other OpenAI-shaped provider or local model later, whereas routing through
DeepSeek's Anthropic-compat shim would buy DeepSeek-only and hide the real
shape differences instead of translating them. See PROJECT_LOG.md.

THE THREE THINGS THAT GENUINELY DIFFER FROM ANTHROPIC, ALL TRANSLATED HERE:
1. EFFORT: Anthropic's output_config.effort becomes OpenAI's `reasoning_effort`
   parameter. DeepSeek accepts "high"/"max", Grok 4.6 "low"/"medium"/"high"/
   "xhigh" (see agents/model_registry.py) — the per-model reconciliation in
   agents/agent_settings.py guarantees the effort handed to us is one this
   model actually accepts.
2. THINKING: streamed as `delta.reasoning_content` chunks, not Anthropic's
   summarized thinking blocks. Shown dimmed and logged, same as AnthropicBackend.
3. CACHING: automatic — there are NO cache_control breakpoints to place and no
   5m/1h TTL to choose. Tokens come back already split into cache-hit vs
   cache-miss, which we record straight onto AgentResponse for the cost log
   (agents/pricing.py prices a DeepSeek cache read at a flat hit rate).
   The one knob a vendor CAN expose is routing: xAI's cache lives on
   individual servers, so every Grok call carries an `x-grok-conv-id`
   header (declared per model in agents/model_registry.py as
   cache_affinity_header) valued with this backend's own conversation id,
   so one agent's calls keep landing on the server that holds its cache.
   DeepSeek declares no header and gets none. Added 2026-09-03 after xAI's
   docs named a missing id as the first cause of cache misses.

Tool use is the standard OpenAI function-calling schema: finish_reason
"tool_calls" (vs Anthropic's stop_reason "tool_use"), arguments arriving as a
JSON string to parse (vs an already-parsed dict), and a result handed back as
a role:"tool" message (vs an Anthropic tool_result block). The agent-facing
tool definitions and the executor don't change at all — only their wire shape,
adapted by _to_openai_tools() below.
"""

import base64
import json
import os
import sys
import threading
import uuid
from typing import Callable, Optional

from dotenv import load_dotenv

from agents import model_registry
from agents import api_keys
from agents.agent_notes import take_notes
from agents.agent_settings import live_settings, require_known_agent
from agents.live_thinking import clear_live_thinking, update_live_answer, update_live_thinking
from agents.backend import (
    DECLINED_AT_LIMIT,
    LAST_ROUND_NOTE,
    AgentBackend,
    AgentResponse,
    EmptyFinalReplyError,
    ResponseCutOffError,
    _finalize_response_text,
    mark_stopped,
    retry_with_backoff,
    stopped_usage,
)
from agents.progress_log import emit
from agents.run_control import RunStopped, check_stop, current_stop_event

# Same Windows-console UTF-8 fix as agents/backend.py — a DeepSeek reply full
# of ordinary math notation must not crash an already-billed run on a print.
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Each vendor's API base URL and key env-var name live on its ModelSpec in
# agents/model_registry.py (api_key_env / base_url_env / default_base_url) —
# they became per-model facts when xAI's Grok joined DeepSeek on this
# backend, so the hardcoded DEEPSEEK_* constants that used to sit here moved
# to the one place a model's facts are declared.


class ProviderStoppedMidReply(Exception):
    """
    The provider sent an error in the middle of a streamed reply, after the call itself had
    succeeded: a model behind OpenRouter that stopped half-way ("Upstream error from Relace: The
    model stopped before completing the response", live 2026-11-04, one build of twenty lost). It
    is the provider's trouble, not the request's, so the call is retried like a dropped connection.
    """


class ContextFull(Exception):
    """
    A local server said, mid-reply, that the prompt and the reply no longer fit in the context
    the model was loaded with (LM Studio: "Context size has been exceeded.", live 2026-11-10,
    Gemma 4 E2B loaded with 32K). The same request can never fit, so it is NOT retried: before
    this, it was taken for a provider's passing trouble and tried six times, two minutes of waits.
    """


# What LM Studio's llama.cpp engine says when the context is full (seen live; other servers'
# wording is added here when one is seen, not guessed).
_CONTEXT_FULL_WORDS = ("context size has been exceeded",)


def _context_full(error: Exception) -> bool:
    """True when a mid-reply error is the server's "the context is full"."""
    return any(words in str(error).lower() for words in _CONTEXT_FULL_WORDS)


def _sent_mid_reply(error: Exception) -> bool:
    """
    True for the error the openai package raises when a stream carries an error event: its plain
    APIError, never one of the subclasses it raises for an HTTP status (a bad request stays fatal).
    """
    import openai  # only reached once a real stream was read
    return type(error) is openai.APIError


def _chunks_until_stopped(stream):
    """
    The streamed reply's chunks, one at a time as they arrive, checking the
    UI's Stop button (agents/run_control.py) before each one.

    The stream is closed however the reading ends, a Stop included.
    Anthropic's SDK does this through its `with` block (agents/backend.py);
    an OpenAI-compatible stream abandoned mid-reply keeps its connection
    open, and the model keeps generating, until garbage collection gets to
    it.
    """
    close = getattr(stream, "close", None)
    stop, finished = current_stop_event(), threading.Event()
    if stop is not None and close is not None:
        # A reasoning model sends nothing while it thinks, so a Stop checked between chunks waited
        # for its next one, a minute or more (issue #40). A watcher closes the stream at the Stop;
        # the read then fails, and that failure is the Stop.
        def watch() -> None:
            while not finished.wait(0.25):
                if stop.is_set():
                    try:
                        close()
                    except Exception:  # noqa: BLE001 - already closing: the read ends either way
                        pass
                    return
        threading.Thread(target=watch, daemon=True, name="stop-watch").start()
    try:
        for chunk in stream:
            check_stop()
            yield chunk
    except Exception as error:
        check_stop()  # closed by the watcher: a Stop, not a failure to retry
        if _sent_mid_reply(error):
            if _context_full(error):
                raise ContextFull(
                    "The prompt and the reply no longer fit in the context the model was loaded "
                    "with on your server. Load the model with a longer context (LM Studio: "
                    "`lms load <model> --context-length <tokens>`), or ask for fewer candidates "
                    f"at once, then run again. The server said: {error}"
                ) from error
            raise ProviderStoppedMidReply(str(error)) from error
        raise
    finally:
        finished.set()
        if close is not None:
            close()


def _to_openai_tools(tools: Optional[list]) -> Optional[list]:
    """
    Translate this project's Anthropic-shaped tool definitions into OpenAI's
    function-calling schema. Pure (no API, no state) so it's unit-testable
    without a network call — same "separate the deterministic part" split
    agents/backend.py uses for _build_system_param.

    Anthropic shape (see agents/author.py's READ_REFERENCE_FILE_TOOL):
        {"name", "description", "input_schema": {...}}
    OpenAI shape:
        {"type": "function", "function": {"name", "description", "parameters": {...}}}

    The actual JSON schema of the arguments (`input_schema`) is identical in
    both — only the envelope differs — so the tool's real contract is carried
    across untouched.
    """
    if not tools:
        return None
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool["input_schema"],
            },
        }
        for tool in tools
    ]


def _build_messages(
    system_prompt: str,
    system_prompt_tail: Optional[str],
    conversation_history: Optional[list],
    user_message: str,
    images: Optional[list] = None,
) -> list:
    """
    Build the OpenAI `messages` list for a call. Pure, for the same
    unit-testability reason as _to_openai_tools.

    system_prompt and its optional tail are joined into ONE system message —
    unlike AnthropicBackend, which keeps them as two separately *cached*
    blocks. That two-block split exists purely to share an Anthropic prompt
    cache across roles; DeepSeek caches automatically with no breakpoints, so
    there's nothing to gain by splitting, and one system message is the
    simpler, equivalent thing.

    A real multi-turn conversation_history (see agents/planning_session.py) is
    prepended before this turn's user_message, exactly as AnthropicBackend
    does — the caller owns and grows that list; this never mutates it.

    `images` (agents/backend.py's ImageInput) go after the text as data-URL
    image_url parts, the shape xAI's docs give for image input.
    """
    system_text = system_prompt
    if system_prompt_tail:
        system_text = f"{system_prompt}\n\n{system_prompt_tail}"

    messages = [{"role": "system", "content": system_text}]
    if conversation_history:
        messages.extend(conversation_history)
    content = user_message
    if images:
        content = [{"type": "text", "text": user_message}] + [
            {"type": "image_url",
             "image_url": {"url": f"data:{image.media_type};base64,{base64.b64encode(image.data).decode('ascii')}"}}
            for image in images
        ]
    messages.append({"role": "user", "content": content})
    return messages


def _charged(usage) -> Optional[float]:
    """
    What OpenRouter charged for this call, in dollars (its credits), None when it doesn't say. With the person's own key at the
    maker behind it (is_byok), `cost` is OpenRouter's fee alone, and the maker's price is in cost_details: both are paid.
    """
    cost = getattr(usage, "cost", None)
    if not isinstance(cost, (int, float)) or isinstance(cost, bool) or cost < 0:
        return None
    if getattr(usage, "is_byok", False):
        details = getattr(usage, "cost_details", None) or {}
        upstream = details.get("upstream_inference_cost") if isinstance(details, dict) else getattr(details, "upstream_inference_cost", None)
        if not isinstance(upstream, (int, float)):
            return None
        cost += upstream
    return float(cost)


def _map_usage(usage) -> dict:
    """
    Turn one OpenAI/DeepSeek usage object into the four token counts
    AgentResponse carries. Pure and defensive (providers spell the cache
    fields differently), so it's unit-testable and doesn't crash on a usage
    object missing an optional field.

    DeepSeek reports cache hits directly (prompt_cache_hit_tokens /
    prompt_cache_miss_tokens); the OpenAI-standard spelling is
    prompt_tokens_details.cached_tokens. Either way, cached tokens map to
    cache_read_input_tokens and the rest (the misses) to input_tokens. There's
    no separate cache WRITE in this model — caching is automatic — so
    cache_creation_input_tokens is always 0, which is exactly what
    agents/pricing.py's DeepSeek cache style expects.
    """
    prompt_tokens = getattr(usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(usage, "completion_tokens", 0) or 0

    cached = getattr(usage, "prompt_cache_hit_tokens", None)
    if cached is None:
        details = getattr(usage, "prompt_tokens_details", None)
        cached = getattr(details, "cached_tokens", 0) if details else 0
    cached = cached or 0

    return {
        "input_tokens": max(prompt_tokens - cached, 0),   # the cache MISSES
        "output_tokens": completion_tokens,
        "cache_read_input_tokens": cached,                # the cache HITS
        "cache_creation_input_tokens": 0,                 # no separate write
    }


def _accumulate_tool_call_deltas(streamed: dict, deltas: list) -> None:
    """
    Fold one streamed chunk's partial tool-call deltas into `streamed`
    (keyed by the tool call's index). OpenAI streams a tool call in pieces —
    the id and name arrive first, then the JSON arguments a few characters at
    a time across many chunks — so they have to be stitched back together by
    index before the arguments string is complete enough to parse. Mutates
    `streamed` in place; pure aside from that (no API), so it's testable.
    """
    for delta in deltas or []:
        slot = streamed.setdefault(delta.index, {"id": None, "name": None, "arguments": ""})
        if delta.id:
            slot["id"] = delta.id
        if delta.function and delta.function.name:
            slot["name"] = delta.function.name
        if delta.function and delta.function.arguments:
            slot["arguments"] += delta.function.arguments


class OpenAICompatibleBackend(AgentBackend):
    """
    Calls a model that speaks the OpenAI ChatCompletions API — DeepSeek V4 Pro
    and xAI's Grok 4.6 today. Same generate() contract and same AgentResponse
    as AnthropicBackend, so it's a drop-in for any agent whose selected model
    is served this way. ONE instance serves every such model (see
    agents/backend_router.py), so anything vendor-specific — key, endpoint,
    output budget — is resolved per call from the model's own ModelSpec, never
    baked in here.
    """

    # Same safety cap as AnthropicBackend: stop asking for more tool calls
    # after this many rounds so a confused agent can't loop forever. Overridable
    # per call via generate()'s max_tool_rounds, identically.
    MAX_TOOL_ROUNDS = 3

    # Conservative default output budget (reasoning tokens count against it
    # too), used only for a model whose ModelSpec declares no
    # max_output_tokens of its own — the real budgets are per-model now (see
    # agents/model_registry.py: Grok 4.6 gets 64000 to match the Anthropic
    # backend; DeepSeek deliberately stays at this 32000).
    MAX_TOKENS = 32000

    # Used only when this backend is built with no agent_name and no explicit
    # model — a sensible default, not where the pipeline's model is chosen
    # (that's agents/agent_settings.py).
    FALLBACK_MODEL = "deepseek-v4-pro"
    FALLBACK_EFFORT = "high"

    def __init__(
        self,
        agent_name: Optional[str] = None,
        model: Optional[str] = None,
        effort: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        conversation_id: Optional[str] = None,
    ):
        """
        agent_name / model / effort behave exactly as in AnthropicBackend: name
        an agent and this looks its model+effort up live per turn (so a slider
        change reaches it), or pin a model/effort explicitly for a one-off.

        conversation_id is the value sent in a vendor's cache-affinity header
        (xAI's x-grok-conv-id — see agents/model_registry.py). One fresh id
        per backend instance is the right grain: the router builds one of
        these per agent per session, and an agent's stream of calls — same
        system prompt, growing history — IS the "conversation" whose prefix
        the vendor can reuse; a new session naturally gets a new id. The
        argument exists for one-offs and tests; the pipeline never passes it.

        Each vendor's API key is resolved separately from Anthropic's: this
        argument (an explicit override, for tests/one-offs), else the env/.env
        variable the model's own ModelSpec names — DEEPSEEK_API_KEY for
        DeepSeek, XAI_API_KEY for Grok (see agents/model_registry.py). It is
        NOT the session's api_key (that one bills Anthropic) — a per-user
        second-provider key for a web service is deliberately deferred (see
        PROJECT_LOG.md); today one key per vendor in .env is the whole story,
        exactly as Anthropic worked before per-session keys existed.

        The client itself is built lazily on the first real call, not here, so
        a Claude-only run never needs a DeepSeek or xAI key configured just to
        construct the four pipeline backends.
        """
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        load_dotenv(os.path.join(project_root, ".env"))

        if agent_name is not None:
            require_known_agent(agent_name)  # fail now, not on the first billed call
        self.agent_name = agent_name
        self.pinned_model = model
        self.pinned_effort = effort
        self._api_key = api_key
        self._base_url = base_url
        self.conversation_id = conversation_id or uuid.uuid4().hex
        self._clients = {}  # one per (key, endpoint), built on first use — see _get_client()

    def _get_client(self, model: str):
        """
        The OpenAI SDK client for `model`'s vendor, built on first use and
        reused.

        Which key and which endpoint are PER-MODEL facts now that two vendors
        speak the OpenAI shape (DeepSeek, xAI's Grok): each model's ModelSpec
        names its key env var and default base URL. Cached per (key, endpoint)
        pair rather than once per backend, because the router holds ONE of
        this backend for every OpenAI-compatible model — an agent switched
        from DeepSeek to Grok mid-run must get a client pointed at xAI, not
        the cached DeepSeek one.

        Lazy on purpose, as before: importing the openai package and requiring
        a vendor's key should only ever be forced on someone actually running
        that vendor's model, not on every pipeline that merely constructs the
        backends. Imported here rather than at module top for the same reason.
        """
        spec = model_registry.spec(model)
        api_key = self._api_key or (os.environ.get(spec.api_key_env) if spec.api_key_env else None)
        if not api_key and not spec.api_key_optional:
            # The dropdown offers every model whether or not its key is set up
            # (see agents/api_keys.py), so say plainly which .env line is
            # missing instead of letting the SDK fail with its own terse error.
            raise ValueError(api_keys.missing_key_message(model))
        if not api_key and spec.api_key_optional:
            # A self-hosted server (vLLM, Ollama) usually ignores the key, but
            # the OpenAI SDK won't build a client without one — so send a
            # harmless placeholder rather than make people invent a key.
            api_key = "not-needed"
        base_url = (
            self._base_url
            or (os.environ.get(spec.base_url_env) if spec.base_url_env else None)
            or spec.default_base_url
        )
        if not base_url:
            # Only a self-hosted model has no default endpoint (see
            # agents/model_registry.py's Qwen entry). Without this check the
            # OpenAI SDK would silently fall back to api.openai.com — the one
            # place this backend must never send anything.
            raise ValueError(
                f"{spec.display_name} runs on your own server, and no address "
                f"for it is set. Put your server's OpenAI-compatible URL in "
                f"{spec.base_url_env} in .env (e.g. http://localhost:8000/v1 "
                f"for vLLM, http://localhost:11434/v1 for Ollama, "
                f"http://localhost:1234/v1 for LM Studio) — see README.md."
            )
        cache_key = (api_key, base_url)
        if cache_key not in self._clients:
            import openai  # local import: only needed when a real call happens
            self._clients[cache_key] = openai.OpenAI(api_key=api_key, base_url=base_url)
        return self._clients[cache_key]

    def _resolve_for_turn(self) -> tuple:
        """
        The model and effort for ONE turn, decided when the turn starts — the
        exact same live-per-turn resolution AnthropicBackend uses (see its
        docstring for why it's read per turn and snapshotted for the turn), so
        a slider moved mid-run reaches this backend too.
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

        # Tools that end the call at the decision — same contract as
        # AnthropicBackend (see AgentBackend.generate()'s docstring).
        terminal = frozenset(terminal_tools or ())

        # This turn's snapshot — read once, used by every API call this turn
        # makes (including each reference-lookup round). Same reasoning as
        # AnthropicBackend.
        model, effort = self._resolve_for_turn()
        # Recorded onto the response for the cost log's sake. DeepSeek's cache
        # pricing ignores the TTL (see agents/pricing.py), but carrying the
        # session's value keeps the field meaningful and identical in shape to
        # an Anthropic response.
        cache_ttl = live_settings().cache_ttl()

        client = self._get_client(model)
        spec = model_registry.spec(model)
        # This model's output budget, from its ModelSpec (thinking counts
        # against it too — see agents/model_registry.py's max_output_tokens
        # for why it's per-model); the class constant is only the fallback
        # for a spec that declares none.
        max_output_tokens = spec.max_output_tokens or self.MAX_TOKENS
        # The vendor's cache-routing header, if it has one (xAI's
        # x-grok-conv-id; DeepSeek none) — resolved per turn from the model
        # actually being called, so an agent slider-switched between vendors
        # never sends one vendor's header to the other. Valued with this
        # backend's own conversation id: see __init__ for why that grain.
        affinity_headers = (
            {spec.cache_affinity_header: self.conversation_id} if spec.cache_affinity_header else None
        )
        # The name sent to the server. Normally the model's own id; a gateway
        # may know it by another name (OpenRouter: "qwen/qwen3.8-27b"), and a
        # self-hosted server by whatever its owner chose (Ollama:
        # "qwen3:30b-a3b", set in the env var the spec names). Everything
        # else — the cost log included — keeps using `model`.
        wire_model = (
            (os.environ.get(spec.served_model_name_env) if spec.served_model_name_env else None)
            or spec.wire_model_id
            or model
        )
        openai_tools = _to_openai_tools(tools)
        # The person's notes for this agent, if any, at the end of its message
        # (agents/agent_notes.py), as AnthropicBackend does.
        # A conversation keeps the notes it read in its history, so it isn't
        # given them again (repeat_read); every note read goes on the response.
        notes_read = []
        start_notes = take_notes(agent_label, start_of_call=True, repeat_read=conversation_history is None)
        if start_notes:
            user_message = f"{user_message}\n\n{start_notes}"
            notes_read.append(start_notes)
        messages = _build_messages(system_prompt, system_prompt_tail, conversation_history, user_message, images)
        # The round in flight, for a Stop that cuts it short (agents/backend.py's stopped_usage).
        partial = {}

        usage_so_far = {
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation_input_tokens": 0,
            "cache_read_input_tokens": 0,
        }
        # What the provider said it charged, a figure for each round (OpenRouter only; see _charged).
        charged = []
        tool_calls_made = []
        tool_calls_detail_made = []

        _DIM = "\033[2m"
        _RESET = "\033[0m"
        display_label = agent_label.capitalize()

        def call_model(allow_tools: bool) -> dict:
            """
            Make one streamed API call. Streams reasoning (dimmed) and the
            answer live, token by token, exactly like AnthropicBackend — and
            stitches any streamed tool-call fragments back together. Adds this
            call's usage to the running totals and returns a normalized result
            the loop below can act on, independent of OpenAI's wire types.

            A transient rate-limit/overload/connection error retries the
            whole attempt automatically (see agents/backend.py's
            retry_with_backoff) instead of failing this call outright — the
            same protection AnthropicBackend gets, so DeepSeek calls aren't
            second-class next to Claude ones.
            """
            create_kwargs = {
                "model": wire_model,
                # "max_tokens" everywhere but OpenAI's own API, whose reasoning
                # models want "max_completion_tokens" (the spec's output_limit_param).
                spec.output_limit_param: max_output_tokens,
                "messages": messages,
                "stream": True,
                # Ask for usage on the final chunk — OpenAI-style streaming
                # omits usage unless this is set, and without it every DeepSeek
                # call would log zero cost.
                "stream_options": {"include_usage": True},
            }
            if spec.effort_levels:
                # OpenAI's name for effort. Our per-model reconciliation
                # (agents/agent_settings.py) guarantees `effort` is one this
                # model accepts, so this never 400s on an out-of-range level.
                # A model with NO effort levels (the self-hosted Qwen) gets
                # none at all: its stored effort is left over from whatever
                # model the agent used before, and means nothing to it.
                create_kwargs["reasoning_effort"] = effort
            if affinity_headers:
                create_kwargs["extra_headers"] = affinity_headers
            if allow_tools and openai_tools:
                create_kwargs["tools"] = openai_tools

            def attempt() -> dict:
                text_parts = []
                reasoning_parts = []
                streamed_tool_calls = {}
                finish_reason = None
                final_usage = None
                printing_reasoning = False
                printing_answer = False

                check_stop()  # the UI's Stop button: no new call once it's pressed (agents/run_control.py)
                # No usage arrives before the last chunk: the input is estimated from the request's length.
                partial.clear()
                partial["input_tokens"] = len(json.dumps(messages, default=str)) // 4
                for chunk in _chunks_until_stopped(client.chat.completions.create(**create_kwargs)):
                    # DeepSeek's documented shape puts real usage on a dedicated
                    # trailing chunk with an EMPTY choices list, and a null usage
                    # on every other chunk — but the check below doesn't depend on
                    # that pairing. It's read independently, on every chunk, so a
                    # provider that (against the documented shape, or via some
                    # proxy) attaches usage somewhere else — e.g. the same chunk
                    # that also carries finish_reason — is still caught, rather
                    # than silently discarded because it didn't arrive on an
                    # empty-choices chunk specifically.
                    usage = getattr(chunk, "usage", None)
                    if usage is not None:
                        final_usage = usage

                    if not chunk.choices:
                        continue  # the usage-only trailing chunk carries no delta to read

                    choice = chunk.choices[0]
                    delta = choice.delta

                    # DeepSeek, xAI and Alibaba call the field reasoning_content;
                    # newer vLLM and Ollama call it `reasoning`. Read either.
                    reasoning = getattr(delta, "reasoning_content", None) or getattr(delta, "reasoning", None)
                    if reasoning or delta.content:
                        partial["output_chars"] = partial.get("output_chars", 0) + len(reasoning or "") + len(delta.content or "")
                    if reasoning:
                        if not printing_reasoning:
                            print(f"\n{_DIM}[{display_label} thinking] ", end="", flush=True)
                            printing_reasoning = True
                        print(reasoning, end="", flush=True)
                        reasoning_parts.append(reasoning)
                        # Same live view for the UI as AnthropicBackend keeps
                        # (see agents/live_thinking.py) — DeepSeek turns must
                        # not be second-class in the browser either.
                        update_live_thinking(agent_label, "".join(reasoning_parts))

                    if delta.content:
                        if printing_reasoning:
                            print(_RESET, end="", flush=True)  # close the dimmed thinking
                            print()
                            printing_reasoning = False
                        if not printing_answer:
                            print(f"\n{display_label}: ", end="", flush=True)
                            printing_answer = True
                        print(delta.content, end="", flush=True)
                        text_parts.append(delta.content)
                        update_live_answer("".join(text_parts))

                    if delta.tool_calls:
                        _accumulate_tool_call_deltas(streamed_tool_calls, delta.tool_calls)

                    if choice.finish_reason:
                        finish_reason = choice.finish_reason

                # Tidy the terminal line if we ended mid-thinking or mid-answer.
                if printing_reasoning:
                    print(_RESET, end="", flush=True)
                if printing_reasoning or printing_answer:
                    print()

                if final_usage is not None:
                    mapped = _map_usage(final_usage)
                    for key, value in mapped.items():
                        usage_so_far[key] += value
                if spec.api_key_env == "OPENROUTER_API_KEY":
                    charged.append(_charged(final_usage) if final_usage is not None else None)
                partial.clear()  # in usage_so_far now

                full_reasoning = "".join(reasoning_parts)
                # Cleared before the durable emit, unconditionally — same
                # ordering reasoning as AnthropicBackend's call site (see
                # clear_live_thinking's docstring).
                clear_live_thinking()
                if full_reasoning:
                    # Already streamed live above (console=False here) — this just
                    # records the complete text in the JSONL log, same as
                    # AnthropicBackend does for thinking.
                    emit(agent_label, "thinking", full_reasoning, console=False)

                # The same trouble as an error event, said the other way: OpenRouter ends the stream
                # with finish_reason "error" when the host behind it fails (MiMo V2.6 Flash, live
                # 2026-11-05, one build lost). Its usage is already counted above.
                if finish_reason == "error":
                    raise ProviderStoppedMidReply("The provider ended the reply with finish_reason 'error'.")

                # Tool calls in ascending index order — the order the model asked.
                ordered_tool_calls = [streamed_tool_calls[i] for i in sorted(streamed_tool_calls)]
                return {
                    "text": "".join(text_parts),
                    "tool_calls": ordered_tool_calls,
                    "finish_reason": finish_reason,
                }

            # Lazy import, same reasoning as _get_client() above: only pull in
            # the openai package (and its exception classes) when a DeepSeek
            # call is actually happening, not just because a router exists.
            import httpx
            import openai
            return retry_with_backoff(
                attempt,
                # httpx.TransportError: a stream dropped mid-reply (see agents/backend.py);
                # ProviderStoppedMidReply: one the provider ended with an error.
                (openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError,
                 httpx.TransportError, ProviderStoppedMidReply),
                agent_label,
            )

        def build_response(text: str, hit_limit: bool) -> AgentResponse:
            """Package the running totals into the AgentResponse callers expect — identical shape to AnthropicBackend's."""
            stripped_text = _finalize_response_text(text, strip_code_fence)
            emit(agent_label, emit_event, stripped_text, console=False, hit_limit=hit_limit)
            return AgentResponse(
                text=stripped_text,
                model=model,  # this turn's snapshot — what actually priced the call
                input_tokens=usage_so_far["input_tokens"],
                output_tokens=usage_so_far["output_tokens"],
                cache_creation_input_tokens=usage_so_far["cache_creation_input_tokens"],
                cache_read_input_tokens=usage_so_far["cache_read_input_tokens"],
                cache_ttl=cache_ttl,
                charged_usd=sum(charged) if charged and None not in charged else None,
                tool_calls=tool_calls_made,
                tool_calls_detail=tool_calls_detail_made,
                hit_tool_round_limit=hit_limit,
                agent_label=agent_label,
                notes_read="\n\n".join(notes_read),
            )

        def final_text_or_raise(result: dict) -> str:
            """Handle a result that should be a final answer (finish_reason isn't tool_calls)."""
            if result["finish_reason"] == "length":
                # Cut off mid-answer — same failure AnthropicBackend guards on
                # its max_tokens stop_reason. Treating this as done would save a
                # truncated, broken question, so fail loudly instead — carrying
                # the billed usage so the router journals this call's real cost
                # (see ResponseCutOffError in agents/backend.py).
                raise ResponseCutOffError(
                    "The model's response was cut off (hit the max_tokens "
                    "limit) before finishing. The output would be incomplete "
                    "— increase max_tokens rather than using this result.",
                    agent_label=agent_label, model=model,
                    usage=usage_so_far, cache_ttl=cache_ttl,
                )
            if result["finish_reason"] in ("stop", None):
                if not (result["text"] or "").strip():
                    # Same failure AnthropicBackend guards as its no-text-block
                    # end_turn (see EmptyFinalReplyError): a successfully
                    # billed call with nothing usable in it. Guarded on both
                    # backends so the empty-reply protection doesn't quietly
                    # make one provider more reliable than the other — the
                    # exact asymmetry this project's model-agnostic goal
                    # forbids (see retry_with_backoff's docstring).
                    raise EmptyFinalReplyError(
                        "The model's final reply contained no text.",
                        agent_label=agent_label, model=model,
                        usage=usage_so_far, cache_ttl=cache_ttl,
                    )
                return result["text"]
            raise RuntimeError(f"Unexpected finish_reason from the model: '{result['finish_reason']}'.")

        def is_empty_final(result: dict) -> bool:
            """A final-looking reply with no text at all — the EmptyFinalReplyError shape, checked BEFORE extraction so it can be retried."""
            return result["finish_reason"] in ("stop", None) and not (result["text"] or "").strip()

        def append_assistant_tool_call_message(result: dict) -> None:
            """Record the assistant's tool-call turn back into `messages`, in OpenAI's shape, so the model sees its own request alongside the results."""
            messages.append({
                "role": "assistant",
                "content": result["text"] or None,
                "tool_calls": [
                    {
                        "id": call["id"],
                        "type": "function",
                        "function": {"name": call["name"], "arguments": call["arguments"]},
                    }
                    for call in result["tool_calls"]
                ],
            })

        # ONE free re-ask for an empty final reply, mirroring AnthropicBackend's
        # (see EmptyFinalReplyError in agents/backend.py for the live evidence
        # and why retry_with_backoff can never catch this).
        empty_final_retried = False

        # A Stop cuts the call short: what it was billed for so far goes on the
        # RunStopped, and agents/backend_router.py journals it (session 5, 2026-10-22).
        try:
            for round_index in range(max_tool_rounds):
                result = call_model(allow_tools=True)

                if result["finish_reason"] != "tool_calls":
                    if is_empty_final(result) and not empty_final_retried:
                        empty_final_retried = True
                        emit(
                            agent_label, "retry",
                            "The model's final reply contained no text at all — re-asking once "
                            "(a second empty reply fails the call for real).",
                        )
                        result = call_model(allow_tools=True)
                    # The re-ask may legitimately decide to use tools after all —
                    # then it falls through to the normal tool handling below.
                    if result["finish_reason"] != "tool_calls":
                        return build_response(final_text_or_raise(result), hit_limit=False)

                requested = [f"{c['name']}({c['arguments']})" for c in result["tool_calls"]]
                # A terminal tool completes the call — executed below, then
                # returned from; checked before the round limit so a decision on
                # the last round is not declined as a lookup (mirrors
                # AnthropicBackend).
                terminal_requested = any(c["name"] in terminal for c in result["tool_calls"])

                # A call that ends on a decision runs its last round's tools (AnthropicBackend).
                if round_index == max_tool_rounds - 1 and not terminal_requested and stop_when is None:
                    # Out of lookups. Same handling as AnthropicBackend: tell the
                    # model plainly, disable tools, and take one best-effort final
                    # answer — flagged, since it may be less complete.
                    emit(
                        agent_label, "tool_round_limit",
                        f"round limit reached — already fetched: {tool_calls_made or '(nothing yet)'}. "
                        f"Wanted: {requested}. Asking it to finish with what it has instead.",
                        tool_calls_made=list(tool_calls_made), requested=requested,
                    )
                    append_assistant_tool_call_message(result)
                    decline_message = DECLINED_AT_LIMIT
                    for call in result["tool_calls"]:
                        messages.append({
                            "role": "tool",
                            "tool_call_id": call["id"],
                            "content": decline_message,
                        })
                    final_result = call_model(allow_tools=False)
                    if is_empty_final(final_result) and not empty_final_retried:
                        empty_final_retried = True
                        emit(
                            agent_label, "retry",
                            "The model's final reply contained no text at all — re-asking once "
                            "(a second empty reply fails the call for real).",
                        )
                        final_result = call_model(allow_tools=False)
                    return build_response(final_text_or_raise(final_result), hit_limit=True)

                # Otherwise: run every requested tool call, hand each result back as
                # its own role:"tool" message, and loop again.
                append_assistant_tool_call_message(result)
                for call in result["tool_calls"]:
                    arguments = json.loads(call["arguments"]) if call["arguments"] else {}
                    description = f"{call['name']}({arguments})"
                    tool_calls_made.append(description)
                    tool_calls_detail_made.append({"name": call["name"], "input": arguments})
                    emit(agent_label, "tool_call", description, tool_name=call["name"], tool_input=arguments)
                    result_text = tool_executor(call["name"], arguments)
                    messages.append({
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": result_text,
                    })

                if terminal_requested or (stop_when is not None and stop_when()):
                    # Same contract as AnthropicBackend's terminal_requested block:
                    # the decision is recorded, the call is over, and any text the
                    # model wrote alongside the call is the reply.
                    return build_response(result["text"] or "", hit_limit=False)

                if round_index == max_tool_rounds - 1:
                    # Its last round ran and decided nothing: one final answer, tools off
                    # (mirrors AnthropicBackend).
                    emit(
                        agent_label, "tool_round_limit",
                        f"round limit reached after: {tool_calls_made}. Asking it to finish without tools.",
                        tool_calls_made=list(tool_calls_made), requested=requested,
                    )
                    messages.append({"role": "user", "content": LAST_ROUND_NOTE})
                    final_result = call_model(allow_tools=False)
                    if is_empty_final(final_result) and not empty_final_retried:
                        empty_final_retried = True
                        emit(
                            agent_label, "retry",
                            "The model's final reply contained no text at all — re-asking once "
                            "(a second empty reply fails the call for real).",
                        )
                        final_result = call_model(allow_tools=False)
                    return build_response(final_text_or_raise(final_result), hit_limit=True)

                # Another round follows. A note sent while it worked is read now: a
                # user message after the tool results (agents/agent_notes.py); not
                # before the return above, where the model would never see it.
                notes = take_notes(agent_label, start_of_call=False)
                if notes:
                    messages.append({"role": "user", "content": notes})
                    notes_read.append(notes)
        except RunStopped as stop:
            mark_stopped(stop, agent_label, model, stopped_usage(usage_so_far, partial), cache_ttl)
            raise
