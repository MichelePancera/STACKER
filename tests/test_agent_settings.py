"""
Per-agent model/effort settings, and the two ways to change them mid-run
(the UI's sliders and the terminal's /effort command).

WHAT'S WORTH TESTING HERE, AND WHY:
The whole point of agents/agent_settings.py is that ONE place decides what
every agent runs at, and that a change reaches an agent that is already
running. Both properties are invisible at rest and expensive to check by
hand — checking the second one live means paying for a real multi-turn
session and watching a slider take effect. So:
  - the recommended values are pinned here, because they encode real,
    hard-won reasoning (see agent_settings.py's docstring) that a careless
    edit could silently undo;
  - the backend is checked to resolve its settings LIVE rather than at
    construction, since baking them in at __init__ is exactly what this
    change fixed and exactly what a future refactor might reintroduce;
  - the /effort parser is checked to leave ordinary messages alone, because
    a false positive there would silently eat a real message to an agent
    instead of sending it.
"""

import pytest

import anthropic

from agents import backend as backend_module
from agents import model_registry
from agents.agent_settings import (
    AGENT_NAMES,
    AVAILABLE_MODELS,
    CACHE_TTLS,
    DEFAULT_CACHE_TTL,
    EFFORT_LEVELS,
    RECOMMENDED,
    TOGGLABLE_AGENTS,
    AgentSetting,
    live_settings,
)
from agents.backend import AnthropicBackend
from agents.backend_router import build_backend
from agents.openai_backend import OpenAICompatibleBackend
from agents.pricing import estimate_cost_usd
from agents.settings_command import handle_settings_command, install_console_commands

# NO TEARDOWN FIXTURE HERE, DELIBERATELY: there used to be an autouse
# `restore_live_settings` that called reset() after every test, because the
# settings were one module-level singleton that survived between tests in the
# same process. They now belong to a session, and conftest.py's
# isolated_session gives every test its own — so a test that turns Author
# down cannot leak into the next one, because the next one isn't looking at
# the same object. Removing the fixture is part of the change rather than an
# oversight: kept, it would have gone on passing while checking nothing.


@pytest.fixture
def dummy_client(monkeypatch):
    """
    Let a test build a real AnthropicBackend without a real client.

    conftest's no_api_calls makes anthropic.Anthropic() raise, on purpose —
    but the thing under test here (which model/effort a backend picks) is
    decided entirely before any call is made. Replacing the client with an
    inert object keeps that guarantee intact — this cannot reach the network
    — while letting the constructor run.
    """
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())


def test_recommended_covers_every_agent_with_valid_values():
    assert set(RECOMMENDED) == set(AGENT_NAMES)
    for setting in RECOMMENDED.values():
        assert setting.effort in EFFORT_LEVELS
        assert setting.model


def test_recommended_efforts_are_the_agreed_ones():
    """
    Pinned deliberately: these four values are a judgement about wall-clock
    speed vs. correctness risk, re-derived from real per-call timing
    measured across three live tests on 2026-07-21/22 (see
    PROJECT_LOG.md) — not the older cost-only reasoning these replaced. If
    this test fails, the question to answer is "did we genuinely change our
    minds, informed by new evidence?" — not "what number makes it pass?".

    Planner alone sits above "low": unlike the Author (whose mistakes
    are backstopped by the STACK-API round-trip most of the time) a Planner
    mistake propagates into every later call's `topic` for the rest of the
    session — confirmed live 2026-07-22, when a "low" Planner misdiagnosed
    a build failure. See agents/agent_settings.py's own module docstring
    for the full reasoning behind all four.
    """
    assert RECOMMENDED["author"].effort == "low"
    assert RECOMMENDED["retriever"].model == "claude-haiku-5-5"
    assert RECOMMENDED["planner"].effort == "medium"
    assert RECOMMENDED["concierge"].effort == "low"
    # Models re-pinned 2026-10-19 (Michele): Concierge/Planner/Author on
    # Sonnet 5.5, the Retriever on Haiku 5.5 (they were on Grok 4.6 from
    # 2026-09-03). The efforts above deliberately did NOT move: they're
    # per-role judgements that transfer.
    assert RECOMMENDED["author"].model == "claude-sonnet-5-5"
    assert RECOMMENDED["planner"].model == "claude-sonnet-5-5"
    assert RECOMMENDED["concierge"].model == "claude-sonnet-5-5"


def test_every_offered_model_can_actually_be_priced():
    """
    THE invariant behind AVAILABLE_MODELS. estimate_cost_usd() raises on a
    model it doesn't know, and it runs at the END of a sitting
    (agents/pipeline_runner.py) — so an unpriced model offered in the UI
    wouldn't fail when it was picked. The whole session would run, bill real
    money, and then crash on the way to reporting what it cost. Adding a
    model means pricing it too, and this is what says so.
    """
    for model in AVAILABLE_MODELS:
        estimate_cost_usd(model, input_tokens=1000, output_tokens=100)


