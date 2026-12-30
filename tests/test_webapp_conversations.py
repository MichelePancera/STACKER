"""
webapp/server/conversations.py: the chat panel's conversations (issue #6
part A, 2026-10-13). A conversation is a list of sittings, at most the last
one live; its events are kept on disk, so it survives a restart; the page
says what is on screen, and the agent hears of it once, with the next
message. Driven through FastAPI's test client with stand-in pipelines on
real threads: no key, no Docker, no network.
"""

import json
import uuid

from fastapi.testclient import TestClient

from agents.agent_settings import has_any_key
from agents.app_service import earlier_messages_note, screen_note, screen_seen
from agents.progress_log import emit
from agents.session import new_session
from tests.test_bank_requests import BANK, _requests, standin  # noqa: F401 (standin is a fixture)
from tests.test_webapp_server import FakeBrowser, _state, _until, _wait_for, all_api_routes
from webapp.server import conversations
from webapp.server.app import create_app
from webapp.server.conversations import ConversationStore
from webapp.server.foundations import Account, Directory, Workspace, local_account, local_workspace
from webapp.server.run_host import InProcessRunHost

QUESTION_SCREEN = {"page": "question", "bank_name": "Bank", "relative_path": "algebra/q.xml",
                   "title": "Expand a square", "version": "v3 (the latest)"}


def _concierge(heard, gate=None):
    """A stand-in Concierge: a greeting, then each message heard and echoed, until one ends with "bye"."""

    def pipeline():
        emit("concierge", "message", "Hello! What shall we do?", console=False)
        while True:
            line = input("You: ")
            heard.append(line)
            if gate is not None:
                gate.wait(5)  # working, until the test lets it go on
            if line.endswith("bye"):
                emit("concierge", "message", "Goodbye.", console=False)
                return "done"
            emit("concierge", "message", f"You said: {line.split(chr(10) * 2)[-1]}", console=False)

    return pipeline


def _client(tmp_path, pipeline, has_key=True, folder=None, directory=None, new_question_pipeline=None):
    """The API on a host whose sittings run `pipeline`, conversations in `folder` (tmp by default)."""
    prefix = uuid.uuid4().hex[:6]  # two hosts on one tmp folder (a restart) keep their logs apart
    count = iter(range(1000))
    host = InProcessRunHost(pipeline=pipeline,
                            new_session=lambda: new_session(log_path=str(tmp_path / f"{prefix}-{next(count)}.jsonl")))
    options = {"new_question_pipeline": new_question_pipeline} if new_question_pipeline else {}
    app = create_app(host=host, directory=directory, new_browser=FakeBrowser, stream_seconds=0.4,
                     keepalive_seconds=0.1, conversations_dir=str(folder or tmp_path / "conversations"),
                     has_ai_key=lambda: has_key, **options)
    return TestClient(app)


def _conversation(client):
    response = client.post("/api/conversations")
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _say(client, conversation_id, text, client_id=None):
    return client.post(f"/api/conversations/{conversation_id}/messages",
                       json={"text": text, "client_id": client_id or uuid.uuid4().hex})


def _screen(client, conversation_id, screen):
    return client.put(f"/api/conversations/{conversation_id}/screen", json=screen)


def _waiting(client, sitting_id):
    """Waiting for the person, the first message already handed over."""
    assert _until(lambda: (s := _state(client, sitting_id))["state"] == "waiting_for_user"
                  and s["prompt_kind"] == "chat" and not s["first_reply_pending"]), _state(client, sitting_id)


def _records(client, sitting_id):
    return [e.data for e in client.app.state.host.events_after(sitting_id, 0) if "event" in e.data]


# --- the texts, in agents/app_service.py ------------------------------------------------------


