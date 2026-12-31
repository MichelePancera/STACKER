"""
The web app's hand editor, server side (phase 1 step 2, 2026-10-07):
the PRT and INPUT/QTEST forms served from the agents' own parsers, Check
with STACK, Add to bank (checked by the server, never trusted from the
page), drafts in a question's versions, and the whole road on the stand-in
server: a real git bank, a stand-in GitHub, no network.
"""

import os
import re
import subprocess
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agents import editor_store, question_bank
from agents.prt_qtest_format import parse_prt_spec
from agents.question_bank import QuestionVersion
from tests.test_session_draft import QUESTION_XML, RELATIVE_PATH
from tests.test_webapp_server import NEW_TEXT, FakeBrowser, _client, _new_sitting, _preview, _sections, _wait_for, saves  # noqa: F401
from webapp.server.standin import create_standin_app

ON_THIS_MACHINE = ("127.0.0.1", 50000)

THREE_NODES = """NODE 0:
TANS: ta
FALSENEXT: 1
DESCRIPTION: Is it right?
NODE 1:
TANS: tb
TRUENEXT: 2
NODE 2:
TANS: tc
FALSEFEEDBACK: <p>no</p>"""


def _stack(monkeypatch, passed=True, unreachable=False, messages=(), observations=()):
    """The check's STACK-API stood in: every question checked is kept in the returned list."""
    checked = []
    result = SimpleNamespace(connection_error="Could not reach STACK" if unreachable else None, passed=passed,
                             observations=list(observations), messages=list(messages))
    monkeypatch.setattr(editor_store, "StackApiClient",
                        lambda: SimpleNamespace(check_question=lambda xml: checked.append(xml) or result))
    return checked


# --- the forms, from the server's parser ------------------------------------------------------


def test_the_prt_form_is_the_agents_own_reading_of_the_tree(tmp_path):
    client = _client(tmp_path)
    form = client.post("/api/forms/prt", json={"name": "prt_ans1", "body": THREE_NODES}).json()
    assert [n["number"] for n in form["nodes"]] == [1, 2, 3]
    assert form["nodes"][0]["sans"] == "ans1", "an empty SAns reads as the input the tree's name implies"
    assert form["nodes"][0]["true"]["automatic_note"] == "prt_ans1-1-T"
    tree = form["tree"]["nodes"]
    assert tree[0]["caption"] == "Is it right?" and tree[0]["described"] is True
    assert tree[1]["caption"] == "AlgEquiv(ans1, tb)" and tree[1]["described"] is False
    assert tree[0]["branches"]["F"] == {"next": 1, "change": "= 0"} and tree[0]["branches"]["T"]["next"] is None
    assert form["undescribed"] == [2, 3], "how many have none: the page says it in one quiet line (D3)"

    changed = client.post("/api/forms/prt", json={"name": "prt_ans1", "body": THREE_NODES, "change": {
        "kind": "node", "index": 1, "attr": "truescore", "value": "0.5"}}).json()
    assert parse_prt_spec("prt_ans1", changed["body"]).nodes[1].truescore == "0.5"
    added = client.post("/api/forms/prt", json={"name": "prt_ans1", "body": changed["body"],
                                                 "change": {"kind": "add_node"}}).json()
    assert [n["number"] for n in added["nodes"]] == [1, 2, 3, 4] and added["unreachable"] == [4]
    wired = client.post("/api/forms/prt", json={"name": "prt_ans1", "body": changed["body"], "change": {
        "kind": "add_node", "after": 2, "attr": "falsenext"}}).json()
    assert wired["nodes"][2]["false"]["next"] == 3 and wired["unreachable"] == [], "Next > a new node: one step, already connected"
    assert client.post("/api/forms/prt", json={"name": "prt_ans1", "body": changed["body"], "change": {
        "kind": "add_node", "after": 7, "attr": "falsenext"}}).status_code == 422
    deleted = client.post("/api/forms/prt", json={"name": "prt_ans1", "body": added["body"],
                                                   "change": {"kind": "delete_node", "index": 1}}).json()
    assert [n["number"] for n in deleted["nodes"]] == [1, 3, 4], "the others keep their numbers, as in Moodle"
    assert deleted["nodes"][0]["false"]["next"] is None, "a branch to the deleted node now stops"

    refused = client.post("/api/forms/prt", json={"name": "prt_ans1", "body": "not a tree at all"})
    assert refused.status_code == 422 and refused.json()["detail"].startswith("This tree can't be shown as a form")


