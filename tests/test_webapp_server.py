"""
webapp/server/: the web app's API (plan section 0, phase 0 part 2,
2026-10-07). Driven through FastAPI's test client, with stand-in pipelines
on real threads and a stand-in bank browser: no key, no Docker, no network.

What phase 0 is done on (plan section 6): the API drives a conversation
(events, thinking, reply, Stop, reconnect) and a hand edit (check, save,
download) end to end, and every route goes through the one permission
check.
"""

import json
import threading
import time
from types import SimpleNamespace

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

from agents.bank_settings import with_a_version
from agents import editor_store
from agents.event_stream import COST
from agents.human_edit import SaveTarget
from agents.live_thinking import clear_live_thinking, update_live_thinking
from agents.moodle_import_defaults import make_import_safe
from agents.navigation_request import NavigationRequest, parse_navigation_request
from agents.progress_log import emit, emit_run_event
from agents.question_bank import QuestionVersion
from agents.session import new_session
from tests.test_session_draft import QUESTION_XML, RELATIVE_PATH
from webapp.server import app as server
from webapp.server import foundations
from webapp.server.app import create_app
from webapp.server.foundations import Account, Directory, Workspace
from webapp.server.run_host import InProcessRunHost

BUILD_PAUSE = "Press Enter to continue (or change a setting above first): "


class FakeBrowser:
    """A bank browser with one bank and one question in two versions; no git, no network."""

    def __init__(self):
        self.forgotten = 0

    def bank_names(self):
        return ["Bank"]

    def questions(self, bank_name):
        return [RELATIVE_PATH]

    def identities(self, bank_name):
        return {RELATIVE_PATH: ("TS.1", ["algebra"])}

    def details(self, bank_name):
        return {RELATIVE_PATH: {"title": "Sample", "category": "algebra"}}

    def histories(self, bank_name):
        return {RELATIVE_PATH: (2, "2026-10-02T10:00:00+02:00")}

    def layout(self, bank_name):
        return "native"

    def open_session_branches(self, bank_name):
        return {RELATIVE_PATH: ["edit/sample"]}

    def reviews(self, bank_name):
        return {RELATIVE_PATH: {"state": "reviewed", "by": ["planner", "person"], "when": "2026-11-11T10:00:00Z"}}

    def versions(self, bank_name, relative_path):
        return [QuestionVersion(commit="b2", date="2026-10-02T10:00:00", subject="Second", ref_label="main"),
                QuestionVersion(commit="a1", date="2026-10-01T10:00:00", subject="First", ref_label="main")]

    def preview_version(self, run, bank_name, relative_path, versions, index):
        run.log("interface", "question_preview", f"Preview: {relative_path}", relative_path=relative_path,
                xml=QUESTION_XML, bank_name=bank_name, version_number=len(versions) - index,
                version_count=len(versions), bank_root="C:/server/banks/bank")

    def forget(self):
        self.forgotten += 1


def _client(tmp_path, pipeline=None, directory=None, stream_seconds=0.4):
    """The API on a host whose sittings run `pipeline`, each with its own session in tmp."""
    count = iter(range(1000))
    host = InProcessRunHost(
        pipeline=pipeline or (lambda: input("You: ")),
        new_session=lambda: new_session(log_path=str(tmp_path / f"sitting{next(count)}.jsonl")),
    )
    app = create_app(host=host, directory=directory, new_browser=FakeBrowser,
                     stream_seconds=stream_seconds, keepalive_seconds=0.1,
                     conversations_dir=str(tmp_path / "conversations"))
    return TestClient(app)


