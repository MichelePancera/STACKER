"""
agents/model_registry.py — the one place a model's capabilities (provider,
effort levels, whether the cache dial applies) are declared, and the
cross-file invariants that keep it honest against agents/pricing.py.

WHAT'S WORTH PINNING HERE:
The registry is what makes "effort is per-model" and "the cache dial is
Anthropic-only" true everywhere at once — the UI, the /effort and /cache
commands, and the settings validation all ask it. Two kinds of thing go
wrong silently and cost real money or a mid-run crash, so both are pinned:
  - a model offered to the user that agents/pricing.py can't price (the whole
    sitting runs, bills, then crashes reporting its cost — same reasoning as
    the old test_every_offered_model_can_actually_be_priced), and
  - the registry's view of caching drifting from pricing.py's (the UI shows a
    live cache dial for a model priced as if it had none, or vice versa).
"""

import pytest

from agents import model_registry
from agents.agent_settings import AVAILABLE_MODELS
from agents.pricing import CACHE_STYLE_BY_MODEL, ANTHROPIC_CACHE_STYLE, estimate_cost_usd


def test_available_models_is_the_registrys_selectable_list():
    """AVAILABLE_MODELS is now derived from the registry — the dropdown and /model offer exactly what's declared selectable."""
    assert AVAILABLE_MODELS == model_registry.selectable_ids()


def test_deepseek_is_offered_and_claude_still_is():
    """The whole point of this change: a second provider's model is selectable alongside Claude."""
    assert "deepseek-v4-pro" in AVAILABLE_MODELS
    assert "claude-sonnet-5" in AVAILABLE_MODELS


def test_the_current_claude_models_are_offered():
    """Opus, Sonnet and Haiku 5.5 (added 2026-10-19) are in the dropdown, next to the ones they succeed."""
    for model in ("claude-opus-5-6", "claude-sonnet-5-6", "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"):
        assert model in AVAILABLE_MODELS, model


def test_grok_is_offered():
    """xAI's Grok 4.6 (added 2026-09-03) is selectable — the third provider through the same registry path."""
    assert "grok-4.6" in AVAILABLE_MODELS


def test_an_open_self_hosted_model_is_offered():
    """Michele 2026-09-30: "I need an open model in the list" — Qwen3 30B-A3B (Apache-2.0) is selectable."""
    assert "qwen3-30b-a3b" in AVAILABLE_MODELS


def test_every_selectable_model_can_actually_be_priced():
    """
    THE invariant behind AVAILABLE_MODELS, unchanged in spirit from its old
    home in test_agent_settings.py: estimate_cost_usd() raises on a model it
    can't price, and runs at the END of a sitting — so an unpriced offered
    model would bill a whole run and then crash reporting its cost.
    """
    for model in model_registry.selectable_ids():
        estimate_cost_usd(model, input_tokens=1000, output_tokens=100)


@pytest.mark.parametrize("model, expected_provider", [
    ("claude-opus-5-6", model_registry.ANTHROPIC),
    ("claude-sonnet-5-6", model_registry.ANTHROPIC),
    ("claude-opus-5-5", model_registry.ANTHROPIC),
    ("claude-sonnet-5-5", model_registry.ANTHROPIC),
    ("claude-haiku-5-5", model_registry.ANTHROPIC),
    ("claude-opus-4-8", model_registry.ANTHROPIC),
    ("claude-sonnet-5", model_registry.ANTHROPIC),
    ("claude-haiku-4-5", model_registry.ANTHROPIC),
    ("deepseek-v4-pro", model_registry.OPENAI_COMPATIBLE),
    ("grok-4.6", model_registry.OPENAI_COMPATIBLE),
    ("qwen3-30b-a3b", model_registry.OPENAI_COMPATIBLE),
    ("gemma-4-12b", model_registry.OPENAI_COMPATIBLE),
    ("gemma-4-e2b", model_registry.OPENAI_COMPATIBLE),
    ("qwen3.8-27b", model_registry.OPENAI_COMPATIBLE),
    ("qwen3.5-27b", model_registry.OPENAI_COMPATIBLE),
    ("glm-5.3", model_registry.OPENAI_COMPATIBLE),
    ("glm-5.3-flash", model_registry.OPENAI_COMPATIBLE),
    ("deepseek-v4.1-flash", model_registry.OPENAI_COMPATIBLE),
    ("gpt-oss-120b", model_registry.OPENAI_COMPATIBLE),
    ("kimi-k3.1-pro", model_registry.OPENAI_COMPATIBLE),
])
def test_provider_mapping(model, expected_provider):
    """Which backend serves a model — this is what agents/backend_router.py routes on."""
    assert model_registry.provider(model) == expected_provider


