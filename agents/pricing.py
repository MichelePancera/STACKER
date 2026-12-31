"""
Model pricing table — how much each model costs, per token.

WHY THIS FILE IS SEPARATE:
Prices are specific to whichever AI company made the model — this is real
data that has nothing to do with how our agents work. Keeping it in its own
small file means adding a new model (Claude or otherwise) later is just
adding one line here, not touching any agent or backend code.

Prices are in US dollars per 1,000,000 tokens. Anthropic prices are its
published pricing, re-checked 2026-10-14. Claude Sonnet 5's $2.00/$10.00,
announced as introductory until 2026-08-31, became its standard price: the
rise to $3.00/$15.00 never happened. This table carried $3/$15 from
2026-09-03 to 2026-10-14, so Sonnet 5 rows logged in that window read 1.5x
the real cost (PROJECT_LOG.md, 2026-10-14). DeepSeek
V4 Pro's price is its standard list rate as of 2026-07-21 (its 75%-off
launch promo ended 2026-05-31). Grok 4.6's is xAI's published below-200K
rate as of 2026-09-03 — xAI doubles ALL its rates for a request whose input
exceeds 200K tokens, a tier far beyond any prompt this pipeline sends, so it
is deliberately not modeled here (revisit if that ever changes).

TWO PROVIDERS NOW PRICE CACHING DIFFERENTLY, AND THAT DIFFERENCE IS REAL MONEY:
Prompt caching (see PROJECT_LOG.md) changes the effective price of input
tokens depending on what happened to them, but each provider does it its own
way, so this file carries a per-model "cache pricing style" (see
CACHE_STYLE_BY_MODEL below):

- Anthropic style (Claude): a cache WRITE — the first time a block of text is
  sent — costs 1.25x the normal input price at the default 5-minute TTL, or 2x
  at the 1-hour TTL (see agents/agent_settings.py's CACHE_TTLS); a cache READ
  (reusing a block written earlier) costs only 0.1x the normal input price,
  regardless of which TTL wrote it (0.05x on Sonnet 5.5 and Opus 5.5: see
  CACHE_READ_MULTIPLIER_BY_MODEL). This is what the cache-freshness dial tunes.

- DeepSeek style (also xAI/Grok): there is NO separate cache write and NO TTL
  to choose — caching is automatic. Tokens are simply billed as a cache HIT (a
  low fixed per-model rate — about 1/100th of the input price for DeepSeek,
  1/4th for Grok) or a cache MISS (the normal input price). So this style
  ignores cache_ttl entirely and prices any cache read at the vendor's fixed
  hit rate rather than a multiple of the input price.

- OpenAI style (added 2026-12-03, OpenAI's own GPT-6 models and their
  OpenRouter copies): caching is automatic, but since GPT-5.6 a cache WRITE
  costs 1.25x the uncached input price at the default 30-minute lifetime, and
  a READ is a multiple of the input price (0.05x, 0.1x on GPT-6 Luna). Chat
  Completions usage is not known to report writes apart from misses, so every
  uncached input token is priced as a write: the dearest it can be, so an
  estimate never runs low. Being multiples, these follow the long-prompt tier
  (LONG_PROMPT_PRICES) on their own.

- Regular, uncached input tokens cost the normal input price under both.

Keeping the style here (rather than importing agents/model_registry.py's
supports_cache_ttl) preserves this file's independence — pricing is real-world
money data with no dependency on how the agents work. The two are cross-checked
by tests/test_model_registry.py instead of by a shared import, the same
discipline already used between this file and agents/agent_settings.py.
"""

