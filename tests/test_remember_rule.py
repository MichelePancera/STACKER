"""
Remembering (issue #13, milestone 2): an agent saves, changes or removes one
rule in My rules or This bank's rules with remember_rule (agents/rules.py),
the chat gets a "rule_saved" record to show with Undo, and Undo never wipes a
later edit. On the real throwaway git bank; no agent runs.
"""

import json

import pytest

from agents import progress_log, rules
from agents.concierge import build_tool_executor
from agents.planner import PLANNER_TOOLS, _planner_executor
from agents.rules import RuleRefused, edited_rules, execute_rule_tool
from tests.test_webapp_materials import _client


@pytest.fixture
def records(monkeypatch):
    """The records the tool emits, instead of the session's log."""
    seen = []
    monkeypatch.setattr(progress_log, "emit", lambda agent, event, message, **details: seen.append(
        {"agent": agent, "event": event, "message": message, **details}))
    return seen


def _name_the_bank(bank, name="Bank"):
    import agents.question_banks as question_banks
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": name, "path": bank}], f)


# --- One rule at a time -------------------------------------------------------------

def test_a_rule_is_added_changed_and_removed_one_line_at_a_time():
    text = edited_rules("", "Answer in Italian.")
    assert text == "- Answer in Italian."
    text = edited_rules(text, "Penalty 0.1 on numerical answers.")
    text = edited_rules(text, "Answer in English.", replaces="in Italian")
    assert text == "- Answer in English.\n- Penalty 0.1 on numerical answers."
    assert edited_rules(text, "", replaces="penalty") == "- Answer in English."


def test_an_unclear_change_is_refused_rather_than_guessed():
    text = "- Penalty 0.\n- Penalty 0.1 on numerical answers."
    with pytest.raises(RuleRefused, match="already there"):
        edited_rules(text, "penalty 0.")
    with pytest.raises(RuleRefused, match="in 2 rules"):
        edited_rules(text, "Penalty 0.2.", replaces="Penalty 0")
    with pytest.raises(RuleRefused, match="No rule contains"):
        edited_rules(text, "x", replaces="radio")
    # "Penalty 0" is a different rule from "Penalty 0.1 ...": adding it is fine.
    assert edited_rules("- Penalty 0.1 on numerical answers.", "Penalty 0").endswith("- Penalty 0")


# --- The tool -----------------------------------------------------------------------

def test_my_rules_saved_from_the_chat_with_a_record_for_undo(records):
    answer = execute_rule_tool("remember_rule", {"where": "mine", "rule": "Answer in Italian.", "asked": True}, None, "concierge")
    assert answer == "Saved. My rules now read:\n- Answer in Italian."
    assert rules.read_my_rules() == "- Answer in Italian."
    [record] = records
    assert record["event"] == "rule_saved" and record["message"] == "Saved to My rules: Answer in Italian."
    assert record["before"] == "" and record["after"] == "- Answer in Italian.\n" and record["layer"] == "mine"


def test_a_noticed_preference_goes_to_my_rules_and_says_so(records):
    execute_rule_tool("remember_rule", {"where": "mine", "rule": "Prefers dropdowns.", "asked": False}, None, "planner")
    assert records[0]["message"] == "Noticed and saved to My rules: Prefers dropdowns."


def test_a_banks_rules_never_come_from_a_guess(bank, records, standin_github):
    answer = execute_rule_tool("remember_rule", {"where": "bank", "rule": "Italian only.", "asked": False}, bank, "planner")
    assert answer.startswith("Refused: a bank's rules reach its whole team")
    assert rules.read_bank_rules(bank) == "" and records == []


def test_the_planner_proposes_this_banks_rules_as_a_pull_request(bank, records, standin_github):
    _name_the_bank(bank)
    assert any(tool["name"] == "remember_rule" for tool in PLANNER_TOOLS)
    execute = _planner_executor(bank, None)
    answer = execute("remember_rule", {"where": "bank", "rule": "Italian only.", "asked": True})
    # The agent is told it changes a shared file, and when it applies (Michele, 2026-10-15).
    assert answer.startswith("Proposed as a pull request (https://github.invalid/standin/pull/")
    assert "a file shared with everyone on the bank" in answer and answer.endswith("- Italian only.")
    assert rules.read_bank_rules(bank, fetch=True) == ""
    assert rules.bank_rules_proposal(bank)["text"] == "- Italian only."
    assert records[0]["message"] == "Proposed for Bank's rules: Italian only." and records[0]["bank_name"] == "Bank"
    assert records[0]["url"].startswith("https://github.invalid/standin/pull/")


