"""
The Rules page's routes (agents/rules.py in the web app, issue #13, 2026-10-14):
read the four layers, save the person's own rules, save the bank's as a commit
to its main, and never overwrite a teammate's change unseen. On the real
throwaway git bank.
"""

import re
from pathlib import Path

from agents import rules
from agents.show_page_tool import RULE_LAYERS
from tests.conftest import _git
from tests.test_webapp_materials import _client


def test_the_page_reads_every_layer(tmp_path, bank, standin_github):
    layers = _client(tmp_path, bank).get("/api/banks/Bank/rules").json()
    # The assistants' own instructions are on the Agents page since 2026-10-15 (tests/test_webapp_agents_page.py).
    # mine_by_bank: every bank the app lists, and always this page's own.
    assert layers["mine_by_bank"]["Bank"] == "" and set(layers["mine_by_bank"].values()) == {""}
    assert {k: v for k, v in layers.items() if k != "mine_by_bank"} == {
        "mine": "", "bank": "", "proposal": None, "proposal_problem": "", "order": ["bank", "mine", "mine_bank"]}


def test_without_github_the_page_still_opens_and_says_why_proposals_are_missing(tmp_path, bank):
    # No stand-in here: tests may not reach the real gh, which answers with an error.
    from agents import question_bank
    real = question_bank._run
    layers = None
    try:
        question_bank._run = lambda args, cwd: (_ for _ in ()).throw(RuntimeError("gh: not signed in")) if args[0] == "gh" else real(args, cwd)
        layers = _client(tmp_path, bank).get("/api/banks/Bank/rules").json()
    finally:
        question_bank._run = real
    assert layers["proposal"] is None and "not signed in" in layers["proposal_problem"]


def test_my_rules_are_saved_on_this_computer_and_reach_the_agents(tmp_path, bank, standin_github):
    client = _client(tmp_path, bank)
    saved = client.put("/api/banks/Bank/rules/mine", json={"text": "  Answer in Italian.\n\n"})
    assert saved.status_code == 200 and saved.json()["mine"] == "Answer in Italian."
    with open(rules.my_rules_path(), encoding="utf-8") as f:
        assert f.read() == "Answer in Italian.\n"
    assert "Answer in Italian." in rules.with_rules("Instructions.\n")
    # And for one bank only, from the same page's dropdown.
    one = client.put("/api/banks/Bank/rules/mine", json={"text": "Dropdowns here.", "for_bank": "Bank"})
    assert one.status_code == 200 and one.json()["mine_by_bank"]["Bank"] == "Dropdowns here."
    assert client.put("/api/banks/Bank/rules/mine", json={"text": "x", "for_bank": "Nope"}).status_code == 404


def test_the_banks_rules_are_proposed_merged_and_then_followed(tmp_path, bank, standin_github):
    client = _client(tmp_path, bank)
    proposed = client.put("/api/banks/Bank/rules/bank", json={"text": "Italian only.", "opened_as": ""}).json()
    assert proposed["bank"] == "" and proposed["proposal"]["text"] == "Italian only."
    assert rules.read_bank_rules(bank) == ""
    merged = client.post("/api/banks/Bank/rules/bank/merge")
    assert merged.status_code == 200 and merged.json()["bank"] == "Italian only." and merged.json()["proposal"] is None
    # Read without a fetch, as an agent's prompt is: the merge already refreshed main.
    assert rules.read_bank_rules(bank) == "Italian only."
    assert _git(["log", "-1", "--format=%s", "origin/main"], cwd=bank).startswith("Merge pull request")


def test_a_merge_github_refuses_keeps_the_proposal_for_someone_who_can(tmp_path, bank, standin_github, monkeypatch):
    client = _client(tmp_path, bank)
    client.put("/api/banks/Bank/rules/bank", json={"text": "Italian only.", "opened_as": ""})
    real_answer = standin_github.answer

    def no_write_access(args, cwd, real):
        if args[:2] == ["pr", "merge"]:
            raise RuntimeError("GraphQL: you can't merge: Permission denied")
        return real_answer(args, cwd, real)

    monkeypatch.setattr(standin_github, "answer", no_write_access)
    refused = client.post("/api/banks/Bank/rules/bank/merge")
    assert refused.status_code == 403 and "only someone with write access" in refused.json()["detail"]
    assert "Permission denied" not in refused.text
    assert client.get("/api/banks/Bank/rules").json()["proposal"]["text"] == "Italian only."
    withdrawn = client.post("/api/banks/Bank/rules/bank/withdraw")
    assert withdrawn.status_code == 200 and withdrawn.json()["proposal"] is None