def test_the_input_form_shows_moodles_settings_in_moodles_order(tmp_path):
    client = _client(tmp_path)
    body = "TYPE: algebraic\nTANS: ta\nANSWERTEST: AlgEquiv\nMUSTVERIFY: 0\nBOXSIZE: 15"
    form = client.post("/api/forms/keyed", json={"kind": "INPUT", "body": body}).json()
    assert [r["key"] for r in form["rows"]] == ["TYPE", "TANS", "BOXSIZE", "MUSTVERIFY", "ANSWERTEST"]
    assert [r["label"] for r in form["rows"]][:4] == ["Input type", "Model answer", "Input box size", "Student must verify"]
    assert next(r for r in form["rows"] if r["key"] == "ANSWERTEST")["hidden"] is True
    assert next(r for r in form["rows"] if r["key"] == "MUSTVERIFY")["choices"] == [["0", "No"], ["1", "Yes"]]
    assert "ANSWERTEST" not in [a["key"] for a in form["addable"]]

    position = next(r["position"] for r in form["rows"] if r["key"] == "BOXSIZE")
    changed = client.post("/api/forms/keyed", json={"kind": "INPUT", "body": body,
                                                    "change": {"kind": "set", "position": position, "value": "20"}})
    assert "BOXSIZE: 20" in changed.json()["body"] and "ANSWERTEST: AlgEquiv" in changed.json()["body"]
    added = client.post("/api/forms/keyed", json={"kind": "INPUT", "body": body,
                                                  "change": {"kind": "add", "key": "SYNTAXHINT", "value": "x^2"}})
    assert "SYNTAXHINT: x^2" in added.json()["body"]

    test = client.post("/api/forms/keyed", json={"kind": "QTEST", "body": "DESCRIPTION: right\nINPUT ans1: ta\n"
                                                 "EXPECT prt1: NODE0-T", "prt_names": ["prt1"]}).json()
    assert [r["label"] for r in test["rows"]] == ["Description", "What ans1 gets", "Tree prt1 should end at"]
    refused = client.post("/api/forms/keyed", json={"kind": "INPUT", "body": "this is not KEY: value\nat all"})
    assert refused.status_code == 422


# --- the editor's data, Check with STACK, Add to bank ---------------------------------------


def test_the_editor_gets_the_read_only_settings_and_new_sections_for_new_tags(tmp_path):
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    fields = client.get(f"/api/sittings/{sitting_id}/records/{seq}/fields").json()
    assert fields["bank_name"] == "Bank" and fields["version_number"] == 2 and fields["version_count"] == 2
    settings = fields["settings"]
    assert {"name", "idnumber", "penalty", "tags", "options", "specificfeedback"} <= set(settings)
    assert [o["label"] for o in settings["options"]][0] == "Question-level simplify"
    assert settings["penalty"] in ("0", "0.1"), "written short, as a person reads it"

    sections = _sections(client, sitting_id, seq, NEW_TEXT + " [[input:ans2]] [[validation:ans2]]")
    built = client.post(f"/api/sittings/{sitting_id}/edits/build", json={"seq": seq, "sections": sections}).json()
    assert [s["label"] for s in built["new_sections"]] == ["INPUT ans2"]


def test_check_with_stack_says_when_stack_is_not_answering(tmp_path, monkeypatch):
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    _stack(monkeypatch, unreachable=True)
    checked = client.post(f"/api/sittings/{sitting_id}/edits/validate",
                          json={"seq": seq, "sections": _sections(client, sitting_id, seq)}).json()
    assert checked["passed"] is False and checked["unreachable"] is True


def test_add_to_bank_is_checked_with_stack_on_the_server_first(tmp_path, monkeypatch, saves):
    """A clear-cut decision the server checks (plan section 3.3): nothing goes in the bank unless STACK's check passes."""
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    body = {"seq": seq, "sections": _sections(client, sitting_id, seq, NEW_TEXT)}

    _stack(monkeypatch, passed=False, messages=["Render failed: a missing bracket"])
    failed = client.post(f"/api/sittings/{sitting_id}/edits/add", json=body)
    assert failed.status_code == 422 and "a missing bracket" in failed.json()["detail"]
    _stack(monkeypatch, unreachable=True)
    down = client.post(f"/api/sittings/{sitting_id}/edits/add", json=body)
    assert down.status_code == 503 and "Nothing was changed" in down.json()["detail"]
    assert saves.added == []

    checked = _stack(monkeypatch)
    added = client.post(f"/api/sittings/{sitting_id}/edits/add", json=body)
    assert added.status_code == 200 and added.json()["added"] is True
    assert "What is 2+2?" in checked[0], "the edit itself was checked, not what the page last saw"
    assert saves.added[0].edit is not None and saves.added[0].log is False
    new_seq = added.json()["seq"]
    assert "What is 2+2?" in client.get(f"/api/sittings/{sitting_id}/records/{new_seq}/xml").text

    unchanged = {"seq": seq, "sections": _sections(client, sitting_id, seq)}
    client.post(f"/api/sittings/{sitting_id}/edits/add", json=unchanged)
    assert saves.added[1].edit is None, "no edit: the draft it was opened from is what goes in"


def test_add_to_bank_lists_the_questions_own_tests_that_fail_and_add_anyway_adds_it(tmp_path, monkeypatch, saves):
    """Michele, 2026-11-02: a test that disagrees with the question isn't added quietly; Add anyway is the person's act."""
    from agents.stack_api_client import QtestObservation
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    body = {"seq": seq, "sections": _sections(client, sitting_id, seq, NEW_TEXT)}
    invalid = QtestObservation(testcase="4", prt_name="prt1", entered="ans1=x+", expected_score="0", expected_penalty="0",
                               expected_note="prt1-1-F", observed_score=None, observed_penalty=None, observed_note="",
                               invalid=True)
    _stack(monkeypatch, observations=[invalid])
    refused = client.post(f"/api/sittings/{sitting_id}/edits/add", json=body)
    detail = refused.json()["detail"]
    assert refused.status_code == 409 and detail["anyway"] is True and saves.added == []
    assert detail["problems"] == ["Test 4: the answer it enters isn't accepted by its box."]
    added = client.post(f"/api/sittings/{sitting_id}/edits/add", json={**body, "anyway": True})
    assert added.status_code == 200 and len(saves.added) == 1