def test_the_screen_note_names_the_place_and_says_it_is_not_a_request():
    note = screen_note(QUESTION_SCREEN)
    assert note == ("[Interface note: the user is on question 'algebra/q.xml' in bank 'Bank', v3 (the latest), "
                    "which IS in the bank now, whatever was said before, in the preview; \"this question\"/\"this issue\" means that. Not a request to start work.]")
    assert "in the hand editor (unsaved changes)" in screen_note(
        {"page": "editor", "bank_name": "Bank", "relative_path": "q.xml", "unsaved": True})
    in_bank = "IS in the bank now"   # the Guide went on saying "not in the bank yet" after the person added it (2026-12-30)
    assert in_bank in note and in_bank not in screen_note({**QUESTION_SCREEN, "version": "the draft"})
    assert "issue #4 in bank 'Bank'" in screen_note({"page": "request", "bank_name": "Bank", "request_number": 4})
    assert "the list of their banks" in screen_note({"page": "home"})
    assert "the Assistants page" in screen_note({"page": "pipeline"})  # no bank needed (2026-10-23)
    # No note where the conversation is already about the question, or where the page said too little.
    assert screen_note({"page": "ai", "bank_name": "Bank", "relative_path": "q.xml"}) == ""
    assert screen_note({"page": "other"}) == screen_note({"page": "bank"}) == screen_note(None) == ""


def test_the_sees_line_is_a_few_plain_words():
    assert screen_seen(QUESTION_SCREEN) == "Expand a square, v3 (the latest)"
    assert screen_seen({"page": "question", "bank_name": "Bank", "relative_path": "top/a/sum.xml"}) == "sum"
    assert screen_seen({"page": "editor", "bank_name": "B", "relative_path": "q.xml", "title": "T",
                        "unsaved": True}) == "T, open in the editor, not saved"
    assert screen_seen({"page": "home"}) == "Your banks"
    assert screen_seen({"page": "pipeline"}) == "Assistants"
    assert screen_seen({"page": "materials", "bank_name": "B"}) == "Materials in B"
    assert screen_seen({"page": "request", "bank_name": "B", "request_number": 7}) == "Issue #7"
    assert screen_seen({"page": "ai", "bank_name": "B"}) == screen_seen({"page": "other"}) == ""
    agents = {"page": "agents", "title": "Planner: Talk", "unsaved": True}
    assert screen_seen(agents) == "Agents: Planner: Talk"
    assert "the Assistants › Instructions page, the part 'Planner: Talk' of the assistants' own instructions (unsaved changes)" in screen_note(agents)
    assert screen_seen({"page": "agents"}) == screen_note({"page": "agents"}) == ""


def test_the_earlier_messages_block_keeps_the_last_twenty_conversational_messages_cut_short():
    messages = [("user", f"message {i}") for i in range(25)] + [("author", "not a conversational agent"),
                                                                 ("planner", "x" * 700 + "\n\nmore")]
    block = earlier_messages_note(messages)
    lines = block.splitlines()
    assert lines[0] == "[Interface note: the conversation so far, which you don't remember, oldest first:"
    assert len(lines) == 22, "the opening line, twenty messages, the closing line"
    assert lines[1] == "User: message 6", "the last twenty, oldest first"
    assert lines[-2] == "Planner: " + "x" * 600 + "…", "each on one line, cut to 600 characters"
    assert lines[-1] == "Not a new request.]"
    assert "Author" not in block
    assert earlier_messages_note([("author", "x")]) == ""


def test_any_vendor_key_counts_as_an_ai_key():
    assert has_any_key({}) is False and has_any_key({"ANTHROPIC_API_KEY": ""}) is False
    assert has_any_key({"ANTHROPIC_API_KEY": "k"}) and has_any_key({"XAI_API_KEY": "k"})
    assert has_any_key({"DEEPSEEK_API_KEY": "k"})


# --- the store ------------------------------------------------------------------------------------