def _until(condition, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def _state(client, sitting_id):
    return client.get(f"/api/sittings/{sitting_id}").json()


def _wait_for(client, sitting_id, state, prompt_kind=None):
    assert _until(lambda: (s := _state(client, sitting_id))["state"] == state
                  and (prompt_kind is None or s["prompt_kind"] == prompt_kind)), _state(client, sitting_id)


def _events(client, sitting_id, last_id=None, after=None):
    """(status, [{"id", "event", "data"}]): one events connection, read until the server closes it."""
    headers = {"Last-Event-ID": str(last_id)} if last_id is not None else {}
    params = {"after": after} if after is not None else {}
    response = client.get(f"/api/sittings/{sitting_id}/events", headers=headers, params=params)
    events = []
    for block in response.text.split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if line.startswith(":"):
                continue  # a keep-alive comment
            key, _, value = line.partition(":")
            fields[key] = value[1:] if value.startswith(" ") else value
        if "data" in fields:
            events.append({"id": fields.get("id"), "event": fields.get("event"), "data": json.loads(fields["data"])})
    return response.status_code, events


def _command(client, sitting_id, kind, client_id, **fields):
    return client.post(f"/api/sittings/{sitting_id}/commands", json={"type": kind, "client_id": client_id, **fields})


def _new_sitting(client):
    response = client.post("/api/sittings")
    assert response.status_code == 201
    return response.json()["id"]


# --- the one permission check ---------------------------------------------------


def all_api_routes(app):
    """
    Every /api route, including those of included routers. FastAPI 0.142 keeps
    an included router as one object in app.routes (not its routes, flattened),
    so a plain look at app.routes missed the preview's and the forms' routes:
    found 2026-10-08, when the desktop Settings' routes didn't show up either.
    """
    found = []
    for route in app.routes:
        if isinstance(route, APIRoute):
            found.append(route)
        elif hasattr(route, "effective_route_contexts"):
            found.extend(route.effective_route_contexts())
    return [route for route in found if route.path.startswith("/api/")]


_api_routes = all_api_routes


def test_every_route_asks_the_one_permission_check(tmp_path):
    """Plan section 5.1 point 2: no request handler decides access on its own. A new route without guard() fails here."""
    app = _client(tmp_path).app
    routes = _api_routes(app)
    assert len(routes) >= 18
    unguarded = [route.path for route in routes
                 if not any(hasattr(dep.call, "permission_check") for dep in route.dependant.dependencies)]
    assert unguarded == []


def test_a_check_that_says_no_refuses_every_route(tmp_path, monkeypatch):
    """The other half: the check is really asked, before the route does anything, on every route and method."""
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    conversation_id = client.post("/api/conversations").json()["id"]
    asked = []
    monkeypatch.setattr(foundations, "may", lambda directory, account, action, thing: asked.append(action) or False)
    for route in _api_routes(client.app):
        path = route.path.format(sitting_id=sitting_id, seq=1, bank_name="Bank", name="plot.svg", number=1, stem="quiz-1",
                                 conversation_id=conversation_id, agent="planner", step="silent_marks", run="a-run")
        for method in route.methods:
            response = client.request(method, path, json={}, params={"path": RELATIVE_PATH})
            assert response.status_code == 403, (method, route.path, response.status_code)
    assert len(asked) >= 18


def test_a_sitting_of_another_workspace_is_neither_listed_nor_reachable(tmp_path):
    """The one rule today: members of the thing's workspace may do everything; nobody else may do anything."""
    me, someone = foundations.local_account(), Account(id="someone", name="Someone")
    directory = Directory(accounts=[me, someone],
                          workspaces=[foundations.local_workspace(),
                                      Workspace(id="theirs", name="Theirs", member_ids=frozenset({"someone"}))])
    client = _client(tmp_path, directory=directory)
    theirs = client.app.state.host.create("someone", "theirs")
    mine = _new_sitting(client)
    assert [s["id"] for s in client.get("/api/sittings").json()["sittings"]] == [mine]
    assert client.get(f"/api/sittings/{theirs}").status_code == 403
    assert _command(client, theirs, "stop", "c1").status_code == 403
    assert client.get("/api/sittings/nope").status_code == 404


def test_me_is_the_local_account_with_github_as_a_linked_identity(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_LOGIN", "octo")
    me = _client(tmp_path).get("/api/me").json()
    assert me["account"]["identities"] == [{"provider": "github", "subject": "octo"}]
    assert {c["kind"] for c in me["account"]["connections"]} == {"repos", "model_keys"}
    assert me["workspace"]["id"] == foundations.LOCAL_WORKSPACE_ID


# --- a sitting, end to end ------------------------------------------------------------


def _conversation(heard):
    """A recorded-conversation stand-in: a greeting, a reply, thinking, a cost, a build pause, a last reply."""

    def pipeline():
        emit("concierge", "message", "Hello! What shall we work on?", console=False)
        heard.append(input("You: "))
        emit("planner", "thinking", "Let me think.", console=False)
        emit("planner", "message", "Here is the plan.", console=False, bank_root="C:/server/banks/bank")
        emit_run_event(COST, agent="planner", cost_usd=0.12, seconds=3.0)
        heard.append(input(BUILD_PAUSE))
        heard.append(input("You: "))
        return "done"

    return pipeline


def test_a_sitting_runs_end_to_end_and_a_reconnect_loses_or_doubles_nothing(tmp_path):
    heard = []
    client = _client(tmp_path, pipeline=_conversation(heard))
    sitting_id = _new_sitting(client)
    assert _state(client, sitting_id)["state"] == "created" and heard == [], "nothing runs before Start"
    assert [s["id"] for s in client.get("/api/sittings").json()["sittings"]] == [sitting_id]

    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "waiting_for_user", "chat")
    status, first = _events(client, sitting_id)
    assert status == 200
    assert [(e["event"], e["data"].get("text"), e["data"].get("prompt_kind")) for e in first] == [
        ("message", "Hello! What shall we work on?", None), ("waiting", None, "chat")]

    assert _command(client, sitting_id, "reply", "c1", text="Make a question").status_code == 200
    _wait_for(client, sitting_id, "waiting_for_user", "build_pause")
    refused = _command(client, sitting_id, "reply", "c2", text="go")
    assert refused.status_code == 409 and "Continue" in refused.json()["detail"]
    assert _command(client, sitting_id, "continue", "c3").status_code == 200
    _wait_for(client, sitting_id, "waiting_for_user", "chat")
    assert _command(client, sitting_id, "reply", "c4", text="Thanks").status_code == 200
    _wait_for(client, sitting_id, "finished")
    assert heard == ["Make a question", "", "Thanks"]

    # The rest, resumed from the last event the first connection saw.
    _, rest = _events(client, sitting_id, last_id=first[-1]["id"])
    _, whole = _events(client, sitting_id, after=0)
    assert first + rest == whole, "a resume gets exactly what came after: nothing lost, nothing doubled"
    ids = [int(e["id"]) for e in whole]
    assert ids == sorted(set(ids))
    assert whole[-1]["event"] == "finished" and whole[-1]["data"]["outcome"] == "finished"
    assert "cost" not in {e["event"] for e in whole}, "no running cost during a run"
    assert "C:/server" not in json.dumps(whole), "the server's folders never reach the browser"
    assert _events(client, sitting_id, last_id=whole[-1]["id"])[0] == 204, "over, nothing new: stop reconnecting"


def test_a_retried_command_is_applied_once(tmp_path):
    heard = []

    def pipeline():
        heard.append(input("You: "))
        heard.append(input("You: "))

    client = _client(tmp_path, pipeline=pipeline)
    sitting_id = _new_sitting(client)
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "waiting_for_user")
    assert _command(client, sitting_id, "reply", "same", text="once").status_code == 200
    _until(lambda: heard == ["once"])
    _wait_for(client, sitting_id, "waiting_for_user")
    assert _command(client, sitting_id, "reply", "same", text="once").status_code == 200, "the retry gets the same answer"
    time.sleep(0.1)
    assert heard == ["once"], "and nothing is sent again"