def test_add_to_bank_waits_until_the_pipeline_is_not_working(tmp_path, monkeypatch, saves):
    import threading
    gate = threading.Event()
    client = _client(tmp_path, pipeline=lambda: gate.wait(5))
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "working")
    _stack(monkeypatch)
    busy = client.post(f"/api/sittings/{sitting_id}/edits/add",
                       json={"seq": seq, "sections": _sections(client, sitting_id, seq, NEW_TEXT)})
    assert busy.status_code == 409 and saves.added == []
    gate.set()


def test_a_draft_is_marked_and_never_counted_as_a_bank_version(tmp_path, monkeypatch):
    monkeypatch.setattr(FakeBrowser, "versions", lambda self, bank, path: [
        QuestionVersion(commit="d1", date="2026-10-07T10:00:00", subject="Human edit", ref_label="human-edit/x"),
        QuestionVersion(commit="b2", date="2026-10-02T10:00:00", subject="Second", ref_label="main"),
        QuestionVersion(commit="a1", date="2026-10-01T10:00:00", subject="First", ref_label="main")])
    client = _client(tmp_path)
    listed = client.get("/api/banks/Bank/versions", params={"path": RELATIVE_PATH}).json()["versions"]
    assert [(v["number"], v["draft"], v["latest"]) for v in listed] == [(3, True, False), (2, False, True), (1, False, False)]


def test_what_changed_between_two_versions_names_everything_that_moved():
    from pathlib import Path
    from agents.version_changes import changes
    before = (Path(__file__).parent.parent / "evals/files/T28/calculus_1_export.xml").read_text(encoding="utf-8")
    before = '<?xml version="1.0" encoding="UTF-8"?>\n<quiz>\n' + next(
        "<question type=\"stack\">" + part.split("</question>")[0] + "</question>" for part in before.split("<question type=\"stack\">")[1:]) + "\n</quiz>"
    assert changes(before, before) == {"parts": [], "others": []}

    text = re.search(r"<questiontext[^>]*>\s*<text>(?:<!\[CDATA\[)?(.{20})", before, re.S).group(1)
    one = changes(before, before.replace(text, "Look here. " + text, 1))
    assert [(p["name"], p["how"]) for p in one["parts"]] == [("question text", "changed")] and one["others"] == []
    assert {sign for sign, _ in one["parts"][0]["lines"]} >= {"-", "+"}

    # A default left out, which the bank writes out at the first save, is no change.
    from agents.moodle_import_defaults import make_import_safe
    assert make_import_safe(before) != before and changes(before, make_import_safe(before)) == {"parts": [], "others": []}

    # What the parts of the editor don't show is named, never passed over.
    tagged = before.replace("</question>", "<deployedseed>7</deployedseed></question>")
    assert changes(before, tagged) == {"parts": [], "others": ["deployed variants"]}


# --- the whole road on the stand-in server: real git, a stand-in GitHub -------------------------


def _git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=True).stdout


@pytest.fixture
def standin(tmp_path, monkeypatch):
    """The stand-in server, with the globals it changes put back after the test."""
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    folder = tmp_path / "standin"
    folder.mkdir()
    return SimpleNamespace(client=TestClient(create_standin_app(str(folder)), client=ON_THIS_MACHINE),
                           origin=str(folder / "native" / "origin.git"))


def test_on_the_standin_a_hand_edit_is_saved_as_a_draft_then_added_to_the_bank(standin):
    client = standin.client
    listed = {q["title"]: q for q in client.get("/api/banks/Stand-in bank/questions").json()["questions"]}
    path = listed["Expand a square"]["path"]
    sitting_id = client.post("/api/sittings").json()["id"]
    seq = client.post(f"/api/sittings/{sitting_id}/preview",
                      json={"bank_name": "Stand-in bank", "relative_path": path}).json()["seq"]
    sections = client.get(f"/api/sittings/{sitting_id}/records/{seq}/fields").json()["sections"]
    for section in sections:
        if section["label"] == "QUESTIONTEXT":
            section["body"] = section["body"].replace("Expand", "Multiply out")

    assert client.post(f"/api/sittings/{sitting_id}/edits/validate",
                       json={"seq": seq, "sections": sections}).json()["passed"] is True
    saved = client.post(f"/api/sittings/{sitting_id}/edits/save", json={"seq": seq, "sections": sections})
    assert saved.status_code == 200 and saved.json()["saved"] is True, saved.text
    branch = saved.json()["branch_name"]
    changed = _git(["diff", "--name-only", "main", branch], standin.origin).split()
    assert changed == [f"questions/{path}"], "the question's XML only: no log file (plan section 3.5)"

    versions = client.get("/api/banks/Stand-in bank/versions", params={"path": path}).json()["versions"]
    assert [(v["number"], v["draft"]) for v in versions] == [(2, True), (1, False)]
    listed = {q["title"]: q for q in client.get("/api/banks/Stand-in bank/questions").json()["questions"]}
    assert listed["Expand a square"]["open_branches"] == [branch]

    # Add to bank from the saved draft, with nothing changed since: the draft is what goes in.
    draft_seq = saved.json()["seq"]
    draft_sections = client.get(f"/api/sittings/{sitting_id}/records/{draft_seq}/fields").json()["sections"]
    added = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": draft_seq, "sections": draft_sections})
    assert added.status_code == 200, added.text
    assert "Multiply out" in _git(["show", f"main:questions/{path}"], standin.origin)
    assert branch not in _git(["branch", "--list"], standin.origin), "merged, and the branch deleted"
    versions = client.get("/api/banks/Stand-in bank/versions", params={"path": path}).json()["versions"]
    assert [(v["number"], v["draft"], v["latest"]) for v in versions] == [(2, False, True), (1, False, False)]

    # Once it's in the bank, Add to bank again has nothing to add.
    again_seq = added.json()["seq"]
    again = client.get(f"/api/sittings/{sitting_id}/records/{again_seq}/fields").json()["sections"]
    nothing = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": again_seq, "sections": again})
    assert nothing.status_code == 422 and "already the current version" in nothing.json()["detail"]
    assert os.path.isdir(standin.origin)