def test_the_store_writes_and_reads_conversations_and_skips_a_torn_last_line(tmp_path):
    store = ConversationStore(str(tmp_path / "c"))
    assert store.list("local") == [] and store.find("nope") is None, "nothing written before a conversation is made"
    first = store.create("local", "me")
    second = store.create("local", "me")
    assert store.find(first["id"])["created_by"] == "me"
    assert [c["id"] for c in store.list("local")] == [second["id"], first["id"]], "newest first"
    store.update("local", first["id"], lambda c: c.update(updated_at="9999"))
    assert store.list("local")[0]["id"] == first["id"]

    store.append_events("local", first["id"], "s1", [{"seq": 1, "kind": "message", "text": "Ciao è"}])
    with open(tmp_path / "c" / "local" / first["id"] / "s1.jsonl", "a", encoding="utf-8") as handle:
        handle.write('{"seq": 2, "kind": "mess')  # the server stopped mid-line
    assert store.read_events("local", first["id"], "s1") == [{"seq": 1, "kind": "message", "text": "Ciao è"}]
    assert store.read_events("local", first["id"], "missing") == []
    assert store.find("../local") is None and store.read("..", first["id"]) is None, "an id never leaves the folder"


# --- the routes -------------------------------------------------------------------------------------


def test_the_conversation_routes_are_guarded_and_another_workspaces_conversation_is_out_of_reach(tmp_path):
    someone = Account(id="someone", name="Someone")
    directory = Directory(accounts=[local_account(), someone],
                          workspaces=[local_workspace(),
                                      Workspace(id="theirs", name="Theirs", member_ids=frozenset({"someone"}))])
    client = _client(tmp_path, _concierge([]), directory=directory)
    routes = [r for r in all_api_routes(client.app) if r.path.startswith("/api/conversations")]
    assert len(routes) == 6
    assert all(any(hasattr(d.call, "permission_check") for d in r.dependant.dependencies) for r in routes)

    theirs = client.app.state.conversations.create("theirs", "someone")["id"]
    mine = _conversation(client)
    assert [c["id"] for c in client.get("/api/conversations").json()["conversations"]] == [mine]
    assert client.get(f"/api/conversations/{theirs}").status_code == 403
    assert _say(client, theirs, "hi").status_code == 403
    assert client.get("/api/conversations/nope").status_code == 404


def test_saying_what_is_on_screen_is_free_and_answers_the_sees_line(tmp_path):
    heard = []
    client = _client(tmp_path, _concierge(heard))
    conversation_id = _conversation(client)
    before = client.get(f"/api/conversations/{conversation_id}").json()
    assert before["sees"] == "" and before["sittings"] == [] and before["current_sitting"] is None
    assert before["ai_ready"] is True and before["title"] == ""

    answer = _screen(client, conversation_id, QUESTION_SCREEN)
    assert answer.status_code == 200 and answer.json() == {"sees": "Expand a square, v3 (the latest)"}
    after = client.get(f"/api/conversations/{conversation_id}").json()
    assert after["sees"] == "Expand a square, v3 (the latest)"
    assert after["updated_at"] == before["updated_at"], "looking around doesn't make a conversation newer"
    assert client.get("/api/sittings").json()["sittings"] == [] and heard == [], "nothing started, nothing sent"
    assert _screen(client, conversation_id, {"page": "kitchen"}).status_code == 422


def test_a_first_message_starts_the_concierge_with_the_screen_note_in_front(tmp_path):
    heard = []
    client = _client(tmp_path, _concierge(heard))
    conversation_id = _conversation(client)
    _screen(client, conversation_id, QUESTION_SCREEN)
    answer = _say(client, conversation_id, "What does this one test?")
    assert answer.status_code == 200, answer.text
    conversation, state = answer.json()["conversation"], answer.json()["state"]
    sitting_id = state["id"]
    assert conversation["sittings"] == [{"id": sitting_id, "live": True}]
    assert conversation["current_sitting"] == sitting_id and conversation["title"] == "What does this one test?"
    assert _until(lambda: len(heard) == 1)
    assert heard[0] == screen_note(QUESTION_SCREEN) + "\n\nWhat does this one test?", \
        "the screen note in front; no earlier-messages block in a conversation with none"
    logged = [(r["agent"], r["event"]) for r in _records(client, sitting_id)]
    assert ("interface", "selection_note") in logged and ("interface", "earlier_messages") not in logged