@pytest.mark.parametrize("model, levels", [
    ("claude-sonnet-5", ("low", "medium", "high", "xhigh", "max")),
    ("claude-opus-4-8", ("low", "medium", "high", "xhigh", "max")),
    ("claude-opus-5-6", ("low", "medium", "high", "xhigh", "max")),
    ("claude-sonnet-5-6", ("low", "medium", "high", "xhigh", "max")),
    ("claude-opus-5-5", ("low", "medium", "high", "xhigh", "max")),
    ("claude-sonnet-5-5", ("low", "medium", "high", "xhigh", "max")),
    ("claude-haiku-5-5", ("low", "medium", "high", "xhigh", "max")),  # unlike Haiku 4.5, takes effort
    ("deepseek-v4-pro", ("high", "max")),
    ("grok-4.6", ("low", "medium", "high", "xhigh")),  # xAI's real four, no 5->N translation
    ("claude-haiku-4-5", ()),  # takes no effort parameter at all
    ("qwen3-30b-a3b", ()),     # open Qwen3: thinking on/off only, no graded effort
    ("qwen3.5-27b", ()),       # OpenRouter lists no reasoning_effort for it
    ("mimo-v2.6-flash", ()),   # the same (2026-12-04: it offered low/medium/high it does not have)
    ("gemma-4-12b", ()),       # a local Gemma: thinking on/off only
    ("gemma-4-e2b", ()),
])
def test_effort_levels_are_per_model(model, levels):
    assert model_registry.effort_levels(model) == levels


def test_every_default_effort_is_a_level_its_model_accepts():
    """default_effort is what set_model snaps to — it must itself be valid for the model, or the snap would 400. Checked for every model that takes an effort at all (was DeepSeek-only before Grok joined)."""
    for model in model_registry.known_ids():
        spec = model_registry.spec(model)
        if spec.effort_levels:
            assert spec.default_effort in spec.effort_levels, model
        else:
            assert spec.default_effort is None, model


@pytest.mark.parametrize("model, supports", [
    ("claude-sonnet-5", True),
    ("claude-opus-4-8", True),
    ("claude-opus-5-5", True),
    ("claude-sonnet-5-5", True),
    ("claude-haiku-5-5", True),
    ("claude-haiku-4-5", True),
    ("deepseek-v4-pro", False),
    ("grok-4.6", False),  # xAI caches automatically too — no TTL dial
    ("qwen3-30b-a3b", False),  # self-hosted: nothing to tune
    ("gemma-4-12b", False),    # on the person's own computer: the same
    ("gemma-4-e2b", False),
])
def test_supports_cache_ttl_is_per_model(model, supports):
    assert model_registry.supports_cache_ttl(model) is supports


def test_registry_and_pricing_agree_on_which_models_have_a_cache_ttl():
    """
    The cross-file invariant: the registry's supports_cache_ttl (what the UI
    uses to enable/disable the cache dial) must match agents/pricing.py's
    cache style (Anthropic-style = has a TTL to price; DeepSeek-style = none).
    They're kept in sync by THIS test rather than a shared import, the same
    discipline used between pricing.py and agent_settings.py.
    """
    for model in model_registry.known_ids():
        style = CACHE_STYLE_BY_MODEL[model]
        assert model_registry.supports_cache_ttl(model) == (style == ANTHROPIC_CACHE_STYLE), model


def test_any_supports_cache_ttl():
    """Used to decide whether the whole-session cache dial is live — true if ANY agent is on a model it affects."""
    assert model_registry.any_supports_cache_ttl(["deepseek-v4-pro", "claude-sonnet-5"]) is True
    assert model_registry.any_supports_cache_ttl(["deepseek-v4-pro"]) is False
    assert model_registry.any_supports_cache_ttl([]) is False


def test_unknown_model_raises_rather_than_guessing():
    with pytest.raises(ValueError):
        model_registry.spec("gpt-4")