def test_a_draft_that_moved_on_under_an_untouched_editor_is_shown_again_not_refused_twice(standin):
    # T42, 2026-12-31: opened a moment before its author's second look was saved; Add to bank offered "Replace the version there
    # with mine", though nothing was typed, and then refused that too.
    client = standin.client
    path = _expand_path(client)
    sitting_id, seq = _open(client, path)
    first = client.post(f"/api/sittings/{sitting_id}/edits/save",
                        json={"seq": seq, "sections": _text_edit(client, sitting_id, seq, "Expand", "Multiply out")}).json()
    other, other_seq = _open(client, path)
    moved_on = client.post(f"/api/sittings/{other}/edits/save",
                           json={"seq": other_seq, "sections": _text_edit(client, other, other_seq, "Multiply out", "Open the brackets of")})
    assert moved_on.status_code == 200, moved_on.text

    untouched = client.get(f"/api/sittings/{sitting_id}/records/{first['seq']}/fields").json()["sections"]
    refused = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": first["seq"], "sections": untouched})
    assert refused.status_code == 409 and refused.json()["detail"]["moved"] is True and "options" not in refused.json()["detail"]
    assert "Open the brackets" not in _git(["show", f"main:questions/{path}"], standin.origin)

    # What the page does then: opens the draft as it is now, and the same button adds it.
    now_seq = client.post(f"/api/sittings/{sitting_id}/preview", json={"bank_name": "Stand-in bank", "relative_path": path}).json()["seq"]
    now = client.get(f"/api/sittings/{sitting_id}/records/{now_seq}/fields").json()["sections"]
    added = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": now_seq, "sections": now})
    assert added.status_code == 200, added.text
    assert "Open the brackets" in _git(["show", f"main:questions/{path}"], standin.origin)


def test_on_the_standin_add_to_bank_on_a_draft_pushes_the_edit_and_its_mark_once(standin, monkeypatch):
    # Michele's Add to bank of 2026-11-29 took 41 s, most of it round trips to GitHub: on a draft
    # that has its PR, the edit and the review mark go up with the merge, in its one push (no push
    # of the branch at all), and both reach main.
    from agents.question_review import mark_path
    client = standin.client
    path = _expand_path(client)
    sitting_id, seq = _open(client, path)
    saved = client.post(f"/api/sittings/{sitting_id}/edits/save",
                        json={"seq": seq, "sections": _text_edit(client, sitting_id, seq, "Expand", "Multiply out")})
    assert saved.status_code == 200, saved.text
    draft_seq = saved.json()["seq"]
    pushes, real_push = [], question_bank._push_branch
    monkeypatch.setattr(question_bank, "_push_branch", lambda branch, cwd: (pushes.append(branch), real_push(branch, cwd))[-1])

    added = client.post(f"/api/sittings/{sitting_id}/edits/add",
                        json={"seq": draft_seq, "sections": _text_edit(client, sitting_id, draft_seq, "Multiply out", "Work out")})

    assert added.status_code == 200, added.text
    assert pushes == [], "the edit and the mark go up with the merge"
    assert "Work out" in _git(["show", f"main:questions/{path}"], standin.origin)
    assert saved.json()["branch_name"] not in _git(["branch", "--list"], standin.origin), "deleted in the same push"
    assert _git(["show", f"main:{mark_path(path)}"], standin.origin).strip(), "the review mark is on main"


def _open(client, path, index=0, sitting_id=None):
    sitting_id = sitting_id or client.post("/api/sittings").json()["id"]
    seq = client.post(f"/api/sittings/{sitting_id}/preview",
                      json={"bank_name": "Stand-in bank", "relative_path": path, "index": index}).json()["seq"]
    return sitting_id, seq


def _text_edit(client, sitting_id, seq, old, new):
    sections = client.get(f"/api/sittings/{sitting_id}/records/{seq}/fields").json()["sections"]
    for section in sections:
        if section["label"] == "QUESTIONTEXT":
            section["body"] = section["body"].replace(old, new)
    return sections


def _expand_path(client):
    listed = {q["title"]: q for q in client.get("/api/banks/Stand-in bank/questions").json()["questions"]}
    return listed["Expand a square"]["path"]


# --- a conversation on the draft, while it is edited by hand (issue #63) ------------------------


def _sitting_state(sitting_id, state, branch):
    """A sitting as RunHost.list gives it, only the parts the check reads."""
    return {"id": sitting_id, "state": state, "conversation": {"question": {"branch_name": branch}}}