def test_a_reply_to_a_waiting_sitting_carries_the_screen_note_only_when_the_screen_changed(tmp_path):
    heard = []
    client = _client(tmp_path, _concierge(heard))
    conversation_id = _conversation(client)
    _screen(client, conversation_id, QUESTION_SCREEN)
    sitting_id = _say(client, conversation_id, "first").json()["state"]["id"]
    _waiting(client, sitting_id)

    assert _say(client, conversation_id, "second").status_code == 200
    assert _until(lambda: len(heard) == 2) and heard[1] == "second", "already told: not twice"
    _waiting(client, sitting_id)
    _screen(client, conversation_id, {"page": "bank", "bank_name": "Bank"})
    _screen(client, conversation_id, {"page": "ai", "bank_name": "Bank"})  # no note here: nothing to tell
    _screen(client, conversation_id, {"page": "bank", "bank_name": "Bank"})
    assert _say(client, conversation_id, "third").status_code == 200
    assert _until(lambda: len(heard) == 3)
    assert heard[2] == screen_note({"page": "bank", "bank_name": "Bank"}) + "\n\nthird"
    _waiting(client, sitting_id)
    _say(client, conversation_id, "fourth")
    assert _until(lambda: len(heard) == 4) and heard[3] == "fourth"
    assert len(client.get(f"/api/conversations/{conversation_id}").json()["sittings"]) == 1


def test_a_message_while_the_agent_works_is_refused_in_words_and_not_remembered(tmp_path):
    import threading

    gate = threading.Event()
    heard = []
    client = _client(tmp_path, _concierge(heard, gate))
    conversation_id = _conversation(client)
    sitting_id = _say(client, conversation_id, "start").json()["state"]["id"]
    assert _until(lambda: len(heard) == 1)
    _wait_for(client, sitting_id, "working")
    refused = _say(client, conversation_id, "too soon", client_id="same")
    assert refused.status_code == 409 and refused.json()["detail"] == \
        "The assistant is working. Wait until it asks you something."
    gate.set()
    _waiting(client, sitting_id)
    # The panel sends what was typed once the agent waits, possibly with the same id.
    assert _say(client, conversation_id, "too soon", client_id="same").status_code == 200
    assert _until(lambda: heard[-1] == "too soon")


def test_a_retried_message_is_delivered_once(tmp_path):
    heard = []
    client = _client(tmp_path, _concierge(heard))
    conversation_id = _conversation(client)
    first = _say(client, conversation_id, "hello", client_id="m1").json()
    again = _say(client, conversation_id, "hello", client_id="m1").json()
    assert first["state"]["id"] == again["state"]["id"]
    _waiting(client, first["state"]["id"])
    assert heard == ["hello"] and len(client.get("/api/sittings").json()["sittings"]) == 1


def test_with_no_ai_key_a_message_is_refused_and_nothing_starts(tmp_path):
    client = _client(tmp_path, _concierge([]), has_key=False)
    conversation_id = _conversation(client)
    assert client.get(f"/api/conversations/{conversation_id}").json()["ai_ready"] is False
    refused = _say(client, conversation_id, "hello")
    assert refused.status_code == 409 and refused.json()["detail"] == "No AI key is set up. Add one in Settings → AI keys."
    assert client.get("/api/sittings").json()["sittings"] == []


def _ended_first_sitting(client, heard):
    """A conversation whose first sitting said hello and ended: (conversation id, sitting id)."""
    conversation_id = _conversation(client)
    first = _say(client, conversation_id, "hello").json()["state"]["id"]
    _waiting(client, first)
    _say(client, conversation_id, "bye")
    _wait_for(client, first, "finished")
    return conversation_id, first