# (price per 1M input tokens, price per 1M output tokens), in USD
PRICE_PER_MILLION_TOKENS = {
    "claude-sonnet-5": (2.00, 10.00),   # the launch price became standard; no rise to $3/$15 (see docstring)
    "claude-sonnet-5-6": (2.00, 10.00),   # Anthropic's list, read 2026-12-29: the 5.6 models cost what the 5.5 do
    "claude-opus-5-6": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),    # Anthropic's list, 2026-12-30
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-haiku-5-5": (0.10, 0.50),   # prompts up to 100K tokens; above, see LONG_PROMPT_PRICES
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-haiku-4-5-20251001": (1.00, 5.00),  # exact dated model ID the API expects/echoes back
    "deepseek-v4-pro": (1.32, 3.96),    # its own price page, 2026-12-31, the peak rate; off-peak hours cost half
    "grok-4.7": (2.00, 6.00),           # docs.grok.com, 2026-12-30: 4.6's prices, both tiers
    "grok-4.6": (2.00, 6.00),           # xAI's below-200K rate (see module docstring re the 200K tier)
    "grok-4.20-0309-non-reasoning": (1.25, 2.50),  # docs.x.ai/docs/models, 2026-10-08, below-200K rate
    # Self-hosted (see agents/model_registry.py): nobody bills per token, so
    # the cost log honestly reads $0. The real cost — the GPU's time and
    # electricity — is the host's, and isn't something this table can know.
    "qwen3-30b-a3b": (0.00, 0.00),
    # On the person's own computer (LM Studio, Ollama): $0 for the same reason.
    "gemma-4-12b": (0.00, 0.00),
    "gemma-4-e2b": (0.00, 0.00),
    # Through OpenRouter: its listed price on 2026-09-30. An ESTIMATE, not a
    # bill — OpenRouter routes each request to one of several hosts, which
    # charge differently (Qwen3.8-27B's input ranges from $0.02 to $0.45
    # across hosts). OpenRouter's own dashboard has the real figure.
    "qwen3.8-27b": (0.0249, 4.35),
    # Listed 2026-11-10 at $0.26/$2.60; its seven hosts range $0.195-0.30
    # input, $1.56-2.60 output. The dearest of each, like GLM-5.3 Flash below.
    "qwen3.5-27b": (0.30, 2.60),
    "glm-5.3": (1.40, 4.40),
    # Listed 2026-11-03, no headline price: hosts range $0.0313-0.225 input,
    # $0.18-0.75 output. The dearest host, so an estimate never runs low.
    "glm-5.3-flash": (0.225, 0.75),
    "deepseek-v4.1-flash": (0.0198, 0.396),
    "gpt-oss-120b": (0.037, 0.17),
    # OpenRouter's listed prices, 2026-12-29.
    "gpt-oss-20b": (0.03, 0.13),
    "gemma-4-26b": (0.064, 0.192),
    # The Maxima author's candidates (OpenRouter's hosts, 2026-11-05): the
    # dearest host, like GLM-5.3 Flash above (cheapest: $0.0434/$0.30,
    # $0.075/$0.30 and $0.10/$0.28).
    "deepseek-v4-flash-0731": (0.44, 1.32),
    "minimax-m3.1-flash": (0.15, 0.60),
    "mimo-v2.6-flash": (0.175, 0.35),
    # Listed 2026-10-27. Moonshot is its only host there, at two prices:
    # this one and $4/$20; which requests get the dearer one is unverified.
    "kimi-k3.1-pro": (2.00, 10.00),
    # OpenAI (developers.openai.com/api/docs/pricing, 2026-12-03, standard
    # tier, prompts up to 272K tokens; above, LONG_PROMPT_PRICES). OpenRouter
    # lists the same prices for its copies, read from its /models that day.
    "gpt-6.2-sol": (2.00, 10.00),
    "gpt-6.3-astra": (8.00, 40.00),   # its page, 2026-12-30: 6.2 Astra's prices
    "gpt-6.3-astra-openrouter": (8.00, 40.00),
    # OpenRouter's /models list, 2026-12-30 (an estimate, as above).
    "gemini-4-carbon": (4.00, 20.00),
    "gemini-helium": (1.50, 7.50),
    "mistral-5-flash": (0.084, 0.24),
    "kimi-k3.2-flash": (0.30, 1.20),
    "glm-5.4": (1.40, 4.40),
    "deepseek-v4.1-flash-1214": (0.21, 1.10),   # its dearest host; the listed price is $0.015/$0.06
    "qwen4-35b-a3b": (0.06, 0.36),
    "gpt-6.2-astra": (8.00, 40.00),
    "gpt-6.2-sol-openrouter": (2.00, 10.00),
    "gpt-6.2-astra-openrouter": (8.00, 40.00),
    "gpt-6.1-terra-openrouter": (1.00, 5.00),
    "gpt-6-luna-openrouter": (0.10, 0.50),
}

