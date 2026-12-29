"""
agents/analysis_chat.py: Analyze in the app's chat. The Guide gets the `analyze` tool only while that is the way of
working; one `start` runs it all and opens its page. No model and no engine here.
"""

from types import SimpleNamespace

import pytest

from agents import analysis_chat as chat
from agents import analysis_run as runs
from agents import bank_analysis as a


@pytest.fixture
def started(monkeypatch):
    """What start asked for, in order; a set of `total` questions."""
    did = SimpleNamespace(total=3, calls=[])
    monkeypatch.setattr(runs, "begin", lambda bank, only, ai, outline: did.calls.append(("begin", bank, only, ai)) or "r1")
    monkeypatch.setattr(runs, "view", lambda run: {"total": did.total})
    monkeypatch.setattr(runs, "go", lambda run, ai=None: did.calls.append(("go", ai)))
    monkeypatch.setattr("agents.show_page_tool.execute_show_page", lambda target, who: did.calls.append(("show", target["page"], target["run"])))
    return did


def test_the_guide_has_the_tool_only_while_it_is_the_way_of_working(monkeypatch):
    from agents.concierge import build_concierge_tools
    monkeypatch.setenv("PIPELINE", "standard")
    assert chat.ANALYZE not in {t["name"] for t in build_concierge_tools()}
    monkeypatch.setenv("PIPELINE", "analysis")
    tools = {t["name"]: t for t in build_concierge_tools()}
    assert "handover only on their own" in tools[chat.ANALYZE]["description"]


def test_start_runs_it_all_and_opens_its_page(started):
    said = chat.execute({"action": "start", "bank_name": "Bank", "only": ["U1"]})
    assert started.calls == [("begin", "Bank", ["U1"], False), ("go", True), ("show", "analysis", "r1")]
    assert "the AI reads them" in said


def test_many_questions_wait_for_a_yes_before_the_ai_is_paid_for(started):
    started.total = chat.ASK_FIRST_ABOVE + 1
    assert "ask first" in chat.execute({"action": "start", "bank_name": "Bank"}) and ("go", True) not in started.calls
    chat.execute({"action": "start", "bank_name": "Bank", "ai": True})
    assert ("go", True) in started.calls


def test_refusals_come_back_in_words(monkeypatch, tmp_path):
    monkeypatch.setenv(a.HOME_ENV, str(tmp_path))
    assert chat.execute({"action": "start"}).startswith("Error: say which bank")
    assert chat.execute({"action": "summary", "run": "nope"}).startswith("Error: There is no analysis called 'nope'")
    assert chat.execute({"action": "stop", "run": "nope"}).startswith("Error: There is no analysis")
    assert chat.execute({"action": "dance"}).startswith("Error: action is one of")