def test_a_hand_edit_waits_for_a_conversation_working_on_its_draft():
    from webapp.server.run_host import DRAFT_BUSY, DRAFT_HELD, hand_edit_refused
    working = [_sitting_state("planner", "working", "draft/q")]
    waiting = [_sitting_state("planner", "waiting_for_user", "draft/q")]
    assert hand_edit_refused(working, "draft/q") == DRAFT_BUSY
    assert hand_edit_refused(working, "draft/q", adding=True) == DRAFT_BUSY
    assert hand_edit_refused([_sitting_state("planner", "stopping", "draft/q")], "draft/q") == DRAFT_BUSY
    assert hand_edit_refused(waiting, "draft/q") == "", "waiting for you: the save is safe, the Planner hears of it"
    assert hand_edit_refused(waiting, "draft/q", adding=True) == DRAFT_HELD, "add from its review"
    # Not counted: an ended or never-started sitting, the editor's own, another draft, a save to a new branch.
    others = [_sitting_state("a", "finished", "draft/q"), _sitting_state("b", "created", "draft/q"),
              _sitting_state("editor", "working", "draft/q"), _sitting_state("c", "working", "draft/other")]
    assert hand_edit_refused(others, "draft/q", but="editor", adding=True) == ""
    assert hand_edit_refused(working, None, adding=True) == ""


def test_on_the_standin_the_editor_waits_for_the_conversation_on_its_draft(standin, monkeypatch):
    """Regression (issue #63): the editor's idle sitting never saw the conversation on the draft, so a
    save landed while the AI built or the Planner took its turn, and Add to bank went in behind its back."""
    from webapp.server.run_host import DRAFT_BUSY, DRAFT_HELD
    client = standin.client
    path = _expand_path(client)
    sitting_id, seq = _open(client, path)
    saved = client.post(f"/api/sittings/{sitting_id}/edits/save",
                        json={"seq": seq, "sections": _text_edit(client, sitting_id, seq, "Expand", "Multiply out")}).json()
    branch, draft_seq = saved["branch_name"], saved["seq"]
    before = _git(["rev-parse", branch], standin.origin)

    host = client.app.state.host
    real_list, on_draft = host.list, []
    monkeypatch.setattr(host, "list", lambda workspace_id: on_draft + real_list(workspace_id))
    at_work = lambda: client.get("/api/banks/Stand-in bank/drafts/at-work",
                                 params={"branch": branch, "but": sitting_id}).json()
    assert at_work() == {"sitting": None, "working": False}

    # The AI works on the draft: no save, no add, and the branch is untouched.
    on_draft.append(_sitting_state("planner", "working", branch))
    assert at_work() == {"sitting": "planner", "working": True}
    again = _text_edit(client, sitting_id, draft_seq, "Multiply out", "Work out")
    busy = client.post(f"/api/sittings/{sitting_id}/edits/save", json={"seq": draft_seq, "sections": again})
    assert busy.status_code == 409 and busy.json()["detail"] == DRAFT_BUSY
    assert _git(["rev-parse", branch], standin.origin) == before

    # It waits for you: the save goes on the draft; Add to bank still waits for its review.
    on_draft[0]["state"] = "waiting_for_user"
    assert at_work() == {"sitting": "planner", "working": False}
    resaved = client.post(f"/api/sittings/{sitting_id}/edits/save", json={"seq": draft_seq, "sections": again})
    assert resaved.status_code == 200, resaved.text
    new_seq = resaved.json()["seq"]
    sections = client.get(f"/api/sittings/{sitting_id}/records/{new_seq}/fields").json()["sections"]
    held = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": new_seq, "sections": sections})
    assert held.status_code == 409 and held.json()["detail"] == DRAFT_HELD
    assert "Work out" not in _git(["show", f"main:questions/{path}"], standin.origin)

    # The conversation over: Add to bank goes through.
    on_draft.clear()
    added = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": new_seq, "sections": sections})
    assert added.status_code == 200, added.text
    assert "Work out" in _git(["show", f"main:questions/{path}"], standin.origin)


def test_add_with_no_edit_never_merges_a_draft_stack_did_not_check(standin, monkeypatch):
    """Regression (the review of 2026-10-07): opened on the bank's version with no edit, "replace" put the
    draft's own, never-checked text into the bank, while STACK had only checked the bank's version."""
    client = standin.client
    path = _expand_path(client)
    sitting_id, seq = _open(client, path)
    saved = client.post(f"/api/sittings/{sitting_id}/edits/save",
                        json={"seq": seq, "sections": _text_edit(client, sitting_id, seq, "Expand", "BROKEN")}).json()
    monkeypatch.setattr(editor_store, "StackApiClient", lambda: SimpleNamespace(check_question=lambda xml: SimpleNamespace(
        connection_error=None, passed="BROKEN" not in xml, observations=[], messages=["broken"])))
    versions = client.get("/api/banks/Stand-in bank/versions", params={"path": path}).json()["versions"]
    _, seq_main = _open(client, path, next(v["index"] for v in versions if not v["draft"]), sitting_id)
    sections = client.get(f"/api/sittings/{sitting_id}/records/{seq_main}/fields").json()["sections"]
    refused = client.post(f"/api/sittings/{sitting_id}/edits/add", json={
        "seq": seq_main, "sections": sections, "choice": {"branch_name": saved["branch_name"], "replace": True}})
    assert refused.status_code == 409 and refused.json()["detail"]["moved"] and "different version" in refused.json()["detail"]["message"]
    assert "BROKEN" not in _git(["show", f"main:questions/{path}"], standin.origin)


