"""
The description keeper (agents/description_keeper.py; webapp/server/description_routes.py;
Michele, 2026-11-29): once a question changed by hand goes into the bank, one small call proposes
small changes to its description, or none, and nothing changes unless the person applies them.
No model is called here: a fake backend, or the stand-in server's scripted keeper.
"""

import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agents import description_keeper, editor_store, question_bank
from agents.description_keeper import (
    TOOL, NoKey, ask_model, changes_between, check, commit_description, hand_changed, offer_check, proposal_from,
)
from agents.definitions import agent_prompt
from tests.conftest import FakeResponse, _git, write_question
from tests.test_session_draft import QUESTION_XML, RELATIVE_PATH
from webapp.server.standin import create_standin_app

DESCRIPTION = "GOAL: The student adds one and one.\nSTRUCTURE: One algebraic input.\nFEEDBACK: (none)\n"
DESCRIPTION_PATH = "questions/algebra/sample/sample_description.md"
EDITED_XML = QUESTION_XML.replace("What is 1+1?", "What is 2+2?").replace("ta1: 2;", "ta1: 4;")


# --- The proposal: the half rule, applied all or nothing -----------------------------------------


def test_edits_are_applied_to_the_description_and_shown_as_a_small_before_after():
    reply = {"edits": [{"old_string": "adds one and one", "new_string": "adds two and two"}], "why": "The sum changed."}
    proposal = proposal_from(DESCRIPTION, reply)
    assert proposal.state == "change" and proposal.why == "The sum changed."
    assert proposal.description.startswith("GOAL: The student adds two and two.")
    assert proposal.changes == [{"before": "GOAL: The student adds one and one.", "after": "GOAL: The student adds two and two."}]


def test_edits_that_dont_fit_change_nothing_and_say_so():
    reply = {"edits": [{"old_string": "adds one and one", "new_string": "x"}, {"old_string": "not there", "new_string": "y"}],
             "why": "w"}
    proposal = proposal_from(DESCRIPTION, reply)
    assert proposal.state == "unclear" and proposal.description == "" and "didn't fit" in proposal.problem


def test_a_whole_description_nothing_to_change_and_no_answer():
    whole = proposal_from(DESCRIPTION, {"description": "GOAL: Two and two.\n", "why": "Rewritten."})
    assert whole.state == "change" and whole.description == "GOAL: Two and two."
    assert proposal_from(DESCRIPTION, {"nothing_to_change": True, "why": "Still fits."}).state == "fine"
    assert proposal_from(DESCRIPTION, {"description": DESCRIPTION, "why": "Same."}).state == "fine", "the same text is no change"
    assert proposal_from(DESCRIPTION, None).state == "unclear"


def test_changes_between_lists_only_the_lines_that_differ():
    assert changes_between("a\nb\nc", "a\nB\nc\nd") == [{"before": "b", "after": "B"}, {"before": "", "after": "d"}]


# --- The call -------------------------------------------------------------------------------------


class _Keeper:
    """A backend answering with the tool, as the model would; it keeps what it was sent."""

    def __init__(self, reply):
        self.reply, self.sent = reply, {}

    def generate(self, **kwargs):
        self.sent = kwargs
        if self.reply is not None:
            kwargs["tool_executor"](TOOL, self.reply)
        return FakeResponse(agent_label=kwargs["agent_label"])


def test_one_call_with_the_agents_own_prompt_the_description_and_the_change():
    keeper = _Keeper({"nothing_to_change": True, "why": "Still fits."})
    assert ask_model(DESCRIPTION, "Sections changed: QUESTIONTEXT.", backend=keeper) == {"nothing_to_change": True,
                                                                                         "why": "Still fits."}
    sent = keeper.sent
    assert sent["system_prompt"] == agent_prompt("description_keeper") and sent["agent_label"] == "description_keeper"
    assert DESCRIPTION in sent["user_message"] and "Sections changed: QUESTIONTEXT." in sent["user_message"]
    assert [t["name"] for t in sent["tools"]] == [TOOL] and sent["terminal_tools"] == {TOOL}
    assert ask_model(DESCRIPTION, "c", backend=_Keeper(None)) is None, "plain words instead of the tool"


