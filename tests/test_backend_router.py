"""
agents/backend_router.py — RoutingBackend.generate()'s real wall-clock
timing (AgentResponse.duration_seconds, added 2026-07-22, see
PROJECT_LOG.md). No network calls: the concrete Anthropic/OpenAI-compatible
backends are swapped out for a fake, and time.time() is monkeypatched to
deterministic values rather than a real sleep, so this stays fast and exact.
"""

import csv
from dataclasses import dataclass

import anthropic
import pytest

import agents.backend_router as backend_router_module
from agents import pipeline_usage_log
from agents.backend_router import RoutingBackend


@pytest.fixture(autouse=True)
def dummy_anthropic_client(monkeypatch):
    """
    Let a test build a real AnthropicBackend (inside RoutingBackend's own
    constructor) without a real client — conftest's no_api_calls makes
    anthropic.Anthropic() raise on purpose; every test here replaces the
    concrete backend before generate() is ever called, so the constructor
    just needs to not explode. Same pattern as test_agent_settings.py's own
    dummy_client fixture.
    """
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())


@dataclass
class _FakeDelegateResponse:
    text: str = "ok"
    model: str = "claude-sonnet-5"
    input_tokens: int = 1
    output_tokens: int = 1
    duration_seconds: float = 0.0
    # Everything journal_call() reads off a response (see
    # agents/pipeline_usage_log.py) — the router writes a usage row for every
    # call, so a fake missing these would be journalled as nothing at all and
    # the durability tests below would pass without proving anything.
    agent_label: str = "retriever"
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    cache_ttl: str = "5m"


class _FakeDelegate:
    """Stands in for a concrete backend (Anthropic or OpenAI-compatible) — no real call."""

    def generate(self, **kwargs):
        return _FakeDelegateResponse()


def test_routing_backend_sets_real_duration_seconds_on_the_response(monkeypatch):
    router = RoutingBackend(agent_name="author")
    monkeypatch.setattr(router, "_select_backend", lambda: _FakeDelegate())

    ticks = iter([100.0, 102.5])  # start, then end — 2.5s elapsed
    monkeypatch.setattr(backend_router_module.time, "time", lambda: next(ticks))

    response = router.generate(system_prompt="sys", user_message="hi", agent_label="author")

    assert response.duration_seconds == 2.5


def test_routing_backend_overwrites_whatever_the_delegate_itself_set(monkeypatch):
    """
    The router's timing must win, not silently trust an already-populated
    field from a concrete backend or a replayed response — RoutingBackend is
    the one place every real call passes through (see this module's own
    docstring), so it owns this field.
    """
    router = RoutingBackend(agent_name="retriever")

    class _StaleDelegate:
        def generate(self, **kwargs):
            return _FakeDelegateResponse(duration_seconds=999.0)

    monkeypatch.setattr(router, "_select_backend", lambda: _StaleDelegate())
    response = router.generate(system_prompt="sys", user_message="hi", agent_label="retriever")

    assert response.duration_seconds != 999.0
    assert response.duration_seconds >= 0.0


# --------------------------------------------------------------------------
# Usage survives a crash (live-test damage, 2026-08-01)
# --------------------------------------------------------------------------

def test_every_call_is_journalled_as_it_happens(monkeypatch, tmp_path):
    """
    Two live sittings died on 2026-08-01 — one on an invented branch name,
    one on a GitHub 503 during push — and BOTH lost their entire cost record,
    because pipeline_usage_log.csv is only written by run_and_report() once
    the sitting is over. The responses are locals inside run_planned_pipeline,
    so no try/finally further out can reach them; the record has to be made
    at call time, here, the one place every real call passes through.
    """
    journal = tmp_path / "journal.csv"
    monkeypatch.setattr(pipeline_usage_log, "JOURNAL_PATH", str(journal))

    router = RoutingBackend(agent_name="retriever")
    monkeypatch.setattr(router, "_select_backend", lambda: _FakeDelegate())
    router.generate(system_prompt="sys", user_message="hi", agent_label="retriever")

    rows = list(csv.DictReader(journal.open(encoding="utf-8")))
    assert len(rows) == 1, "the call should be on disk the moment it returns"
    assert rows[0]["agent"] == "retriever"
    assert float(rows[0]["cost_usd"]) >= 0.0