def test_an_older_version_added_as_it_is_becomes_the_current_one_again(standin):
    """The walk round (2026-10-30): version 1 opened in the editor said "no change from the bank's
    version" and couldn't be put back. Added as it is, after saying yes to replacing the current one,
    it is the bank's version again."""
    client = standin.client
    path = _expand_path(client)
    sitting_id, seq = _open(client, path)
    saved = client.post(f"/api/sittings/{sitting_id}/edits/save",
                        json={"seq": seq, "sections": _text_edit(client, sitting_id, seq, "Expand", "Multiply out")}).json()
    client.post(f"/api/sittings/{sitting_id}/edits/add", json={
        "seq": saved["seq"], "sections": client.get(f"/api/sittings/{sitting_id}/records/{saved['seq']}/fields").json()["sections"]})
    assert "Multiply out" in _git(["show", f"main:questions/{path}"], standin.origin)
    versions = client.get("/api/banks/Stand-in bank/versions", params={"path": path}).json()["versions"]
    first = next(v for v in versions if v["number"] == 1)
    _, old_seq = _open(client, path, first["index"], sitting_id)
    sections = client.get(f"/api/sittings/{sitting_id}/records/{old_seq}/fields").json()["sections"]
    asked = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": old_seq, "sections": sections})
    assert asked.status_code == 409 and asked.json()["detail"]["options"] == [{"branch_name": None, "different_version": True}]
    restored = client.post(f"/api/sittings/{sitting_id}/edits/add", json={
        "seq": old_seq, "sections": sections, "choice": {"branch_name": None, "replace": True}})
    assert restored.status_code == 200, restored.text
    assert "Multiply out" not in _git(["show", f"main:questions/{path}"], standin.origin)
    versions = client.get("/api/banks/Stand-in bank/versions", params={"path": path}).json()["versions"]
    assert [(v["number"], v["latest"]) for v in versions] == [(3, True), (2, False), (1, False)]


def test_a_failed_merge_keeps_the_draft_and_it_can_be_reopened_and_saved(standin, tmp_path):
    """Regression (the review of 2026-10-07): a merge that fails leaves the edit committed on its branch, and the
    page must be told so; the branch's worktree is gone, so the draft is reopened from the bank, and saves again."""
    client = standin.client
    path = _expand_path(client)
    sitting_id, seq = _open(client, path)
    saved = client.post(f"/api/sittings/{sitting_id}/edits/save",
                        json={"seq": seq, "sections": _text_edit(client, sitting_id, seq, "Expand", "Multiply out")}).json()
    # Someone changes the same line on main meanwhile: the merge will conflict.
    other = tmp_path / "other"
    _git(["clone", "--quiet", standin.origin, str(other)], str(tmp_path))
    question = other / "questions" / path
    question.write_text(question.read_text(encoding="utf-8").replace("Expand", "Develop"), encoding="utf-8")
    _git(["-c", "user.email=a@b.c", "-c", "user.name=Other", "commit", "-qam", "Theirs"], str(other))
    _git(["push", "--quiet", "origin", "main"], str(other))

    draft_seq = saved["seq"]
    edit = _text_edit(client, sitting_id, draft_seq, "Multiply out", "Multiply out fully")
    failed = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": draft_seq, "sections": edit})
    assert failed.status_code == 422
    detail = failed.json()["detail"]
    assert detail["committed"] is True and "Your draft is still saved" in detail["message"]
    assert "git" not in detail["message"], "git's own words are kept apart, for the technical details"
    assert "Multiply out fully" in _git(["show", f"{saved['branch_name']}:questions/{path}"], standin.origin)

    versions = client.get("/api/banks/Stand-in bank/versions", params={"path": path}).json()["versions"]
    _, reopened = _open(client, path, next(v["index"] for v in versions if v["draft"]), sitting_id)
    again = client.post(f"/api/sittings/{sitting_id}/edits/save", json={
        "seq": reopened, "sections": _text_edit(client, sitting_id, reopened, "fully", "completely")})
    assert again.status_code == 200 and again.json()["saved"] is True, again.text


def _blank(client, name="Area of a circle"):
    """A blank question on a new sitting, as Write it myself opens one: (sitting, seq, its sections)."""
    sitting = client.post("/api/sittings").json()["id"]
    made = client.post(f"/api/sittings/{sitting}/blank", json={"bank_name": "Stand-in bank", "category": "geometry",
                                                               "name": name})
    assert made.status_code == 200, made.text
    seq = made.json()["seq"]
    return sitting, seq, client.get(f"/api/sittings/{sitting}/records/{seq}/fields").json()["sections"]


def test_a_blank_form_builds_before_anything_is_typed(standin):
    """The walk of 2026-10-30: the blank form opened red, its model answer and node 1 empty, so it didn't build."""
    client = standin.client
    sitting, seq, sections = _blank(client)
    bodies = {s["label"]: s["body"] for s in sections}
    assert "TANS: ta1" in bodies["INPUT ans1"] and "TANS: ta1" in bodies["PRT prt1"]
    built = client.post(f"/api/sittings/{sitting}/edits/build", json={"seq": seq, "sections": sections})
    assert built.status_code == 200, built.text
    assert built.json()["status"]["kind"] != "error"