def test_my_rules_for_this_bank_are_saved_at_once(bank, records):
    _name_the_bank(bank)
    execute = _planner_executor(bank, None)
    assert execute("remember_rule", {"where": "mine_bank", "rule": "Dropdowns here.", "asked": False}).startswith("Saved.")
    assert rules.read_my_rules("Bank") == "- Dropdowns here." and rules.read_my_rules() == ""
    assert records[0]["message"] == "Noticed and saved to my rules for Bank: Dropdowns here."


def test_the_concierge_needs_no_bank_for_my_rules_and_names_one_for_a_banks(bank, records, standin_github):
    _name_the_bank(bank)
    execute, _ = build_tool_executor()
    assert execute("remember_rule", {"where": "mine", "rule": "Be brief.", "asked": True}).startswith("Saved.")
    assert execute("read_rules", {"where": "mine"}) == "- Be brief."
    assert execute("read_rules", {"where": "bank", "bank_name": "Bank"}) == "(this bank's rules: none yet)"
    execute("remember_rule", {"where": "bank", "bank_name": "Bank", "rule": "Italian only.", "asked": True})
    assert execute("read_rules", {"where": "bank", "bank_name": "Bank"}) == "- Italian only."


def test_the_concierge_saves_my_rules_for_one_bank_by_naming_it(bank, records):
    # Regression (2026-10-15): the Concierge resolved a bank only for a bank's own rules, so
    # "my rules for this bank" from its chat failed with "name the bank".
    _name_the_bank(bank)
    execute, _ = build_tool_executor()
    answer = execute("remember_rule", {"where": "mine_bank", "bank_name": "Bank", "rule": "Dropdowns here.", "asked": True})
    assert answer.startswith("Saved.") and rules.read_my_rules("Bank") == "- Dropdowns here."


def test_the_concierge_and_the_planner_can_change_the_persons_copy_of_instructions(bank, records):
    from agents.concierge import build_concierge_tools
    _name_the_bank(bank)
    assert any(tool["name"] == "edit_instructions" for tool in build_concierge_tools())
    assert any(tool["name"] == "edit_instructions" for tool in PLANNER_TOOLS)
    execute, _ = build_tool_executor()
    assert "Never use the user's name." in execute("edit_instructions", {"target": "part", "path": "planner/3_talk.md"})


# --- The next turn uses it ----------------------------------------------------------
#
# Saving is half of remembering: the rule must reach the agents' instructions on
# their next call, in this conversation or a later one. Each agent builds its
# instructions on every call, so the real turn functions are run here with a fake
# model that records what it was sent. The Author matters most: it never sees the
# chat, so its instructions are the only way a rule reaches it.

def _instructions_sent(fake_backend, bank):
    """Run one turn of the Planner, the Concierge and the Author; each one's system prompt."""
    from agents.author import write_question
    from agents.concierge import concierge_turn
    from agents.planner import plan_turn
    backend = fake_backend()
    plan_turn(backend, [], "Next question, please.", bank_root=bank)
    concierge_turn(backend, [], "Hello again.")
    write_question(backend, "Solve 2x + 3 = 7.", bank_root=bank)
    return {call["agent_label"]: call["system_prompt"] for call in backend.calls}


def test_rules_saved_in_the_planners_chat_reach_every_agents_next_turn(bank, records, fake_backend, standin_github):
    _name_the_bank(bank)
    execute = _planner_executor(bank, None)
    execute("remember_rule", {"where": "mine", "rule": "Worked solution in Italian.", "asked": True})
    execute("remember_rule", {"where": "bank", "rule": "Yes/no answers use a dropdown.", "asked": True})
    rules.merge_bank_rules(bank)  # a bank's rule reaches the agents once merged
    sent = _instructions_sent(fake_backend, bank)
    assert set(sent) == {"planner", "concierge", "author"}
    for agent in ("planner", "author"):
        assert "Worked solution in Italian." in sent[agent], agent
        assert "Yes/no answers use a dropdown." in sent[agent], agent
    # The Concierge works across banks: My rules, never one bank's.
    assert "Worked solution in Italian." in sent["concierge"]
    assert "Yes/no answers use a dropdown." not in sent["concierge"]


