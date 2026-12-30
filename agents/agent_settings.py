"""
The ONE place to change which model each agent uses and how hard it thinks.

WHY THIS FILE EXISTS:
Until now, every entry point spelled out its own four AnthropicBackend(...)
lines — run_planned_experiment.py, run_live_test.py and ui/app.py each had
a copy, and three single-agent scripts mirrored one line each. Seven places
kept in sync by hand, held together only by comments saying "matches
run_planned_experiment.py". Michele asked for one place instead: change
RECOMMENDED below and every entry point follows, because they now ask for
an agent BY NAME (AnthropicBackend(agent_name="author")) rather than
repeating a model and an effort.

TWO THINGS LIVE HERE, AND THE DIFFERENCE MATTERS:
1. RECOMMENDED — the settings every run starts from. This is the dial to
   turn by editing code: it is where both the model and the effort of every
   agent are decided.
2. live_settings() — the same values, but changeable while the app is running
   (the UI's controls write here — see ui/app.py; the terminal's /effort
   command writes here too — see agents/settings_command.py). RECOMMENDED
   is what it starts from, and what "reset" returns it to.

WHY live_settings() IS A FUNCTION AND NOT ONE SHARED OBJECT:
it used to be a single module-level LIVE_SETTINGS that everything imported.
That is correct for one person running one session in one process — and
silently wrong the moment this becomes a web service, because "Author's
effort" would be one value shared by every user at once: one person moving
their slider would move everyone else's, mid-run. So the settings now belong
to a session rather than to the process (see agents/session.py), and this
function hands back the ones belonging to whoever is running right now. For
a terminal run that is the one process-default session, so nothing changed.

EFFORT, MODEL, AND ENABLED ARE ALL CHANGEABLE AT ANY TIME, INCLUDING MID-RUN:
each takes effect on the agent's next turn (see agents/backend.py's
_resolve_for_turn) and never disturbs a turn already in flight — same
mechanism, same "next turn" boundary, for all three dials.

Model used to be restricted to "only between runs," enforced by the UI
graying out its dropdown for as long as a session existed. Lifted
2026-07-17 at Michele's request, once it was clear the restriction was
policy rather than mechanism: _resolve_for_turn() already read model fresh
every turn, identically to effort, so nothing had to change here to make a
live switch actually take effect. The one real cost, worth knowing rather
than hiding: prompt caching is keyed on model, so switching an agent's
model orphans its existing cache entry — its very next call pays a fresh,
uncached system-prompt write, then re-caches under the new model. That's a
one-time cost per switch, not a correctness problem, and it doesn't corrupt
cost reporting — AgentResponse.model already records which model priced
which call (see agents/pricing.py), so a run mixing two models for one
agent still totals correctly.

ENABLED (added 2026-07-17, see PROJECT_LOG.md's "Planner-owned per-agent
enable/disable" design) follows the same live-changeable pattern. Only an
agent whose agent.json says `can_switch_off` has a real switch
(TOGGLABLE_AGENTS below: the Author, and since 2026-10-22 the two
students) — Planner and Concierge
are structurally load-bearing (Planner runs the planning/approval
conversation this whole loop depends on; Concierge routes every session),
so disabling either would leave nothing to run it. Whether an agent runs at
all is checked once per orchestration step (see
agents/retrieved_authoring.py), not per API call — there's no "mid-turn"
concept for enabled the way there is for effort/model, since an agent
that's off simply isn't invoked that step.

WHY EFFORT IS SET PER AGENT AT ALL:
Effort buys thinking depth, and thinking costs both tokens and wall-clock
time. So it is worth paying where a mistake is silent and expensive to
unwind, and not worth paying where a human or a later step still catches
it. That reasoning held while cost was the main concern; the three live
tests on 2026-07-21/22 (see PROJECT_LOG.md) then measured wall-clock
directly and made speed the deciding factor instead — real per-call timing
showed Author/Concierge calls at `high`/`max` running minutes long, while
the exact same roles at `low` finished in 12-22 seconds each, with no drop
in end-to-end correctness once the concrete gaps that surfaced were closed
at the prompt level. That is the reasoning behind the four values below:
  - author    low     Its output ships into the question bank verbatim,
                      but the Planner plan it works from is now detailed
                      enough (see planner's own `medium` below) that
                      Author's job is closer to faithful execution than
                      open-ended judgment — confirmed empirically: `low`
                      Author passed STACK-API on the first attempt in
                      every live-test round observed so far. Worth
                      re-measuring now that the same `low` Author also owns
                      the PRT/qtest work the Reviewer used to do
                      (2026-07-31), which is the harder half of a question.
  - planner   medium  Bumped from `low` 2026-07-22: unlike the Author, a
                      Planner mistake propagates to every later call in the
                      session (its plan IS the `topic` every Retriever and
                      Author call reads) rather than being caught by the
                      STACK-API round-trip that backstops the build —
                      confirmed live the same day, when a `low` Planner
                      misdiagnosed a build failure and would have burned a
                      further round had the user not caught it. Highest
                      leverage point to keep sharp; Michele still steers it
                      live, so a slower plan-forming conversation is a
                      smaller wall-clock cost than a `low` Author one
                      anyway (few calls, not a per-round loop).
  - concierge low     Bumped to `medium` 2026-07-18 for "generation, not
                      classification" reasons that still hold in principle,
                      but the 2026-07-21/22 live tests found no correctness
                      gap at `low` (clean bank/issue/branch handling both
                      times) and a real, measured speed gain (single-digit-
                      to-teens-of-seconds turns vs. much longer at
                      `medium`) — revisit if a live test ever surfaces a
                      real Concierge mistake specifically traceable to
                      effort.

A NOTE ON HAIKU 4.5: agents/backend.py deliberately sends no effort at all
for a model with no effort levels in agents/model_registry.py, such as Haiku
4.5, which rejects the parameter outright (confirmed by a real 400 — see that
file). An effort set here for such an agent is therefore ignored, not an
error. Haiku 5.5 does take effort.
"""