def test_a_typed_reply_that_looks_like_navigation_is_refused(tmp_path):
    """Regression (tech plan section 2.2 item 1): a typed reply starting with the marker was read as a Switch request."""
    heard = []
    client = _client(tmp_path, pipeline=lambda: heard.append(input("You: ")))
    sitting_id = _new_sitting(client)
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "waiting_for_user")
    forged = '[[interface-navigation]] {"bank_name": "Bank", "relative_path": "q.xml", "agent": "planner"}'
    response = _command(client, sitting_id, "reply", "c1", text=forged)
    assert response.status_code == 422 and "navigation" in response.json()["detail"]
    assert _state(client, sitting_id)["state"] == "waiting_for_user" and heard == []


def test_commands_are_refused_where_they_dont_fit(tmp_path):
    def pipeline():
        input("Delete the whole branch instead? (yes/no): ")

    client = _client(tmp_path, pipeline=pipeline)
    sitting_id = _new_sitting(client)
    assert _command(client, sitting_id, "reply", "c1", text="hi").status_code == 409, "not started"
    assert _command(client, sitting_id, "dance", "c2").status_code == 422
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "waiting_for_user", "yes_no")
    assert _command(client, sitting_id, "continue", "c3").status_code == 409
    assert _command(client, sitting_id, "navigate", "c4", agent="concierge").status_code == 409
    assert _command(client, sitting_id, "reply", "c5", text="   ").status_code == 422
    assert _command(client, sitting_id, "reply", "", text="yes").status_code == 422, "a command needs a client_id"
    assert client.post(f"/api/sittings/{sitting_id}/start").status_code == 409, "started already"
    assert _command(client, sitting_id, "reply", "c6", text="no").status_code == 200
    _wait_for(client, sitting_id, "finished")


