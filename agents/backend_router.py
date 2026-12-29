"""
One backend per agent that routes each call to the right provider.

WHY THIS FILE EXISTS:
Two things are both true and, without this, in tension:
1. An agent's model can be changed live, mid-run, by moving a slider or typing
   /model — and the change must take effect on the agent's next turn. The whole
   settings design rests on this (see agents/agent_settings.py and
   agents/backend.py's _resolve_for_turn); the four backends are built once when
   a session starts and are never rebuilt when a setting moves.
2. A model now belongs to one of two providers (Anthropic or OpenAI-compatible/
   DeepSeek — see agents/model_registry.py), each served by a DIFFERENT concrete
   backend (AnthropicBackend vs OpenAICompatibleBackend).

If an agent could be switched from Claude to DeepSeek mid-run but its backend
was fixed at construction, that switch would either be ignored or would send a
DeepSeek model to the Anthropic API. So the thing built once per agent is this
router: it holds one of EACH concrete backend and, per call, looks at which
model the agent is currently set to and delegates to the matching one. Building
both up front costs nothing — the DeepSeek client is built lazily on first real
use (see OpenAICompatibleBackend), so a Claude-only session never needs a
DeepSeek key just because a router exists.

Every entry point builds its pipeline backends through build_backend() below
instead of naming a concrete backend, which is the one-line change that lets any
agent run on any provider's model. Agents still see only the neutral
AgentBackend interface — they never learn a router exists.
"""

import contextlib
import contextvars
import time
from typing import Callable, Optional

from agents import model_registry
from agents.agent_settings import live_settings, require_known_agent
from agents.backend import (
    AgentBackend,
    AgentResponse,
    AnthropicBackend,
    EmptyFinalReplyError,
    ResponseCutOffError,
)
from agents.openai_backend import OpenAICompatibleBackend
from agents.event_stream import COST
from agents import ai_account
from agents.pipeline_usage_log import journal_call, journal_failed_call
from agents.progress_log import emit_run_event
from agents.run_control import RunStopped


class RoutingBackend(AgentBackend):
    """
    An AgentBackend that forwards each generate() call to whichever concrete
    backend serves the agent's currently-selected model. Same interface and
    same AgentResponse as either concrete backend, so it's a drop-in wherever
    one of them used to be constructed.
    """

    def __init__(
        self,
        agent_name: Optional[str] = None,
        model: Optional[str] = None,
        effort: Optional[str] = None,
        api_key: Optional[str] = None,
    ):
        """
        agent_name / model / effort / api_key mean exactly what they do on the
        concrete backends, and are passed straight through to both — so a pin
        (a one-off experiment fixing a model/effort) still works, and still
        wins over the live settings, whichever provider it lands on.
        """
        if agent_name is not None:
            require_known_agent(agent_name)  # fail now, not on the first billed call
        self.agent_name = agent_name
        self.pinned_model = model
        self.pinned_effort = effort
        self._api_key = api_key
        # Each built on its first real use, then kept; each resolves model/effort
        # live per turn on its own, so nothing here is rebuilt when a slider moves.
        # The Anthropic api_key is the session/Anthropic key; each OpenAI-compatible
        # vendor's key (DeepSeek's, xAI's) is resolved separately inside
        # OpenAICompatibleBackend, per model, with its own lazy client. Not built up
        # front since 2026-11-25: a sitting run from the person's CLI
        # (agents/client_models.py) never uses either, and building the Anthropic
        # client with no key set fails.
        self._anthropic_backend: Optional[AgentBackend] = None
        self._openai_backend: Optional[AgentBackend] = None

    @property
    def _anthropic(self) -> AgentBackend:
        if self._anthropic_backend is None:
            self._anthropic_backend = AnthropicBackend(
                agent_name=self.agent_name, model=self.pinned_model, effort=self.pinned_effort, api_key=self._api_key
            )
        return self._anthropic_backend

    @_anthropic.setter
    def _anthropic(self, backend: AgentBackend) -> None:
        self._anthropic_backend = backend

    @property
    def _openai(self) -> AgentBackend:
        if self._openai_backend is None:
            self._openai_backend = OpenAICompatibleBackend(
                agent_name=self.agent_name, model=self.pinned_model, effort=self.pinned_effort
            )
        return self._openai_backend

    @_openai.setter
    def _openai(self, backend: AgentBackend) -> None:
        self._openai_backend = backend

    def _resolve_model(self) -> str:
        """
        Which model this agent would use for a call right now — a pin if one
        was given, else the live setting, else (no agent named) the Anthropic
        fallback. Only the model is needed here; each concrete backend still
        resolves the full model+effort itself when it actually runs.
        """
        if self.pinned_model:
            return self.pinned_model
        if self.agent_name is None:
            return AnthropicBackend.FALLBACK_MODEL
        return live_settings().get(self.agent_name).model

    def _select_backend(self) -> AgentBackend:
        """
        The concrete backend for this agent's current model. Exposed as its own
        method (not inlined into generate) so a test can assert the routing
        decision directly — mirroring how test_agent_settings.py checks
        _resolve_for_turn — without making a billed call.
        """
        if model_registry.provider(self._resolve_model()) == model_registry.OPENAI_COMPATIBLE:
            return self._openai
        return self._anthropic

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
        # A sitting run from the person's own CLI (agents/client_models.py): the call goes to their
        # model, not to a provider, unbilled here and unjournaled. In the MCP server's process no call
        # may reach a provider at all, so one that arrives with no sitting to take it is refused.
        from agents import client_models
        hub = client_models.current_hub()
        if hub is not None:
            return hub.generate(
                system_prompt=system_prompt, user_message=user_message, tools=tools,
                tool_executor=tool_executor, max_tool_rounds=max_tool_rounds, agent_label=agent_label,
                conversation_history=conversation_history, system_prompt_tail=system_prompt_tail,
                strip_code_fence=strip_code_fence, emit_event=emit_event, terminal_tools=terminal_tools,
                stop_when=stop_when, images=images,
            )
        if client_models.client_only():
            raise client_models.NoClientModel(
                f"The {agent_label}'s model call has no CLI to do it, and this process never calls a "
                f"provider's API (agents/client_models.py): nothing was billed.")
        # Real wall-clock, not inferred from token counts — every live call
        # from every entry point passes through here regardless of provider
        # (see AgentResponse.duration_seconds's own docstring for why this
        # is the one place to time, and PROJECT_LOG.md, 2026-07-22, for why
        # it was added: this project's only prior timing was one total per
        # whole sitting, so no per-call speed claim had ever been measured).
        # An image goes only to a model whose vendor documents image input:
        # refused here, before anything is billed, rather than as the
        # vendor's own error mid-call. Passed on only when there is one, so
        # a backend written before images existed never sees the argument.
        extra = {}
        if images:
            model = self._resolve_model()
            if not model_registry.reads_images(model):
                raise ValueError(f"{model_registry.spec(model).display_name} can't read images.")
            extra["images"] = images
        start = time.time()
        try:
            response = self._select_backend().generate(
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
                **extra,
            )
        except (EmptyFinalReplyError, ResponseCutOffError) as error:
            # The call failed AFTER being billed (a valid HTTP response with
            # no usable text — still empty after the backend's own free
            # re-ask — or one cut off by the max_tokens ceiling) — journal
            # what it actually cost before letting the error continue to the
            # crash boundary. Without this, the exact calls that trigger
            # crashes were the ones no cost record ever saw (confirmed live
            # 2026-08-13, three identical Retriever crashes; again 2026-09-01,
            # an Author call cut off after a full 32K-token output budget,
            # the priciest call of its sitting and the only one unrecorded).
            # Same one-place-to-record reasoning as journal_call below.
            duration_seconds = time.time() - start
            cost_usd = journal_failed_call(error, duration_seconds=duration_seconds)
            _report_cost(getattr(error, "agent_label", "") or agent_label, getattr(error, "billed_model", ""),
                         cost_usd, duration_seconds)
            raise
        except RunStopped as stop:
            # A call cut short by Stop was billed for what it had done (log
            # 2026-10-22, session 5; moved there from session 1). The backend
            # put that on the RunStopped (agents/backend.py's mark_stopped):
            # one row, "<agent> (stopped)". Nothing when nothing was billed.
            journal_failed_call(stop, duration_seconds=time.time() - start)
            raise
        except Exception as error:   # refused for credit: said beside the box where one asks (agents/ai_account.py)
            if ai_account.for_credit(error):
                ai_account.call_failed(self._resolve_model(), error)
            raise
        ai_account.call_worked(response.model)
        response.duration_seconds = time.time() - start
        # Journal the call NOW, not at the end of the sitting. Confirmed live
        # twice on 2026-08-01: pipeline_usage_log.csv is only written by
        # run_and_report() once everything is over, so a crash mid-sitting
        # (an invented branch name, then a GitHub 503 on push) left ZERO rows
        # and the whole run's cost was unrecoverable — the responses are
        # locals inside run_planned_pipeline, so no try/finally further out
        # can reach them. This is the one place every real call passes
        # through, so it is the only place a record can be made durable.
        cost_usd = journal_call(response)
        _report_cost(response.agent_label, response.model, cost_usd, response.duration_seconds)
        return response