def test_after_a_sitting_ends_the_next_message_starts_another_with_the_earlier_messages(tmp_path):
    heard = []
    client = _client(tmp_path, _concierge(heard))
    conversation_id, first = _ended_first_sitting(client, heard)
    answer = _say(client, conversation_id, "one more thing")
    assert answer.status_code == 200, answer.text
    second = answer.json()["state"]["id"]
    assert answer.json()["conversation"]["sittings"] == [{"id": first, "live": False}, {"id": second, "live": True}]
    assert _until(lambda: len(heard) == 3)
    block, _, text = heard[2].rpartition("\n\n")
    assert text == "one more thing"
    assert block.splitlines()[1:-1] == ["Guide: Hello! What shall we do?", "User: hello",
                                        "Guide: You said: hello", "User: bye", "Guide: Goodbye."]
    told = [r for r in _records(client, second) if r["event"] == "earlier_messages"]
    assert len(told) == 1 and told[0]["told"] == block, "the transcript shows a short line, the block in its details"
    assert "User:" not in told[0]["message"]

    # The history: the ended sitting's events, not the live one's.
    events = client.get(f"/api/conversations/{conversation_id}/history").json()["events"]
    assert {e["sitting"] for e in events} == {first}
    assert events[-1]["kind"] == "finished" and [e["seq"] for e in events] == sorted(e["seq"] for e in events)


def test_the_earlier_messages_block_is_one_switch(tmp_path, monkeypatch):
    monkeypatch.setattr(conversations, "EARLIER_MESSAGES_ON", False)
    heard = []
    client = _client(tmp_path, _concierge(heard))
    conversation_id, _ = _ended_first_sitting(client, heard)
    _say(client, conversation_id, "again")
    assert _until(lambda: len(heard) == 3) and heard[2] == "again"


def test_after_a_restart_the_conversation_is_restored_readable_and_not_live(tmp_path):
    heard = []
    folder = tmp_path / "kept"
    before = _client(tmp_path, _concierge(heard), folder=folder)
    conversation_id, first = _ended_first_sitting(before, heard)
    store = before.app.state.conversations
    assert _until(lambda: [e["kind"] for e in store.read_events("local", conversation_id, first)][-1:] == ["finished"]), \
        "every event written to disk as it came"
    history_before = before.get(f"/api/conversations/{conversation_id}/history").json()["events"]
    on_disk = store.read_events("local", conversation_id, first)
    assert history_before == [{**e, "sitting": first} for e in on_disk], "the file holds what the browser was sent"

    after = _client(tmp_path, _concierge(heard), folder=folder)  # a new process: a new host, the same folder
    restored = after.get(f"/api/conversations/{conversation_id}").json()
    assert restored["sittings"] == [{"id": first, "live": False}] and restored["current_sitting"] is None
    assert restored["title"] == "hello"
    assert after.get("/api/conversations").json()["conversations"][0]["live"] is False
    assert after.get(f"/api/conversations/{conversation_id}/history").json()["events"] == history_before
    # The next message starts a sitting in this process, told the restored messages.
    second = _say(after, conversation_id, "still there?").json()["state"]["id"]
    assert _until(lambda: len(heard) == 3) and "User: bye" in heard[2]
    assert second != first


# --- the other roads into a conversation ------------------------------------------------------


def _new_question_pipeline(heard):
    def make(bank_name, save_path, resume_branch=""):
        def pipeline():
            emit("planner", "message", "Hello from the Planner.", console=False)
            heard.append(input("You: "))
            input("You: ")
        return pipeline
    return make


def test_a_new_question_joins_the_conversation_named_and_stops_a_concierge_only_waiting(tmp_path):
    heard, planner_heard = [], []
    client = _client(tmp_path, _concierge(heard), new_question_pipeline=_new_question_pipeline(planner_heard))
    conversation_id = _conversation(client)
    concierge = _say(client, conversation_id, "I want a new question").json()["state"]["id"]
    _waiting(client, concierge)

    answer = client.post("/api/new-question", json={"bank_name": "Bank", "description": "Expand (x+1)^2",
                                                    "conversation_id": conversation_id})
    assert answer.status_code == 201, answer.text
    planner = answer.json()["id"]
    _wait_for(client, concierge, "stopped")
    conversation = client.get(f"/api/conversations/{conversation_id}").json()
    # "replaced": the app stopped it, not the person (the chat says "Ended when you started a new question").
    assert conversation["sittings"] == [{"id": concierge, "live": False, "replaced": True}, {"id": planner, "live": True}]
    assert conversation["title"] == "I want a new question", "the first message named it"
    assert _until(lambda: planner_heard == ["Expand (x+1)^2"])

    # A new question with no conversation named stays out of every conversation.
    alone = client.post("/api/new-question", json={"bank_name": "Bank", "description": "Something else"}).json()["id"]
    assert alone not in [s["id"] for s in client.get(f"/api/conversations/{conversation_id}").json()["sittings"]]
    missing = client.post("/api/new-question", json={"bank_name": "Bank", "description": "x", "conversation_id": "nope"})
    assert missing.status_code == 404