# === connection facts: two vendors share one backend, so key/endpoint are per-model ===

def test_openai_compatible_models_declare_their_own_key_and_endpoint():
    """
    What OpenAICompatibleBackend builds its client from since Grok joined
    DeepSeek on the same backend (2026-09-03): each vendor's key env var and
    documented endpoint live on its ModelSpec. If these drifted, a mid-run
    model switch could bill the wrong vendor or hit the wrong endpoint.
    """
    deepseek = model_registry.spec("deepseek-v4-pro")
    assert deepseek.api_key_env == "DEEPSEEK_API_KEY"
    assert deepseek.base_url_env == "DEEPSEEK_BASE_URL"
    assert deepseek.default_base_url == "https://api.deepseek.com"

    grok = model_registry.spec("grok-4.6")
    assert grok.api_key_env == "XAI_API_KEY"
    assert grok.base_url_env == "XAI_BASE_URL"
    assert grok.default_base_url == "https://api.x.ai/v1"


def test_every_openai_compatible_model_has_complete_connection_facts():
    """
    A model routed to OpenAICompatibleBackend with no key env var or endpoint
    would fail only on its first billed call — pin it here instead. Since the
    self-hosted Qwen (2026-09-30) a model may have NO default endpoint, but
    then it must name the env var people set it in, or nobody could use it.
    """
    for model in model_registry.known_ids():
        spec = model_registry.spec(model)
        if spec.provider == model_registry.OPENAI_COMPATIBLE:
            assert spec.api_key_env, model
            assert spec.default_base_url or spec.base_url_env, model


def test_only_self_hosted_models_skip_the_key_and_the_default_endpoint():
    """
    The self-hosted Qwen has no vendor, so no required key and no default
    endpoint (a default would point at someone's cloud — the thing the ETA
    registry's no-egress rating rules out). Every PAID vendor keeps both: a
    missing key there is a real error, not something to paper over.
    """
    qwen = model_registry.spec("qwen3-30b-a3b")
    assert qwen.api_key_optional is True
    assert qwen.default_base_url is None
    assert qwen.base_url_env == "QWEN_BASE_URL"
    assert qwen.served_model_name_env == "QWEN_MODEL_NAME"
    for model in ("deepseek-v4-pro", "grok-4.6"):
        spec = model_registry.spec(model)
        assert spec.api_key_optional is False, model
        assert spec.default_base_url, model


@pytest.mark.parametrize("model, lm_studio_name, name_env", [
    ("gemma-4-12b", "google/gemma-4-12b", "GEMMA_4_12B_MODEL_NAME"),
    ("gemma-4-e2b", "google/gemma-4-e2b", "GEMMA_4_E2B_MODEL_NAME"),
])
def test_local_gemma_models_share_one_local_server_and_cost_nothing(model, lm_studio_name, name_env):
    """
    Gemma 4 E2B and 12B (2026-11-10) run on the person's own computer: one
    address for both (one local server holds several models), no key, no
    default address (a machine's own value lives in .env), LM Studio's name
    on the wire unless the person's server calls the model something else.
    """
    assert model in AVAILABLE_MODELS
    spec = model_registry.spec(model)
    assert spec.base_url_env == "LOCAL_MODEL_BASE_URL"
    assert spec.default_base_url is None
    assert spec.api_key_env == "LOCAL_MODEL_API_KEY"
    assert spec.api_key_optional is True
    assert spec.wire_model_id == lm_studio_name
    assert spec.served_model_name_env == name_env
    assert spec.reads_images is True
    # Nobody bills a model on your own computer.
    assert estimate_cost_usd(model, input_tokens=1_000_000, output_tokens=1_000_000) == 0


def test_output_budgets_are_per_model():
    """
    Grok gets the Anthropic backend's 64000 so a Grok-vs-Claude A/B isn't
    budget-lopsided; DeepSeek deliberately keeps the old 32000 (its real
    ceiling is unverified — see PROJECT_LOG.md 2026-09-01/03).
    """
    assert model_registry.spec("grok-4.6").max_output_tokens == 64000
    assert model_registry.spec("deepseek-v4-pro").max_output_tokens == 32000