import os
import threading
from dataclasses import dataclass, replace

from agents import agent_registry, model_registry
from agents.progress_log import emit
from agents.session import current_session

# Every agent that gets its own backend. Also the order the UI shows them
# in — pipeline order (who speaks first), not alphabetical, so the sliders
# read like the conversation they configure. Registered once, by each agent's
# definitions/agents/<agent>/agent.json (agents/agent_registry.py).
AGENT_NAMES = agent_registry.names()

# Claude's five effort levels, cheapest/fastest first. Kept here (re-exported
# from agents/model_registry.py) for the callers that still want Claude's
# canonical list by name — but effort is now a PER-MODEL question, not one
# global tuple: DeepSeek accepts only two levels, Haiku 4.5 none. Anything that
# validates or renders a specific agent's effort must ask the registry for
# THAT agent's model's levels (model_registry.effort_levels(model)), not read
# this. See set_effort below and ui/app.py.
EFFORT_LEVELS = model_registry.CLAUDE_EFFORT_LEVELS

# The models an agent can be set to, most capable first — this is what the
# UI's dropdown and the /model command offer. Derived from the model
# registry's own selectable list (agents/model_registry.py), which is now the
# single place a model and its capabilities are declared.
#
# THE INVARIANT BEHIND IT, UNCHANGED: every entry must have a price in
# agents/pricing.py, because estimate_cost_usd() RAISES on a model it doesn't
# know — and it runs at the end of a sitting, in agents/pipeline_runner.py. So
# an unpriced model offered here wouldn't fail when it was picked; the whole
# sitting would run, bill real money, and then crash on the way to reporting
# what it cost, taking the usage log with it. Adding a model is therefore a
# ModelSpec in the registry plus a price in pricing.py;
# tests/test_model_registry.py holds that invariant so the two can't drift.
#
# No longer Claude-specific: this is where a second provider (DeepSeek) shows
# up, exactly as the old comment here predicted it eventually would. Agents
# still only ever talk to the backend-neutral AgentBackend (see
# agents/backend.py); which concrete backend actually runs a chosen model is
# resolved by provider in agents/backend_router.py.
AVAILABLE_MODELS = model_registry.selectable_ids()