def test_recommended_models_are_offered_in_the_dropdown():
    """Otherwise "Reset to recommended" would set a value the dropdown can't display."""
    for setting in RECOMMENDED.values():
        assert setting.model in AVAILABLE_MODELS


def test_set_model_changes_what_get_returns():
    assert live_settings().set_model("author", "claude-opus-4-8") is True
    assert live_settings().get("author").model == "claude-opus-4-8"


def test_set_model_leaves_the_effort_alone():
    before = live_settings().get("author").effort
    live_settings().set_model("author", "claude-opus-4-8")
    assert live_settings().get("author").effort == before


def test_set_model_reports_a_no_op():
    live_settings().set_model("author", "claude-opus-4-8")
    assert live_settings().set_model("author", "claude-opus-4-8") is False


@pytest.mark.parametrize("model", [
    "claude-opus-4-7",              # a real model, but this project has no price for it
    "claude-haiku-4-5-20251001",    # priced, but a dated alias the dropdown doesn't offer
    "gpt-4",
    "",
])
def test_set_model_rejects_anything_not_offered(model):
    with pytest.raises(ValueError):
        live_settings().set_model("author", model)


def test_reset_restores_models_too_not_just_effort():
    # Dirty effort while still on a model that accepts it, THEN dirty the
    # model — order matters now that effort is validated per model (Haiku
    # accepts no effort at all, so setting one on it would rightly refuse).
    live_settings().set_effort("author", "low")
    live_settings().set_model("author", "claude-haiku-4-5")
    live_settings().reset()
    assert live_settings().get("author") == RECOMMENDED["author"]


def test_recommended_agents_default_to_enabled():
    # But Ben's enricher (2026-11-25): his /develop-section doesn't run it, so it starts off.
    for name, setting in RECOMMENDED.items():
        assert setting.enabled is (name != "ben_enricher"), name


def test_only_the_author_and_the_students_are_togglable():
    """
    Pinned deliberately, same reasoning as test_recommended_efforts_are_the_
    agreed_ones: Planner and Concierge being structurally load-bearing (see
    PROJECT_LOG.md's "Planner-owned per-agent enable/disable" design) is a
    judgement call, not an implementation detail that should drift silently.
    The Reviewer left this set on 2026-07-31 along with the agent itself; the
    two students joined it on 2026-10-22 (session 3), each with its switch;
    Small steps' blind solver on 2026-11-02 (agents/small_steps.py); Ben's enricher on 2026-11-25
    (agents/ben_pipeline.py), a separate step in his own kit.
    """
    assert set(TOGGLABLE_AGENTS) == {"orchestrator", "author", "breaker", "student", "solver", "ben_enricher"}


def test_set_enabled_changes_what_get_returns():
    assert live_settings().set_enabled("author", False) is True
    assert live_settings().get("author").enabled is False


def test_set_enabled_leaves_effort_and_model_alone():
    before = live_settings().get("author")
    live_settings().set_enabled("author", False)
    after = live_settings().get("author")
    assert after.effort == before.effort
    assert after.model == before.model


def test_set_enabled_reports_a_no_op():
    live_settings().set_enabled("author", False)
    assert live_settings().set_enabled("author", False) is False


@pytest.mark.parametrize("agent_name", ["planner", "concierge"])
def test_set_enabled_rejects_disabling_a_non_togglable_agent(agent_name):
    """
    Planner and Concierge can't be turned off — Planner runs the approval
    loop the rest of the pipeline depends on, and Concierge routes every
    session. A test suite that could silently let this slip would defeat
    the whole point of the restriction.
    """
    with pytest.raises(ValueError):
        live_settings().set_enabled(agent_name, False)
    # And the attempt must not have partially applied.
    assert live_settings().get(agent_name).enabled is True


@pytest.mark.parametrize("agent_name", ["planner", "concierge", "author", "retriever"])
def test_set_enabled_always_allows_turning_something_on(agent_name):
    """Turning ON is never rejected, even for a non-togglable agent — it's a no-op there, which is what lets reset() restore every agent uniformly."""
    assert live_settings().set_enabled(agent_name, True) is False  # already on


def test_reset_restores_enabled_too():
    live_settings().set_enabled("author", False)
    live_settings().reset()
    assert live_settings().get("author").enabled is True


# === cache TTL — one session-wide dial, not per-agent (see set_cache_ttl) ===

