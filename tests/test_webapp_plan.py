"""
The plan editor (issue #6 part B, 2026-10-13): a question's plan read and
saved by hand (webapp/server/plan_routes.py), its sections
(agents/question_plan.py), the plan_saved record the page follows
(agents/display_projection.py), and the screen it reports
(agents/app_service.py). On the stand-in server: real git banks with a
local origin, a stand-in GitHub, no model, no network.
"""
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from agents import editor_store, question_bank, question_banks
from agents.app_service import screen_note, screen_seen
from agents.display_projection import project_record
from agents.definitions import agent_prompt
from agents.progress_log import emit
from agents.question_plan import is_placeholder_plan, new_plan_file, plan_from_sections, plan_sections
from tests.test_webapp_server import all_api_routes
from webapp.server import foundations, scripted_sitting
from webapp.server.conversations import add_sitting
from webapp.server.plan_routes import plan_token
from webapp.server.standin import AREA_PLAN, DERIVATIVE_PLAN, create_standin_app

ON_THIS_MACHINE = ("127.0.0.1", 50000)
NATIVE, GITSYNC = "Stand-in bank", "Stand-in gitsync bank"
DERIVATIVE = "calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial.xml"
DERIVATIVE_PLAN_FILE = "questions/calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial_description.md"
EXPAND = "algebra/expand_a_square/expand_a_square.xml"
AREA = "Geometry/area_of_a_square.xml"


