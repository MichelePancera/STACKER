"""
agents/analysis_chat.py (2026-12-01): the Analysis pipeline in the app's chat. The Guide gets the `analyze` tool only
while the Analysis pipeline is in use; the check and the model's parts run in threads; no model and no engine here.
"""

import re
import time
from types import SimpleNamespace

import pytest

from agents import analysis_chat as chat
from agents import bank_analysis as a
from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.question_fields_bridge import apply_fields_to_xml

XML = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "Worked example")


@pytest.fixture
def run(tmp_path, monkeypatch):
    """A run of a small bank (a folder here, the bank's resolution left out), in a home of its own."""
    home = tmp_path / "runs"
    monkeypatch.setenv(a.HOME_ENV, str(home))
    for name in ("q1", "q2", "q3"):
        folder = tmp_path / "b" / "questions" / "U1" / name
        folder.mkdir(parents=True)
        (folder / f"{name}.xml").write_text(XML, encoding="utf-8")
    return re.search(r"Run `([^`]+)`", a.start(path=str(tmp_path / "b"))).group(1)


def _wait(run, part):
    for _ in range(200):
        if not chat.running(run, part):
            return
        time.sleep(0.05)


def test_the_guide_has_the_tool_only_while_the_analysis_pipeline_is_in_use(monkeypatch):
    from agents.concierge import build_concierge_tools
    monkeypatch.setenv("PIPELINE", "standard")
    assert chat.ANALYZE not in {t["name"] for t in build_concierge_tools()}
    monkeypatch.setenv("PIPELINE", "analysis")
    tools = {t["name"]: t for t in build_concierge_tools()}
    assert chat.ANALYZE in tools and "Start fixing" in tools[chat.ANALYZE]["description"]


def test_the_check_runs_as_a_thread_of_the_server_and_says_what_is_new(run, monkeypatch):
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", lambda xml, client, root, say=None: SimpleNamespace(
        check_result=SimpleNamespace(passed=True, messages=[], connection_error=""), warnings=[],
        observation=SimpleNamespace(problems=[])))
    first = chat.execute({"action": "check", "run": run})
    _wait(run, "check")
    said = chat.execute({"action": "check", "run": run})
    assert "3/3 checked" in first + said and "Done." in said


def test_the_organizer_s_call_is_made_by_the_app_and_its_groups_kept(run):
    def ask(agent, words, overview):
        assert agent == "bank_organizer" and "CODE'S PROPOSAL" in overview
        return "GROUP | G1 | sequence | Unit 1 | Differentiate\n- U1/q1\n- U1/q2\n- U1/q3\n"
    assert "1 group" in chat.organize_in_app(run, ask=ask)
    assert "GROUP | G1 | sequence | Unit 1 | Differentiate" in chat.execute({"action": "groups", "run": run})


def test_the_ai_parts_run_in_the_background_and_say_how_they_ended(run, monkeypatch):
    monkeypatch.setattr(a, "read_in_app", lambda run_name, client, describe="none": f"read, {describe}")
    monkeypatch.setattr(a, "gaps_in_app", lambda run_name, outline="": "2 gaps")
    assert chat.execute({"action": "run_ai", "run": run}).startswith("Nothing asked")
    said = chat.execute({"action": "run_ai", "run": run, "reading": True, "describe": "missing", "gaps": True})
    assert "the reading of each question" in said and "what is missing" in said
    _wait(run, "reading"), _wait(run, "gaps")
    status = chat.execute({"action": "ai_status", "run": run})
    assert "- reading: read, missing" in status and "- gaps: 2 gaps" in status


def test_refusals_come_back_in_words(run):
    assert chat.execute({"action": "start"}).startswith("Error: say which bank")
    assert chat.execute({"action": "summary", "run": "nope"}).startswith("Error: There is no analysis called 'nope'")
    assert chat.execute({"action": "dance", "run": run}).startswith("Error: action is one of")