def _report_cost(agent: str, model: str, cost_usd: Optional[float], duration_seconds: float) -> None:
    """
    One "cost" event on the session's live stream (agents/event_stream.py)
    for a call that was billed, so a front end could show a running cost.
    The UI doesn't, for now (Michele, cleanup review D2). Nothing when the
    journal couldn't price the call.
    """
    if cost_usd is None:
        return
    emit_run_event(COST, agent=agent, model=model, cost_usd=cost_usd, seconds=round(duration_seconds, 2))


# Stand-in backends by agent name, for a run that must call no model (the stand-in server's scripted sitting,
# webapp/server/scripted_sitting.py). An agent built deep inside the pipeline by name, as the docs finder and
# readers are, gets its stand-in instead of a real client: since 2026-11-26 ours really calls them in the app.
_STAND_INS = contextvars.ContextVar("stand_in_backends", default=None)


@contextlib.contextmanager
def stand_in_backends(backends: dict):
    """While inside, build_backend(agent_name=X) returns backends[X] for each X given (in this thread's context
    and the threads that copy it)."""
    token = _STAND_INS.set({**(_STAND_INS.get() or {}), **backends})
    try:
        yield
    finally:
        _STAND_INS.reset(token)


def build_backend(
    agent_name: Optional[str] = None,
    model: Optional[str] = None,
    effort: Optional[str] = None,
    api_key: Optional[str] = None,
) -> AgentBackend:
    """
    The one call every entry point uses to build an agent's backend. Returns a
    RoutingBackend so the agent can run on any provider's model and switch
    between them live. Signature mirrors the concrete backends' constructors so
    it's a direct replacement for AnthropicBackend(agent_name=...). Inside
    stand_in_backends, a named agent's stand-in instead.
    """
    stand_ins = _STAND_INS.get()
    if stand_ins and agent_name in stand_ins:
        return stand_ins[agent_name]
    from agents import agent_settings
    return RoutingBackend(agent_name=agent_name, model=model and (agent_settings.ONLY_MODEL or model), effort=effort, api_key=api_key)