def test_navigate_reaches_the_pipeline_as_the_interfaces_own_request(tmp_path):
    heard = []
    client = _client(tmp_path, pipeline=lambda: heard.append(input("You: ")))
    sitting_id = _new_sitting(client)
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "waiting_for_user")
    assert _command(client, sitting_id, "navigate", "c1", agent="planner", bank_name="Bank").status_code == 422, \
        "the Planner needs a question"
    assert _command(client, sitting_id, "navigate", "c2", agent="planner", bank_name="Bank",
                    relative_path=RELATIVE_PATH).status_code == 200
    _wait_for(client, sitting_id, "finished")
    assert parse_navigation_request(heard[0]) == NavigationRequest("Bank", RELATIVE_PATH, "planner")


def test_start_straight_to_the_planner_is_handed_over_on_the_server(tmp_path):
    """Tech plan section 2.2 item 5: the request waits for the first prompt, with no page redraw to send it."""
    heard = []
    client = _client(tmp_path, pipeline=lambda: heard.append(input("You: ")))
    sitting_id = _new_sitting(client)
    bad = client.post(f"/api/sittings/{sitting_id}/start", json={"then": {"agent": "planner", "bank_name": "Bank"}})
    assert bad.status_code == 422 and _state(client, sitting_id)["state"] == "created"
    then = {"agent": "planner", "bank_name": "Bank", "relative_path": RELATIVE_PATH}
    assert client.post(f"/api/sittings/{sitting_id}/start", json={"then": then}).status_code == 200
    _wait_for(client, sitting_id, "finished")
    assert parse_navigation_request(heard[0]) == NavigationRequest("Bank", RELATIVE_PATH, "planner")


def test_stop_works_waiting_before_start_and_after_the_end(tmp_path):
    client = _client(tmp_path, pipeline=lambda: input("You: "))
    waiting = _new_sitting(client)
    client.post(f"/api/sittings/{waiting}/start")
    _wait_for(client, waiting, "waiting_for_user")
    assert _command(client, waiting, "stop", "c1").status_code == 200
    _wait_for(client, waiting, "stopped")
    assert _events(client, waiting)[1][-1]["data"]["outcome"] == "stopped"
    assert _command(client, waiting, "stop", "c2").status_code == 200, "Stop always succeeds"

    unstarted = _new_sitting(client)
    assert _command(client, unstarted, "stop", "c1").status_code == 200
    assert _state(client, unstarted)["state"] == "stopped"
    assert client.post(f"/api/sittings/{unstarted}/start").status_code == 409
    assert [e["data"]["outcome"] for e in _events(client, unstarted)[1]] == ["stopped"]