def test_a_teammates_change_is_never_overwritten_unseen(tmp_path, bank, standin_github):
    client = _client(tmp_path, bank)
    client.put("/api/banks/Bank/rules/bank", json={"text": "First.", "opened_as": ""})
    # A second window opened the page before the first proposal: it started from "".
    refused = client.put("/api/banks/Bank/rules/bank", json={"text": "Mine.", "opened_as": ""})
    assert refused.status_code == 409 and "changed since you opened them" in refused.json()["detail"]
    assert client.get("/api/banks/Bank/rules").json()["proposal"]["text"] == "First."


def test_a_push_github_refuses_leaves_the_rules_as_they_were(tmp_path, bank, standin_github, monkeypatch):
    from agents import question_bank
    real = question_bank._run

    def refused(args, cwd):
        if args[:2] == ["git", "push"]:
            raise RuntimeError("Command failed: git push\nremote: Permission denied")
        return real(args, cwd)

    monkeypatch.setattr(question_bank, "_run", refused)
    response = _client(tmp_path, bank).put("/api/banks/Bank/rules/bank", json={"text": "X", "opened_as": ""})
    assert response.status_code == 502 and "the bank's rules are as they were" in response.json()["detail"]
    assert "Permission denied" not in response.text


def test_the_order_of_the_layers_is_saved_and_checked(tmp_path, bank):
    client = _client(tmp_path, bank)
    assert client.put("/api/rules/order", json={"order": ["mine", "mine_bank", "bank"]}).json() == {"order": ["mine", "mine_bank", "bank"]}
    assert rules.read_rules_order() == ["mine", "mine_bank", "bank"]
    assert client.put("/api/rules/order", json={"order": ["mine", "mine"]}).status_code == 422


def test_an_unknown_bank_has_no_rules_page(tmp_path, bank):
    assert _client(tmp_path, bank).get("/api/banks/Nope/rules").status_code == 404


def test_the_page_never_wipes_a_rule_an_assistant_saved_meanwhile(tmp_path, bank):
    # The page opened My rules empty; then an assistant saved one from the chat.
    client = _client(tmp_path, bank)
    opened = client.get("/api/banks/Bank/rules").json()["mine"]
    rules.execute_rule_tool("remember_rule", {"where": "mine", "rule": "Answer in Italian.", "asked": True}, None, "concierge")
    refused = client.put("/api/banks/Bank/rules/mine", json={"text": "Be brief.", "opened_as": opened})
    assert refused.status_code == 409 and "an assistant may have saved one" in refused.json()["detail"]
    assert rules.read_my_rules() == "- Answer in Italian."
    # From the text as it now reads, the save goes through.
    assert client.put("/api/banks/Bank/rules/mine", json={"text": "- Answer in Italian.\nBe brief.",
                                                         "opened_as": "- Answer in Italian.\n"}).status_code == 200


def test_the_page_s_tabs_are_the_layers_the_assistants_open_and_a_proposal_is_an_on_github_link():
    """
    Pipeline > Rules (docs/ui_restructure.md 2.4 P16, 2.5, 2.6): the empty "This issue" tab went (an
    issue's rules are the issue and its plan, on its page; the layer keeps its line in "Which wins"),
    so the tabs are the layers show_page can open. The person's proposal shows a small On GitHub link,
    not "pull request #N", and the toast says what happens in plain words.
    """
    page = (Path(__file__).resolve().parent.parent / "webapp" / "web" / "src" / "pages" / "RulesPage.tsx").read_text(encoding="utf-8")
    code = re.sub(r"^\s*//.*$", "", re.sub(r"/\*.*?\*/", "", page, flags=re.S), flags=re.M)
    tabs = code[code.index("const TABS"):code.index("];", code.index("const TABS"))]
    assert tuple(re.findall(r'id: "([a-z]+)"', tabs)) == RULE_LAYERS
    assert "<OnGitHub url={data.proposal.url} number={data.proposal.number} />" in code
    assert not re.search(r"pull request", code, re.I)
    assert "This issue: its plan" in code   # still last in the order of the layers
