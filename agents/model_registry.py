"""
The ONE place that says what each model can do — its provider, how many
effort levels it accepts, and whether the caching dial applies to it.

WHY THIS FILE EXISTS:
Until now, three facts about "the models" lived as flat, global tuples in
agents/agent_settings.py — EFFORT_LEVELS (five, the ones Claude Sonnet 5
accepts), AVAILABLE_MODELS (a list of names), and the assumption that the
5m/1h cache dial applies to everything. That was fine while every model was
a Claude model that worked the same way. It stops being fine the moment a
second provider is added whose models genuinely differ:

  - DeepSeek V4 Pro accepts only TWO graded effort levels ("high"/"max"),
    not Claude's five.
  - Claude Haiku 4.5 accepts NO effort parameter at all.
  - DeepSeek caches automatically, with no 5-minute/1-hour choice to make —
    so the cache-freshness dial is meaningless for it (see
    agents/agent_settings.py's CACHE_TTLS and agents/pricing.py).

So "which effort levels are valid" and "does the cache dial apply" are not
one global answer anymore — they are per-model answers. This file is where a
model declares them, and the rest of the code (the sliders in ui/app.py, the
/effort and /cache commands in agents/settings_command.py, the validation in
agents/agent_settings.py) asks HERE instead of reading a global tuple.

WHAT LIVES HERE VS. WHAT LIVES IN agents/pricing.py:
This file holds a model's *capabilities* (provider, effort levels, caching
style as the UI sees it). agents/pricing.py holds a model's *price*. They are
kept deliberately separate — pricing is real-world money data with no bearing
on how the agents work (see that file's own docstring) — and the two are
cross-checked by tests rather than by importing one into the other, the same
discipline this project already uses between pricing.py and agent_settings.py.

ADDING A MODEL IS STILL A SMALL, LOCAL CHANGE: add one ModelSpec below and one
price in agents/pricing.py. tests/test_model_registry.py holds the invariant
that every selectable model here is priceable there, so the two can't drift.
"""

from dataclasses import dataclass
from typing import Optional

# The provider tags a model can carry. A provider is "who to talk to and in
# what shape" — it decides which backend actually makes the call
# (see agents/backend_router.py): "anthropic" -> AnthropicBackend, and
# "openai_compatible" -> OpenAICompatibleBackend (DeepSeek, and any other
# model that speaks the OpenAI ChatCompletions shape).
ANTHROPIC = "anthropic"
OPENAI_COMPATIBLE = "openai_compatible"

# Claude's five effort levels, cheapest/fastest first — the order is what
# makes a slider a slider (see ui/app.py) rather than a dropdown, so keep it
# sorted by how hard the model works. Shared by every Claude model but Haiku 4.5.
CLAUDE_EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")

# DeepSeek V4 Pro's graded reasoning effort. It exposes exactly two levels
# through its `reasoning_effort` parameter — "high" (its default thinking
# depth) and "max" (maximum) — plus a non-thinking mode this project doesn't
# use (our authoring work always wants reasoning). Deliberately NOT mapped
# onto Claude's five: Michele's call is that the slider should show a model's
# REAL states, not a made-up 5->2 translation (see PROJECT_LOG.md).
DEEPSEEK_EFFORT_LEVELS = ("high", "max")

# Grok 4.6's graded reasoning effort — xAI's `reasoning_effort` accepts
# exactly these four, default "high" (per docs.x.ai, verified 2026-09-03).
# Pleasantly, they're real named states almost identical to Claude's ladder
# (minus "max"), so the same no-translation rule holds with no compromise.
GROK_EFFORT_LEVELS = ("low", "medium", "high", "xhigh")

# OpenRouter's reasoning effort. Its API accepts a longer list ("minimal" up
# to "max", per openrouter.ai/docs, checked 2026-09-30) and translates each
# into the model's own control; we offer the three every reasoning model
# there honours, rather than rungs some models would quietly collapse.
OPENROUTER_EFFORT_LEVELS = ("low", "medium", "high")

# OpenAI's own API (added 2026-12-03). GPT-6.2 Astra and Sol accept these five
# (developers.openai.com/api/docs/models, read that day); both refuse "none".
# Real named states, so no translation, the same rule as Grok's.
OPENAI_EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")

# Every model reached on OpenAI's own API shares these connection facts.
_OPENAI = dict(
    provider=OPENAI_COMPATIBLE,
    effort_levels=OPENAI_EFFORT_LEVELS,
    default_effort="medium",    # OpenAI's documented default on its GPT-6 pages
    supports_cache_ttl=False,   # automatic caching, 30 minutes by default: no dial here
    api_key_env="OPENAI_API_KEY",
    api_key_url="https://platform.openai.com/api-keys",
    base_url_env="OPENAI_BASE_URL",
    default_base_url="https://api.openai.com/v1",
    # OpenAI's reasoning models take the output budget as max_completion_tokens:
    # its API reference calls max_tokens deprecated and not compatible with
    # its reasoning models. Not yet tried with a real call (no OpenAI key here).
    output_limit_param="max_completion_tokens",
    reads_images=True,          # text and image input, on both model pages
    max_output_tokens=64000,    # their ceiling is 128,000; 64000 matches the Claude side
)

