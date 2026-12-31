"""Today's prices and whether a model is still offered (agents/live_prices.py), and a question not checked twice (agents/checked_already.py)."""
import json
import threading
import time
from types import SimpleNamespace

import pytest

from agents import checked_already, live_prices, model_registry, pricing
from agents.openai_backend import _charged
from webapp.server import model_list


@pytest.fixture(autouse=True)
def fresh():
    live_prices._state.update(checked=0.0, next=0.0, offered={}, busy=False, loaded="")
    yield
    live_prices._state.update(checked=0.0, next=0.0, offered={}, busy=False, loaded="")


def _listed(name, read="0.000002", written="0.00001", **more):
    return {"id": name, "pricing": {"prompt": read, "completion": written, **more}}


def _lists(own=None, public=()):
    asked = []

    def get(url, headers):
        asked.append((url, headers))
        if url == live_prices.PUBLIC_LIST:
            return {"data": list(public)}
        if own is None:
            raise OSError("no answer")
        return {"data": [{"id": n} for n in own]}
    get.asked = asked
    return get


def test_every_model_with_a_price_list_has_a_name_there():
    assert live_prices.public_name("claude-opus-5-6") == "anthropic/claude-opus-5.6"
    assert live_prices.public_name("claude-sonnet-5") == "anthropic/claude-sonnet-5"
    assert live_prices.public_name("grok-4.7") == "x-ai/grok-4.7"
    assert live_prices.public_name("gpt-6.2-sol") == "openai/gpt-6.2-sol"
    assert live_prices.public_name("glm-5.4") == "z-ai/glm-5.4"
    assert live_prices.public_name("deepseek-v4-pro") is None   # other hosts' prices, not its maker's
    assert live_prices.public_name("gemma-4-12b") is None


def test_a_price_that_moved_is_the_one_used_and_shown():
    before = pricing.estimate_cost_usd("glm-5.3-flash", 1_000_000, 0, cache_read_input_tokens=1_000_000)
    get = _lists(public=[_listed("z-ai/glm-5.3-flash", "0.0000005", "0.000003", input_cache_read="0.0000001")])
    assert live_prices.check(get)
    assert pricing.price_of("glm-5.3-flash") == (0.5, 3.0)
    assert pricing.estimate_cost_usd("glm-5.3-flash", 1_000_000, 0, cache_read_input_tokens=1_000_000) == pytest.approx(0.6) != before
    assert next(m for m in model_list.choices() if m["id"] == "glm-5.3-flash")["price"] == [0.5, 3.0]
    # Kept for the next start.
    assert json.load(open(live_prices._file(), encoding="utf-8"))["prices"]["glm-5.3-flash"]["price"] == [0.5, 3.0]


def test_a_long_prompts_price_comes_from_the_same_list():
    live_prices.check(_lists(public=[_listed("anthropic/claude-haiku-5.5", "0.0000002", "0.000001",
                                             overrides=[{"min_prompt_tokens": 100000, "prompt": "0.000001", "completion": "0.000005"}])]))
    assert pricing.estimate_cost_usd("claude-haiku-5-5", 50_000, 0) == pytest.approx(0.01)
    assert pricing.estimate_cost_usd("claude-haiku-5-5", 200_000, 0) == pytest.approx(0.2)


def test_an_answer_that_is_no_price_changes_nothing():
    for odd in ({"prompt": "-1", "completion": "-1"}, {"prompt": "0", "completion": "0"}, {}, {"prompt": "x", "completion": "1"}):
        assert live_prices.read_price({"pricing": odd}) is None
    assert not live_prices.check(_lists(public=[]))
    assert pricing.LIVE == {}


