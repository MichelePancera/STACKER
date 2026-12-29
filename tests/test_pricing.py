"""
agents/pricing.py — the model price table and cache-TTL-aware cost math.

WHY THIS IS WORTH ITS OWN FILE, NOW:
estimate_cost_usd() used to price every cache write at a single flat
multiplier (1.25x), which was correct only because there was only ever one
TTL to write at. Adding the cache-TTL slider (agents/agent_settings.py's
CACHE_TTLS) means a cache write can now be priced two different ways, and
getting this wrong doesn't fail loudly — it just silently under-reports
real spend in every cost log this project has (experiments/*_log.csv). That
combination (silent, money-related, easy to get backwards) is exactly what's
worth pinning here rather than trusting by inspection.
"""

import pytest

from agents.pricing import CACHE_READ_MULTIPLIER, CACHE_WRITE_MULTIPLIER_BY_TTL, estimate_cost_usd


def test_cache_write_multipliers_are_the_two_real_anthropic_prices():
    """
    Pinned deliberately: 1.25x for the 5-minute default, 2x for the 1-hour
    option — these are Anthropic's published multipliers, not a judgement
    call this project made up. If this fails, the question is "did the real
    price change?", not "what number makes it pass?".
    """
    assert CACHE_WRITE_MULTIPLIER_BY_TTL == {"5m": 1.25, "1h": 2.0}


def test_a_1h_cache_write_costs_more_than_a_5m_write_for_the_same_tokens():
    cost_5m = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0,
        cache_creation_input_tokens=1_000_000, cache_ttl="5m",
    )
    cost_1h = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0,
        cache_creation_input_tokens=1_000_000, cache_ttl="1h",
    )
    assert cost_1h > cost_5m
    # Exactly 2x/1.25x of the same input price — not just "some" increase.
    assert cost_1h / cost_5m == pytest.approx(2.0 / 1.25)


def test_cache_ttl_defaults_to_5m_when_the_caller_omits_it():
    """
    Every call site written before the TTL slider existed doesn't pass
    cache_ttl at all — this is what keeps that code pricing exactly as it
    always did, rather than raising or silently repricing under a new
    default.
    """
    with_default = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0, cache_creation_input_tokens=1000,
    )
    explicit_5m = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0,
        cache_creation_input_tokens=1000, cache_ttl="5m",
    )
    assert with_default == explicit_5m


def test_cache_read_price_does_not_depend_on_which_ttl_wrote_it():
    """A cache READ is 0.1x regardless of TTL — only the WRITE price differs."""
    read_after_5m = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0,
        cache_read_input_tokens=1_000_000, cache_ttl="5m",
    )
    read_after_1h = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0,
        cache_read_input_tokens=1_000_000, cache_ttl="1h",
    )
    assert read_after_5m == read_after_1h
    assert CACHE_READ_MULTIPLIER == 0.1


def test_unknown_cache_ttl_raises_rather_than_silently_mispricing():
    """
    Same reasoning as the unknown-model check this file already had: an
    unpriced TTL must fail loudly and immediately, not silently price a
    cache write for free (or at the wrong rate) and only surface as a wrong
    number in a cost report nobody double-checks by hand.

    Still true for an Anthropic-style model — this is the branch that consults
    the TTL. A DeepSeek-style model, which has no TTL, deliberately does NOT
    raise here (see test_deepseek_ignores_cache_ttl below).
    """
    with pytest.raises(ValueError):
        estimate_cost_usd(
            "claude-sonnet-5", input_tokens=0, output_tokens=0,
            cache_creation_input_tokens=1000, cache_ttl="10m",
        )


# === the DeepSeek cache style (shared by Grok since 2026-09-03) — flat hit rate, no write premium, no TTL ===
# Parametrized over both vendors that price this way, so Grok can't quietly
# drift out of the contract DeepSeek established.

@pytest.mark.parametrize("model", ["deepseek-v4-pro", "grok-4.6"])
def test_automatic_cache_hit_is_cheaper_than_a_miss(model):
    """
    A cached (hit) input token costs a flat per-vendor rate below the uncached
    (miss) price — not Anthropic's 0.1x-of-input read discount, a different
    model. The discount's size is each vendor's own (DeepSeek ~1/100th, Grok
    1/4th), so only the direction is pinned here.
    """
    miss = estimate_cost_usd(model, input_tokens=1_000_000, output_tokens=0)
    hit = estimate_cost_usd(
        model, input_tokens=0, output_tokens=0, cache_read_input_tokens=1_000_000
    )
    assert 0 < hit < miss