# The agents the person (or the Planner) may turn OFF: `can_switch_off` in
# their agent.json. Planner and Concierge are structurally load-bearing, and
# the Retriever is not a step you'd skip so much as one whose picks you might
# disagree with (turning it off would leave the Author with no cheat-sheets).
# Setting an agent back to enabled=True is always allowed for any agent: it's
# a no-op for the others, which is what lets LiveSettings.reset() restore
# every agent uniformly.
TOGGLABLE_AGENTS = agent_registry.switchable()

# How long Anthropic keeps a cache entry alive after it's written, cheapest
# first — see agents/backend.py and shared prompt-caching docs. Unlike
# effort/model/enabled, this is ONE dial for the whole session, not one per
# agent: every agent's system prompt shares the same cache-freshness
# tradeoff, and Michele's own framing for wanting this ("if I know I'm
# working for a long time, switch to 1h") is about the whole sitting, not
# about any one agent in particular.
#
# WHY 1H COSTS MORE, AND WHY THAT'S NOT JUST A UI LABEL:
# a cache WRITE costs 1.25x the normal input price at the 5-minute TTL,
# but 2x at the 1-hour TTL — see agents/pricing.py's CACHE_WRITE_MULTIPLIER_BY_TTL,
# which is the other half of this feature: without it, switching to 1h would
# silently under-report real cost, since the pricing table used to assume
# every cache write was priced the same regardless of TTL.
CACHE_TTLS = ("5m", "1h")
# Default is 1h, not the cheaper-per-write 5m (Michele's call, 2026-07-22):
# a live-test sitting routinely runs long enough (planning back-and-forth,
# a multi-round build loop, review) to blow past a 5-minute gap between
# calls, which forces a fresh (expensive) cache WRITE instead of a cheap
# cache READ — 1h's pricier write is worth it once a session's real call
# spacing is taken into account, not just the per-write sticker price.
DEFAULT_CACHE_TTL = "1h"

# THERE IS NO LONGER A REFERENCE-MODE SETTING (removed 2026-08-10).
# How agents get their STACK reference material is now one mechanism, not a
# choice: cheat-sheets chosen per question by the Retriever
# (agents/retriever.py) and pasted in, plus a hand-curated on-demand menu
# fetchable via the read_reference_file tool. See agents/reference_loader.py.
#
# The alternative was "rag" — automatic embedding + keyword hybrid retrieval,
# cross-encoder re-ranked, added 2026-07-22 so the two could be A/B compared.
# The comparison never ran, and by the time anyone looked the RAG indexed a
# corpus the pipeline had stopped using (the raw on-demand docs, not the
# cheat-sheets), so the A/B would have measured two things changing at once.
# Retired rather than repaired — see PROJECT_LOG.md, 2026-08-10, which records
# what it measured and what a rebuild should start from.


@dataclass(frozen=True)
class AgentSetting:
    """
    What one agent runs with. Frozen (immutable) on purpose: a caller that
    reads a setting gets a value it can hold on to for a whole turn without
    it changing underneath — which is exactly what agents/backend.py relies
    on to keep a turn already in flight running at the setting it started
    with.
    """
    model: str
    effort: str
    enabled: bool = True