# Models whose price goes up when one request's prompt is long:
# model -> (threshold in tokens, (input, output) price per 1M above it).
# Anthropic's pricing page, 2026-10-19: Haiku 5.5 pays 5x on a prompt over
# 100,000 tokens, counting ALL its input — regular, cache writes and cache
# reads — and every price of that request moves (cache prices follow the
# input price). It matters here: the retriever reads the whole cheat-sheet
# corpus in one request. Grok's 200K tier is left out (see the docstring).
LONG_PROMPT_PRICES = {
    "claude-haiku-5-5": (100_000, (0.50, 2.50)),
    # OpenAI's GPT-6 models, its pricing page 2026-12-03: above 272K input
    # tokens, input and cache rates double and output is 1.5x, for the whole
    # request. Cache prices follow, being multiples (OPENAI_CACHE_STYLE).
    "gpt-6.2-sol": (272_000, (4.00, 15.00)),
    "gpt-6.2-astra": (272_000, (16.00, 60.00)),
    "gpt-6.3-astra": (272_000, (16.00, 60.00)),
    "gpt-6.3-astra-openrouter": (272_000, (16.00, 60.00)),
    "gpt-6.2-sol-openrouter": (272_000, (4.00, 15.00)),
    "gpt-6.2-astra-openrouter": (272_000, (16.00, 60.00)),
    "gpt-6.1-terra-openrouter": (272_000, (2.00, 7.50)),
    "gpt-6-luna-openrouter": (272_000, (0.20, 0.75)),
}

# The two cache-pricing styles (see the module docstring). A model priced
# under the "anthropic" style uses CACHE_WRITE_MULTIPLIER_BY_TTL /
# CACHE_READ_MULTIPLIER below; one priced "deepseek" uses
# DEEPSEEK_CACHE_HIT_PRICE_PER_MILLION and ignores the TTL.
ANTHROPIC_CACHE_STYLE = "anthropic"
DEEPSEEK_CACHE_STYLE = "deepseek"
OPENAI_CACHE_STYLE = "openai"

CACHE_STYLE_BY_MODEL = {
    "claude-sonnet-5": ANTHROPIC_CACHE_STYLE,
    "claude-sonnet-5-6": ANTHROPIC_CACHE_STYLE,
    "claude-opus-5-6": ANTHROPIC_CACHE_STYLE,
    "claude-fable-5-2": ANTHROPIC_CACHE_STYLE,
    "claude-sonnet-5-5": ANTHROPIC_CACHE_STYLE,
    "claude-opus-5-5": ANTHROPIC_CACHE_STYLE,
    "claude-opus-4-8": ANTHROPIC_CACHE_STYLE,
    "claude-haiku-5-5": ANTHROPIC_CACHE_STYLE,
    "claude-haiku-4-5": ANTHROPIC_CACHE_STYLE,
    "claude-haiku-4-5-20251001": ANTHROPIC_CACHE_STYLE,
    "deepseek-v4-pro": DEEPSEEK_CACHE_STYLE,
    # xAI prices caching the exact same way DeepSeek does — automatic, no
    # TTL, a flat per-model cached-input rate — so Grok reuses the style
    # (named after the vendor that introduced it, not the only one using it).
    "grok-4.7": DEEPSEEK_CACHE_STYLE,
    "gemini-4-carbon": DEEPSEEK_CACHE_STYLE,
    "gemini-helium": DEEPSEEK_CACHE_STYLE,
    "mistral-5-flash": DEEPSEEK_CACHE_STYLE,
    "kimi-k3.2-flash": DEEPSEEK_CACHE_STYLE,
    "glm-5.4": DEEPSEEK_CACHE_STYLE,
    "deepseek-v4.1-flash-1214": DEEPSEEK_CACHE_STYLE,
    "qwen4-35b-a3b": DEEPSEEK_CACHE_STYLE,
    "grok-4.6": DEEPSEEK_CACHE_STYLE,
    "grok-4.20-0309-non-reasoning": DEEPSEEK_CACHE_STYLE,
    # No TTL to choose on a self-hosted server either; with every rate at
    # zero the style only matters for keeping the tables complete.
    "qwen3-30b-a3b": DEEPSEEK_CACHE_STYLE,
    "gemma-4-12b": DEEPSEEK_CACHE_STYLE,
    "gemma-4-e2b": DEEPSEEK_CACHE_STYLE,
    # OpenRouter bills cached input at a flat per-model rate too.
    "qwen3.8-27b": DEEPSEEK_CACHE_STYLE,
    "qwen3.5-27b": DEEPSEEK_CACHE_STYLE,
    "glm-5.3": DEEPSEEK_CACHE_STYLE,
    "glm-5.3-flash": DEEPSEEK_CACHE_STYLE,
    "deepseek-v4.1-flash": DEEPSEEK_CACHE_STYLE,
    "gpt-oss-120b": DEEPSEEK_CACHE_STYLE,
    "gpt-oss-20b": DEEPSEEK_CACHE_STYLE,
    "gemma-4-26b": DEEPSEEK_CACHE_STYLE,
    "kimi-k3.1-pro": DEEPSEEK_CACHE_STYLE,
    "deepseek-v4-flash-0731": DEEPSEEK_CACHE_STYLE,
    "minimax-m3.1-flash": DEEPSEEK_CACHE_STYLE,
    "mimo-v2.6-flash": DEEPSEEK_CACHE_STYLE,
}
CACHE_STYLE_BY_MODEL.update({
    "gpt-6.2-sol": OPENAI_CACHE_STYLE,
    "gpt-6.2-astra": OPENAI_CACHE_STYLE,
    "gpt-6.3-astra": OPENAI_CACHE_STYLE,
    "gpt-6.3-astra-openrouter": OPENAI_CACHE_STYLE,
    "gpt-6.2-sol-openrouter": OPENAI_CACHE_STYLE,
    "gpt-6.2-astra-openrouter": OPENAI_CACHE_STYLE,
    "gpt-6.1-terra-openrouter": OPENAI_CACHE_STYLE,
    "gpt-6-luna-openrouter": OPENAI_CACHE_STYLE,
})