def test_a_rule_saved_in_the_concierges_chat_reaches_the_author_later(bank, records, fake_backend, standin_github):
    _name_the_bank(bank)
    execute, _ = build_tool_executor()
    execute("remember_rule", {"where": "mine", "rule": "Exact answers, never decimals.", "asked": True})
    execute("remember_rule", {"where": "bank", "bank_name": "Bank", "rule": "Penalty 0.1.", "asked": True})
    rules.merge_bank_rules(bank)
    sent = _instructions_sent(fake_backend, bank)
    assert "Exact answers, never decimals." in sent["author"] and "Penalty 0.1." in sent["author"]


def test_a_changed_or_removed_rule_is_gone_from_the_next_turn(bank, records, fake_backend, standin_github):
    _name_the_bank(bank)
    execute = _planner_executor(bank, None)
    execute("remember_rule", {"where": "mine", "rule": "Worked solution in Italian.", "asked": True})
    execute("remember_rule", {"where": "mine", "rule": "Worked solution in English.", "replaces": "in Italian"})
    execute("remember_rule", {"where": "bank", "rule": "Penalty 0.1.", "asked": True})
    execute("remember_rule", {"where": "bank", "rule": "", "replaces": "Penalty 0.1", "asked": True})
    sent = _instructions_sent(fake_backend, bank)
    for agent in ("planner", "author"):
        assert "Worked solution in English." in sent[agent], agent
        assert "Italian" not in sent[agent] and "Penalty 0.1" not in sent[agent], agent


# --- Undo ---------------------------------------------------------------------------

def test_undo_puts_my_rules_back_but_never_over_a_later_edit(tmp_path, bank, records):
    client = _client(tmp_path, bank)
    execute_rule_tool("remember_rule", {"where": "mine", "rule": "Answer in Italian.", "asked": True}, None, "concierge")
    saved = records[0]
    rules.write_my_rules("- Answer in Italian.\n- Edited by hand since.")
    refused = client.post("/api/rules/mine/undo", json={"before": saved["before"], "after": saved["after"]})
    assert refused.status_code == 409 and "changed since" in refused.json()["detail"]
    rules.write_my_rules(saved["after"])
    undone = client.post("/api/rules/mine/undo", json={"before": saved["before"], "after": saved["after"]})
    assert undone.status_code == 200 and rules.read_my_rules() == ""


def test_undo_of_a_banks_rule_takes_the_proposal_back(tmp_path, bank, records, standin_github):
    _name_the_bank(bank)
    client = _client(tmp_path, bank)
    execute_rule_tool("remember_rule", {"where": "bank", "rule": "Italian only.", "asked": True}, bank, "planner")
    saved = records[0]
    undone = client.post("/api/banks/Bank/rules/undo", json={"before": saved["before"], "after": saved["after"]})
    # Nothing is left to propose: the pull request is closed, and main never changed.
    assert undone.status_code == 200 and undone.json()["proposal"] is None
    assert rules.read_bank_rules(bank, fetch=True) == ""


def test_undo_puts_my_rules_for_one_bank_back(tmp_path, bank, records):
    _name_the_bank(bank)
    client = _client(tmp_path, bank)
    execute_rule_tool("remember_rule", {"where": "mine_bank", "rule": "Dropdowns here.", "asked": True}, bank, "planner")
    saved = records[0]
    undone = client.post("/api/rules/mine/undo", json={"before": saved["before"], "after": saved["after"], "bank_name": "Bank"})
    assert undone.status_code == 200 and rules.read_my_rules("Bank") == ""


def test_the_chat_gets_the_record_with_what_undo_needs():
    from agents.display_projection import project_record
    shown = project_record({"agent": "planner", "event": "rule_saved", "message": "Saved to My rules: Be brief.",
                            "layer": "mine", "bank_name": "", "before": "", "after": "- Be brief.\n"})
    assert shown["text"] == "Saved to My rules: Be brief."
    assert shown["details"]["before"] == "" and shown["details"]["after"] == "- Be brief.\n"