def test_a_model_its_maker_no_longer_lists_is_said_gone(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
    public = [_listed("anthropic/claude-opus-5.6")]
    get = _lists(own=["claude-opus-5-6", "claude-haiku-4-5-20251001"], public=public)
    live_prices.check(get)
    assert not live_prices.gone("claude-opus-5-6")
    assert not live_prices.gone("claude-haiku-4-5")      # listed under its dated name
    assert live_prices.gone("claude-sonnet-5")
    assert not live_prices.gone("grok-4.7")              # no key, no list: nothing is said
    # The person's key goes to its own provider only, and the public list hears of none.
    for url, headers in get.asked:
        assert ("a-key" in str(headers)) == url.startswith("https://api.anthropic.com/")


def test_a_list_that_does_not_answer_says_nothing_of_its_models(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key")
    live_prices.check(_lists(own=None, public=[_listed("anthropic/claude-opus-5.6")]))
    assert not any(live_prices.gone(m) for m in model_registry.selectable_ids() if live_prices.key_of(m) == "ANTHROPIC_API_KEY")


def test_the_lists_are_never_asked_from_a_test():
    live_prices.keep_fresh()
    assert live_prices._state["busy"] is False


def test_what_the_provider_charged_is_the_cost():
    assert _charged(SimpleNamespace(cost=0.0123)) == 0.0123
    assert _charged(SimpleNamespace(cost=0.001, is_byok=True, cost_details={"upstream_inference_cost": 0.02})) == pytest.approx(0.021)
    assert _charged(SimpleNamespace(cost=0.001, is_byok=True)) is None
    assert _charged(SimpleNamespace()) is None
    response = SimpleNamespace(charged_usd=0.0123, model="glm-5.4")
    assert pricing.response_cost_usd(response) == 0.0123


def test_what_a_question_usually_costs_on_each_choice(monkeypatch):
    env = {"ANTHROPIC_API_KEY": "k"}
    found = {s["kind"]: s for s in model_list.suggested(env)}
    assert found["cheapest"]["id"] == "claude-haiku-5-5"
    quick = {kind: s["typical"]["lightning"]["usd"] for kind, s in found.items()}
    assert 0.005 < quick["cheapest"] < quick["recommended"] < quick["strongest"] < 1
    for s in found.values():
        assert s["typical"]["standard"]["usd"] > s["typical"]["lightning"]["usd"]
    # Every suggested model is one there is, and none is an earlier one.
    for pair in model_list._SUGGESTED.values():
        assert all(m is None or (m in model_registry.selectable_ids() and not model_registry.spec(m).older) for m in pair)
    # An analysis is said before it starts, a question at a time: 28 of them cost 22 cents on 2026-12-31.
    assert found["recommended"]["typical"]["analysis"]["usd"] * 28 == pytest.approx(0.223, abs=0.02)
    # Small steps' form is filled in by the model its pipeline names, whatever is chosen: the strongest doesn't change that part.
    assert "claude-haiku-5-5" in found["strongest"]["typical"]["small_steps"]["models"]
    assert found["strongest"]["typical"]["lightning"]["models"] == ["claude-opus-5-6"]
    # With no key at all there is only the recommendation.
    assert [s["kind"] for s in model_list.suggested({})] == ["recommended"]


def test_a_question_that_just_passed_is_not_checked_again():
    calls = []
    ok = SimpleNamespace(passed=True, connection_error=None)
    xml = "<question><name><text>a</text></name></question>"
    assert checked_already.once(xml, lambda: calls.append(1) or ok) is ok
    assert checked_already.once(xml.replace("\n", "\r\n"), lambda: calls.append(1) or ok) is ok
    assert calls == [1]
    checked_already.once(xml.replace(">a<", ">b<"), lambda: calls.append(2) or ok)
    assert calls == [1, 2]


def test_one_that_failed_or_was_not_reached_is_checked_again():
    for result in (SimpleNamespace(passed=False, connection_error=None), SimpleNamespace(passed=True, connection_error="down")):
        calls = []
        for _ in range(2):
            checked_already.once("<question/>", lambda: calls.append(1) or result)
        assert calls == [1, 1]


def test_an_add_pressed_during_the_check_waits_for_it():
    calls = []

    def slow():
        calls.append(1)
        time.sleep(0.2)
        return SimpleNamespace(passed=True, connection_error=None)
    threads = [threading.Thread(target=checked_already.once, args=("<question/>", slow)) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert calls == [1]