# One gateway, one key, many open-weight models: every OpenRouter entry below
# shares these connection facts.
_OPENROUTER = dict(
    provider=OPENAI_COMPATIBLE,
    effort_levels=OPENROUTER_EFFORT_LEVELS,
    default_effort="high",
    supports_cache_ttl=False,   # caching is automatic, per host, no TTL to pick
    api_key_env="OPENROUTER_API_KEY",
    base_url_env="OPENROUTER_BASE_URL",
    default_base_url="https://openrouter.ai/api/v1",
    api_key_url="https://openrouter.ai/keys",
)

# Small models run on the person's OWN COMPUTER by a local server (LM Studio,
# Ollama, llama.cpp): every such entry below shares these connection facts.
# One address for all of them, because one local server holds several models
# and tells them apart by name. No default address, as for the self-hosted
# Qwen: a value that belongs to one machine lives in .env (CLAUDE.md,
# "Infrastructure"), and a run with it unset stops with a message naming it.
_LOCAL = dict(
    provider=OPENAI_COMPATIBLE,
    effort_levels=(),           # thinking on or off, no graded effort: no slider
    default_effort=None,
    supports_cache_ttl=False,   # nothing to tune on a server you run yourself
    api_key_env="LOCAL_MODEL_API_KEY",
    api_key_optional=True,      # a local server usually runs without one
    base_url_env="LOCAL_MODEL_BASE_URL",
    default_base_url=None,
)