def test_cache_ttls_are_the_two_offered_values():
    """
    Pinned deliberately, same reasoning as test_only_the_author_is_togglable: agents/pricing.py's CACHE_WRITE_MULTIPLIER_BY_TTL has one
    entry per value here, kept in sync by hand rather than by a shared
    import (see that file's docstring) — a silent third value added here
    would otherwise raise only deep inside a real, billed call.
    """
    assert CACHE_TTLS == ("5m", "1h")


def test_default_cache_ttl_is_1h():
    """
    Changed from 5m, 2026-07-22 (Michele's call, see PROJECT_LOG.md): a
    real sitting's actual call spacing (planning back-and-forth, a
    multi-round build loop, review) routinely exceeds 5 minutes, forcing
    an expensive fresh cache WRITE instead of a cheap cache READ — 1h's
    pricier write is worth it once that's accounted for.
    """
    assert live_settings().cache_ttl() == DEFAULT_CACHE_TTL == "1h"


def test_set_cache_ttl_changes_what_cache_ttl_returns():
    assert live_settings().set_cache_ttl("5m") is True
    assert live_settings().cache_ttl() == "5m"


def test_set_cache_ttl_reports_a_no_op():
    live_settings().set_cache_ttl("5m")
    assert live_settings().set_cache_ttl("5m") is False


@pytest.mark.parametrize("ttl", ["1H", "1 hour", "5min", "", "10m"])
def test_set_cache_ttl_rejects_anything_not_offered(ttl):
    """
    Same reasoning as set_effort/set_model: an invalid value stored here
    wouldn't fail here — it would fail as a 400 from the API on the next
    real call, after the run had already spent money getting there.
    """
    with pytest.raises(ValueError):
        live_settings().set_cache_ttl(ttl)


def test_reset_restores_cache_ttl_too():
    live_settings().set_cache_ttl("5m")
    live_settings().reset()
    assert live_settings().cache_ttl() == DEFAULT_CACHE_TTL


def test_cache_ttl_is_independent_of_every_agent_setting():
    """Switching the session-wide cache TTL must not touch any agent's own model/effort/enabled."""
    before = live_settings().all()
    live_settings().set_cache_ttl("5m")
    assert live_settings().all() == before


def test_backend_picks_up_a_model_chosen_before_the_run(dummy_client):
    """
    The model dropdown's whole job: chosen on the start screen, in effect
    for the session that follows. Backends are built when the session
    starts, so this is the ordering that matters.
    """
    live_settings().set_model("author", "claude-opus-4-8")
    author = AnthropicBackend(agent_name="author")
    assert author._resolve_for_turn() == ("claude-opus-4-8", RECOMMENDED["author"].effort)


def test_set_effort_changes_what_get_returns():
    # "xhigh", not "max": Grok's top level is "xhigh", and "xhigh" is also
    # valid on every effort-taking Claude model, so this test doesn't care
    # which side of the registry the default sits on.
    assert live_settings().set_effort("author", "xhigh") is True
    assert live_settings().get("author").effort == "xhigh"


def test_set_effort_reports_a_no_op_rather_than_announcing_one():
    """False means 'already there' — what stops the UI/terminal saying something changed when nothing did."""
    live_settings().set_effort("author", "xhigh")
    assert live_settings().set_effort("author", "xhigh") is False


def test_set_effort_leaves_the_model_alone():
    """Effort is the runtime dial; the model is not (see agent_settings.py's docstring)."""
    before = live_settings().get("planner").model
    live_settings().set_effort("planner", "high")
    assert live_settings().get("planner").model == before


@pytest.mark.parametrize("agent_name, effort", [
    ("author", "ultracode"),   # plausible-looking but not a real API level
    ("author", "HIGH"),        # the API is case-sensitive; near-misses must not slip through
    ("autor", "high"),         # typo'd agent
])
def test_set_effort_rejects_junk_instead_of_storing_it(agent_name, effort):
    """
    An invalid value stored here wouldn't fail here — it would fail as a 400
    from the API on the next real call, mid-run, after the run had already
    spent money getting there. So it has to be refused at the door.
    """
    with pytest.raises(ValueError):
        live_settings().set_effort(agent_name, effort)


def test_reset_restores_every_recommended_value():
    # Dirty every agent in a way its own model allows: effort where the model
    # takes one, else the model itself. Every default model takes effort since
    # 2026-10-19 (Haiku 5.5 does), so the retriever is also moved to Haiku
    # 4.5, which takes none: reset must restore a no-effort agent too.
    for agent_name in AGENT_NAMES:
        if model_registry.effort_levels(live_settings().get(agent_name).model):
            # "xhigh" is a real level on Grok AND on every effort-taking
            # Claude model.
            live_settings().set_effort(agent_name, "xhigh")
        else:
            live_settings().set_model(agent_name, "claude-sonnet-5")
    live_settings().set_model("retriever", "claude-haiku-4-5")
    live_settings().reset()
    assert live_settings().all() == RECOMMENDED