def test_add_to_bank_refuses_a_question_with_no_text_and_changes_nothing(standin):
    """The walk of 2026-10-30 put an untouched blank question in the bank: it built, and STACK passed it."""
    client = standin.client
    sitting, seq, sections = _blank(client)
    refused = client.post(f"/api/sittings/{sitting}/edits/add", json={"seq": seq, "sections": sections})
    assert refused.status_code == 422
    assert refused.json()["detail"] == "A question needs its text before it goes in your bank. Nothing was changed."
    assert "geometry/area_circle" not in _git(["ls-tree", "-r", "--name-only", "main"], standin.origin)

    for section in sections:
        if section["label"] == "QUESTIONTEXT":
            section["body"] = section["body"].replace("<p></p>", "<p>A circle has radius 2. What is its area?</p>")
    added = client.post(f"/api/sittings/{sitting}/edits/add", json={"seq": seq, "sections": sections})
    assert added.status_code == 200, added.text
    assert "geometry/area_circle/area_circle.xml" in _git(["ls-tree", "-r", "--name-only", "main"], standin.origin)


@pytest.mark.parametrize("text, has_text", [
    ("<p></p>\n<p>[[input:ans1]] [[validation:ans1]]</p>\n<p>[[feedback:prt1]]</p>", False),
    ("<p>&nbsp;</p><p>[[input:ans1]]</p>", False),
    ("<p>What is {@a@}+1?</p><p>[[input:ans1]]</p>", True),
    ("[[lang code='en']]<p>Find it.</p>[[/lang]][[input:ans1]]", True),
    ('<p><img src="@@PLUGINFILE@@/graph.png"></p>[[input:ans1]]', True),
], ids=["blank-form", "only-a-space", "words", "lang-block", "a-picture"])
def test_what_counts_as_a_questions_text(text, has_text):
    from agents.new_question import has_question_text
    xml = (f'<quiz><question type="category"><category><text>$course$/top/x</text></category></question>'
           f'<question type="stack"><name><text>Q</text></name><questiontext format="html">'
           f'<text><![CDATA[{text}]]></text></questiontext></question></quiz>')
    assert has_question_text(xml) is has_text
    assert has_question_text("not xml at all") is False


def test_a_change_the_forms_cannot_make_is_refused_in_words(tmp_path):
    """Regression (the review of 2026-10-07): these were 500s."""
    client = _client(tmp_path)
    out_of_range = client.post("/api/forms/prt", json={"name": "prt1", "body": THREE_NODES,
                                                       "change": {"kind": "delete_node", "index": 9}})
    assert out_of_range.status_code == 422
    empty = client.post("/api/forms/prt", json={"name": "prt1", "body": THREE_NODES,
                                                "change": {"kind": "node", "index": 0, "attr": "truescore", "value": None}})
    assert empty.status_code == 200


def test_the_standin_github_refuses_any_bank_but_its_own(tmp_path):
    from webapp.server.standin import StandinGitHub
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # this project: its origin is a real repo
    with pytest.raises(RuntimeError, match="of the banks on this computer only"):
        StandinGitHub(str(tmp_path)).answer(["pr", "list", "--json", "url"], repo, question_bank._run)


def test_a_tree_with_no_model_answer_yet_shows_as_a_form_and_still_does_not_build():
    # 2026-10-07, the blank question: Moodle's form shows an empty TAns to fill in; the
    # form refused it, so a new question's tree could only be edited as text.
    from agents.prt_form import prt_form
    from agents.prt_qtest_format import parse_prt_spec
    form = prt_form("prt1", "NODE 0:\nSANS: ans1\nTANS:")
    assert form["nodes"][0]["tans"] == ""
    filled = prt_form("prt1", form["body"], {"kind": "node", "index": 0, "attr": "tans", "value": "2*x"})
    assert "TANS: 2*x" in filled["body"]
    with pytest.raises(ValueError, match="missing TANS"):
        parse_prt_spec("prt1", "NODE 0:\nSANS: ans1\nTANS:")


def test_a_standin_keeps_its_banks_in_the_folder_its_caller_gives(tmp_path):
    """The walk round (2026-10-30): the browser test deleted every stack-standin-* folder that appeared during
    its run, other runs' live banks too; now it gives its own folder and deletes only that."""
    from webapp.server.standin import stand_in_folder
    given = tmp_path / "mine"
    assert stand_in_folder(str(given)) == str(given) and given.is_dir()
    (given / "bank").mkdir()
    with pytest.raises(SystemExit, match="not empty"):
        stand_in_folder(str(given))
    made = stand_in_folder()
    try:
        assert os.path.basename(made).startswith("stack-standin-") and os.listdir(made) == []
    finally:
        os.rmdir(made)


# --- Beside the fields: tags, ID number, description... and a copy (2026-12-29) ---------------------------