def test_a_new_question_waits_while_the_conversations_agent_is_working(tmp_path):
    import threading

    gate = threading.Event()
    client = _client(tmp_path, _concierge([], gate), new_question_pipeline=_new_question_pipeline([]))
    conversation_id = _conversation(client)
    busy = _say(client, conversation_id, "start").json()["state"]["id"]
    _wait_for(client, busy, "working")
    refused = client.post("/api/new-question", json={"bank_name": "Bank", "description": "x",
                                                     "conversation_id": conversation_id})
    assert refused.status_code == 409 and "still working" in refused.json()["detail"]
    assert len(client.get("/api/sittings").json()["sittings"]) == 1, "nothing started, the busy one left alone"
    gate.set()


def test_a_requests_ai_author_joins_the_conversation_named(standin):  # noqa: F811 (the fixture)
    client = standin.client
    conversation_id = _conversation(client)
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    draft = client.post(f"{BANK}/requests/{number}/start", json={"mode": "NEW", "name": "Diagonalise"}).json()
    answer = client.post(f"{BANK}/requests/{number}/plan", json={**draft, "conversation_id": conversation_id})
    assert answer.status_code == 201, answer.text
    sitting_id = answer.json()["id"]
    conversation = client.get(f"/api/conversations/{conversation_id}").json()
    assert [s["id"] for s in conversation["sittings"]] == [sitting_id]
    assert conversation["title"] == f"Issue #{number}: Diagonalise a symmetric 3x3 matrix"
    client.post(f"/api/sittings/{sitting_id}/commands", json={"type": "stop", "client_id": "stop-1"})


def test_the_standin_server_keeps_conversations_in_its_own_folder_and_needs_no_key(standin):  # noqa: F811
    client = standin.client
    conversation_id = _conversation(client)
    assert client.get(f"/api/conversations/{conversation_id}").json()["ai_ready"] is True
    store = client.app.state.conversations
    assert "standin" in store.root and store.find(conversation_id) is not None
    sitting_id = _say(client, conversation_id, "hello").json()["state"]["id"]
    assert _until(lambda: any("You said: hello" in json.dumps(r) for r in _records(client, sitting_id)))
    client.post(f"/api/sittings/{sitting_id}/commands", json={"type": "stop", "client_id": "stop-1"})


# --- found by the review of 2026-10-13 ----------------------------------------------------------


def test_start_working_refuses_a_busy_chat_before_making_the_draft(standin, monkeypatch):  # noqa: F811 (the fixture)
    # The draft used to be made on GitHub first (/start) and the busy chat refused only at /plan:
    # the page said "we couldn't make the draft" about a draft that was made, and a retry made another.
    from agents import bank_requests
    from webapp.server import requests_routes
    from webapp.server.run_host import CommandRefused

    made = []
    monkeypatch.setattr(bank_requests, "start_working", lambda *a, **k: made.append(a) or {"branch": "b", "path": "p"})

    def busy(request, account, conversation_id):
        raise CommandRefused("The assistant is still working in this conversation. "
                             "Wait until it asks you something, or press Stop first.")

    monkeypatch.setattr(requests_routes, "check_room_for_new_sitting", busy)
    client = standin.client
    number = _requests(client)["Diagonalise a symmetric 3x3 matrix"]["number"]
    refused = client.post(f"{BANK}/requests/{number}/start",
                          json={"mode": "NEW", "name": "Diagonalise", "conversation_id": _conversation(client)})
    assert refused.status_code == 409 and "still working" in refused.json()["detail"]
    assert made == [], "nothing was written on GitHub"