def test_thinking_in_flight_comes_without_an_id_and_closing_the_stream_leaves_the_job_running(tmp_path):
    gate = threading.Event()

    def pipeline():
        update_live_thinking("author", "x" * 30000)
        gate.wait(5)
        clear_live_thinking()
        emit("author", "thinking", "All thought through.", console=False)
        input("You: ")

    client = _client(tmp_path, pipeline=pipeline, stream_seconds=0.6)
    sitting_id = _new_sitting(client)
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "working")
    assert _until(lambda: client.app.state.host.live_thinking(sitting_id)[1] is not None)

    attached = []
    watcher = threading.Thread(target=lambda: attached.append(_events(client, sitting_id)))
    watcher.start()
    assert _until(lambda: _state(client, sitting_id)["attached"] == 1), "an open stream is an attached tab"
    watcher.join(5)
    live = [e for e in attached[0][1] if e["event"] == "live_thinking"]
    assert len(live) == 1 and live[0]["id"] is None, "replaced, not kept: no id to resume from"
    assert live[0]["data"]["agent"] == "author" and len(live[0]["data"]["text"]) == 20000 + len("(…) ")
    assert _state(client, sitting_id)["attached"] == 0 and _state(client, sitting_id)["state"] == "working", \
        "detaching never stops the job"

    gate.set()
    _wait_for(client, sitting_id, "waiting_for_user")
    _, events = _events(client, sitting_id)
    assert "live_thinking" not in {e["event"] for e in events}, "nothing in flight now: nothing to show or clear"
    assert events[-2]["data"]["text"] == "All thought through."


def test_every_events_connection_asks_the_browser_to_come_back_within_a_second(tmp_path):
    # The routine close every stream_seconds showed "Reconnecting" for the browser's default 3-5 s
    # (and, before the page's fix, until the next event): the stream sets the retry itself.
    def pipeline():
        input("You: ")

    client = _client(tmp_path, pipeline=pipeline)
    sitting_id = _new_sitting(client)
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "waiting_for_user")
    for _ in range(2):  # the first connection and a reconnection alike
        text = client.get(f"/api/sittings/{sitting_id}/events").text
        assert text.startswith("retry: 1000\n"), text[:80]


def test_a_crash_reaches_the_browser_in_plain_words_without_the_technical_text(tmp_path):
    def pipeline():
        raise RuntimeError("needs an API key; secret sk-ant-XYZ in C:/server/agents/x.py")

    client = _client(tmp_path, pipeline=pipeline)
    sitting_id = _new_sitting(client)
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "crashed")
    state = _state(client, sitting_id)
    assert "API key" in state["crash"]
    _, events = _events(client, sitting_id)
    assert [e["event"] for e in events] == ["error", "finished"]
    assert events[0]["data"]["message"] == state["crash"]
    assert "sk-ant" not in json.dumps(events) and "Traceback" not in json.dumps(events)


# --- banks, and a preview on the sitting ------------------------------------------------


def test_banks_questions_and_versions_are_listed(tmp_path):
    client = _client(tmp_path)
    assert client.get("/api/banks").json() == {"banks": [{"name": "Bank", "layout": "native"}]}
    assert client.get("/api/banks/Elsewhere/questions").status_code == 404
    assert client.get("/api/banks/Bank/questions").json()["questions"] == [
        {"path": RELATIVE_PATH, "idnumber": "TS.1", "tags": ["algebra"], "title": "Sample", "category": "algebra",
         "version_count": 2, "changed": "2026-10-02T10:00:00+02:00", "variants": None, "open_branches": ["edit/sample"],
         # Whether this exact version was reviewed (#28): the browser's answer, as it is.
         "review": {"state": "reviewed", "by": ["planner", "person"], "when": "2026-11-11T10:00:00Z"}}]
    versions = client.get("/api/banks/Bank/versions", params={"path": RELATIVE_PATH}).json()["versions"]
    assert [(v["number"], v["latest"], v["subject"]) for v in versions] == [(2, True, "Second"), (1, False, "First")]
    assert client.post("/api/banks/Bank/refresh").json() == {"refreshed": True}


def _preview(client, sitting_id, index=0):
    response = client.post(f"/api/sittings/{sitting_id}/preview",
                           json={"bank_name": "Bank", "relative_path": RELATIVE_PATH, "index": index})
    assert response.status_code == 200, response.text
    return response.json()["seq"]