# Sonnet 5.6 since 2026-12-30, at Sonnet 5.5's price: on eight requests of university mathematics both passed STACK, and
# 5.6's questions named the usual mistakes, followed a wrong first part through and mostly came right in one call
# (PROJECT_LOG.md, that day). Before it:
# Concierge/Planner/Author default to Claude Sonnet 5.5, the Retriever to
# Claude Haiku 5.5 — Michele's call, 2026-10-19, when both were added. Before
# that the trio ran on Grok 4.6 (2026-09-03, off a same-question A/B where it
# built the better artifact at about a quarter of Sonnet 5's cost); Grok
# stays one slider-move away per agent. Each role keeps the effort level it
# was already tuned to. Sonnet 5.5's levels are recalibrated from Sonnet 5's,
# so the same name may not be the same amount of thinking: a live test should
# confirm "low" is still enough for the Author. The values live in each
# agent's agent.json ("default", and "xai_only" for XAI_ONLY below).
RECOMMENDED = {
    agent.name: AgentSetting(model=agent.model, effort=agent.effort, enabled=agent.on_by_default)
    for agent in agent_registry.AGENTS
}


# ONE PROVIDER IS ENOUGH (Michele, 2026-10-08, desktop app step 3): a person
# with only an Anthropic key, or only an xAI key, gets every assistant on that
# provider. Since 2026-10-19 RECOMMENDED is all Claude, so it IS the
# Anthropic-only set (the same object, not a copy that could drift). With
# xAI alone the three main assistants keep their tuned effort levels and the
# reference picker gets xAI's small, fast model.
ANTHROPIC_ONLY = RECOMMENDED
XAI_ONLY = {
    agent.name: AgentSetting(model=agent.xai_model, effort=agent.xai_effort, enabled=agent.on_by_default)
    for agent in agent_registry.AGENTS
}


# OPENAI ONLY, OPENROUTER ONLY (2026-12-03). Derived, not written into each
# agent.json: an agent whose default is a small model (Haiku) gets the
# provider's small one, every other agent its main one, at the effort it is
# tuned to when that model has it, else the model's own default. Which models
# these are is a first choice, not a measured one (PROJECT_LOG.md, that day):
# - OpenAI: GPT-6.2 Sol for every agent. OpenAI's small models can't call
#   tools through the request shape this app speaks (agents/model_registry.py),
#   so the small agents get Sol too, at its lowest effort.
# - OpenRouter: GPT-6.2 Sol through OpenRouter for the main agents (the price
#   of our default, Sonnet 5.5), GLM-5.3 Flash for the small ones (the best
#   small open model the bench has measured, log 2026-11-05).
_SMALL_DEFAULTS = {"claude-haiku-5-5", "claude-haiku-4-5"}
ONE_KEY_MODELS = {
    # provider: (main model, small model, the small model's effort or None for the agent's own)
    "openai": ("gpt-6.2-sol", "gpt-6.2-sol", "low"),
    "openrouter": ("gpt-6.2-sol-openrouter", "glm-5.3-flash", None),
}


# The one model this process may call, whatever a pipeline, a person or the code picks; "" for any. For a server of testers,
# who are free to press everything: Finest's own models are Opus, and Small steps climbs to bigger ones (2026-12-29).
ONLY_MODEL = ""


def recommend_only(model: str) -> None:
    """This process's recommended settings, all on `model` (in place: every reader holds the same dict)."""
    from agents import model_registry
    levels = model_registry.effort_levels(model)
    for name, setting in list(RECOMMENDED.items()):
        effort = setting.effort if not levels or setting.effort in levels else model_registry.default_effort(model)
        RECOMMENDED[name] = replace(setting, model=model, effort=effort or setting.effort)


def _one_key_set(provider: str) -> dict:
    """Every assistant on one provider's models: see ONE_KEY_MODELS."""
    main, small, small_effort = ONE_KEY_MODELS[provider]
    chosen = {}
    for agent in agent_registry.AGENTS:
        is_small = agent.model in _SMALL_DEFAULTS
        model = small if is_small else main
        effort = (small_effort if is_small and small_effort else agent.effort)
        levels = model_registry.effort_levels(model)
        if levels and effort not in levels:
            effort = model_registry.default_effort(model)
        chosen[agent.name] = AgentSetting(model=model, effort=effort or agent.effort, enabled=agent.on_by_default)
    return chosen