# OpenAI style (see the module docstring): a write is 1.25x the uncached input
# price (the default 30-minute lifetime), a read this multiple of it. Pricing
# page, 2026-12-03: $0.10 cached on $2.00 (Sol), $0.40 on $8.00 (Astra), $0.05
# on $1.00 (Terra), $0.01 on $0.10 (Luna).
OPENAI_CACHE_WRITE_MULTIPLIER = 1.25
OPENAI_CACHE_READ_MULTIPLIER_BY_MODEL = {
    "gpt-6.2-sol": 0.05,
    "gpt-6.2-astra": 0.05,
    "gpt-6.3-astra": 0.05,
    "gpt-6.3-astra-openrouter": 0.05,
    "gpt-6.2-sol-openrouter": 0.05,
    "gpt-6.2-astra-openrouter": 0.05,
    "gpt-6.1-terra-openrouter": 0.05,
    "gpt-6-luna-openrouter": 0.10,
}

# Keyed on the same "5m"/"1h" strings as agents/agent_settings.py's
# CACHE_TTLS — deliberately NOT imported from there, same reasoning as above.
CACHE_WRITE_MULTIPLIER_BY_TTL = {
    "5m": 1.25,
    "1h": 2.0,
}
CACHE_READ_MULTIPLIER = 0.1
# Anthropic models whose cache read is not the usual 0.1x (its pricing page,
# 2026-10-14: "0.05x the base input price" on these two). Writes are unchanged.
CACHE_READ_MULTIPLIER_BY_MODEL = {
    "claude-sonnet-5-6": 0.05,
    "claude-opus-5-6": 0.05,
    "claude-fable-5-2": 0.025,   # $0.20 on $8.00
    "claude-sonnet-5-5": 0.05,
    "claude-opus-5-5": 0.05,
}

# The fixed cache-HIT input price per 1M tokens for each DeepSeek-STYLE
# model — what a reused (cached) input token costs, versus the full
# cache-MISS rate in PRICE_PER_MILLION_TOKENS above. The discount is each
# vendor's own: DeepSeek's hit rate is roughly 1/100th of its miss rate
# (which is why its automatic caching is nearly free), xAI's is 1/4th.
DEEPSEEK_CACHE_HIT_PRICE_PER_MILLION = {
    "deepseek-v4-pro": 0.044,   # peak, as its prices above
    "grok-4.7": 0.50,
    "gemini-4-carbon": 0.20,
    "gemini-helium": 0.075,
    "mistral-5-flash": 0.01,
    "kimi-k3.2-flash": 0.006,
    "glm-5.4": 0.26,
    "deepseek-v4.1-flash-1214": 0.21,   # as uncached: the dearest host's rate isn't listed
    "qwen4-35b-a3b": 0.003,
    "grok-4.6": 0.50,
    "grok-4.20-0309-non-reasoning": 0.20,
    "qwen3-30b-a3b": 0.00,
    "gemma-4-12b": 0.00,
    "gemma-4-e2b": 0.00,
    "qwen3.8-27b": 0.0199,
    "qwen3.5-27b": 0.30,  # most hosts list no cached rate: priced as uncached
    "glm-5.3": 0.26,
    "glm-5.3-flash": 0.225,  # OpenRouter lists no cached rate: priced as uncached
    "deepseek-v4.1-flash": 0.0029,
    "gpt-oss-20b": 0.03,
    "gemma-4-26b": 0.064,
    "gpt-oss-120b": 0.037,  # OpenRouter lists no cached rate: priced as uncached
    "kimi-k3.1-pro": 0.20,
    # The same dearest hosts' cached rates.
    "deepseek-v4-flash-0731": 0.044,
    "minimax-m3.1-flash": 0.015,
    "mimo-v2.6-flash": 0.0037,
}