def test_a_new_sitting_joins_under_the_conversations_delivery_lock(tmp_path, monkeypatch):
    # A chat message and a New question arriving together could both find no live sitting and both
    # start one; the second hid the first (live, but no longer last: never shown, never stoppable).
    # The sitting joins through conversations.joined_by (the one road, agents/work.py, issue #46).
    from webapp.server import conversations as app_module

    client = _client(tmp_path, _concierge([]), new_question_pipeline=_new_question_pipeline([]))
    conversation_id = _conversation(client)
    held = []
    real_add = app_module.add_sitting

    def add_and_check(state, conversation, sitting_id, **kwargs):
        held.append(state.conversations.delivery_lock(conversation["id"]).locked())
        return real_add(state, conversation, sitting_id, **kwargs)

    monkeypatch.setattr(app_module, "add_sitting", add_and_check)
    answer = client.post("/api/new-question", json={"bank_name": "Bank", "description": "Expand (x+1)^2",
                                                    "conversation_id": conversation_id})
    assert answer.status_code == 201, answer.text
    assert held == [True]
    assert not client.app.state.conversations.delivery_lock(conversation_id).locked(), "let go afterwards"
    client.post(f"/api/sittings/{answer.json()['id']}/commands", json={"type": "stop", "client_id": "stop-1"})


def test_the_list_says_whether_an_ai_key_is_set_up(tmp_path):
    # A tab with no conversation yet reads it here (the dock's no-key line on the desktop app).
    assert _client(tmp_path, _concierge([]), has_key=False).get("/api/conversations").json()["ai_ready"] is False
    assert _client(tmp_path, _concierge([])).get("/api/conversations").json()["ai_ready"] is True


# --- the UI restructure (docs/ui_restructure.md 8.6, 2026-10-30) ----------------------------------


def test_a_sitting_the_person_stopped_is_not_marked_replaced(tmp_path):
    # Only a sitting the app stopped to make room for a new question says "Ended when you started
    # a new question"; one the person stopped themselves keeps "Stopped by you".
    client = _client(tmp_path, _concierge([]), new_question_pipeline=_new_question_pipeline([]))
    conversation_id = _conversation(client)
    concierge = _say(client, conversation_id, "hello").json()["state"]["id"]
    _waiting(client, concierge)
    client.post(f"/api/sittings/{concierge}/commands", json={"type": "stop", "client_id": "stop-1"})
    _wait_for(client, concierge, "stopped")
    assert client.get(f"/api/conversations/{conversation_id}").json()["sittings"] == [{"id": concierge, "live": False}]


def test_the_list_names_each_conversations_sittings(tmp_path):
    # The page of a question being written with the AI, opened in a fresh tab, finds its conversation
    # in this list, so its chat column follows it (walk S1 #1: it stayed on the list of old chats).
    client = _client(tmp_path, _concierge([]), new_question_pipeline=_new_question_pipeline([]))
    conversation_id = _conversation(client)
    answer = client.post("/api/new-question", json={"bank_name": "Bank", "description": "Expand (x+1)^2",
                                                    "conversation_id": conversation_id})
    planner = answer.json()["id"]
    listed = {c["id"]: c for c in client.get("/api/conversations").json()["conversations"]}
    assert listed[conversation_id]["sittings"] == [planner]
    # What it is doing, for the top bar's list of everything at work (issue #38).
    now = listed[conversation_id]["now"]
    assert now["sitting"] == planner and now["state"] in ("created", "working", "waiting_for_user")
    client.post(f"/api/sittings/{planner}/commands", json={"type": "stop", "client_id": "stop-1"})
    _wait_for(client, planner, "stopped")
    listed = {c["id"]: c for c in client.get("/api/conversations").json()["conversations"]}
    assert listed[conversation_id]["now"] is None