OPENAI_ONLY = _one_key_set("openai")
OPENROUTER_ONLY = _one_key_set("openrouter")

# Which key's set wins when several are saved, first first: Claude, then Grok
# (as before 2026-12-03), then OpenAI, then OpenRouter. Each entry: the key's
# environment variable and the set it gives.
ONE_KEY_ORDER = (
    ("ANTHROPIC_API_KEY", ANTHROPIC_ONLY),
    ("XAI_API_KEY", XAI_ONLY),
    ("OPENAI_API_KEY", OPENAI_ONLY),
    ("OPENROUTER_API_KEY", OPENROUTER_ONLY),
)


def _key_environment(environ=None):
    """
    Where the AI keys are read from: `environ` when given (tests), otherwise
    this process's environment, where the desktop app puts the keys it holds
    (webapp/server/desktop.py) and .env puts a developer's.
    """
    if environ is None:
        # A developer's keys may still be only in .env (each agent module loads
        # it when it needs a key); in the desktop app load_dotenv is switched off.
        from dotenv import load_dotenv

        load_dotenv(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env"))
        environ = os.environ
    return environ


def has_any_key(environ=None) -> bool:
    """
    Whether any AI key is set up: Anthropic's, or the key of any vendor a
    model in agents/model_registry.py names. The web app's chat (issue #6)
    asks this before starting an agent, so a person with no key is told to
    add one instead of seeing a crash.
    """
    environ = _key_environment(environ)
    names = {"ANTHROPIC_API_KEY"} | {model_registry.spec(model).api_key_env for model in model_registry.known_ids()}
    return any(environ.get(name) for name in names if name)


def recommended_for_keys(environ=None) -> dict:
    """
    The recommended settings for the AI keys this process has: the set of the
    first saved key in ONE_KEY_ORDER (Claude's when its key is there, whatever
    else is), or RECOMMENDED with none (then no assistant runs anyway). Read
    from the environment, where the desktop app puts the keys it holds
    (webapp/server/desktop.py) and .env puts a developer's.
    """
    environ = _key_environment(environ)
    for key_env, chosen in ONE_KEY_ORDER:
        if environ.get(key_env):
            return chosen
    return RECOMMENDED


class LiveSettings:
    """
    The per-agent settings ONE session is currently using, changeable mid-run.

    One of these belongs to each session (agents/session.py builds it), not to
    the process — so two sessions cannot see each other's sliders. Reach for
    live_settings() below rather than building one of these directly; a
    second one for the same session would be a second source of truth, which
    is the exact thing this file exists to remove.

    WHY THIS IS LOCKED:
    The UI reads and writes these from Streamlit's own thread while the
    pipeline reads them from the background thread running the agents (see
    ui/app.py) — two threads, genuinely at the same time, sharing ONE
    session. (Two different sessions never share one of these at all, which
    is a separate concern from this lock — see agents/session.py.) The lock
    is what makes "read a setting" and "replace a setting" indivisible, so a
    reader can never catch a half-applied change.
    """

    def __init__(self, defaults: dict):
        # Reentrant: a setter reads what the agent runs on now (get) while it holds the lock.
        self._lock = threading.RLock()
        self._by_agent = dict(defaults)
        self._cache_ttl = DEFAULT_CACHE_TTL
        # What was changed during this session, agent -> {"model", "effort", "on"}: it wins over the pipeline's choice.
        self._said_here = {}
        # The session's way of working (agents/session.py puts it here): which pipeline's choices count.
        self.way = None

    def get(self, agent_name: str) -> AgentSetting:
        """The settings `agent_name` should use right now."""
        require_known_agent(agent_name)
        with self._lock:
            return self._now(agent_name, self._pipelines_choices())

    def all(self) -> dict:
        """Every agent's current settings, as a plain snapshot dict."""
        with self._lock:
            choices = self._pipelines_choices()
            return {agent: self._now(agent, choices) for agent in self._by_agent}

    def settled(self) -> None:
        """What was set so far is the person's usual choice (their Settings), so a pipeline's own goes over it."""
        with self._lock:
            self._said_here = {}

    def _pipelines_choices(self) -> dict:
        """The models, efforts and switches of the pipeline at work, {agent: {...}} (agents/pipelines.py)."""
        from agents import pipelines
        return pipelines.assistants_of(pipelines.at_work(self.way.mode if self.way else ""))

    def _now(self, agent_name: str, choices: dict) -> AgentSetting:
        """
        What `agent_name` runs on: what was said in this session, else the pipeline's choice, else the person's
        settings. A pipeline's model whose key isn't here is passed over (one brought in from somebody else), and an
        effort the model doesn't have becomes the model's own default, so the two never disagree.
        """
        own = self._by_agent[agent_name]
        choice = {key: value for key, value in choices.get(agent_name, {}).items()
                  if key not in self._said_here.get(agent_name, ())}
        if ONLY_MODEL:
            own, choice = replace(own, model=ONLY_MODEL), {**choice, "model": ONLY_MODEL}
        if not choice:
            return own
        model, effort = own.model, choice.get("effort", own.effort)
        if "model" in choice:
            from agents.api_keys import missing_key_message
            if missing_key_message(choice["model"]):
                effort = own.effort
            else:
                model = choice["model"]
        levels = model_registry.effort_levels(model)
        if levels and effort not in levels:
            effort = model_registry.default_effort(model)
        return AgentSetting(model=model, effort=effort, enabled=choice.get("on", own.enabled))

    def _say(self, agent_name: str, setting: AgentSetting, *what: str) -> None:
        self._by_agent[agent_name] = setting
        self._said_here.setdefault(agent_name, set()).update(what)

    def set_effort(self, agent_name: str, effort: str) -> bool:
        """
        Change one agent's effort from now on. Returns True if this actually
        changed anything (False if it was already set to `effort`), so a
        caller can stay quiet rather than announcing a non-event.

        Rejects an unknown agent or level rather than storing it: an invalid
        effort would otherwise sit here harmlessly until the next real call,
        then fail as a 400 from the API mid-run, after the run had already
        spent money getting there.

        "Valid" is now PER MODEL, not one global list: the level is checked
        against whatever the agent's CURRENT model actually accepts (Claude's
        five, DeepSeek's two, or — for a model like Haiku that takes no effort
        at all — none, which refuses every level with a clear message rather
        than storing one the API would ignore).
        """
        require_known_agent(agent_name)
        with self._lock:
            current = self.get(agent_name)
            valid_levels = model_registry.effort_levels(current.model)
            if not valid_levels:
                raise ValueError(
                    f"'{current.model}' takes no effort setting — it ignores the "
                    f"parameter, so there's nothing to set for {agent_name}."
                )
            if effort not in valid_levels:
                raise ValueError(
                    f"Unknown effort level '{effort}' for {current.model}. "
                    f"Valid levels: {', '.join(valid_levels)}."
                )
            if current.effort == effort:
                return False
            self._say(agent_name, replace(self._by_agent[agent_name], effort=effort), "effort")
        # Outside the lock: emit() writes to a file, and nothing about that
        # needs to hold up another thread's read.
        #
        # Logged rather than applied silently because it changes how the
        # rest of the run behaves and what it costs — a session where Author
        # was quietly turned down halfway through would otherwise be
        # indistinguishable, afterwards, from one that ran at "high"
        # throughout. It also means the UI shows the change in its own
        # transcript for free (ui/app.py renders unknown events as a status
        # line), with no extra plumbing.
        emit(
            agent_name, "effort_changed",
            f"effort {current.effort} -> {effort} (applies from this agent's next turn)",
            previous_effort=current.effort, new_effort=effort,
        )
        return True

    def set_model(self, agent_name: str, model: str) -> bool:
        """
        Change which model one agent runs on, from now on. Returns True if
        this actually changed anything, same as set_effort.

        Live-changeable at any time, including mid-run — see this module's
        docstring for why that's safe (the backend already resolves model
        per turn, same as effort) and what it costs (one uncached call on
        that agent's next turn, as its prompt cache re-keys to the new
        model).

        Rejects a model that isn't in AVAILABLE_MODELS, which is the same
        thing as rejecting one agents/pricing.py can't price — otherwise the
        failure surfaces only after a whole sitting has been paid for, when
        the cost report it can't produce brings the run down at the end.

        RECONCILES EFFORT TO THE NEW MODEL, because effort is now per-model
        and the two must never disagree. If the agent's current effort isn't
        one the new model accepts (a Planner at Claude's "low" moving to
        DeepSeek, which has no "low"), the effort is snapped to the new
        model's default_effort and that snap is logged too — so the stored
        effort is ALWAYS valid for the stored model, and a live model switch
        can never leave behind an effort that would 400 on the next call. A
        model that takes no effort at all (Haiku) leaves the effort untouched:
        it's inert there, and keeping it means switching back to a Claude
        model that DOES use effort restores the level the user last chose.
        """
        require_known_agent(agent_name)
        if model not in AVAILABLE_MODELS:
            raise ValueError(
                f"Unknown model '{model}'. Available: {', '.join(AVAILABLE_MODELS)}. "
                f"To add one, give it a ModelSpec in agents/model_registry.py and a "
                f"price in agents/pricing.py."
            )
        snapped_from = None
        with self._lock:
            current = self.get(agent_name)
            if current.model == model:
                return False
            new_effort = current.effort
            valid_levels = model_registry.effort_levels(model)
            if valid_levels and current.effort not in valid_levels:
                new_effort = model_registry.default_effort(model)
                snapped_from = current.effort
            self._say(agent_name, replace(self._by_agent[agent_name], model=model, effort=new_effort), "model", "effort")
        emit(
            agent_name, "model_changed",
            f"model {current.model} -> {model}",
            previous_model=current.model, new_model=model,
        )
        # Logged as its own event so a cost/behaviour change is never silent —
        # same reasoning as set_effort's own emit(). Only fires when the switch
        # actually forced the effort to move.
        if snapped_from is not None:
            emit(
                agent_name, "effort_changed",
                f"effort {snapped_from} -> {new_effort} (auto-adjusted — {model} "
                f"doesn't accept '{snapped_from}')",
                previous_effort=snapped_from, new_effort=new_effort,
            )
        return True

    def all_on(self, model: str) -> None:
        """Every assistant on `model` from its next turn: the person's choice in the top bar, on a conversation already open. Nothing is written in it."""
        if model not in AVAILABLE_MODELS:
            raise ValueError(f"Unknown model '{model}'.")
        levels = model_registry.effort_levels(model)
        with self._lock:
            for agent_name in AGENT_NAMES:
                effort = self.get(agent_name).effort
                if levels and effort not in levels:
                    effort = model_registry.default_effort(model)
                self._say(agent_name, replace(self._by_agent[agent_name], model=model, effort=effort), "model", "effort")

    def set_enabled(self, agent_name: str, enabled: bool) -> bool:
        """
        Turn one agent on or off, from now on. Returns True if this actually
        changed anything, same as set_effort/set_model.

        Only the Author (TOGGLABLE_AGENTS) can actually be turned OFF —
        see this module's docstring. Turning an agent ON is always accepted,
        even for a non-togglable one, since it's a no-op there — that's what
        lets reset() restore every agent the same way without special-casing
        which ones have a real switch.

        Whether an agent runs at all is checked once per orchestration step
        (agents/retrieved_authoring.py), not per API call, so a change here
        takes effect at that step's next check — there's no "mid-turn"
        concept for this the way there is for effort/model.
        """
        require_known_agent(agent_name)
        if not enabled and agent_name not in TOGGLABLE_AGENTS:
            raise ValueError(
                f"'{agent_name}' can't be disabled — only {', '.join(TOGGLABLE_AGENTS)} "
                f"have a real on/off switch."
            )
        with self._lock:
            current = self.get(agent_name)
            if current.enabled == enabled:
                return False
            self._say(agent_name, replace(self._by_agent[agent_name], enabled=enabled), "on")
        emit(
            agent_name, "enabled_changed",
            f"{'enabled' if enabled else 'disabled'} (applies from this agent's next step)",
            enabled=enabled,
        )
        return True

    def cache_ttl(self) -> str:
        """This session's current cache TTL — "5m" or "1h". See CACHE_TTLS above."""
        with self._lock:
            return self._cache_ttl

    def set_cache_ttl(self, ttl: str) -> bool:
        """
        Change how long this session's prompt cache entries stay warm, from
        now on. Returns True if this actually changed anything, same as
        set_effort/set_model/set_enabled.

        Unlike those three, this isn't per-agent — it's read directly by
        agents/backend.py's generate() for every agent's call, so one switch
        here covers Author, Retriever, Planner, and Concierge together.

        Rejects anything not in CACHE_TTLS rather than storing it, same
        reasoning as set_effort/set_model: an invalid value would otherwise
        sit here harmlessly until the next real call, then fail as a 400
        from the API mid-run.
        """
        if ttl not in CACHE_TTLS:
            raise ValueError(
                f"Unknown cache TTL '{ttl}'. Valid values: {', '.join(CACHE_TTLS)}."
            )
        with self._lock:
            if self._cache_ttl == ttl:
                return False
            previous = self._cache_ttl
            self._cache_ttl = ttl
        # "pipeline" rather than any one agent's name: this dial affects every
        # agent's next call, not one agent's, same convention used elsewhere
        # for whole-sitting events (see agents/planned_authoring.py).
        emit(
            "pipeline", "cache_ttl_changed",
            f"cache TTL {previous} -> {ttl} (applies from each agent's next call)",
            previous_cache_ttl=previous, new_cache_ttl=ttl,
        )
        return True

    def reset(self) -> None:
        """
        Put every agent back to RECOMMENDED — every dial — by assigning the
        recommended setting directly, in one locked step.

        Direct assignment rather than replaying set_model + set_effort because
        effort is validated per model: a recommended model that takes no effort
        at all (Haiku, the retriever's default) would make set_effort(the
        recommended effort) refuse. Assigning the frozen AgentSetting restores
        the exact (model, effort, enabled) triple for every agent whatever its
        model accepts, and can't half-fail partway through the way a sequence
        of validated setters could.
        """
        with self._lock:
            for agent_name, setting in RECOMMENDED.items():
                self._by_agent[agent_name] = setting
            self._said_here = {}
        self.set_cache_ttl(DEFAULT_CACHE_TTL)


def require_known_agent(agent_name: str) -> None:
    """
    Raise unless `agent_name` is one this project actually has. Public
    because agents/backend.py checks it too, at construction time — so a
    typo'd agent name fails when the backend is built, rather than on the
    first billed call it makes.
    """
    if agent_name not in RECOMMENDED:
        raise ValueError(
            f"Unknown agent '{agent_name}'. Valid agents: {', '.join(AGENT_NAMES)}."
        )


def live_settings() -> LiveSettings:
    """
    The settings belonging to whoever is running right now.

    Call this every time rather than holding the result: which session is
    running can change between two calls (in a web service, between two
    requests), and a LiveSettings captured once would pin that caller to one
    user's settings forever. The one exception is a single agent turn, which
    deliberately snapshots what it resolves and holds it for the whole turn —
    see agents/backend.py's _resolve_for_turn() for why.
    """
    return current_session().settings