def _git(args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", check=True).stdout


@pytest.fixture
def standin(tmp_path, monkeypatch):
    """The stand-in server, with the globals it changes put back after the test."""
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    monkeypatch.setattr(question_banks, "_config_path", question_banks._config_path)
    monkeypatch.setenv("QUESTION_BANK_ROOT", str(tmp_path / "unused"))
    folder = tmp_path / "standin"
    folder.mkdir()
    client = TestClient(create_standin_app(str(folder)), client=ON_THIS_MACHINE)
    return SimpleNamespace(client=client, app=client.app, native=str(folder / "native" / "bank"),
                           gitsync=str(folder / "gitsync" / "bank"))


def _get(client, bank, path, branch=None):
    params = {"path": path, **({"branch": branch} if branch else {})}
    response = client.get(f"/api/banks/{bank}/plan", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def _edited(view, label, change):
    """The view's sections with the one under `label` changed by `change(body)`."""
    return [{"head": s["head"], "body": change(s["body"]) if s["label"] == label else s["body"]} for s in view["sections"]]


def _put(client, bank, path, branch, base, sections, conversation_id=None):
    return client.put(f"/api/banks/{bank}/plan", json={"path": path, "branch": branch, "base": base,
                                                        "sections": sections, "conversation_id": conversation_id})


# --- the routes ------------------------------------------------------------------------------


def test_the_plan_routes_ask_the_one_permission_check(standin):
    routes = [r for r in all_api_routes(standin.app) if r.path == "/api/banks/{bank_name}/plan"]
    checks = {next(iter(r.methods)): [d.call.permission_check for d in r.dependant.dependencies
                                      if hasattr(d.call, "permission_check")] for r in routes}
    assert checks == {"GET": [("bank.read", "bank")], "PUT": [("bank.write", "bank")]}


def test_a_check_that_says_no_refuses_the_plan(standin, monkeypatch):
    monkeypatch.setattr(foundations, "may", lambda directory, account, action, thing: False)
    assert standin.client.get(f"/api/banks/{NATIVE}/plan", params={"path": DERIVATIVE}).status_code == 403
    assert _put(standin.client, NATIVE, DERIVATIVE, None, "", []).status_code == 403


def test_get_reads_the_plan_in_the_bank_as_sections(standin):
    view = _get(standin.client, NATIVE, DERIVATIVE)
    assert view["branch"] is None and view["drafts"] == []
    assert view["plan"].strip() == DERIVATIVE_PLAN.strip()
    assert [s["label"] for s in view["sections"]][:4] == ["What it's for", "How it's built", "What changes", "How it's marked"]
    assert view["sections"][0]["head"] == "GOAL (non-negotiable): "
    assert view["base"] == plan_token(DERIVATIVE_PLAN)


def test_no_plan_file_is_no_plan(standin):
    view = _get(standin.client, NATIVE, EXPAND)
    assert (view["plan"], view["sections"], view["branch"]) == ("", [], None)


def test_an_unknown_question_or_draft_is_404(standin):
    client = standin.client
    assert client.get(f"/api/banks/{NATIVE}/plan", params={"path": "no/such.xml"}).status_code == 404
    assert client.get(f"/api/banks/{NATIVE}/plan", params={"path": DERIVATIVE, "branch": "no-such-draft"}).status_code == 404


def test_saving_the_bank_s_plan_makes_a_draft_and_leaves_main_alone(standin):
    client = standin.client
    view = _get(client, NATIVE, DERIVATIVE)
    saved = _put(client, NATIVE, DERIVATIVE, None, view["base"],
                 _edited(view, "What changes", lambda b: b.replace("2 to 5", "2 to 9")))
    assert saved.status_code == 200, saved.text
    body = saved.json()
    branch = body["branch"]
    assert branch and "2 to 9" in body["plan"] and body["planner_sees"] is False
    # The file is on the draft's branch, pushed; main still has the old plan.
    _git(["fetch", "origin"], standin.native)
    assert "2 to 9" in _git(["show", f"origin/{branch}:{DERIVATIVE_PLAN_FILE}"], standin.native)
    assert "2 to 5" in _git(["show", f"origin/main:{DERIVATIVE_PLAN_FILE}"], standin.native)
    # The question's one draft is where the plan opens now, branch named or not.
    again = _get(client, NATIVE, DERIVATIVE)
    assert again["branch"] == branch and again["drafts"] == [branch]
    assert again["base"] == body["base"] and "2 to 9" in again["plan"]
    assert _get(client, NATIVE, DERIVATIVE, branch)["plan"] == again["plan"]


def test_a_save_on_the_draft_commits_there_and_a_stale_base_is_refused_with_the_plan_as_it_is(standin):
    client = standin.client
    first = _get(client, NATIVE, DERIVATIVE)
    made = _put(client, NATIVE, DERIVATIVE, None, first["base"],
                _edited(first, "What changes", lambda b: b + " Planner's change.")).json()
    branch = made["branch"]
    # A save from a page that read the plan before that one: refused, with the plan as it is now.
    stale = _put(client, NATIVE, DERIVATIVE, branch, first["base"],
                 _edited(first, "How it's marked", lambda b: b + " Mine."))
    assert stale.status_code == 409
    conflict = stale.json()
    assert conflict["detail"] == "The plan changed while you were editing it."
    assert conflict["current"]["base"] == made["base"] and conflict["current"]["branch"] == branch
    assert "Planner's change." in conflict["current"]["plan"]
    assert [s["label"] for s in conflict["current"]["sections"]] == [s["label"] for s in made["sections"]]
    # Keep mine: the same sections again, over the new base.
    kept = _put(client, NATIVE, DERIVATIVE, branch, conflict["current"]["base"],
                _edited(first, "How it's marked", lambda b: b + " Mine."))
    assert kept.status_code == 200 and kept.json()["branch"] == branch
    _git(["fetch", "origin"], standin.native)
    on_branch = _git(["show", f"origin/{branch}:{DERIVATIVE_PLAN_FILE}"], standin.native)
    assert "Mine." in on_branch and "Planner's change." not in on_branch
    # One draft still: the saves went to it, never to a second branch.
    assert _get(client, NATIVE, DERIVATIVE)["drafts"] == [branch]


def test_an_empty_plan_is_not_saved(standin):
    view = _get(standin.client, NATIVE, DERIVATIVE)
    blank = [{"head": "", "body": "  "}]
    assert _put(standin.client, NATIVE, DERIVATIVE, None, view["base"], blank).status_code == 422


def test_on_a_gitsync_bank_the_plan_sits_beside_the_xml_under_top(standin):
    client = standin.client
    view = _get(client, GITSYNC, AREA)
    assert view["plan"].strip() == AREA_PLAN.strip()
    saved = _put(client, GITSYNC, AREA, None, view["base"],
                 _edited(view, "What changes", lambda b: "The side from 3 to 9.")).json()
    _git(["fetch", "origin"], standin.gitsync)
    assert "3 to 9" in _git(["show", f"origin/{saved['branch']}:top/Geometry/area_of_a_square.plan.md"], standin.gitsync)
    assert "questions" not in _git(["ls-tree", "-r", "--name-only", f"origin/{saved['branch']}"], standin.gitsync)


def test_a_push_to_the_draft_from_elsewhere_is_never_overwritten(standin, tmp_path):
    """
    Second review of 2026-10-13: a fetch moves only origin/<draft>, and the plan used to be read
    from the local branch first, so after a push from elsewhere a save checked its base against
    the stale local copy, passed, pulled, and wrote over the push.
    """
    client = standin.client
    first = _get(client, NATIVE, DERIVATIVE)
    made = _put(client, NATIVE, DERIVATIVE, None, first["base"],
                _edited(first, "What changes", lambda b: b + " Mine, first.")).json()
    branch = made["branch"]
    # A collaborator pushes a change to the draft's plan from their own clone.
    elsewhere = str(tmp_path / "elsewhere")
    origin = _git(["remote", "get-url", "origin"], standin.native).strip()
    subprocess.run(["git", "clone", "-q", "-b", branch, origin, elsewhere], check=True, capture_output=True)
    plan_file = f"{elsewhere}/{DERIVATIVE_PLAN_FILE}"
    with open(plan_file, encoding="utf-8") as f:
        theirs = f.read() + "\nTheir change, pushed from elsewhere.\n"
    with open(plan_file, "w", encoding="utf-8", newline="") as f:
        f.write(theirs)
    _git(["-c", "user.name=Colleague", "-c", "user.email=c@example.com", "commit", "-q", "-am", "Their edit"], elsewhere)
    _git(["push", "-q", "origin", branch], elsewhere)

    # The page still holds the plan as it was before their push: its save is refused.
    stale = _put(client, NATIVE, DERIVATIVE, branch, made["base"],
                 _edited(made, "How it's marked", lambda b: b + " Mine, second."))
    assert stale.status_code == 409, stale.text
    assert "Their change, pushed from elsewhere." in stale.json()["current"]["plan"]
    assert "Their change, pushed from elsewhere." in _get(client, NATIVE, DERIVATIVE, branch)["plan"]
    _git(["fetch", "-q", "origin"], standin.native)
    assert "Their change" in _git(["show", f"origin/{branch}:{DERIVATIVE_PLAN_FILE}"], standin.native)


def test_with_several_drafts_a_save_of_the_bank_s_plan_asks_which_draft(standin):
    """
    Second review of 2026-10-13: with two drafts the page shows the bank's plan, and every save
    was refused as "has a draft now" with the first draft's plan; Keep mine then wrote over it.
    """
    from agents.human_edit import SaveTarget, open_session_for_save

    client = standin.client
    view = _get(client, NATIVE, DERIVATIVE)
    first = _put(client, NATIVE, DERIVATIVE, None, view["base"], _edited(view, "What changes", lambda b: b + " A.")).json()
    main_xml = question_bank.read_question_file_at_commit("origin/main", DERIVATIVE, bank_root=standin.native)
    other = open_session_for_save(SaveTarget(branch_name=None, current_xml=main_xml), DERIVATIVE, bank_root=standin.native)
    question_bank.commit_plan(other, DERIVATIVE, view["plan"] + "\nB.", "A second draft")
    for browser in standin.app.state.browsers.values():
        browser.forget_open_sessions(NATIVE)

    shown = _get(client, NATIVE, DERIVATIVE)
    assert shown["branch"] is None and sorted(shown["drafts"]) == sorted([first["branch"], other.branch_name])
    refused = _put(client, NATIVE, DERIVATIVE, None, shown["base"], _edited(shown, "What changes", lambda b: b + " C."))
    assert refused.status_code == 409
    assert refused.json() == {"detail": "This question has several drafts: open the plan of the one you mean."}
    assert " C." not in _get(client, NATIVE, DERIVATIVE, first["branch"])["plan"]
    assert " C." not in _get(client, NATIVE, DERIVATIVE, other.branch_name)["plan"]


def test_a_save_that_changes_only_whitespace_commits_nothing(standin):
    """Second review of 2026-10-13: on main it made a draft branch with no commit, which the page then couldn't open."""
    client = standin.client
    view = _get(client, NATIVE, DERIVATIVE)
    heads_before = _git(["ls-remote", "--heads", "origin"], standin.native)
    last = view["sections"][-1]["label"]
    same = _put(client, NATIVE, DERIVATIVE, None, view["base"], _edited(view, last, lambda b: b + "  \n\n"))
    assert same.status_code == 200, same.text
    body = same.json()
    assert body["message"] == "Nothing changed." and body["branch"] is None and body["base"] == view["base"]
    assert _git(["ls-remote", "--heads", "origin"], standin.native) == heads_before
    assert _get(client, NATIVE, DERIVATIVE)["drafts"] == []


# --- the tab's chat hears of a hand save ---------------------------------------------------------


def _sitting_on(standin, branch, path, hold=None):
    """A live sitting whose question is `path` on `branch`: the Planner's preview record, then waiting (or working until `hold`)."""
    def pipeline():
        emit("planner", "question_preview", "The draft", relative_path=path, branch_name=branch,
             bank_name=NATIVE, console=False)
        if hold is not None:
            hold.wait(10)
        input("You: ")

    host = standin.app.state.host
    sitting_id = host.create(foundations.LOCAL_ACCOUNT_ID, foundations.local_workspace().id, pipeline=pipeline)
    return host, sitting_id


def _until(condition, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_a_hand_save_shows_on_the_chat_sitting_on_that_draft(standin):
    client = standin.client
    view = _get(client, NATIVE, DERIVATIVE)
    branch = _put(client, NATIVE, DERIVATIVE, None, view["base"], _edited(view, "What changes", lambda b: b + " a")).json()["branch"]
    conversation_id = client.post("/api/conversations").json()["id"]
    host, sitting_id = _sitting_on(standin, branch, DERIVATIVE)
    add_sitting(standin.app.state, standin.app.state.conversations.find(conversation_id), sitting_id)
    host.start(sitting_id)
    assert _until(lambda: host.state(sitting_id)["state"] == "waiting_for_user")

    now = _get(client, NATIVE, DERIVATIVE)
    saved = _put(client, NATIVE, DERIVATIVE, branch, now["base"], _edited(now, "What changes", lambda b: b + " b"),
                 conversation_id=conversation_id).json()
    assert saved["planner_sees"] is True
    (record,) = [r for r in host.sitting(sitting_id).run.records() if r.get("event") == "plan_saved"]
    assert record["agent"] == "user" and record["locked"] is False
    assert (record["bank_name"], record["relative_path"], record["branch_name"]) == (NATIVE, DERIVATIVE, branch)
    assert record["plan"] == saved["plan"]
    # As the browser gets it: one quiet line, the plan and its sections kept.
    shown = project_record(record)
    assert (shown["show"], shown["text"]) == ("status", "You saved the plan.")
    assert shown["details"]["plan"] == saved["plan"] and shown["details"]["sections"] == saved["sections"]
    host.command(sitting_id, "stop", {}, "end")


def test_a_hand_save_reaches_a_batchs_planner_of_another_conversation(standin):
    """The Coordinator reads the plan from there: it told the Planner to keep the hint the person had just replaced."""
    client = standin.client
    view = _get(client, NATIVE, DERIVATIVE)
    branch = _put(client, NATIVE, DERIVATIVE, None, view["base"], _edited(view, "What changes", lambda b: b + " a")).json()["branch"]
    host, sitting_id = _sitting_on(standin, branch, DERIVATIVE)
    host.start(sitting_id)
    assert _until(lambda: host.state(sitting_id)["state"] == "waiting_for_user")
    now = _get(client, NATIVE, DERIVATIVE)
    saved = _put(client, NATIVE, DERIVATIVE, branch, now["base"], _edited(now, "What changes", lambda b: b + " b")).json()
    assert saved["planner_sees"] is False, "it isn't the chat beside the page"
    (record,) = [r for r in host.sitting(sitting_id).run.records() if r.get("event") == "plan_saved"]
    assert record["plan"] == saved["plan"]
    host.command(sitting_id, "stop", {}, "end")


def test_a_save_while_an_agent_works_on_the_draft_is_refused(standin):
    client = standin.client
    view = _get(client, NATIVE, DERIVATIVE)
    branch = _put(client, NATIVE, DERIVATIVE, None, view["base"], _edited(view, "What changes", lambda b: b + " a")).json()["branch"]
    hold = threading.Event()
    host, sitting_id = _sitting_on(standin, branch, DERIVATIVE, hold=hold)
    host.start(sitting_id)
    try:
        assert _until(lambda: host.state(sitting_id)["conversation"]["question"].get("branch_name") == branch)
        now = _get(client, NATIVE, DERIVATIVE)
        busy = _put(client, NATIVE, DERIVATIVE, branch, now["base"], _edited(now, "What changes", lambda b: b + " b"))
        assert busy.status_code == 409 and "working on this draft" in busy.json()["detail"]
    finally:
        hold.set()
        host.command(sitting_id, "stop", {}, "end")


# --- the scripted Planner saves its first draft (the stand-in) --------------------------------------


def test_the_scripted_planner_saves_its_draft_with_save_plan_draft():
    (draft,) = [r for r in scripted_sitting.scripted_records("main") if r["user_message_preview"] == "the person's description"]
    assert draft["response"]["tool_calls_detail"] == [{"name": "save_plan_draft", "input": {"plan": scripted_sitting.PLAN}}]
    backends = scripted_sitting.scripted_backends("auto")
    assert isinstance(backends["planner"], scripted_sitting.ScriptedPlanner)


# --- sections: the split and the join ----------------------------------------------------------------


def _template_plan() -> str:
    """The plan format the Planner's own prompt teaches it (definitions/agents/planner.md), as one real plan text."""
    prompt = agent_prompt("planner")
    start = prompt.index("GOAL (non-negotiable):")
    end = prompt.index("ADDITIONAL LANGUAGES (optional):", start)
    return prompt[start:prompt.index("\n", end)]


@pytest.mark.parametrize("plan", [
    scripted_sitting.PLAN, scripted_sitting.REVISED_PLAN, scripted_sitting.DESCRIPTION_MAIN,
    scripted_sitting.DESCRIPTION_CHANGES, DERIVATIVE_PLAN, AREA_PLAN, "A first line before any heading.\n\nGOAL: x\n",
    "Only prose, no headings at all.",
])
def test_sections_give_the_very_same_text_back(plan):
    assert plan_from_sections(plan_sections(plan)) == plan


def test_the_planner_s_own_format_splits_into_its_sections():
    sections = plan_sections(_template_plan())
    assert [s["label"] for s in sections] == [
        "What it's for", "How it's built", "What changes", "How it's marked", "What they're told",
        "Answers we'll test", "Reference sheets", "Other languages"]
    assert sections[1]["body"].startswith("<single part, or the numbered parts") and "\nthey relate>" in sections[1]["body"]
    assert plan_from_sections(sections) == _template_plan()


def test_text_before_the_first_heading_and_unknown_headings():
    sections = plan_sections("Intro line\nCUSTOM PART: something\nmore")
    assert [(s["head"], s["label"], s["body"]) for s in sections] == [
        ("", "The plan", "Intro line"), ("CUSTOM PART: ", "Custom part", "something\nmore")]


def test_the_placeholder_is_no_plan():
    for path in ("algebra/x/x.xml", "Geometry/flat.xml"):
        assert is_placeholder_plan(new_plan_file(path))
        assert plan_sections(new_plan_file(path)) == []
    assert is_placeholder_plan("") and is_placeholder_plan("  \n")
    assert not is_placeholder_plan(scripted_sitting.PLAN)
    assert not is_placeholder_plan(new_plan_file("a.xml") + "\nGOAL: something real")


# --- the projection and the screen ------------------------------------------------------------------


def test_the_planner_s_plan_saved_passes_through_without_server_folders():
    shown = project_record({"agent": "planner", "event": "plan_saved", "message": "The Planner saved the plan.",
                            "plan": scripted_sitting.PLAN, "bank_name": NATIVE, "relative_path": DERIVATIVE,
                            "branch_name": "b", "locked": True, "bank_root": "C:/server", "worktree_path": "C:/w"})
    assert (shown["show"], shown["text"]) == ("status", "The Planner saved the plan.")
    details = shown["details"]
    assert {k: details[k] for k in ("bank_name", "relative_path", "branch_name", "locked", "plan")} == {
        "bank_name": NATIVE, "relative_path": DERIVATIVE, "branch_name": "b", "locked": True, "plan": scripted_sitting.PLAN}
    assert "bank_root" not in details and "worktree_path" not in details
    assert [s["label"] for s in details["sections"]][0] == "What it's for"


def test_the_finalize_plan_card_gets_its_sections_from_the_server():
    shown = project_record({"agent": "planner", "event": "tool_call", "message": "finalize_plan(...)",
                            "tool_name": "finalize_plan", "tool_input": {"plan": scripted_sitting.PLAN}})
    assert shown["details"]["plan_sections"] == plan_sections(scripted_sitting.PLAN)


def test_the_plan_page_on_the_screen():
    screen = {"page": "plan", "bank_name": NATIVE, "relative_path": DERIVATIVE, "title": "Derivative"}
    assert screen_note(screen) == (
        f"[Interface note: the user is on the plan of question '{DERIVATIVE}' in bank '{NATIVE}'; "
        "\"this question\"/\"this issue\" means that. Not a request to start work.]")
    assert "(unsaved changes)" in screen_note({**screen, "unsaved": True})
    assert screen_seen(screen) == "Derivative, its plan"
    assert screen_seen({**screen, "unsaved": True}) == "Derivative, its plan, not saved"


def test_the_conversation_takes_the_plan_page_as_a_screen(standin):
    conversation_id = standin.client.post("/api/conversations").json()["id"]
    response = standin.client.put(f"/api/conversations/{conversation_id}/screen",
                                  json={"page": "plan", "bank_name": NATIVE, "relative_path": DERIVATIVE, "title": "D"})
    assert response.status_code == 200 and response.json()["sees"] == "D, its plan"


def test_with_no_description_in_the_bank_the_one_this_computer_holds_is_shown_and_saved_as_a_draft(standin, monkeypatch):
    """2026-11-29: the descriptions written for the person's own questions (tools/own_banks_by_hand.py) are kept on
    this computer; the question page and the plan page show them, saying so, and a save puts one in the bank."""
    from webapp.server import plan_routes
    asked = []
    monkeypatch.setattr(plan_routes, "description_here",
                        lambda bank, path: asked.append((bank, path)) or ("GOAL: Expand a square.\nDESCRIPTION: The student expands.",
                                                                          "Written from the question by Claude Opus on 2026-11-29, on this computer only."))
    view = _get(standin.client, NATIVE, EXPAND)
    assert view["plan"].startswith("GOAL: Expand a square.") and view["here"].startswith("Written from the question")
    assert view["base"] == plan_token(""), "the file's own token: the bank has no description yet"
    assert asked == [(NATIVE, EXPAND)]
    saved = _put(standin.client, NATIVE, EXPAND, None, view["base"], view["sections"])
    assert saved.status_code == 200, saved.text and saved.json()["branch"]
    # A description in the bank's file wins, and says nothing about this computer.
    asked.clear()
    assert _get(standin.client, NATIVE, DERIVATIVE)["here"] == "" and asked == []


def test_the_question_page_asks_for_the_bank_s_description_even_with_a_draft_open(standin):
    client = standin.client
    view = _get(client, NATIVE, DERIVATIVE)
    branch = _put(client, NATIVE, DERIVATIVE, None, view["base"],
                  _edited(view, "What changes", lambda b: b.replace("2 to 5", "2 to 9"))).json()["branch"]
    assert "2 to 9" in _get(client, NATIVE, DERIVATIVE)["plan"], "the plan page opens the one draft"
    bank = client.get(f"/api/banks/{NATIVE}/plan", params={"path": DERIVATIVE, "of_bank": "true"}).json()
    assert bank["branch"] is None and "2 to 5" in bank["plan"] and bank["drafts"] == [branch]


def test_a_question_s_page_path_finds_its_description_kept_here(monkeypatch):
    from agents import plan_library
    from agents.plan_library import PlanEntry
    entry = PlanEntry(id="bank:My bank/algebra/expand_a_square", title="Expand", kind="bank",
                      plan="GOAL: Expand a square.")
    monkeypatch.setattr(plan_library, "private_library", lambda: {entry.id: entry})
    monkeypatch.setattr(plan_library, "read_private_written", lambda: {entry.id: {
        "description": "GOAL: Expand a square.", "by": "Claude Opus", "date": "2026-11-29"}})
    text, here = plan_library.description_here("My bank", "algebra/expand_a_square/expand_a_square.xml")
    assert text == "GOAL: Expand a square." and here == "Written from the question by Claude Opus on 2026-11-29, on this computer only."
    monkeypatch.setattr(plan_library, "read_private_written", lambda: {})
    assert plan_library.description_here("My bank", "algebra/expand_a_square/expand_a_square.xml")[1].startswith("The plan agreed")
    assert plan_library.description_here("My bank", "other/q/q.xml") == ("", "")