def test_backend_resolves_its_settings_live_not_at_construction(dummy_client):
    """
    THE property the sliders depend on: a backend built before a change
    still picks the change up. Construction order here mirrors the real one
    — the UI builds all four backends, then the pipeline runs for minutes,
    then a slider moves.
    """
    author = AnthropicBackend(agent_name="author")
    assert author._resolve_for_turn() == ("claude-sonnet-5-5", RECOMMENDED["author"].effort)

    live_settings().set_effort("author", "xhigh")

    assert author._resolve_for_turn() == ("claude-sonnet-5-5", "xhigh")


def test_backend_pins_win_over_live_settings(dummy_client):
    """A one-off experiment shouldn't be at the mercy of a slider someone else moves."""
    pinned = AnthropicBackend(agent_name="planner", model="claude-haiku-4-5", effort="max")
    live_settings().set_effort("planner", "low")
    assert pinned._resolve_for_turn() == ("claude-haiku-4-5", "max")


def test_backend_pins_only_what_it_was_given(dummy_client):
    """A pinned model still follows the live effort — the two are independent."""
    half_pinned = AnthropicBackend(agent_name="planner", model="claude-haiku-4-5")
    live_settings().set_effort("planner", "xhigh")
    assert half_pinned._resolve_for_turn() == ("claude-haiku-4-5", "xhigh")


def test_backend_without_an_agent_name_falls_back(dummy_client):
    """AnthropicBackend() with nothing still works, exactly as before this change."""
    anonymous = AnthropicBackend()
    assert anonymous._resolve_for_turn() == (
        backend_module.AnthropicBackend.FALLBACK_MODEL,
        backend_module.AnthropicBackend.FALLBACK_EFFORT,
    )


def test_backend_rejects_an_unknown_agent_name_at_construction(dummy_client):
    with pytest.raises(ValueError):
        AnthropicBackend(agent_name="autor")


@pytest.mark.parametrize("message", [
    "Make a question about integration by parts",
    "",
    "   ",
    "what effort are you using?",          # mentions the word, isn't the command
    "/efforts author high",                # near-miss command name
    "/effortless",
    "/modeling author high",               # near-miss of /model
    "/agentic author off",                 # near-miss of /agent
])
def test_ordinary_messages_are_passed_straight_through(message):
    """
    None means "not for me — give it to the agents". A false positive here
    would silently swallow a real message instead of sending it, which is
    worse than the command not working at all.
    """
    assert handle_settings_command(message) is None


def test_command_sets_the_effort_and_stays_quiet_about_it():
    """
    "" means handled-with-nothing-to-print: agent_settings.py already
    announces a change through emit(), so a reply here would print the same
    thing twice in the same terminal. "xhigh" rather than "low": author's
    RECOMMENDED default is "low" itself now, and setting an agent to its
    own current value is correctly a no-op (see the case-insensitive test
    right below, which relies on that same no-op behavior on purpose) — a
    real change needs a genuinely different target. And "xhigh" rather than
    "max" because the author's default model is Grok since 2026-09-03, and
    Grok's ladder tops out at "xhigh".
    """
    assert handle_settings_command("/effort author xhigh") == ""
    assert live_settings().get("author").effort == "xhigh"


def test_command_is_case_and_space_insensitive():
    assert handle_settings_command("  /EFFORT  Author  XHIGH  ") == ""
    assert live_settings().get("author").effort == "xhigh"


def test_bare_command_reports_every_agent_without_changing_anything():
    reply = handle_settings_command("/effort")
    for agent_name in AGENT_NAMES:
        assert agent_name in reply
    assert live_settings().all() == RECOMMENDED


@pytest.mark.parametrize("command", [
    "/effort author",              # missing the level
    "/effort author high please",  # too many words
    "/effort nobody high",         # unknown agent
    "/effort author ultracode",    # unknown level
])
def test_malformed_commands_explain_themselves_and_change_nothing(command):
    """
    A command that's handled but wrong must not raise — it's typed at a chat
    prompt mid-run, and crashing a live, already-paid-for session over a
    typo would be far worse than saying "I didn't understand that".
    """
    reply = handle_settings_command(command)
    assert reply, "a malformed command should say something rather than pass silently"
    assert "/effort" in reply, "the reply should show the usage"
    assert live_settings().all() == RECOMMENDED