def test_a_broken_journal_never_takes_the_call_down_with_it(monkeypatch, tmp_path):
    """
    The journal exists to survive a crash, so it must not CAUSE one. A
    failure to record a call costs a line in a report; propagating it would
    cost the whole run — the exact thing this was built to prevent.
    """
    monkeypatch.setattr(pipeline_usage_log, "JOURNAL_PATH", str(tmp_path / "nope" / "x.csv"))
    monkeypatch.setattr(
        pipeline_usage_log.os, "makedirs",
        lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")),
    )

    router = RoutingBackend(agent_name="retriever")
    monkeypatch.setattr(router, "_select_backend", lambda: _FakeDelegate())

    response = router.generate(system_prompt="sys", user_message="hi", agent_label="retriever")
    assert response.text == "ok"


def test_a_billed_call_that_raises_is_still_journalled(monkeypatch, tmp_path):
    """
    The other half of the 2026-08-13 empty-reply protection (see
    tests/test_backend.py): when both attempts come back empty, the call
    raises AFTER being billed — three identical live crashes were each a
    real, paid call invisible in every cost record. The router must journal
    what the error carries before re-raising, so the crash boundary never
    sees an unrecorded call.
    """
    from agents.backend import EmptyFinalReplyError

    journal = tmp_path / "journal.csv"
    monkeypatch.setattr(pipeline_usage_log, "JOURNAL_PATH", str(journal))

    class _EmptyReplyDelegate:
        def generate(self, **kwargs):
            raise EmptyFinalReplyError(
                "No text block found in the model's reply.",
                agent_label="retriever", model="claude-haiku-4-5",
                usage={"input_tokens": 12, "output_tokens": 3,
                       "cache_creation_input_tokens": 0, "cache_read_input_tokens": 100},
                cache_ttl="5m",
            )

    router = RoutingBackend(agent_name="retriever")
    monkeypatch.setattr(router, "_select_backend", lambda: _EmptyReplyDelegate())

    with pytest.raises(EmptyFinalReplyError):
        router.generate(system_prompt="sys", user_message="hi", agent_label="retriever")

    rows = list(csv.DictReader(journal.open(encoding="utf-8")))
    assert len(rows) == 1, "the failed call's cost must be on disk before the error propagates"
    assert rows[0]["agent"] == "retriever"
    assert rows[0]["input_tokens"] == "12"
    assert float(rows[0]["cost_usd"]) > 0.0


def test_every_billed_call_reports_its_cost_on_the_sessions_stream(monkeypatch, tmp_path):
    """Cleanup review D5: one "cost" event per call, with the journal's own number, for a front end that wants a running cost."""
    from agents.event_stream import COST
    from agents.session import current_session

    journal = tmp_path / "journal.csv"
    monkeypatch.setattr(pipeline_usage_log, "JOURNAL_PATH", str(journal))
    router = RoutingBackend(agent_name="retriever")
    monkeypatch.setattr(router, "_select_backend", lambda: _FakeDelegate())
    router.generate(system_prompt="sys", user_message="hi", agent_label="retriever")

    costs = [event.data for event in current_session().events.events_after(0) if event.kind == COST]
    rows = list(csv.DictReader(journal.open(encoding="utf-8")))
    assert len(costs) == 1
    assert costs[0]["agent"] == "retriever" and costs[0]["model"] == "claude-sonnet-5"
    assert costs[0]["cost_usd"] == pytest.approx(float(rows[0]["cost_usd"]))


def test_a_billed_call_that_raises_still_reports_its_cost(monkeypatch, tmp_path):
    from agents.backend import EmptyFinalReplyError
    from agents.event_stream import COST
    from agents.session import current_session

    monkeypatch.setattr(pipeline_usage_log, "JOURNAL_PATH", str(tmp_path / "journal.csv"))

    class _EmptyReplyDelegate:
        def generate(self, **kwargs):
            raise EmptyFinalReplyError(
                "No text block found in the model's reply.",
                agent_label="retriever", model="claude-haiku-4-5",
                usage={"input_tokens": 12, "output_tokens": 3,
                       "cache_creation_input_tokens": 0, "cache_read_input_tokens": 100},
                cache_ttl="5m",
            )

    router = RoutingBackend(agent_name="retriever")
    monkeypatch.setattr(router, "_select_backend", lambda: _EmptyReplyDelegate())
    with pytest.raises(EmptyFinalReplyError):
        router.generate(system_prompt="sys", user_message="hi", agent_label="retriever")

    costs = [event.data for event in current_session().events.events_after(0) if event.kind == COST]
    assert len(costs) == 1 and costs[0]["model"] == "claude-haiku-4-5" and costs[0]["cost_usd"] > 0