@dataclass(frozen=True)
class ModelSpec:
    """
    Everything the non-pricing parts of this project need to know about one
    model. Frozen (immutable) because a spec is a fixed fact about a model,
    not something any run should be able to edit underneath another.
    """
    # The exact model id the API expects (and this project stores in settings
    # and cost logs), e.g. "claude-sonnet-5" or "deepseek-v4-pro".
    id: str
    # A human-friendly name for the UI dropdown. Kept short.
    display_name: str
    # Which backend makes the call — see ANTHROPIC / OPENAI_COMPATIBLE above.
    provider: str
    # The effort levels this model accepts, cheapest first. EMPTY means the
    # model takes no effort parameter at all (Claude Haiku) — the UI draws no
    # working slider for it, and /effort refuses to set one, rather than
    # offering a control that silently does nothing.
    effort_levels: tuple = ()
    # What to snap an agent's effort to when it switches TO this model and its
    # current effort isn't one this model accepts — e.g. a Planner at Claude's
    # "low" moving to DeepSeek (which has no "low") lands on "high". None for a
    # model with no effort levels (nothing to snap to, and nothing reads it).
    default_effort: Optional[str] = None
    # Whether the 5m/1h cache-freshness dial means anything for this model.
    # True for Claude (Anthropic prices a cache write differently per TTL —
    # see agents/pricing.py). False for DeepSeek, which caches automatically
    # with no TTL to choose: the dial is disabled in the UI when no model in
    # the session supports it (Michele's call — see ui/app.py).
    supports_cache_ttl: bool = True
    # The HTTP header, if any, that this model's vendor uses to route one
    # conversation's requests to the same server so its automatic prompt
    # cache can actually be hit. xAI's cache is PER SERVER — its docs say to
    # "always set x-grok-conv-id" (a UUID or the app's session id), because
    # without it requests bounce between servers and miss even on a
    # byte-identical prefix (docs.x.ai, verified 2026-09-03; the probe in
    # scripts/run_grok_cache_probe.py measured it). None for a vendor whose cache
    # needs no such hint (DeepSeek) and for Anthropic, whose caching is
    # explicit breakpoints, not routing. The OpenAI-compatible backend sends
    # it as `extra_headers`, valued with its own per-instance conversation id.
    cache_affinity_header: Optional[str] = None
    # Whether this id should appear in the UI's model dropdown / the /model
    # command. False hides a dated alias that is the same choice to a person
    # (e.g. claude-haiku-4-5-20251001) from showing up as a duplicate.
    selectable: bool = True
    # --- Connection facts, for OPENAI_COMPATIBLE models only ---------------
    # Two vendors now speak the OpenAI shape (DeepSeek and xAI's Grok), so
    # "whose key" and "which endpoint" stopped being one hardcoded answer in
    # agents/openai_backend.py and became per-model facts declared here —
    # that backend builds its client from these three fields. None for
    # Anthropic models: their key is the session's own (see agents/backend.py).
    # Name of the environment/.env variable holding this vendor's API key.
    api_key_env: Optional[str] = None
    # Name of an OPTIONAL env var overriding the endpoint (for a proxy or a
    # self-hosted OpenAI-compatible server), and the documented default used
    # when it's unset.
    base_url_env: Optional[str] = None
    default_base_url: Optional[str] = None
    # --- Self-hosted models only (added 2026-09-30 with Qwen) ---------------
    # A model people run on their OWN server (vLLM, Ollama...) differs from a
    # vendor's API in two ways. (1) Such a server usually needs no key, so the
    # key env var becomes optional: False here means "a missing key is an
    # error" (every paid vendor), True means "send a placeholder" — the
    # OpenAI SDK refuses to build a client with no key at all. (2) Each
    # server names the model its own way (vLLM serves "qwen3-30b-a3b" if told
    # to, Ollama calls it "qwen3:30b-a3b"), so this env var, when set,
    # replaces the id on the wire. Settings, pricing and the cost log keep
    # using this spec's own `id`, so one person's server naming can't break
    # anything else.
    api_key_optional: bool = False
    served_model_name_env: Optional[str] = None
    # --- Models reached through a gateway (added 2026-09-30 with OpenRouter) -
    # The name the gateway knows the model by, when it differs from our own
    # id — OpenRouter prefixes the maker ("qwen/qwen3.8-27b"). None means the
    # id itself is sent. Like served_model_name_env above, only the wire name
    # changes; settings, pricing and the cost log keep using `id`.
    wire_model_id: Optional[str] = None
    # Where to get this model's key, for the "no key set" message (see
    # agents/api_keys.py). None for a model that needs none.
    api_key_url: Optional[str] = None
    # --- Output budget -----------------------------------------------------
    # The max_tokens this model's calls ask for (thinking counts against it
    # too). Per-model because safe ceilings genuinely differ: raising a
    # shared constant past a model's real limit would 400 EVERY call on that
    # model (the reason 64000 was chosen as the Anthropic-side budget — see
    # PROJECT_LOG.md 2026-09-01). None means "use the backend's own
    # conservative default". Today this field drives the OpenAI-compatible
    # backend; agents/backend.py's Anthropic path still carries its own
    # constant (all Claude models currently share 64000), to be unified here
    # the day two Claude models need different budgets.
    max_output_tokens: Optional[int] = None
    # The name the request gives that budget: "max_tokens" for every vendor
    # until OpenAI's own API (added 2026-12-03), whose reasoning models want
    # "max_completion_tokens". A per-model fact, so a vendor that refuses one
    # spelling is a one-line change here, not a branch in the backend.
    output_limit_param: str = "max_tokens"
    # --- Images ------------------------------------------------------------
    # Whether this model accepts an image in a request. Only the image reader
    # (agents/attachments.py) sends one: plan decision 41 (Michele,
    # 2026-10-12) turns an attached image into text once, so every agent
    # stays text-only and any model can run them. False unless the vendor's
    # docs say so: a text-only model given an image fails the call.
    reads_images: bool = False
    # A newer one of the same maker and size is in the list: this one stays for whoever uses it, in a group of its own at the end.
    # Never on a model an assistant is recommended (tests/test_webapp_settings.py).
    older: bool = False