# Today's prices, read from the makers' public lists (agents/live_prices.py): {model: {"price": [read, written], "cached": a
# million cached tokens or None, "long": [threshold, [read, written]] or None}}. Empty until read, and in the tests; a model
# that isn't here costs what the tables above say.
LIVE: dict = {}


def price_of(model: str) -> tuple:
    """(read, written) in dollars per million tokens: today's when known, else this file's."""
    live = LIVE.get(model)
    return tuple(live["price"]) if live else PRICE_PER_MILLION_TOKENS[model]


def _long_price(model: str):
    """(threshold, (read, written)) for a long prompt, or None: today's list when it was read, else this file's."""
    live = LIVE.get(model)
    if live and live.get("long"):
        return live["long"][0], tuple(live["long"][1])
    if live and tuple(live["price"]) != PRICE_PER_MILLION_TOKENS[model]:
        return None   # the table's tier belongs to a price that is no longer true
    return LONG_PROMPT_PRICES.get(model)


def estimate_cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_creation_input_tokens: int = 0,
    cache_read_input_tokens: int = 0,
    cache_ttl: str = "5m",
    cache_creation_5m_input_tokens: int = 0,
) -> float:
    """
    Work out how much a call to `model` cost, given its full token usage.

    cache_creation_5m_input_tokens is the part of the cache writes made at
    the 5-minute tier on a call whose cache_ttl is "1h" — a tool round's
    breakpoint always is (see agents/backend.py's _IN_TURN_CACHE_CONTROL),
    so one call can write at both prices. Priced at the 5-minute rate; the
    rest of the writes at cache_ttl's. Ignored when cache_ttl is already
    "5m" (everything is at that price then) and by DeepSeek-style models.
    Prefer response_cost_usd() below when you hold an AgentResponse: it
    passes every field, so a new one can't be forgotten at one call site.

    cache_ttl says which cache freshness this specific call's cache WRITE
    (if any) actually ran with — pass the AgentResponse's own cache_ttl
    field, not whatever the live setting has since moved to, since a run
    that switches TTL partway through has calls priced under both. It is used
    only for Anthropic-style models; DeepSeek-style models ignore it (their
    caching has no TTL — see the module docstring), so a DeepSeek call priced
    with any cache_ttl value costs the same.
    """
    if model not in PRICE_PER_MILLION_TOKENS:
        raise ValueError(
            f"No pricing known for model '{model}'. "
            f"Add it to PRICE_PER_MILLION_TOKENS in agents/pricing.py."
        )
    if model not in CACHE_STYLE_BY_MODEL:
        raise ValueError(
            f"No cache-pricing style known for model '{model}'. "
            f"Add it to CACHE_STYLE_BY_MODEL in agents/pricing.py."
        )

    input_price, output_price = price_of(model)
    if _long_price(model):
        threshold, long_prices = _long_price(model)
        if input_tokens + cache_creation_input_tokens + cache_read_input_tokens > threshold:
            input_price, output_price = long_prices
    regular_input_price = input_price
    if CACHE_STYLE_BY_MODEL[model] == OPENAI_CACHE_STYLE:
        # Every uncached token priced as a cache write: see the module docstring.
        regular_input_price = input_price * OPENAI_CACHE_WRITE_MULTIPLIER
    regular_input_cost = (input_tokens / 1_000_000) * regular_input_price
    output_cost = (output_tokens / 1_000_000) * output_price
    cache_cost = _cache_cost_usd(
        model, input_price, cache_creation_input_tokens, cache_read_input_tokens, cache_ttl,
        cache_creation_5m_input_tokens,
    )

    return regular_input_cost + cache_cost + output_cost