def test_the_chat_reads_the_plan_headings_in_the_same_plain_words_as_the_plan_editor():
    # A plan inside a Planner's message is a short card in plain words (walk: "RANDOMIZATION
    # (negotiable)" in raw capitals); its words are a copy of the server's, kept the same here.
    import re
    from pathlib import Path

    from agents.question_plan import PLAN_LABELS

    source = (Path(__file__).resolve().parent.parent / "webapp" / "web" / "src" / "chat" / "transcript.ts").read_text(encoding="utf-8")
    block = source[source.index("export const PLAN_LABELS"):]
    block = block[:block.index("};")]
    assert dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', block)) == PLAN_LABELS


def test_a_long_first_message_is_titled_at_a_whole_word():
    # Past conversations showed "...with two whole-number r" (the polish batch's checker, 2026-10-31).
    long = "Students factorise a monic quadratic with two whole-number roots, then check by expanding"
    title = conversations._title_from(long)
    assert title == "Students factorise a monic quadratic with two whole-number…"
    assert len(title) <= conversations.TITLE_CHARS
    assert conversations._title_from("  Expand   a square ") == "Expand a square"
    assert conversations._title_from("x" * 80) == "x" * (conversations.TITLE_CHARS - 1) + "…"


def test_the_guides_hand_over_puts_the_planner_in_the_same_conversation_with_one_line(tmp_path):
    # The one road (issue #46): the Guide's hand-over starts the Planner in a sitting of its own, in the
    # same conversation, followed by the scheduler; the Planner reads the app's words, the chat shows a line.
    from types import SimpleNamespace

    from agents import batch as batches
    from webapp.server.run_host import HANDED_OVER_LINE
    planner_heard = []
    client = _client(tmp_path, _concierge([]), new_question_pipeline=_new_question_pipeline(planner_heard))
    conversation_id = _conversation(client)
    start = conversations.guide_starter(client.app.state, conversation_id, ())
    planner = start(SimpleNamespace(bank_name="Bank", relative_path="algebra/q.xml", save_path="",
                                    resume_branch="question-edit/q", user_language="Italian"))

    conversation = client.get(f"/api/conversations/{conversation_id}").json()
    assert [s["id"] for s in conversation["sittings"]] == [planner]
    assert _until(lambda: planner_heard)
    assert planner_heard[0].startswith(conversations.GUIDE_HAND_OVER) and "reply in Italian" in planner_heard[0]
    host = client.app.state.host
    assert _until(lambda: any(HANDED_OVER_LINE in str(e.data) for e in host.events_after(planner, 0)))
    [item] = batches.store().all()
    assert item.single and (item.questions[0].sitting, item.questions[0].branch) == (planner, "question-edit/q")
    client.post(f"/api/sittings/{planner}/commands", json={"type": "stop", "client_id": "stop-1"})


def test_a_new_question_from_the_guide_starts_with_the_persons_request_and_no_draft_yet(tmp_path):
    # start_new_question (the one road's condition 2): no issue, no branch; the Planner's first step makes the draft.
    from types import SimpleNamespace

    from agents import batch as batches
    planner_heard = []
    client = _client(tmp_path, _concierge([]), new_question_pipeline=_new_question_pipeline(planner_heard))
    conversation_id = _conversation(client)
    start = conversations.guide_starter(client.app.state, conversation_id, ())
    planner = start(SimpleNamespace(bank_name="Bank", relative_path="algebra/congruence.xml", save_path="algebra/congruence.xml",
                                    resume_branch="", user_language="", request="Solve ax = b mod n."))
    assert _until(lambda: planner_heard)
    assert planner_heard[0] == conversations.GUIDE_HAND_OVER_NEW.format(request="Solve ax = b mod n.")
    [item] = batches.store().all()
    assert item.single and item.questions[0].branch == "" and item.questions[0].mode == "NEW"
    client.post(f"/api/sittings/{planner}/commands", json={"type": "stop", "client_id": "stop-1"})