def test_a_cut_off_call_is_still_journalled(monkeypatch, tmp_path):
    """
    Regression for the 2026-09-01 live crash: the Author hit the max_tokens
    ceiling five minutes into a Venn question — a real, fully billed 32K-token
    output — and the sitting's journal had NO row for it, because the old bare
    RuntimeError carried no usage for the router to record. The cut-off error
    now rides the same journal-before-reraise path as the empty-reply one
    (test above), so the priciest failure mode is no longer the invisible one.
    """
    from agents.backend import ResponseCutOffError

    journal = tmp_path / "journal.csv"
    monkeypatch.setattr(pipeline_usage_log, "JOURNAL_PATH", str(journal))

    class _CutOffDelegate:
        def generate(self, **kwargs):
            raise ResponseCutOffError(
                "The model's response was cut off (hit the max_tokens limit) "
                "before finishing.",
                agent_label="author", model="claude-sonnet-5",
                usage={"input_tokens": 1500, "output_tokens": 32000,
                       "cache_creation_input_tokens": 0, "cache_read_input_tokens": 50000},
                cache_ttl="5m",
            )

    router = RoutingBackend(agent_name="author")
    monkeypatch.setattr(router, "_select_backend", lambda: _CutOffDelegate())

    with pytest.raises(ResponseCutOffError):
        router.generate(system_prompt="sys", user_message="hi", agent_label="author")

    rows = list(csv.DictReader(journal.open(encoding="utf-8")))
    assert len(rows) == 1, "the cut-off call's cost must be on disk before the error propagates"
    assert rows[0]["agent"] == "author"
    assert rows[0]["output_tokens"] == "32000"
    assert float(rows[0]["cost_usd"]) > 0.0


def test_routing_backend_forwards_terminal_tools_to_the_delegate(monkeypatch):
    """
    The router is a pass-through; a kwarg it silently dropped would make the
    Retriever's select_sheets an ordinary tool again — and bring the
    empty-reply crash (2026-08-13 x3, 2026-08-24) straight back.
    """
    captured = {}

    class _CapturingDelegate:
        def generate(self, **kwargs):
            captured.update(kwargs)
            return _FakeDelegateResponse()

    router = RoutingBackend(agent_name="retriever")
    monkeypatch.setattr(router, "_select_backend", lambda: _CapturingDelegate())

    decided = lambda: True
    router.generate(
        system_prompt="sys", user_message="hi", agent_label="retriever",
        terminal_tools={"select_sheets"}, stop_when=decided,
    )

    assert captured["terminal_tools"] == {"select_sheets"}
    # The same pass-through rule for its conditional sibling (2026-10-01):
    # dropping it would bring back the closing-sentence request on every
    # Planner and Concierge decision.
    assert captured["stop_when"] is decided


def test_a_call_refused_for_credit_marks_its_account_until_one_works(monkeypatch):
    """2026-12-29: two testers wrote their wish and sent it before reading that the account was empty."""
    import httpx

    from agents import ai_account
    monkeypatch.setattr(ai_account, "_empty", {})
    router = RoutingBackend(model="claude-haiku-5-5")
    refused = anthropic.BadRequestError("Your credit balance is too low to access the Anthropic API.",
                                        response=httpx.Response(400, request=httpx.Request("POST", "https://api.anthropic.com")), body=None)

    class Refusing:
        def generate(self, **kwargs):
            raise refused
    monkeypatch.setattr(router, "_select_backend", lambda: Refusing())
    with pytest.raises(anthropic.BadRequestError):
        router.generate(system_prompt="sys", user_message="hi", agent_label="author")
    assert ai_account.empty_accounts() == ["Anthropic (Claude)"]
    ai_account.call_failed("claude-haiku-5-5", ValueError("credit, said by our own code"))
    ai_account.call_worked("claude-haiku-5-5")
    assert ai_account.empty_accounts() == []
    ai_account.call_failed("claude-haiku-5-5", ValueError("credit, said by our own code"))
    assert ai_account.empty_accounts() == [], "only a provider's refusal counts"