def response_cost_usd(response) -> float:
    """
    The cost of one AgentResponse (agents/backend.py), from every usage
    field it carries. The one way the cost logs price a response — before
    2026-10-01 each of five call sites passed the six numbers by hand, and
    one of them (agents/usage_log.py) had quietly never passed cache_ttl, so
    it priced every 1-hour cache write at the 5-minute rate.

    When the provider said what it charged (OpenRouter does), that is the cost: no estimate is better.
    """
    charged = getattr(response, "charged_usd", None)
    if charged is not None:
        return charged
    return estimate_cost_usd(
        response.model, response.input_tokens, response.output_tokens,
        response.cache_creation_input_tokens, response.cache_read_input_tokens,
        response.cache_ttl, getattr(response, "cache_creation_5m_input_tokens", 0),
    )


def _cache_cost_usd(
    model: str,
    input_price: float,
    cache_creation_input_tokens: int,
    cache_read_input_tokens: int,
    cache_ttl: str,
    cache_creation_5m_input_tokens: int = 0,
) -> float:
    """
    The cost of one call's cached tokens (writes + reads), priced by the
    model's cache style. Split out so the two genuinely different pricing
    models (Anthropic's write-premium/read-discount vs DeepSeek's flat
    hit-rate) are each readable on their own, rather than tangled into one
    expression — and so each can be unit-tested directly.
    """
    style = CACHE_STYLE_BY_MODEL[model]

    if style == ANTHROPIC_CACHE_STYLE:
        # A write is priced up (per TTL), a read priced way down; both as a
        # multiple of the normal input price. Only this style consults the TTL,
        # so only this style rejects an unknown one — a DeepSeek call must not
        # be forced to carry a valid Anthropic TTL it never uses.
        if cache_ttl not in CACHE_WRITE_MULTIPLIER_BY_TTL:
            raise ValueError(
                f"No cache write price known for TTL '{cache_ttl}'. "
                f"Add it to CACHE_WRITE_MULTIPLIER_BY_TTL in agents/pricing.py."
            )
        write_multiplier = CACHE_WRITE_MULTIPLIER_BY_TTL[cache_ttl]
        # The 5-minute part of a 1-hour call's writes (see estimate_cost_usd);
        # clamped so a malformed count can never price below zero.
        five_minute_writes = 0
        if cache_ttl != "5m":
            five_minute_writes = max(0, min(cache_creation_5m_input_tokens or 0, cache_creation_input_tokens))
        write_cost = (
            ((cache_creation_input_tokens - five_minute_writes) / 1_000_000) * input_price * write_multiplier
            + (five_minute_writes / 1_000_000) * input_price * CACHE_WRITE_MULTIPLIER_BY_TTL["5m"]
        )
        read_multiplier = CACHE_READ_MULTIPLIER_BY_MODEL.get(model, CACHE_READ_MULTIPLIER)
        read_cost = (cache_read_input_tokens / 1_000_000) * input_price * read_multiplier
        return write_cost + read_cost

    if style == OPENAI_CACHE_STYLE:
        # A read is a multiple of the input price (so it follows the long-prompt
        # tier); writes are reported as misses and priced with them, but a
        # write counted apart is priced as one all the same.
        read_multiplier = OPENAI_CACHE_READ_MULTIPLIER_BY_MODEL[model]
        return ((cache_creation_input_tokens / 1_000_000) * input_price * OPENAI_CACHE_WRITE_MULTIPLIER
                + (cache_read_input_tokens / 1_000_000) * input_price * read_multiplier)

    # DeepSeek style: no write premium (caching is automatic, cache_creation
    # is always 0 for these), and a read is a flat hit-rate, not a multiple of
    # the input price. cache_ttl is ignored entirely.
    if model not in DEEPSEEK_CACHE_HIT_PRICE_PER_MILLION:
        raise ValueError(
            f"No cache-hit price known for DeepSeek-style model '{model}'. "
            f"Add it to DEEPSEEK_CACHE_HIT_PRICE_PER_MILLION in agents/pricing.py."
        )
    hit_price = DEEPSEEK_CACHE_HIT_PRICE_PER_MILLION[model]
    if model in LIVE:   # with no cached price in the list, a cached token costs as any other
        hit_price = LIVE[model]["cached"] if LIVE[model]["cached"] is not None else input_price
    return (cache_read_input_tokens / 1_000_000) * hit_price