def test_a_preview_goes_on_the_sitting_and_the_agent_hears_of_it_once(tmp_path):
    heard = []

    def pipeline():
        heard.append(input("You: "))
        heard.append(input("You: "))

    client = _client(tmp_path, pipeline=pipeline)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id, index=1)
    assert client.get(f"/api/sittings/{sitting_id}/records/{seq}/xml").text == QUESTION_XML
    bad = client.post(f"/api/sittings/{sitting_id}/preview", json={"bank_name": "Bank", "relative_path": RELATIVE_PATH, "index": 7})
    assert bad.status_code == 422
    # Asked by its commit, it is that version wherever it stands now: a draft discarded meanwhile showed as "In your bank" (T29, 2026-12-31).
    first = client.get("/api/banks/Bank/versions", params={"path": RELATIVE_PATH}).json()["versions"][1]
    asked = {"bank_name": "Bank", "relative_path": RELATIVE_PATH, "index": 0}
    by_commit = client.post(f"/api/sittings/{sitting_id}/preview", json={**asked, "commit": first["commit"]}).json()["seq"]
    record = next(e["data"] for e in _events(client, sitting_id)[1] if e["data"].get("event") == "question_preview" and e["data"]["seq"] == by_commit)
    assert record["details"]["version_number"] == 1
    assert client.post(f"/api/sittings/{sitting_id}/preview", json={**asked, "commit": "gone"}).status_code == 409
    gone = client.get("/api/banks/Bank/versions/changes", params={"path": RELATIVE_PATH, "commit": "gone"})
    assert gone.status_code == 404 and "Open the question again" in gone.json()["detail"]
    unknown = client.post(f"/api/sittings/{sitting_id}/preview", json={"bank_name": "Elsewhere", "relative_path": "q.xml"})
    assert unknown.status_code == 404
    _, events = _events(client, sitting_id)
    shown = events[0]["data"]
    assert shown["event"] == "question_preview" and shown["has_xml"] and "xml" not in shown["details"]
    assert "bank_root" not in shown["details"]

    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "waiting_for_user")
    _command(client, sitting_id, "reply", "c1", text="What is this?")
    assert _until(lambda: len(heard) == 1)
    _wait_for(client, sitting_id, "waiting_for_user")
    _command(client, sitting_id, "reply", "c2", text="And now?")
    _wait_for(client, sitting_id, "finished")
    assert heard[0].startswith("[Interface note") and "v1 (not the latest, which is v2)" in heard[0]
    assert heard[0].endswith("What is this?") and heard[1] == "And now?", "told once, until the preview changes"


# --- hand edits ------------------------------------------------------------------------------


def _sections(client, sitting_id, seq, new_text=None):
    fields = client.get(f"/api/sittings/{sitting_id}/records/{seq}/fields").json()
    sections = fields["sections"]
    if new_text is not None:
        for section in sections:
            if section["label"] == "QUESTIONTEXT":
                section["body"] = new_text
    return sections


NEW_TEXT = "<p>What is 2+2?</p> [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]"


def test_a_hand_edit_is_built_checked_and_downloaded(tmp_path, monkeypatch):
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    sections = _sections(client, sitting_id, seq, NEW_TEXT)
    assert "QUESTIONTEXT" in [s["label"] for s in sections]

    built = client.post(f"/api/sittings/{sitting_id}/edits/build", json={"seq": seq, "sections": sections})
    assert built.status_code == 200 and "What is 2+2?" in built.json()["xml"]

    checked = []
    monkeypatch.setattr(editor_store, "StackApiClient", lambda: SimpleNamespace(check_question=lambda xml: checked.append(xml) or SimpleNamespace(
        connection_error=None, passed=True, observations=[], messages=[])))
    validated = client.post(f"/api/sittings/{sitting_id}/edits/validate", json={"seq": seq, "sections": sections})
    assert validated.json() == {"passed": True, "unreachable": False, "messages": [], "observations": [],
                                "failing_tests": [], "variants": [], "alike": [],
                                "tried": {"tests": [], "variants": []}}   # one version of it: nothing to list
    assert "What is 2+2?" in checked[0]

    download = client.post(f"/api/sittings/{sitting_id}/edits/export", json={"seq": seq, "sections": sections})
    assert download.headers["content-disposition"] == 'attachment; filename="sample.xml"'
    assert download.text == make_import_safe(with_a_version(built.json()["xml"])), "the import-safe copy, never the compact one"

    for route in ("build", "validate", "save", "add", "export"):
        response = client.post(f"/api/sittings/{sitting_id}/edits/{route}", json={"seq": 999, "sections": sections})
        assert response.status_code == 404, (route, "a record the sitting doesn't have")