# === the cache-affinity header is a per-model fact (2026-09-03) ===
# xAI's cache is per server, so Grok wants a conversation id header on every
# call; DeepSeek's automatic cache needs no hint; Anthropic's caching is
# explicit breakpoints, not routing. Declared once here, read by
# agents/openai_backend.py — never hardcoded next to a vendor's endpoint.

@pytest.mark.parametrize("model, header", [
    ("grok-4.6", "x-grok-conv-id"),
    ("deepseek-v4-pro", None),
    ("claude-sonnet-5", None),
    ("claude-opus-4-8", None),
    ("claude-opus-5-5", None),
    ("claude-sonnet-5-5", None),
    ("claude-haiku-5-5", None),
    ("claude-haiku-4-5", None),
])
def test_cache_affinity_header_is_per_model(model, header):
    assert model_registry.cache_affinity_header(model) == header


def test_no_anthropic_model_declares_an_affinity_header():
    """
    The Anthropic backend sends no extra headers, so a header declared on a
    Claude model would be silently ignored — exactly the "control that does
    nothing" this registry exists to prevent. Pinned so a future spec can't
    copy the Grok line onto the wrong provider.
    """
    for model in model_registry.known_ids():
        if model_registry.provider(model) == model_registry.ANTHROPIC:
            assert model_registry.cache_affinity_header(model) is None, model


# === open models through OpenRouter (2026-09-30) ===
# Michele: the open models should be in the dropdown whether or not anyone
# has a key yet. One gateway, one key, so the connection facts are shared.

OPENROUTER_MODELS = {
    "qwen3.8-27b": "qwen/qwen3.8-27b",
    "glm-5.3": "z-ai/glm-5.3",
    "glm-5.3-flash": "z-ai/glm-5.3-flash",
    "deepseek-v4.1-flash": "deepseek/deepseek-v4.1-flash",
    "gpt-oss-120b": "openai/gpt-oss-120b",
    "kimi-k3.1-pro": "moonshotai/kimi-k3.1-pro",
}


@pytest.mark.parametrize("model, wire_id", sorted(OPENROUTER_MODELS.items()))
def test_openrouter_models_are_offered_with_shared_connection_facts(model, wire_id):
    assert model in AVAILABLE_MODELS
    spec = model_registry.spec(model)
    assert spec.api_key_env == "OPENROUTER_API_KEY"
    assert spec.base_url_env == "OPENROUTER_BASE_URL"
    assert spec.default_base_url == "https://openrouter.ai/api/v1"
    assert spec.api_key_optional is False  # a paid gateway: a missing key is an error
    # OpenRouter knows each model by "maker/name"; our id stays short.
    assert spec.wire_model_id == wire_id
    assert spec.effort_levels == model_registry.OPENROUTER_EFFORT_LEVELS


def test_qwen35_27b_shares_openrouter_connection_but_has_no_effort_slider():
    """
    Qwen3.5 27B (2026-11-10) reaches OpenRouter like the models above, but
    OpenRouter lists no reasoning_effort for it: no slider, so the backend
    sends none (a control that does nothing is what this registry prevents).
    """
    assert "qwen3.5-27b" in AVAILABLE_MODELS
    spec = model_registry.spec("qwen3.5-27b")
    assert spec.api_key_env == "OPENROUTER_API_KEY"
    assert spec.base_url_env == "OPENROUTER_BASE_URL"
    assert spec.default_base_url == "https://openrouter.ai/api/v1"
    assert spec.api_key_optional is False
    assert spec.wire_model_id == "qwen/qwen3.5-27b"
    assert spec.effort_levels == ()
    assert spec.default_effort is None
    assert spec.reads_images is True  # a native vision-language model
    # Its stingiest host allows 65,536 output tokens.
    assert spec.max_output_tokens <= 65536


def test_gpt_oss_gets_a_budget_its_131k_window_can_hold():
    """64000 output plus a long prompt would overflow gpt-oss-120b's 131K context."""
    assert model_registry.spec("gpt-oss-120b").max_output_tokens == 32000


def test_every_model_that_needs_a_key_says_where_to_get_one():
    """The missing-key message (agents/api_keys.py) points at this URL — a keyed model without one would give a half-useful message."""
    for model in model_registry.known_ids():
        spec = model_registry.spec(model)
        if spec.provider == model_registry.OPENAI_COMPATIBLE and not spec.api_key_optional:
            assert spec.api_key_url, model