# Every model this project knows about, most capable first — this order is
# what the UI's dropdown offers (see AVAILABLE_MODELS in agents/agent_settings.py,
# which is derived from the selectable ones here).
_SPECS = (
    # Anthropic's strongest (added 2026-12-30, Michele: "add to the options the latest anthropic models"), at twice Opus 5.6's
    # price. The 5.5 models' request shape: thinking always on, no forced tool call. Not yet tried on our pipelines.
    ModelSpec(
        id="claude-fable-5-2",
        reads_images=True,
        display_name="Claude Fable 5.2",
        provider=ANTHROPIC,
        effort_levels=CLAUDE_EFFORT_LEVELS,
        default_effort="high",
        supports_cache_ttl=True,
    ),
    # Opus 5.6 and Sonnet 5.6 (added 2026-12-29, for the Finest pipeline): the prices, efforts and refusals of the 5.5
    # models below. No assistant of the other pipelines moves to them until it is compared.
    ModelSpec(
        id="claude-opus-5-6",
        reads_images=True,
        display_name="Claude Opus 5.6",
        provider=ANTHROPIC,
        effort_levels=CLAUDE_EFFORT_LEVELS,
        default_effort="medium",
        supports_cache_ttl=True,
    ),
    ModelSpec(
        id="claude-sonnet-5-6",
        reads_images=True,
        display_name="Claude Sonnet 5.6",
        provider=ANTHROPIC,
        effort_levels=CLAUDE_EFFORT_LEVELS,
        default_effort="medium",
        supports_cache_ttl=True,
    ),
    # The current Opus (added 2026-10-19). Cheaper than Opus 4.8 ($4/$20 vs
    # $5/$25). Two things it refuses with a 400: turning thinking off, and
    # forcing a tool call (tool_choice "any"/"tool"). The Anthropic backend
    # does neither: it always sends adaptive thinking and an explicit effort,
    # which also matters because this model's own default effort is "medium",
    # not "high".
    ModelSpec(
        id="claude-opus-5-5",
        older=True,
        reads_images=True,
        display_name="Claude Opus 5.5",
        provider=ANTHROPIC,
        effort_levels=CLAUDE_EFFORT_LEVELS,
        default_effort="high",
        supports_cache_ttl=True,
    ),
    ModelSpec(
        id="claude-opus-4-8",
        older=True,
        reads_images=True,
        display_name="Claude Opus 4.8",
        provider=ANTHROPIC,
        effort_levels=CLAUDE_EFFORT_LEVELS,
        default_effort="high",
        supports_cache_ttl=True,
    ),
    # The current Sonnet (added 2026-10-19). Same price as Sonnet 5 ($2/$10),
    # cache reads at half the usual price (see agents/pricing.py). Like Opus
    # 5.5 it refuses a request that turns thinking off or forces a tool call,
    # and the Anthropic backend does neither. Its effort levels have the same
    # names as Sonnet 5's but are recalibrated, so the same level is not the
    # same amount of work: compare before moving an agent across.
    ModelSpec(
        id="claude-sonnet-5-5",
        older=True,
        reads_images=True,
        display_name="Claude Sonnet 5.5",
        provider=ANTHROPIC,
        effort_levels=CLAUDE_EFFORT_LEVELS,
        default_effort="high",
        supports_cache_ttl=True,
    ),
    ModelSpec(
        id="claude-sonnet-5",
        older=True,
        reads_images=True,
        display_name="Claude Sonnet 5",
        provider=ANTHROPIC,
        effort_levels=CLAUDE_EFFORT_LEVELS,
        default_effort="high",
        supports_cache_ttl=True,
    ),
    # The same four efforts, prices and wire facts as Grok 4.6 (docs.grok.com, read 2026-12-30). Not yet tried here.
    ModelSpec(
        id="grok-4.7",
        reads_images=True,
        display_name="Grok 4.7",
        provider=OPENAI_COMPATIBLE,
        effort_levels=GROK_EFFORT_LEVELS,
        default_effort="high",
        supports_cache_ttl=False,
        cache_affinity_header="x-grok-conv-id",
        api_key_env="XAI_API_KEY",
        api_key_url="https://console.x.ai",
        base_url_env="XAI_BASE_URL",
        default_base_url="https://api.x.ai/v1",
        max_output_tokens=64000,
    ),
    ModelSpec(
        id="grok-4.6",
        reads_images=True,  # xAI docs: text and image input (checked 2026-10-12)
        display_name="Grok 4.6",
        provider=OPENAI_COMPATIBLE,
        effort_levels=GROK_EFFORT_LEVELS,
        default_effort="high",     # xAI's own default
        supports_cache_ttl=False,  # xAI caches automatically, no TTL to pick
        cache_affinity_header="x-grok-conv-id",  # ...but per server: see the field's comment
        api_key_env="XAI_API_KEY",
        api_key_url="https://console.x.ai",
        base_url_env="XAI_BASE_URL",
        default_base_url="https://api.x.ai/v1",
        # xAI documents no output ceiling below this; matching the Anthropic
        # backend's 64000 keeps a Grok-vs-Claude A/B from being quietly
        # lopsided (a question one model has the budget to finish and the
        # other doesn't isn't comparing the models).
        max_output_tokens=64000,
    ),
    # xAI's small, fast choice for the reference picker when xAI is the only
    # provider (Michele, 2026-10-08: "a small model is needed; Haiku for
    # Claude and a similar one for xAI"). docs.x.ai/docs/models, read that
    # day, lists no "mini" or "fast" model any more (Grok 4.1 Fast is gone);
    # this one is the closest to Haiku: $1.25 in / $2.50 out per million
    # tokens, no reasoning, so it answers quickly. Not yet tried on the
    # reference picker's job (TODO.md).
    ModelSpec(
        id="grok-4.20-0309-non-reasoning",
        display_name="Grok 4.20 (fast, no reasoning)",
        provider=OPENAI_COMPATIBLE,
        effort_levels=(),          # no reasoning, so no reasoning_effort is sent
        default_effort=None,
        supports_cache_ttl=False,
        cache_affinity_header="x-grok-conv-id",
        api_key_env="XAI_API_KEY",
        api_key_url="https://console.x.ai",
        base_url_env="XAI_BASE_URL",
        default_base_url="https://api.x.ai/v1",
    ),
    # --- OpenAI's own API (added 2026-12-03) ---------------------------------
    # Only the two GPT-6.2 models whose pages put no limit on tools through
    # Chat Completions, the request shape this backend speaks. GPT-6.1 Terra
    # ("Tool calling requires the Responses API") and GPT-6 Luna ("function
    # calling only with reasoning_effort set to none") are reached through
    # OpenRouter below instead. Prices are in agents/pricing.py.
    ModelSpec(
        id="gpt-6.2-sol",
        display_name="GPT-6.2 Sol",   # OpenAI: "our go-to model for everyday work"
        **_OPENAI,
    ),
    # OpenAI's flagship since 2026-12-11, at 6.2 Astra's price; its page lists Chat Completions and function calling (read
    # 2026-12-30), without saying whether the two go together while it reasons. Not yet tried here.
    ModelSpec(
        id="gpt-6.3-astra",
        display_name="GPT-6.3 Astra",
        **_OPENAI,
    ),
    ModelSpec(
        id="gpt-6.2-astra",
        older=True,
        display_name="GPT-6.2 Astra",  # OpenAI's flagship, four times Sol's price
        **_OPENAI,
    ),
    # The current Haiku (added 2026-10-19), a tenth of Haiku 4.5's price
    # ($0.10/$0.50 for prompts up to 100K tokens). Unlike Haiku 4.5 it takes
    # adaptive thinking and all five effort levels; its own default effort is
    # "medium", but the backend always sends one explicitly.
    ModelSpec(
        id="claude-haiku-5-5",
        reads_images=True,
        display_name="Claude Haiku 5.5",
        provider=ANTHROPIC,
        effort_levels=CLAUDE_EFFORT_LEVELS,
        default_effort="medium",
        supports_cache_ttl=True,
    ),
    ModelSpec(
        id="claude-haiku-4-5",
        older=True,
        reads_images=True,
        display_name="Claude Haiku 4.5",
        provider=ANTHROPIC,
        effort_levels=(),          # Haiku rejects the effort parameter outright
        default_effort=None,
        supports_cache_ttl=True,
    ),
    ModelSpec(
        id="deepseek-v4-pro",
        display_name="DeepSeek V4 Pro",
        provider=OPENAI_COMPATIBLE,
        effort_levels=DEEPSEEK_EFFORT_LEVELS,
        default_effort="high",
        supports_cache_ttl=False,  # DeepSeek caches automatically, no TTL to pick
        api_key_env="DEEPSEEK_API_KEY",
        api_key_url="https://platform.deepseek.com",
        base_url_env="DEEPSEEK_BASE_URL",
        default_base_url="https://api.deepseek.com",
        # Kept at the old shared 32000 on purpose: DeepSeek's real output
        # ceiling is unverified, and raising it blind risks a 400 on every
        # call (PROJECT_LOG.md 2026-09-01). Raise only with evidence.
        max_output_tokens=32000,
    ),
    # The one OPEN-WEIGHT model in the list (added 2026-09-30, Michele: "I
    # need an open model in the list"). Qwen3-30B-A3B, Apache-2.0, chosen
    # because it's the Qwen text model the FarmHack Ethical Tech Assessment
    # registry rates ETA-eligible (88/100) — and that rating assumes it's
    # SELF-HOSTED ("self-host; no egress"). So there is deliberately no
    # default endpoint pointing at a vendor's cloud: whoever picks it sets
    # QWEN_BASE_URL to their own server, and a run with it unset stops with
    # a clear message instead of guessing. Other options considered: the
    # newer Qwen3.8-27B through Alibaba's API (would need a Qwen key and
    # sends data to Alibaba — fails the same registry's no-egress gate), and
    # Qwen2.5-VL-7B (a vision model, not what the agents need).
    ModelSpec(
        id="qwen3-30b-a3b",
        display_name="Qwen3 30B-A3B (open, self-hosted)",
        provider=OPENAI_COMPATIBLE,
        # No slider: the open Qwen3 models have no graded effort, only
        # thinking on/off (and they think by default on vLLM and Ollama).
        # Same "show a model's REAL states" rule as DeepSeek and Haiku: an
        # empty tuple means no working slider and no reasoning_effort sent.
        effort_levels=(),
        default_effort=None,
        supports_cache_ttl=False,  # nothing to tune on a server you run yourself
        api_key_env="QWEN_API_KEY",
        api_key_optional=True,      # vLLM/Ollama usually run without one
        base_url_env="QWEN_BASE_URL",
        default_base_url=None,      # deliberately none: see the comment above
        served_model_name_env="QWEN_MODEL_NAME",
        # Qwen's own recommended output length for its thinking models. A
        # server started with a short context (e.g. Ollama's default) will
        # reject this; README.md says to give it a long one.
        max_output_tokens=32768,
    ),
    # --- Gemma 4 on this computer (added 2026-11-10) -----------------------
    # A colleague runs Gemma 4 E2B through LM Studio and suggested it as a
    # local model; Michele: "I want to test both" (E2B and 12B). The first
    # models here small enough for a laptop: LM Studio's catalogue (read that
    # day) asks 4 GB of memory for E2B and 7 GB for 12B. Google's model card:
    # Apache-2.0, trained for tool calls, context 128K (E2B) and 256K (12B),
    # "E" for effective parameters. Both read images (the same catalogue).
    # The name on the wire is LM Studio's own, so a call loads the model if it
    # isn't loaded yet; another server's name goes in the env var (Ollama's
    # differ). The output budget is a start, not a measured ceiling: it has to
    # fit, with the prompt, in the context the model was LOADED with, which is
    # the person's choice and far below the model's maximum on a laptop.
    ModelSpec(
        id="gemma-4-12b",
        display_name="Gemma 4 12B (open, on your computer)",
        wire_model_id="google/gemma-4-12b",
        served_model_name_env="GEMMA_4_12B_MODEL_NAME",
        max_output_tokens=16384,
        reads_images=True,
        **_LOCAL,
    ),
    ModelSpec(
        id="gemma-4-e2b",
        display_name="Gemma 4 E2B (open, on your computer)",
        wire_model_id="google/gemma-4-e2b",
        served_model_name_env="GEMMA_4_E2B_MODEL_NAME",
        max_output_tokens=16384,
        reads_images=True,
        **_LOCAL,
    ),
    # --- Open-weight models through OpenRouter (added 2026-09-30) ----------
    # Michele: "I want the API connection to be possible and the names in the
    # list ... I want open models to be there." Reached with ONE key
    # (OPENROUTER_API_KEY) instead of one account per maker; adding another
    # is one more entry here plus a price. Each one's weights are public
    # (licence checked on Hugging Face 2026-09-30, noted per entry). Unlike
    # the self-hosted Qwen above, these run in a host's cloud, so the data
    # does leave — the ETA registry's self-hosted rating doesn't carry over.
    # None has been run on this pipeline yet.
    # Kimi K3.1 Pro (added 2026-10-27, Michele: billed as near Opus 5.5 for
    # less; to be measured against Opus 5.5 and Sonnet 5.5 here). The one
    # exception to "weights public" above: on OpenRouter since 2026-10-24,
    # weights only promised for early November, hence no "open" in its name.
    # OpenRouter lists tools, reasoning_effort and image input for it.
    ModelSpec(
        id="kimi-k3.1-pro",
        display_name="Kimi K3.1 Pro (via OpenRouter)",
        wire_model_id="moonshotai/kimi-k3.1-pro",
        max_output_tokens=64000,
        reads_images=True,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="qwen3.8-27b",
        older=True,
        display_name="Qwen3.8 27B (open, via OpenRouter)",
        wire_model_id="qwen/qwen3.8-27b",
        # Apache-2.0. Can also be self-hosted later, like qwen3-30b-a3b.
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    # Qwen3.5 27B (added 2026-11-10, Michele: "i want to add qwen 3.5 27B").
    # The generation before Qwen3.8 (on OpenRouter since 2026-02-25), a
    # dense 27.8B model, Apache-2.0 (Hugging Face, Qwen/Qwen3.5-27B, checked
    # that day): one GPU holds it, so a candidate for self-hosting. It reads
    # images (OpenRouter lists image and video input). OpenRouter lists
    # reasoning on/off but no reasoning_effort for it, so no effort slider and
    # none sent, the same "real states" rule as qwen3-30b-a3b above; the
    # hosts' default (reasoning on or off) is unverified until a first call.
    # Its seven hosts all allow at least 65,536 output tokens and 262K context.
    ModelSpec(
        id="qwen3.5-27b",
        older=True,
        display_name="Qwen3.5 27B (open, via OpenRouter)",
        wire_model_id="qwen/qwen3.5-27b",
        max_output_tokens=64000,
        reads_images=True,
        **{**_OPENROUTER, "effort_levels": (), "default_effort": None},
    ),
    ModelSpec(
        id="glm-5.3",
        older=True,
        display_name="GLM-5.3 (open weights, via OpenRouter)",
        wire_model_id="z-ai/glm-5.3",
        # Weights public, under Z.ai's own "glm-5.3" licence, not a standard
        # open-source one — hence "open weights" rather than "open" above.
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    # GLM-5.3 Flash (added 2026-11-03, Michele: the candidate for a small
    # IDEMS server). MIT (Hugging Face, zai-org/GLM-5.3-Flash, checked that
    # day); 320B total, 18B active, so about 160 GB at 4 bits: 2-4
    # data-centre GPUs. Close to GLM-5.3 on code and agent work (OpenRouter's
    # indexes, 2026-10-28: coding 71.5 vs 74.8, agentic 50.9 vs 53.1).
    ModelSpec(
        id="glm-5.3-flash",
        display_name="GLM-5.3 Flash (open, via OpenRouter)",
        wire_model_id="z-ai/glm-5.3-flash",
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="deepseek-v4.1-flash",
        older=True,
        display_name="DeepSeek V4.1 Flash (open, via OpenRouter)",
        wire_model_id="deepseek/deepseek-v4.1-flash",
        # MIT. Very cheap — a candidate for the Concierge or Planner.
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="gpt-oss-120b",
        display_name="gpt-oss-120b (open, via OpenRouter)",
        wire_model_id="openai/gpt-oss-120b",
        # Apache-2.0. A 131K context window, so a smaller output budget than
        # the others: 64000 plus a long prompt would not fit.
        max_output_tokens=32000,
        **_OPENROUTER,
    ),
    # Two that one ordinary graphics card holds (added 2026-12-29), tried on Small steps' one form
    # (agents/form_build.py; the measures: docs/small_steps_pipeline.md).
    ModelSpec(
        id="gpt-oss-20b",
        display_name="gpt-oss-20b (open, via OpenRouter)",
        wire_model_id="openai/gpt-oss-20b",
        # Apache-2.0, 16 GB of memory; 131K context, like its bigger sister.
        max_output_tokens=32000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="gemma-4-26b",
        display_name="Gemma 4 26B (open, via OpenRouter)",
        wire_model_id="google/gemma-4-26b-a4b-it",
        # Apache-2.0, 262K context, a mixture of experts: 4B of its 26B work at a time.
        max_output_tokens=32000,
        **_OPENROUTER,
    ),
    # --- OpenAI's models through OpenRouter (added 2026-12-03) ----------------
    # One OpenRouter key reaches them, with OpenRouter's three effort levels.
    # Ids of our own, so the direct and the OpenRouter copy of a model are two
    # choices with two prices and two keys. Terra and Luna are only here: see
    # the direct OpenAI entries for why.
    ModelSpec(
        id="gpt-6.2-sol-openrouter",
        display_name="GPT-6.2 Sol (via OpenRouter)",
        wire_model_id="openai/gpt-6.2-sol",
        reads_images=True,
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="gpt-6.2-astra-openrouter",
        older=True,
        display_name="GPT-6.2 Astra (via OpenRouter)",
        wire_model_id="openai/gpt-6.2-astra",
        reads_images=True,
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="gpt-6.1-terra-openrouter",
        display_name="GPT-6.1 Terra (via OpenRouter)",
        wire_model_id="openai/gpt-6.1-terra",
        reads_images=True,
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="gpt-6-luna-openrouter",
        display_name="GPT-6 Luna (via OpenRouter)",
        wire_model_id="openai/gpt-6-luna",
        reads_images=True,
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    # --- The newest of each maker, through OpenRouter (added 2026-12-30) -------
    # Michele: "add ... openai models, and maybe other models". One strong and one cheap where a maker has both; each lists
    # tools and reasoning_effort on OpenRouter that day. None has been run on our pipelines yet.
    ModelSpec(
        id="gpt-6.3-astra-openrouter",
        display_name="GPT-6.3 Astra (via OpenRouter)",
        wire_model_id="openai/gpt-6.3-astra",
        reads_images=True,
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="gemini-4-carbon",
        display_name="Gemini 4 Carbon (via OpenRouter)",   # Google's frontier model
        wire_model_id="google/gemini-4-carbon",
        reads_images=True,
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="gemini-helium",
        display_name="Gemini Helium (via OpenRouter)",     # the fast one, successor of Gemini 4 Hydrogen
        wire_model_id="google/gemini-helium",
        reads_images=True,
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="mistral-5-flash",
        display_name="Mistral 5 Flash (via OpenRouter)",
        wire_model_id="mistralai/mistral-5-flash",
        reads_images=True,
        max_output_tokens=64000,
        **{**_OPENROUTER, "effort_levels": ("low", "high", "max")},   # no "medium" on its page
    ),
    ModelSpec(
        id="kimi-k3.2-flash",
        display_name="Kimi K3.2 Flash (via OpenRouter)",
        wire_model_id="moonshotai/kimi-k3.2-flash",
        reads_images=True,
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="glm-5.4",
        display_name="GLM-5.4 (via OpenRouter)",
        wire_model_id="z-ai/glm-5.4",
        reads_images=True,
        max_output_tokens=64000,
        **{**_OPENROUTER, "effort_levels": ("low", "high", "max")},
    ),
    ModelSpec(
        id="deepseek-v4.1-flash-1214",
        display_name="DeepSeek V4.1 Flash 1214 (via OpenRouter)",
        wire_model_id="deepseek/deepseek-v4.1-flash-1214",
        reads_images=True,
        max_output_tokens=64000,
        **{**_OPENROUTER, "effort_levels": ("low", "high", "max")},
    ),
    ModelSpec(
        id="qwen4-35b-a3b",
        display_name="Qwen4 35B (open, via OpenRouter)",
        wire_model_id="qwen/qwen4-35b-a3b",
        reads_images=True,
        max_output_tokens=64000,
        **{**_OPENROUTER, "effort_levels": ("low", "high", "xhigh")},
    ),
    # --- Candidates for the Maxima author (added 2026-11-05) --------------
    # Michele: "il punto per il modello di maxima non è che sia piccolo, ma che
    # sia minore o uguale di glm e più bravo in maxima, se esiste". So: open
    # weights, at most GLM-5.3 Flash's 321B in all (Hugging Face's own count,
    # read that day), and close to it on Artificial Analysis's indexes as
    # OpenRouter lists them (GLM-5.3 Flash: coding 71.5, intelligence 27.8).
    # No public index measures Maxima, hence the measure
    # (tools/author_bench.py --step-models maxima=...,
    # --settings stop_after_core=true; Qwen3.8 27B above is the fourth).
    ModelSpec(
        id="deepseek-v4-flash-0731",
        older=True,
        # MIT, 304B in all (13B active); coding 69.1, agentic 41.
        display_name="DeepSeek V4 Flash 0731 (open, via OpenRouter)",
        wire_model_id="deepseek/deepseek-v4-flash-0731",
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="minimax-m3.1-flash",
        # MiniMax's own licence, 220B in all; intelligence 29.1 (above GLM
        # Flash), not on the coding index yet.
        display_name="MiniMax M3.1 Flash (open weights, via OpenRouter)",
        wire_model_id="minimax/minimax-m3.1-flash",
        max_output_tokens=64000,
        **_OPENROUTER,
    ),
    ModelSpec(
        id="mimo-v2.6-flash",
        # MIT, 311B in all (15B active); intelligence 26.7, not on the coding
        # index yet. OpenRouter lists no reasoning_effort for it, so no effort
        # slider and none sent, as Qwen3.5 27B above (Michele, 2026-12-04: it
        # offered low/medium/high it doesn't have).
        display_name="MiMo V2.6 Flash (open, via OpenRouter)",
        wire_model_id="xiaomi/mimo-v2.6-flash",
        max_output_tokens=64000,
        **{**_OPENROUTER, "effort_levels": (), "default_effort": None},
    ),
)

_BY_ID = {spec.id: spec for spec in _SPECS}


def known_ids() -> tuple:
    """Every model id this file knows, selectable or not — in declared order."""
    return tuple(spec.id for spec in _SPECS)


def selectable_ids() -> tuple:
    """
    The model ids the UI offers and /model accepts, most capable first. This
    is what agents/agent_settings.py's AVAILABLE_MODELS is built from.
    """
    return tuple(spec.id for spec in _SPECS if spec.selectable)


def spec(model: str) -> ModelSpec:
    """The ModelSpec for `model`, or raise if it's one this file doesn't know."""
    if model not in _BY_ID:
        raise ValueError(
            f"Unknown model '{model}'. Known models: {', '.join(known_ids())}. "
            f"To add one, give it a ModelSpec in agents/model_registry.py and a "
            f"price in agents/pricing.py."
        )
    return _BY_ID[model]


def provider(model: str) -> str:
    """Which backend makes this model's calls — ANTHROPIC or OPENAI_COMPATIBLE."""
    return spec(model).provider


def effort_levels(model: str) -> tuple:
    """
    The effort levels `model` accepts, cheapest first — possibly empty (a
    model that takes no effort parameter, e.g. Claude Haiku). Callers use this
    instead of the old global EFFORT_LEVELS tuple, which only ever described
    Claude's five.
    """
    return spec(model).effort_levels


def default_effort(model: str) -> Optional[str]:
    """
    What to snap an agent's effort to when it moves to `model` and its current
    effort isn't valid here. None for a model with no effort levels.
    """
    return spec(model).default_effort


def reads_images(model: str) -> bool:
    """Whether `model` accepts an image in a request (see ModelSpec.reads_images)."""
    return spec(model).reads_images


def supports_cache_ttl(model: str) -> bool:
    """
    Whether the 5m/1h cache-freshness dial applies to `model`. True for
    Anthropic models, False for DeepSeek (automatic caching, no TTL).
    """
    return spec(model).supports_cache_ttl


def cache_affinity_header(model: str) -> Optional[str]:
    """
    The conversation-routing header `model`'s vendor wants on every call so
    its per-server prompt cache is hit ("x-grok-conv-id" for Grok), or None
    when the vendor needs no hint. See ModelSpec.cache_affinity_header.
    """
    return spec(model).cache_affinity_header


def any_supports_cache_ttl(models) -> bool:
    """
    True if ANY model id in `models` supports the cache-TTL dial. Used to
    decide whether the cache-freshness control is live at all this session:
    the dial is a whole-session setting (see agents/agent_settings.py's
    set_cache_ttl), so it stays meaningful as long as at least one agent is on
    a model it affects.
    """
    return any(supports_cache_ttl(m) for m in models)