def test_no_key_for_its_model_skips_the_call_before_anything_is_billed(monkeypatch):
    from agents import api_keys
    monkeypatch.setattr(api_keys, "missing_key_message", lambda model: "Claude Haiku 5.5 needs an API key.")
    with pytest.raises(NoKey, match="needs an API key"):
        ask_model(DESCRIPTION, "c")


def test_the_keeper_defaults_to_a_small_model_like_the_other_small_agents():
    from agents import agent_registry
    keeper, reader = (next(a for a in agent_registry.AGENTS if a.name == n) for n in ("description_keeper", "plan_reader"))
    assert (keeper.model, keeper.effort, keeper.xai_model) == (reader.model, reader.effort, reader.xai_model)


# --- On a real bank: changed by hand, offered, checked, applied -------------------------------------


def _bank_with_a_described_question(bank):
    write_question(bank, RELATIVE_PATH, QUESTION_XML)
    with open(f"{bank}/{DESCRIPTION_PATH}", "w", encoding="utf-8") as f:
        f.write(DESCRIPTION)
    _git(["add", "."], cwd=bank)
    _git(["commit", "-m", "its description"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)


def _draft(bank, subject):
    """A draft branch changing the question in one commit with `subject`, pushed."""
    _git(["checkout", "-b", "draft"], cwd=bank)
    with open(f"{bank}/questions/{RELATIVE_PATH}", "w", encoding="utf-8") as f:
        f.write(EDITED_XML)
    _git(["commit", "-am", subject], cwd=bank)
    _git(["push", "origin", "draft"], cwd=bank)
    _git(["checkout", "main"], cwd=bank)


def test_a_draft_counts_as_changed_by_hand_only_with_a_hand_edits_commit_on_that_question(bank):
    _bank_with_a_described_question(bank)
    _draft(bank, f"Human edit: {RELATIVE_PATH}")
    assert hand_changed(bank, "draft") and hand_changed(bank, "draft", RELATIVE_PATH)
    assert not hand_changed(bank, "draft", "algebra/other/other.xml")
    offered = offer_check(bank, "native", RELATIVE_PATH, "draft", by_hand=False)
    assert offered == {"path": RELATIVE_PATH, "before": _git(["rev-parse", "origin/main"], cwd=bank)}


def test_an_ai_draft_or_a_question_with_no_description_is_not_offered(bank):
    _bank_with_a_described_question(bank)
    _draft(bank, "Author: round 1 passed")
    assert not hand_changed(bank, "draft")
    assert offer_check(bank, "native", RELATIVE_PATH, "draft", by_hand=False) is None
    assert offer_check(bank, "native", "algebra/none/none.xml", None, by_hand=True) is None, "no description"
    assert offer_check(bank, "native", RELATIVE_PATH, None, by_hand=True)["path"] == RELATIVE_PATH, "an edit sent with Add to bank"


def test_the_check_compares_main_before_with_main_now_and_calls_only_when_it_changed(bank):
    _bank_with_a_described_question(bank)
    before = _git(["rev-parse", "HEAD"], cwd=bank)
    asked = []

    def ask(description, change):
        asked.append((description, change))
        return {"edits": [{"old_string": "adds one and one", "new_string": "adds two and two"}], "why": "The sum changed."}

    assert check(bank, "native", RELATIVE_PATH, before, ask) == {"state": "no_change"} and not asked
    with open(f"{bank}/questions/{RELATIVE_PATH}", "w", encoding="utf-8") as f:
        f.write(EDITED_XML)
    _git(["commit", "-am", "merged"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)
    found = check(bank, "native", RELATIVE_PATH, before, ask)
    assert found["state"] == "change" and "adds two and two" in found["description"]
    assert found["description_read"].strip() == DESCRIPTION.strip()
    assert "QUESTIONTEXT" in asked[0][1] and "What is 2+2?" in asked[0][1], "the fields views' diff"
    with pytest.raises(ValueError):
        check(bank, "native", RELATIVE_PATH, "main; rm -rf", ask)


def test_apply_is_one_commit_on_main_and_refuses_a_description_changed_meanwhile(bank):
    _bank_with_a_described_question(bank)
    commits = int(_git(["rev-list", "--count", "origin/main"], cwd=bank))
    commit_description(bank, "native", RELATIVE_PATH, "GOAL: Two and two.", DESCRIPTION)
    assert _git(["show", f"origin/main:{DESCRIPTION_PATH}"], cwd=bank) == "GOAL: Two and two."
    assert int(_git(["rev-list", "--count", "origin/main"], cwd=bank)) == commits + 1
    assert _git(["log", "-1", "--format=%s", "origin/main"], cwd=bank).startswith("Description kept in step")
    with pytest.raises(description_keeper.DescriptionChanged):
        commit_description(bank, "native", RELATIVE_PATH, "GOAL: Three.", DESCRIPTION)
    assert _git(["show", f"origin/main:{DESCRIPTION_PATH}"], cwd=bank) == "GOAL: Two and two.", "nothing written"


# --- The routes, on the stand-in server (its keeper is scripted: no model) ---------------------------

BANK = "/api/banks/Stand-in bank"
DERIVATIVE = "calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial.xml"


@pytest.fixture
def standin(tmp_path, monkeypatch):
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    folder = tmp_path / "standin"
    folder.mkdir()
    return SimpleNamespace(client=TestClient(create_standin_app(str(folder)), client=("127.0.0.1", 50000)),
                           origin=str(folder / "native" / "origin.git"))


def _edited_sections(client, path):
    sitting = client.post("/api/sittings").json()["id"]
    seq = client.post(f"/api/sittings/{sitting}/preview", json={"bank_name": "Stand-in bank", "relative_path": path}).json()["seq"]
    sections = client.get(f"/api/sittings/{sitting}/records/{seq}/fields").json()["sections"]
    for section in sections:
        if section["label"] == "QUESTIONTEXT":
            section["body"] = "<p>Differentiate, by hand.</p> " + section["body"]
    return sitting, seq, sections


def _description_on_main(origin):
    return subprocess.run(["git", "show", f"main:questions/{DERIVATIVE[:-4]}_description.md"], cwd=origin,
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout


def test_the_editors_add_to_bank_offers_a_check_and_apply_commits_the_proposal(standin):
    client = standin.client
    sitting, seq, sections = _edited_sections(client, DERIVATIVE)
    added = client.post(f"/api/sittings/{sitting}/edits/add", json={"seq": seq, "sections": sections})
    assert added.status_code == 200, added.text
    [offer] = added.json()["description_checks"]
    assert offer["path"] == DERIVATIVE
    before = _description_on_main(standin.origin)

    found = client.post(f"{BANK}/description-check", json=offer).json()
    assert found["state"] == "change" and found["why"] == "Your edit changed the question text."
    assert found["changes"] == [{"before": "", "after": "The question text was changed by hand since this was written."}]
    assert _description_on_main(standin.origin) == before, "checking writes nothing"

    body = {"path": DERIVATIVE, "base": found["base"], "description": found["description"]}
    assert client.post(f"{BANK}/description-apply", json=body).json() == {"applied": True}
    assert "changed by hand since" in _description_on_main(standin.origin)
    again = client.post(f"{BANK}/description-apply", json=body)
    assert again.status_code == 409 and "changed since it was checked" in again.json()["detail"]


def test_a_draft_saved_by_hand_and_added_offers_a_check_and_with_no_key_it_is_skipped(standin):
    client = standin.client
    sitting, seq, sections = _edited_sections(client, DERIVATIVE)
    saved = client.post(f"/api/sittings/{sitting}/edits/save", json={"seq": seq, "sections": sections})
    assert saved.status_code == 200, saved.text
    merged = client.post(f"{BANK}/drafts/merge", json={"branch": saved.json()["branch_name"]})
    assert merged.status_code == 200, merged.text
    [offer] = merged.json()["description_checks"]
    client.app.state.has_ai_key = lambda: False
    skipped = client.post(f"{BANK}/description-check", json=offer).json()
    assert skipped["state"] == "no_key" and "No AI key" in skipped["message"]


def test_the_routes_ask_read_to_check_and_write_to_apply(standin):
    from tests.test_webapp_server import all_api_routes
    checks = {r.path: [d.call.permission_check for d in r.dependant.dependencies if hasattr(d.call, "permission_check")]
              for r in all_api_routes(standin.client.app) if "/description-" in r.path}
    assert checks == {"/api/banks/{bank_name}/description-check": [("bank.read", "bank")],
                      "/api/banks/{bank_name}/description-apply": [("bank.write", "bank")]}