def test_installed_command_is_swallowed_and_never_reaches_the_agents(monkeypatch, capsys):
    """
    The seam the whole terminal feature hangs on: install_console_commands()
    wraps input(), so a /effort line must be applied and then NOT returned —
    the pipeline should see only the real message that follows it. If this
    regressed, an agent would receive "/effort author low" as a chat turn
    and earnestly try to answer it.
    """
    typed = iter(["/effort author low", "Make a question about limits"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    install_console_commands()
    received = input("You: ")

    assert received == "Make a question about limits"
    assert live_settings().get("author").effort == "low"


def test_installed_command_prints_the_status_table_and_reprompts(monkeypatch, capsys):
    typed = iter(["/effort", "hello"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    install_console_commands()
    received = input("You: ")

    assert received == "hello"
    assert "author" in capsys.readouterr().out


def test_settings_are_immutable_so_a_reader_can_hold_one_for_a_whole_turn():
    """
    agents/backend.py holds a resolved setting for the length of a turn.
    That's only safe if what it holds can't be mutated underneath it.
    """
    setting = live_settings().get("author")
    with pytest.raises(Exception):
        setting.effort = "low"
    assert isinstance(setting, AgentSetting)


# === /model command — same shape as /effort, now live-changeable too ===

def _keys_as_given(monkeypatch, **keys):
    """
    Make the missing-key check (agents/api_keys.py) see exactly these keys:
    it reloads the real .env on every call, which would otherwise make these
    tests pass or fail depending on whose machine runs them.
    """
    monkeypatch.setattr("agents.api_keys.load_dotenv", lambda *a, **k: None)
    for name in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY", "XAI_API_KEY", "DEEPSEEK_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    for name, value in keys.items():
        monkeypatch.setenv(name, value)


def test_command_sets_the_model_and_stays_quiet_about_it(monkeypatch):
    _keys_as_given(monkeypatch, ANTHROPIC_API_KEY="test-key")
    assert handle_settings_command("/model author claude-opus-4-8") == ""
    assert live_settings().get("author").model == "claude-opus-4-8"


def test_model_command_is_case_and_space_insensitive(monkeypatch):
    _keys_as_given(monkeypatch, ANTHROPIC_API_KEY="test-key")
    assert handle_settings_command("  /MODEL  Author  Claude-Opus-4-8  ") == ""
    assert live_settings().get("author").model == "claude-opus-4-8"


@pytest.mark.parametrize("command", [
    "/model author",                       # missing the model
    "/model author claude-opus-4-8 extra",  # too many words
    "/model nobody claude-opus-4-8",       # unknown agent
    "/model author gpt-4",                 # unknown/unpriced model
])
def test_malformed_model_commands_explain_themselves_and_change_nothing(command):
    reply = handle_settings_command(command)
    assert reply, "a malformed command should say something rather than pass silently"
    assert "/model" in reply, "the reply should show the usage"
    assert live_settings().all() == RECOMMENDED


def test_bare_model_command_reports_every_agent_without_changing_anything():
    reply = handle_settings_command("/model")
    for agent_name in AGENT_NAMES:
        assert agent_name in reply
    assert live_settings().all() == RECOMMENDED


# === /agent command — the on/off switch, the Author only ===

def test_command_turns_an_agent_off_and_stays_quiet_about_it():
    assert handle_settings_command("/agent author off") == ""
    assert live_settings().get("author").enabled is False


def test_command_turns_an_agent_back_on():
    handle_settings_command("/agent author off")
    assert handle_settings_command("/agent author on") == ""
    assert live_settings().get("author").enabled is True


def test_agent_command_is_case_and_space_insensitive():
    assert handle_settings_command("  /AGENT  Author  OFF  ") == ""
    assert live_settings().get("author").enabled is False


@pytest.mark.parametrize("agent_name", ["planner", "concierge"])
def test_agent_command_refuses_to_disable_a_non_togglable_agent(agent_name):
    """
    Same rule as agents/agent_settings.py's set_enabled, surfaced as a clear
    chat reply rather than a raised exception — this is typed live, mid-run,
    and must not crash the session over an attempt that was never going to
    be allowed.
    """
    reply = handle_settings_command(f"/agent {agent_name} off")
    assert reply, "should explain why, not silently do nothing"
    assert live_settings().get(agent_name).enabled is True


@pytest.mark.parametrize("command", [
    "/agent author",             # missing on/off
    "/agent author maybe",       # not on/off
    "/agent nobody off",         # unknown agent
])
def test_malformed_agent_commands_explain_themselves_and_change_nothing(command):
    reply = handle_settings_command(command)
    assert reply, "a malformed command should say something rather than pass silently"
    assert live_settings().all() == RECOMMENDED


def test_bare_agent_command_reports_every_agent_without_changing_anything():
    reply = handle_settings_command("/agent")
    for agent_name in AGENT_NAMES:
        assert agent_name in reply
    assert live_settings().all() == RECOMMENDED


def test_installed_agent_command_is_swallowed_and_never_reaches_the_agents(monkeypatch):
    typed = iter(["/agent author off", "Make a question about limits"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    install_console_commands()
    received = input("You: ")

    assert received == "Make a question about limits"
    assert live_settings().get("author").enabled is False


def test_model_command_switches_to_a_keyless_model_but_says_the_key_is_missing(monkeypatch):
    """Michele 2026-09-30: every open model stays pickable; a missing key gets a proper message, not a refusal."""
    _keys_as_given(monkeypatch)
    reply = handle_settings_command("/model author glm-5.3")
    assert live_settings().get("author").model == "glm-5.3"  # switched anyway
    assert "OPENROUTER_API_KEY" in reply and "openrouter.ai/keys" in reply


# === /cache command — session-wide, unlike /effort/model/agent (no agent argument) ===

def test_command_sets_the_cache_ttl_and_stays_quiet_about_it():
    assert handle_settings_command("/cache 5m") == ""
    assert live_settings().cache_ttl() == "5m"


def test_cache_command_is_case_and_space_insensitive():
    assert handle_settings_command("  /CACHE  5M  ") == ""
    assert live_settings().cache_ttl() == "5m"


@pytest.mark.parametrize("command", [
    "/cache",                  # bare — should report, not error (covered separately below)
    "/cache 1h extra",         # too many words
    "/cache 10m",              # not a real TTL
    "/cache 1hour",            # near-miss
])
def test_malformed_cache_commands_leave_the_ttl_unchanged(command):
    handle_settings_command(command)
    assert live_settings().cache_ttl() == DEFAULT_CACHE_TTL


@pytest.mark.parametrize("command", ["/cache 1h extra", "/cache 10m", "/cache 1hour"])
def test_malformed_cache_commands_explain_themselves(command):
    reply = handle_settings_command(command)
    assert reply, "a malformed command should say something rather than pass silently"
    assert "/cache" in reply


def test_bare_cache_command_reports_current_ttl_without_changing_anything():
    reply = handle_settings_command("/cache")
    assert "1h" in reply
    assert live_settings().cache_ttl() == DEFAULT_CACHE_TTL


def test_cache_command_reports_a_no_op():
    handle_settings_command("/cache 5m")
    reply = handle_settings_command("/cache 5m")
    assert "nothing changed" in reply


def test_installed_cache_command_is_swallowed_and_never_reaches_the_agents(monkeypatch):
    typed = iter(["/cache 5m", "Make a question about limits"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))

    install_console_commands()
    received = input("You: ")

    assert received == "Make a question about limits"
    assert live_settings().cache_ttl() == "5m"


def test_an_unknown_slash_command_is_passed_through_to_the_agents_untouched():
    """
    The counterpart to the four handled commands: anything else starting with
    a slash is ordinary conversation and must reach the agent verbatim. This
    replaced the /reference-mode swallowing tests when that command was
    removed (2026-08-10) — worth keeping the shape, since the risk it covers
    (a command word silently eating a real user message) outlives any one
    command.
    """
    assert handle_settings_command("/reference-mode rag") is None, \
        "a command that no longer exists must be treated as ordinary text, not swallowed"
    assert handle_settings_command("/sketch a parabola") is None


# === effort is per-model now — validation and reconciliation on a model switch ===

def test_set_effort_rejects_a_level_the_current_model_doesnt_support():
    """
    Effort is validated against the agent's CURRENT model. DeepSeek has no
    "low", so once an agent is on it, "low" must be refused — otherwise it
    would sit stored until the next call and fail as a 400 mid-run, the same
    failure the old global-list check guarded against.
    """
    live_settings().set_model("author", "deepseek-v4-pro")
    with pytest.raises(ValueError):
        live_settings().set_effort("author", "low")
    # And a level the model DOES accept still works.
    assert live_settings().set_effort("author", "max") is True


def test_set_effort_refuses_a_model_that_takes_no_effort_at_all():
    """Haiku accepts no effort parameter — set_effort must refuse rather than store an inert level the API would reject."""
    live_settings().set_model("author", "claude-haiku-4-5")
    with pytest.raises(ValueError):
        live_settings().set_effort("author", "high")


def test_set_model_snaps_an_incompatible_effort_to_the_new_models_default():
    """
    THE invariant that keeps a live model switch safe: Planner's recommended
    "medium" isn't a DeepSeek level, so switching Planner to DeepSeek must
    snap its effort to DeepSeek's default ("high"), never leave "medium"
    behind to 400 on the next call.
    """
    assert live_settings().get("planner").effort == "medium"
    live_settings().set_model("planner", "deepseek-v4-pro")
    assert live_settings().get("planner").model == "deepseek-v4-pro"
    assert live_settings().get("planner").effort == "high"


def test_set_model_keeps_an_effort_the_new_model_already_accepts():
    """
    "high" is valid on both Claude and DeepSeek, so switching must NOT
    disturb it. Set explicitly rather than relying on RECOMMENDED: Author's
    own default is "low" now, which DeepSeek doesn't have at all, so it
    would exercise the SNAP path this test isn't about.
    """
    live_settings().set_effort("author", "high")
    live_settings().set_model("author", "deepseek-v4-pro")
    assert live_settings().get("author").effort == "high"


def test_switching_to_a_no_effort_model_and_back_preserves_the_chosen_level():
    """
    A model with no effort levels (Haiku) leaves the stored effort untouched
    (it's inert there), so returning to a Claude model restores exactly the
    level the user last chose rather than a snapped-to default.
    """
    live_settings().set_effort("author", "xhigh")
    live_settings().set_model("author", "claude-haiku-4-5")
    assert live_settings().get("author").effort == "xhigh"  # kept, inert
    live_settings().set_model("author", "claude-sonnet-5")
    assert live_settings().get("author").effort == "xhigh"  # restored, live again


def test_reset_recovers_cleanly_even_from_a_no_effort_model():
    """
    reset() restores each agent's recommended setting directly (not by
    replaying set_effort), so an agent parked on Haiku — which rejects every
    effort — is still restored cleanly to its recommended model and effort.
    """
    live_settings().set_model("author", "claude-haiku-4-5")
    live_settings().reset()
    assert live_settings().get("author") == RECOMMENDED["author"]


# === the routing backend picks a provider by the agent's current model ===

def test_router_routes_a_claude_model_to_the_anthropic_backend(dummy_client):
    # The retriever defaults to Claude Haiku 5.5 (2026-10-19).
    router = build_backend(agent_name="retriever")
    assert isinstance(router._select_backend(), AnthropicBackend)


def test_router_follows_a_live_switch_to_deepseek_across_providers(dummy_client):
    """
    The whole reason RoutingBackend exists: a backend built once at session
    start must follow an agent switched from Claude to DeepSeek mid-run —
    across providers, not just across Claude models. Mirrors
    test_backend_resolves_its_settings_live for the cross-provider case.
    (The Claude starting point is set explicitly, whatever the default is.)
    """
    router = build_backend(agent_name="author")
    live_settings().set_model("author", "claude-sonnet-5")
    assert isinstance(router._select_backend(), AnthropicBackend)
    live_settings().set_model("author", "deepseek-v4-pro")
    assert isinstance(router._select_backend(), OpenAICompatibleBackend)


def test_router_honors_a_pinned_deepseek_model_over_the_live_setting(dummy_client):
    """A pin wins over the slider, whichever provider it lands on — same guarantee as the concrete backends."""
    router = build_backend(agent_name="planner", model="deepseek-v4-pro")
    live_settings().set_model("planner", "claude-sonnet-5")
    assert isinstance(router._select_backend(), OpenAICompatibleBackend)


# === Grok (added 2026-09-03) rides the same per-model machinery ===

def test_router_routes_grok_to_the_openai_compatible_backend(dummy_client):
    """Grok speaks the OpenAI shape, so the router must send it to the same backend DeepSeek uses — no third backend to build. (It was the author's default route from 2026-09-03 to 2026-10-19.)"""
    router = build_backend(agent_name="author")
    live_settings().set_model("author", "grok-4.6")
    assert isinstance(router._select_backend(), OpenAICompatibleBackend)


def test_switching_to_grok_snaps_claudes_max_but_keeps_a_shared_level():
    """
    Claude's "max" isn't a Grok level, so it must snap to Grok's default
    "high" (never 400 on the next call) — while "medium", which Grok really
    has, survives the switch untouched. The same reconciliation the DeepSeek
    tests pin, exercised against Grok's four-level ladder. (The
    Claude-at-max starting point is set up explicitly.)
    """
    live_settings().set_model("author", "claude-sonnet-5")
    live_settings().set_effort("author", "max")
    live_settings().set_model("author", "grok-4.6")
    assert live_settings().get("author").effort == "high"

    live_settings().set_model("planner", "claude-sonnet-5")  # medium survives the round-trip
    live_settings().set_model("planner", "grok-4.6")
    assert live_settings().get("planner").effort == "medium"


# === terminal commands respect per-model effort and offer DeepSeek ===

def test_model_command_accepts_deepseek(monkeypatch):
    # The key it needs, set here: it used to pass only on a machine whose .env had one (review, 2026-10-08).
    monkeypatch.setenv("DEEPSEEK_API_KEY", "not-a-real-key")
    assert handle_settings_command("/model author deepseek-v4-pro") == ""
    assert live_settings().get("author").model == "deepseek-v4-pro"


def test_effort_command_validates_against_the_agents_deepseek_levels():
    handle_settings_command("/model planner deepseek-v4-pro")  # snaps low -> high
    # "low" is no longer valid for this agent's model — explained, not applied.
    reply = handle_settings_command("/effort planner low")
    assert reply and "high" in reply and "max" in reply
    # "max" is a real DeepSeek level.
    assert handle_settings_command("/effort planner max") == ""
    assert live_settings().get("planner").effort == "max"


def test_effort_command_on_a_no_effort_model_explains_itself():
    handle_settings_command("/model author claude-haiku-4-5")
    reply = handle_settings_command("/effort author high")
    assert reply and "no effort" in reply.lower()
    assert live_settings().all()["author"].model == "claude-haiku-4-5"


# --- One provider is enough (Michele, 2026-10-08, desktop app step 3) ----------------------

def test_one_key_puts_every_assistant_on_that_provider():
    from agents import model_registry
    from agents.agent_settings import ANTHROPIC_ONLY, XAI_ONLY, recommended_for_keys

    assert recommended_for_keys({"ANTHROPIC_API_KEY": "a"}) is ANTHROPIC_ONLY
    assert recommended_for_keys({"XAI_API_KEY": "x"}) is XAI_ONLY
    assert recommended_for_keys({"ANTHROPIC_API_KEY": "a", "XAI_API_KEY": "x"}) is RECOMMENDED
    assert recommended_for_keys({}) is RECOMMENDED
    for setup, provider_key in ((ANTHROPIC_ONLY, "ANTHROPIC_API_KEY"), (XAI_ONLY, "XAI_API_KEY")):
        assert set(setup) == set(AGENT_NAMES)
        for setting in setup.values():
            spec = model_registry.spec(setting.model)
            assert (spec.api_key_env or "ANTHROPIC_API_KEY") == provider_key, setting.model
    assert ANTHROPIC_ONLY["retriever"].model == "claude-haiku-5-5"           # a small, fast model
    assert XAI_ONLY["retriever"].model == "grok-4.20-0309-non-reasoning"
    assert {ANTHROPIC_ONLY[a].model for a in ("concierge", "planner", "author")} == {"claude-sonnet-5-5"}


def test_a_new_session_starts_from_the_setup_its_keys_allow(monkeypatch):
    from agents.session import new_session

    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")   # only the keys set here
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a")
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    session = new_session(write_log_file=False)
    assert session.settings.get("planner").model == "claude-sonnet-5-5"


def test_an_openai_or_openrouter_key_alone_runs_every_assistant_on_it():
    """
    2026-12-03: an OpenAI or an OpenRouter key alone used to get the all-Claude setup, so no
    assistant could run. Each now gets its own set, every model on that key; Claude, then Grok,
    then OpenAI, then OpenRouter wins when several keys are saved.
    """
    from agents import model_registry
    from agents.agent_settings import (ANTHROPIC_ONLY, OPENAI_ONLY, OPENROUTER_ONLY, XAI_ONLY,
                                       recommended_for_keys)

    assert recommended_for_keys({"OPENAI_API_KEY": "o"}) is OPENAI_ONLY
    assert recommended_for_keys({"OPENROUTER_API_KEY": "r"}) is OPENROUTER_ONLY
    assert recommended_for_keys({"OPENAI_API_KEY": "o", "OPENROUTER_API_KEY": "r"}) is OPENAI_ONLY
    assert recommended_for_keys({"XAI_API_KEY": "x", "OPENAI_API_KEY": "o"}) is XAI_ONLY
    assert recommended_for_keys({"ANTHROPIC_API_KEY": "a", "OPENROUTER_API_KEY": "r"}) is ANTHROPIC_ONLY
    for setup, provider_key in ((OPENAI_ONLY, "OPENAI_API_KEY"), (OPENROUTER_ONLY, "OPENROUTER_API_KEY")):
        assert set(setup) == set(AGENT_NAMES)
        for agent, setting in setup.items():
            spec = model_registry.spec(setting.model)
            assert spec.api_key_env == provider_key, (agent, setting.model)
            assert not spec.effort_levels or setting.effort in spec.effort_levels, (agent, setting)
    # The small agents get the provider's small choice; the main ones keep their tuned effort.
    assert OPENROUTER_ONLY["retriever"].model == "glm-5.3-flash"
    assert OPENROUTER_ONLY["planner"] == AgentSetting("gpt-6.2-sol-openrouter", "medium")
    assert OPENAI_ONLY["retriever"] == AgentSetting("gpt-6.2-sol", "low")
    assert OPENAI_ONLY["author"].effort == "low"