def test_tags_id_number_and_variants_are_changed_by_hand_and_nothing_else_is(standin):
    """They were shown "as the file has it": for a tag, a teacher went to Moodle."""
    client = standin.client if hasattr(standin, "client") else standin
    sitting, seq, sections = _blank(client)
    body = {s["label"]: s["body"] for s in sections}
    assert body["TAGS"] == body["IDNUMBER"] == body["DEPLOYED"] == ""
    body.update(QUESTIONTEXT="<p>Two?</p><p>[[input:ans1]] [[validation:ans1]]</p><p>[[feedback:prt1]]</p>", QUESTIONVARIABLES="ta1: 2;",
                TAGS="algebra, first year & more, algebra", IDNUMBER="alg-1", DESCRIPTION="Tests 1 < 2.", DEPLOYED="3, 14")
    built = client.post(f"/api/sittings/{sitting}/edits/build", json={"seq": seq, "sections": [{"label": k, "body": v} for k, v in body.items()]})
    assert built.status_code == 200, built.text
    from agents.question_details import details_of, with_details
    xml = built.json()["xml"]
    now = details_of(xml)
    assert now["TAGS"] == "algebra, first year & more" and now["IDNUMBER"] == "alg-1" and now["DEPLOYED"] == "3 14"
    assert now["DESCRIPTION"] == "Tests 1 < 2."
    assert with_details(xml, now) == xml, "left as they are, the file is the same byte for byte"
    assert details_of(with_details(xml, {"TAGS": "", "DEPLOYED": ""}))["TAGS"] == ""
    assert details_of(with_details(xml, {"DEPLOYED": "2, 5 - 8"}))["DEPLOYED"] == "2 5 6 7 8", "a range, as people write one"
    pictured = xml.replace("<questiondescription format=\"html\">", "<questiondescription format=\"markdown\">").replace(
        "</questiondescription>", '<file name="graph.png" encoding="base64">AAAA</file></questiondescription>')
    changed = with_details(pictured, {"DESCRIPTION": "Tests it."})
    assert pictured != xml and details_of(changed)["DESCRIPTION"] == "Tests it."
    assert 'name="graph.png"' in changed and '<questiondescription format="markdown">' in changed, "its words alone change"
    body["DEPLOYED"] = "3 x"
    refused = client.post(f"/api/sittings/{sitting}/edits/build", json={"seq": seq, "sections": [{"label": k, "body": v} for k, v in body.items()]})
    assert refused.status_code == 422 and "whole numbers" in refused.text


def test_a_copy_starts_as_the_question_it_copies_with_its_own_name_and_no_id_number(standin):
    client = standin.client if hasattr(standin, "client") else standin
    path = client.get("/api/banks/Stand-in bank/questions").json()["questions"][0]["path"]
    sitting = client.post("/api/sittings").json()["id"]
    made = client.post(f"/api/sittings/{sitting}/blank", json={"bank_name": "Stand-in bank", "category": "geometry", "name": "Another one", "copy_path": path})
    assert made.status_code == 200, made.text
    seq = made.json()["seq"]
    fields = client.get(f"/api/sittings/{sitting}/records/{seq}/fields").json()
    assert fields["settings"]["name"] == "Another one" and fields["settings"]["idnumber"] == "" and "geometry/" in made.json()["relative_path"]
    assert any(s["label"].startswith("PRT ") for s in fields["sections"])
    saved = client.post(f"/api/sittings/{sitting}/edits/save", json={"seq": seq, "sections": fields["sections"]})
    assert saved.status_code == 200 and saved.json()["saved"], saved.text  # as it is: a copy is worth saving before it is changed
    path = "algebra/sum_of_two_integers/sum_of_two_integers.xml"
    commits = [v["commit"] for v in client.get("/api/banks/Stand-in bank/versions", params={"path": path}).json()["versions"]]
    copies = [client.post(f"/api/sittings/{sitting}/blank", json={"bank_name": "Stand-in bank", "name": "Old", "copy_path": path, "copy_commit": commit}).json()["seq"]
              for commit in (commits[0], commits[-1])]
    now, first = (client.get(f"/api/sittings/{sitting}/records/{n}/fields").json()["sections"] for n in copies)
    assert now != first, "a copy of the version on screen"
    gone = client.post(f"/api/sittings/{sitting}/blank", json={"bank_name": "Stand-in bank", "name": "X", "copy_path": "nowhere/x.xml"})
    assert gone.status_code == 422


def test_add_to_bank_does_not_check_again_what_was_just_checked(standin, monkeypatch):
    """Michele, 2026-12-31: the page already said STACK had accepted the question, and Add to bank checked it once more.
    The check now runs while the question is read (edits/ready), and Add to bank uses it; a changed question is checked."""
    from agents import checked_already
    checked_already.forget()
    real, checks = editor_store.StackApiClient, []

    def counting():
        return SimpleNamespace(check_question=lambda xml: checks.append(xml) or real().check_question(xml))
    monkeypatch.setattr(editor_store, "StackApiClient", counting)
    client = standin.client
    path = _expand_path(client)
    sitting_id, seq = _open(client, path)
    ready = client.post(f"/api/sittings/{sitting_id}/edits/ready",
                        json={"seq": seq, "sections": _text_edit(client, sitting_id, seq, "Expand", "Multiply out")})
    told = ready.json()
    right, tests = told.pop("tests")
    assert told == {"passed": True, "unreachable": False, "messages": [], "failing_tests": []} and right == tests
    assert len(checks) == 1
    assert "Multiply out" not in _git(["show", f"main:questions/{path}"], standin.origin), "nothing is written by it"

    changed = _text_edit(client, sitting_id, seq, "Expand", "Work out")
    assert client.post(f"/api/sittings/{sitting_id}/edits/ready", json={"seq": seq, "sections": changed}).json()["passed"]
    assert len(checks) == 2, "another text is another question"
    added = client.post(f"/api/sittings/{sitting_id}/edits/add", json={"seq": seq, "sections": changed})
    assert added.status_code == 200, added.text
    assert len(checks) == 2, "Add to bank found the check done"
    assert "Work out" in _git(["show", f"main:questions/{path}"], standin.origin)