def test_an_edit_that_does_not_build_says_why(tmp_path):
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    sections = _sections(client, sitting_id, seq)
    for section in sections:
        if section["label"].startswith("PRT"):
            section["body"] = "not a PRT at all"
    response = client.post(f"/api/sittings/{sitting_id}/edits/build", json={"seq": seq, "sections": sections})
    assert response.status_code == 422 and response.json()["detail"].startswith("Can't build this edit")


@pytest.fixture
def saves(monkeypatch):
    """The save's two git steps stood in for: where it can go (settable), and the commit (recorded, and logged as the real one is)."""
    calls = SimpleNamespace(options=[SaveTarget(branch_name=None, current_xml=QUESTION_XML)], targets=[], commits=[],
                            added=[])

    def save_targets(record, relative_path, base_xml):
        calls.targets.append(record)
        return calls.options, False

    def commit_hand_edit(run, record, target, from_record, relative_path, xml, base_fields, new_fields, log=True):
        calls.commits.append(SimpleNamespace(record=record, target=target, xml=xml, log=log))
        run.log("user", "human_edit", f"Human edit committed on the branch: {relative_path}",
                relative_path=relative_path, xml=xml, branch_name="human-edit/sample")
        return SimpleNamespace(branch_name="human-edit/sample", pr_url=None)

    def add_to_bank(run, record, target, from_record, relative_path, xml, edit=None, log=True):
        calls.added.append(SimpleNamespace(target=target, xml=xml, edit=edit, log=log))
        run.log("user", "added_to_bank", f"Added to the bank: {relative_path}", relative_path=relative_path,
                xml=xml, bank_name=record.get("bank_name"))
        return SimpleNamespace(branch_name="human-edit/sample", pr_url=None)

    monkeypatch.setattr(server, "save_targets", save_targets)
    monkeypatch.setattr(server, "commit_hand_edit", commit_hand_edit)
    monkeypatch.setattr(server, "add_to_bank", add_to_bank)
    return calls


def test_a_save_uses_the_record_the_server_holds_never_one_from_the_page(tmp_path, saves):
    """Regression guard for the 2026-10-07 save-path fix: the page names a record by seq; folders it sends are ignored."""
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    sections = _sections(client, sitting_id, seq, NEW_TEXT)
    forged = {"seq": seq, "sections": sections, "record": {"bank_root": "C:/elsewhere"}, "bank_root": "C:/elsewhere"}
    saved = client.post(f"/api/sittings/{sitting_id}/edits/save", json=forged)
    assert saved.status_code == 200 and saved.json()["saved"] is True, saved.text
    assert saves.targets[0]["bank_root"] == "C:/server/banks/bank" and saves.targets[0]["bank_name"] == "Bank"
    assert saves.commits[0].record is saves.targets[0] and "What is 2+2?" in saves.commits[0].xml
    assert saves.commits[0].log is False, "the web app writes no log file in the bank (plan section 3.5)"
    new_seq = saved.json()["seq"]
    assert "What is 2+2?" in client.get(f"/api/sittings/{sitting_id}/records/{new_seq}/xml").text

    unchanged = _sections(client, sitting_id, seq)
    nothing = client.post(f"/api/sittings/{sitting_id}/edits/save", json={"seq": seq, "sections": unchanged})
    assert nothing.json()["saved"] is False and len(saves.commits) == 1