@pytest.mark.parametrize("model", ["deepseek-v4-pro", "grok-4.6"])
def test_automatic_caching_ignores_cache_ttl_entirely(model):
    """
    These vendors cache automatically with no 5m/1h choice, so their cost must
    be identical regardless of the TTL carried on the response — and an
    unknown TTL must NOT raise (unlike an Anthropic-style model), because the
    TTL is never consulted at all.
    """
    at_5m = estimate_cost_usd(model, 0, 0, cache_read_input_tokens=1_000_000, cache_ttl="5m")
    at_1h = estimate_cost_usd(model, 0, 0, cache_read_input_tokens=1_000_000, cache_ttl="1h")
    nonsense = estimate_cost_usd(
        model, 0, 0, cache_read_input_tokens=1_000_000, cache_ttl="not-a-real-ttl"
    )
    assert at_5m == at_1h == nonsense


@pytest.mark.parametrize("model", ["deepseek-v4-pro", "grok-4.6"])
def test_automatic_caching_has_no_separate_cache_write_cost(model):
    """
    Caching is automatic — there's no cache WRITE to bill (cache_creation is
    always 0 for these), so any cache_creation tokens contribute nothing, at
    any TTL. This is what makes it wrong to price these vendors with
    Anthropic's write-premium formula.
    """
    cost = estimate_cost_usd(
        model, input_tokens=0, output_tokens=0,
        cache_creation_input_tokens=1_000_000, cache_ttl="1h",
    )
    assert cost == 0.0


def test_deepseek_output_is_priced_at_its_own_rate():
    """A plain (uncached) DeepSeek call still prices input and output at its list rate."""
    cost = estimate_cost_usd("deepseek-v4-pro", input_tokens=1_000_000, output_tokens=1_000_000)
    assert cost == pytest.approx(1.74 + 3.48)


def test_grok_rates_match_xais_published_below_200k_pricing():
    """
    Grok 4.6 as priced 2026-09-03: $2/M in, $6/M out, $0.50/M cached input.
    Pinned exactly (unlike the direction-only tests above) because these are
    the numbers the A/B cost comparison against Sonnet 5 rests on.
    """
    plain = estimate_cost_usd("grok-4.6", input_tokens=1_000_000, output_tokens=1_000_000)
    assert plain == pytest.approx(2.00 + 6.00)
    cached = estimate_cost_usd("grok-4.6", 0, 0, cache_read_input_tokens=1_000_000)
    assert cached == pytest.approx(0.50)


def test_sonnet_5_is_at_its_standard_rate_which_is_the_launch_price():
    """
    $2/$10, announced as introductory until 2026-08-31, became the standard
    price; the rise to $3/$15 never happened (Anthropic's pricing page,
    re-checked 2026-10-14). The table carried $3/$15 for six weeks before
    anyone noticed. If Anthropic's pricing moves again, this test is the
    reminder that the table and the journal's future rows move with it.
    """
    cost = estimate_cost_usd("claude-sonnet-5", input_tokens=1_000_000, output_tokens=1_000_000)
    assert cost == pytest.approx(2.00 + 10.00)


@pytest.mark.parametrize("model, input_price, output_price", [
    ("claude-sonnet-5-6", 2.00, 10.00),
    ("claude-opus-5-6", 4.00, 20.00),
    ("claude-sonnet-5-5", 2.00, 10.00),
    ("claude-opus-5-5", 4.00, 20.00),
])
def test_the_5_5_and_5_6_models_read_the_cache_at_half_the_usual_discount(model, input_price, output_price):
    """
    Sonnet 5.5 and Opus 5.5 (Anthropic's pricing page, 2026-10-14): list
    price, cache writes at the usual 1.25x/2x, but cache reads at 0.05x of
    input instead of 0.1x. Priced at 0.1x, every cached read would show
    double its real cost.
    """
    assert estimate_cost_usd(model, 1_000_000, 1_000_000) == pytest.approx(input_price + output_price)
    assert estimate_cost_usd(model, 0, 0, cache_read_input_tokens=1_000_000) == pytest.approx(input_price * 0.05)
    assert estimate_cost_usd(
        model, 0, 0, cache_creation_input_tokens=1_000_000, cache_ttl="1h",
    ) == pytest.approx(input_price * 2.0)


