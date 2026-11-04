"""
agents/rules.py: My rules and This bank's rules on top of the agents'
instructions (the "onion", issue #13, 2026-10-14).
"""

import os
from pathlib import Path

from agents import rules
from agents.author import build_author_system_prompt
from agents.concierge import build_concierge_system_prompt
from agents.definitions import agent_prompt
from agents.planner import build_cheat_sheet_list, build_planner_system_prompt
from tests.conftest import _git


def _write_my_rules(text):
    with open(rules.my_rules_path(), "w", encoding="utf-8") as f:
        f.write(text)


def _push_bank_rules(bank, text):
    Path(bank, rules.BANK_RULES_FILE).write_text(text, encoding="utf-8")
    _git(["add", rules.BANK_RULES_FILE], cwd=bank)
    _git(["commit", "-m", "Bank rules"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)


def test_with_no_rules_the_prompt_is_the_agents_own(bank):
    assert rules.with_rules("Instructions.\n", bank) == "Instructions.\n"
    assert build_planner_system_prompt(bank) == agent_prompt("planner", cheat_sheet_list=build_cheat_sheet_list())


def test_my_rules_come_after_the_instructions_under_their_own_heading():
    _write_my_rules("Always use radio inputs for yes/no.\n")
    prompt = rules.with_rules("Instructions.\n")
    assert prompt.startswith("Instructions.\n\n## Rules from other layers")
    assert "### My rules (this person's own, in every bank)\n\nAlways use radio inputs for yes/no.\n" in prompt
    assert "This bank's rules" not in prompt


def test_the_bank_rules_are_read_from_main_not_from_an_uncommitted_file(bank):
    Path(bank, rules.BANK_RULES_FILE).write_text("Not committed yet.\n", encoding="utf-8")
    assert rules.read_bank_rules(bank) == ""
    _push_bank_rules(bank, "Italian only.\n")
    assert rules.read_bank_rules(bank) == "Italian only."


def test_a_folder_that_is_not_a_bank_has_no_rules_and_stops_nothing(tmp_path):
    assert rules.read_bank_rules(str(tmp_path)) == ""


def _name_the_bank(bank, name="Bank"):
    import json
    import agents.question_banks as question_banks
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": name, "path": bank}], f)


def test_by_default_my_rules_come_after_the_banks_so_they_win_and_the_planner_asks_once(bank):
    # Michele, 2026-10-15: a person's own preferences override the bank's.
    _write_my_rules("Penalty 0.1.\n")
    _push_bank_rules(bank, "Penalty 0.\n")
    planner = build_planner_system_prompt(bank)
    assert planner.index("### This bank's rules") < planner.index("### My rules")
    assert "the later one wins. The first time that happens in this conversation" in planner
    # The Author never talks with the person: it follows the order without asking.
    author = build_author_system_prompt(bank)
    assert "Penalty 0.1." in author and "Penalty 0." in author
    assert "Where these layers disagree, the later one wins." in author and "ask whether" not in author


def test_my_rules_for_one_bank_reach_that_bank_only_and_come_last(bank, tmp_path):
    _name_the_bank(bank)
    _write_my_rules("Answer in Italian.\n")
    rules.write_my_rules("Penalty 0.2 here.", bank_name="Bank")
    prompt = rules.with_rules("Instructions.\n", bank)
    assert prompt.index("### My rules (this person's own, in every bank)") < prompt.index("### My rules for this bank")
    assert "Penalty 0.2 here." in prompt
    # Another bank, and the Concierge (no bank), don't get them.
    assert "Penalty 0.2 here." not in rules.with_rules("Instructions.\n", str(tmp_path))
    assert "Penalty 0.2 here." not in rules.with_rules("Instructions.\n", bank, include_bank=False)
    # A bank's name may hold anything: its file name holds only safe characters.
    assert os.path.basename(rules.my_rules_path("Algebra / Year 1")) == "Algebra_Year_1.md"


def test_the_order_is_the_persons_own(bank):
    _name_the_bank(bank)
    _write_my_rules("Mine.\n")
    _push_bank_rules(bank, "The bank's.\n")
    assert rules.read_rules_order() == ["bank", "mine", "mine_bank"]
    rules.write_rules_order(["mine", "mine_bank", "bank"])
    prompt = rules.with_rules("Instructions.\n", bank)
    assert prompt.index("### My rules") < prompt.index("### This bank's rules")
    import pytest
    with pytest.raises(ValueError):
        rules.write_rules_order(["mine", "bank"])
    assert rules.read_rules_order() == ["mine", "mine_bank", "bank"]


def test_a_change_to_the_banks_rules_is_a_pull_request_the_agents_follow_once_merged(bank, standin_github):
    proposal = rules.propose_bank_rules("Italian only.", bank, opened_as="")
    assert proposal["text"] == "Italian only." and proposal["branch"] == "bank-rules/you-standin"
    assert proposal["url"].startswith("https://github.invalid/standin/pull/")
    # Not on main yet: the agents still follow the rules in use.
    assert rules.read_bank_rules(bank, fetch=True) == ""
    assert "Italian only." not in rules.with_rules("Instructions.\n", bank)
    # A later save adds to the same proposal, from the text it opened.
    again = rules.propose_bank_rules("Italian only.\nPenalty 0.", bank, opened_as="Italian only.")
    assert again["number"] == proposal["number"] and again["text"] == "Italian only.\nPenalty 0."
    rules.merge_bank_rules(bank)
    assert rules.bank_rules_proposal(bank) is None
    assert rules.read_bank_rules(bank) == "Italian only.\nPenalty 0."
    assert "Penalty 0." in rules.with_rules("Instructions.\n", bank)


def test_a_proposal_back_to_what_main_has_is_closed_and_a_withdrawn_one_too(bank, standin_github):
    _push_bank_rules(bank, "In use.\n")
    rules.propose_bank_rules("Changed.", bank, opened_as="In use.")
    assert rules.propose_bank_rules("In use.", bank, opened_as="Changed.") is None
    assert rules.bank_rules_proposal(bank) is None
    # A new proposal starts again from main, whatever the closed one left on the branch.
    assert rules.propose_bank_rules("Changed again.", bank, opened_as="In use.")["text"] == "Changed again."
    rules.withdraw_bank_rules(bank)
    assert rules.bank_rules_proposal(bank) is None and rules.read_bank_rules(bank, fetch=True) == "In use."


def test_a_proposal_from_an_old_page_never_overwrites_a_newer_one(bank, standin_github):
    rules.propose_bank_rules("First.", bank, opened_as="")
    import pytest
    with pytest.raises(rules.RulesChanged):
        rules.propose_bank_rules("Second.", bank, opened_as="")
    assert rules.bank_rules_proposal(bank)["text"] == "First."


def test_the_concierge_gets_my_rules_but_no_banks_rules(bank, monkeypatch):
    _write_my_rules("Answer in Italian.\n")
    _push_bank_rules(bank, "Bank-only rule.\n")
    monkeypatch.setenv("QUESTION_BANK_ROOT", bank)
    prompt = build_concierge_system_prompt()
    assert "Answer in Italian." in prompt
    assert "Bank-only rule." not in prompt


def test_the_tests_never_read_a_real_my_rules_file(tmp_path):
    # tests/conftest.py points MY_RULES_FILE into each test's own temp folder.
    assert os.path.dirname(rules.my_rules_path()) == str(tmp_path)
    assert not os.path.exists(rules.my_rules_path())