def test_a_save_with_a_choice_to_make_asks_first(tmp_path, saves):
    client = _client(tmp_path)
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    body = {"seq": seq, "sections": _sections(client, sitting_id, seq, NEW_TEXT)}
    saves.options = [SaveTarget(branch_name="edit/a", current_xml=QUESTION_XML),
                     SaveTarget(branch_name="edit/b", current_xml=QUESTION_XML.replace("1+1", "3+3"))]
    asked = client.post(f"/api/sittings/{sitting_id}/edits/save", json=body)
    assert asked.status_code == 409
    assert asked.json()["detail"]["options"] == [{"branch_name": "edit/a", "different_version": False},
                                                 {"branch_name": "edit/b", "different_version": True}]
    unconfirmed = client.post(f"/api/sittings/{sitting_id}/edits/save", json={**body, "choice": {"branch_name": "edit/b"}})
    assert unconfirmed.status_code == 409, "replacing a different version needs a yes"
    assert saves.commits == []
    confirmed = client.post(f"/api/sittings/{sitting_id}/edits/save",
                            json={**body, "choice": {"branch_name": "edit/b", "replace": True}})
    assert confirmed.status_code == 200 and saves.commits[0].target.branch_name == "edit/b"


def test_a_save_waits_until_the_pipeline_is_not_working(tmp_path, saves):
    gate = threading.Event()
    client = _client(tmp_path, pipeline=lambda: gate.wait(5))
    sitting_id = _new_sitting(client)
    seq = _preview(client, sitting_id)
    client.post(f"/api/sittings/{sitting_id}/start")
    _wait_for(client, sitting_id, "working")
    busy = client.post(f"/api/sittings/{sitting_id}/edits/save",
                       json={"seq": seq, "sections": _sections(client, sitting_id, seq, NEW_TEXT)})
    assert busy.status_code == 409 and "busy" in busy.json()["detail"]
    assert saves.commits == []
    gate.set()


def test_a_page_from_elsewhere_is_refused_this_machine_passes(tmp_path):
    """
    Review 2026-10-07: a body-less POST (make a sitting, re-read a bank) skips the
    browser's CORS check, so any website, or the sandboxed preview's teacher HTML
    (Origin "null"), could fire it. Only pages on this machine pass.
    """
    client = _client(tmp_path)
    for origin in ("null", "https://evil.example", "http://192.168.1.5:5173", "http://localhost.evil.example"):
        assert client.post("/api/sittings", headers={"Origin": origin}).status_code == 403, origin
    for origin in ("http://127.0.0.1:5173", "http://localhost:5173", "http://[::1]:8000"):
        assert client.post("/api/sittings", headers={"Origin": origin}).status_code == 201, origin
    assert client.post("/api/sittings").status_code == 201  # no Origin: curl, the tests


def test_the_web_apps_server_says_it_isnt_the_desktop_app(tmp_path):
    """The pages ask for Settings only when /api/me says desktop (2026-10-08: a 404 for every page otherwise)."""
    assert _client(tmp_path).get("/api/me").json()["desktop"] is False


def test_mark_as_reviewed_answers_in_words_and_reads_the_list_again(tmp_path, monkeypatch):
    """#28's follow-up (2026-11-11): Mark as reviewed for a question already in the bank."""
    from agents.app_service import ReviewChanged
    client = _client(tmp_path)
    marked = []

    def mark(bank_name, path, seen):
        marked.append((bank_name, path, seen))
        return {"state": "reviewed", "by": ["person"], "when": "2026-11-11T10:00:00Z"}

    monkeypatch.setattr(server, "mark_reviewed", mark)
    answer = client.post("/api/banks/Bank/review", json={"path": RELATIVE_PATH, "seen_versions": 2})
    assert answer.status_code == 200 and answer.json()["review"]["state"] == "reviewed"
    assert marked == [("Bank", RELATIVE_PATH, 2)]

    def changed(*args):
        raise ReviewChanged("This question changed since you opened it.")

    monkeypatch.setattr(server, "mark_reviewed", changed)
    refused = client.post("/api/banks/Bank/review", json={"path": RELATIVE_PATH, "seen_versions": 1})
    assert refused.status_code == 409 and "changed since you opened it" in refused.json()["detail"]