def test_haiku_5_5_pays_five_times_more_on_a_prompt_over_100k_tokens():
    """
    Anthropic's pricing page, 2026-10-19: $0.10/$0.50 up to 100,000 prompt
    tokens, $0.50/$2.50 above, cache prices moving with the input price. The
    threshold counts cache reads and writes too, so a mostly-cached long
    prompt still pays the higher rate. Priced flat, every long retriever call
    would show a fifth of its real cost.
    """
    short = estimate_cost_usd("claude-haiku-5-5", 100_000, 1_000_000)
    assert short == pytest.approx(0.10 * 0.1 + 0.50)

    # 1,000 uncached + 100,000 cache-read = 101,000: over the threshold.
    long_ = estimate_cost_usd("claude-haiku-5-5", 1_000, 1_000_000, cache_read_input_tokens=100_000)
    assert long_ == pytest.approx(0.50 * 0.001 + 0.50 * 0.1 * 0.1 + 2.50)

    # The usual 0.1x read and 1.25x 5-minute write, at the long price.
    assert estimate_cost_usd(
        "claude-haiku-5-5", 0, 0, cache_creation_input_tokens=200_000,
    ) == pytest.approx(0.50 * 0.2 * 1.25)


# === Two cache-write prices in one call (2026-10-01, cleanup review C3) =======
#
# A tool round's cache breakpoint is always written at the 5-minute tier, even
# when the session runs at 1 hour (agents/backend.py's _IN_TURN_CACHE_CONTROL),
# so one call can write at both prices. Priced as one, it would silently
# over-report every such call by 60%.

def test_the_five_minute_part_of_a_one_hour_call_is_priced_at_five_minutes():
    mixed = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0,
        cache_creation_input_tokens=1_000_000, cache_ttl="1h", cache_creation_5m_input_tokens=400_000,
    )
    # $2/M input: 600k at 2x plus 400k at 1.25x.
    assert mixed == pytest.approx(0.6 * 2.0 * 2.0 + 0.4 * 2.0 * 1.25)


def test_a_five_minute_call_is_priced_the_same_with_or_without_the_split():
    plain = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0, cache_creation_input_tokens=1000, cache_ttl="5m",
    )
    split = estimate_cost_usd(
        "claude-sonnet-5", input_tokens=0, output_tokens=0, cache_creation_input_tokens=1000, cache_ttl="5m",
        cache_creation_5m_input_tokens=1000,
    )
    assert plain == split


def test_response_cost_usd_prices_a_response_from_every_field_it_carries():
    """
    The one way the cost logs price a response. Regression for the call site
    it replaced in agents/usage_log.py, which never passed cache_ttl and so
    priced every 1-hour write at the 5-minute rate.
    """
    from agents.backend import AgentResponse
    from agents.pricing import response_cost_usd

    response = AgentResponse(
        text="", model="claude-sonnet-5", input_tokens=0, output_tokens=0,
        cache_creation_input_tokens=1_000_000, cache_ttl="1h", cache_creation_5m_input_tokens=400_000,
    )
    assert response_cost_usd(response) == pytest.approx(0.6 * 2.0 * 2.0 + 0.4 * 2.0 * 1.25)


# === the OpenAI cache style (2026-12-03): writes at 1.25x, reads a multiple, both following the long tier ===

@pytest.mark.parametrize("model", ["gpt-6.2-sol", "gpt-6.2-sol-openrouter"])
def test_openai_prices_every_uncached_token_as_a_cache_write(model):
    """
    Since GPT-5.6 OpenAI bills a cache write at 1.25x the input price by default, and Chat Completions
    is not known to report writes apart from misses: so a miss is priced as a write ($2.50, not $2.00,
    for Sol), and an estimate never runs low.
    """
    # 100K tokens each, under the 272K long-prompt line.
    assert estimate_cost_usd(model, input_tokens=100_000, output_tokens=0) == pytest.approx(0.250)
    assert estimate_cost_usd(model, 0, 100_000) == pytest.approx(1.00)
    assert estimate_cost_usd(model, 0, 0, cache_read_input_tokens=100_000) == pytest.approx(0.010)
    assert estimate_cost_usd(model, 0, 0, cache_read_input_tokens=100_000, cache_ttl="nonsense") == pytest.approx(0.010)


def test_openai_long_prompts_double_input_and_cache_and_raise_output_by_half():
    """Above 272K input tokens every rate of the request moves: $4 in (so $5 as a write), $15 out, $0.20 cached."""
    cost = estimate_cost_usd("gpt-6.2-sol", input_tokens=200_000, output_tokens=100_000, cache_read_input_tokens=100_000)
    assert cost == pytest.approx(0.2 * 5.00 + 0.1 * 15.00 + 0.1 * 0.20)
    assert estimate_cost_usd("gpt-6.2-sol", input_tokens=272_000, output_tokens=0) == pytest.approx(0.272 * 2.50)


def test_luna_reads_its_cache_at_a_tenth_not_a_twentieth():
    assert estimate_cost_usd("gpt-6-luna-openrouter", 0, 0, cache_read_input_tokens=100_000) == pytest.approx(0.001)
