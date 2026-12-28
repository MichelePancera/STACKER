"""
The materials routes (agents/materials.py in the web app, 2026-10-12): list,
add (private, or shared with the bank as a commit to its main), remove, the
text an assistant reads, search, and a message pointing to a material. On the
real throwaway git bank; the image reader is a fake.
"""

import base64

from fastapi.testclient import TestClient

from agents.session import new_session
from tests.test_materials import make_pdf
from tests.test_webapp_server import FakeBrowser, _command, _new_sitting, _until, _wait_for
from webapp.server.app import create_app
from webapp.server.run_host import InProcessRunHost


def _client(tmp_path, bank, pipeline=None):
    count = iter(range(1000))
    host = InProcessRunHost(pipeline=pipeline or (lambda: input("You: ")),
                            new_session=lambda: new_session(log_path=str(tmp_path / f"s{next(count)}.jsonl")))
    app = create_app(host=host, new_browser=FakeBrowser, transcribe=lambda data, name: f"Testo di {name}",
                     bank_root=lambda name: bank, stream_seconds=0.4, keepalive_seconds=0.1)
    return TestClient(app)


def _add(client, filename, data, scope="private"):
    return client.post("/api/banks/Bank/materials", json={"filename": filename, "data": base64.b64encode(data).decode(), "scope": scope})


def test_add_list_read_search_and_remove(tmp_path, bank):
    client = _client(tmp_path, bank)

    assert _add(client, "cap3.pdf", make_pdf(["Capitolo 3", "Esercizio 4: Gram-Schmidt"]), "shared").status_code == 201
    assert _add(client, "foto.png", b"img").json()["name"] == "private/foto.png"

    listed = client.get("/api/banks/Bank/materials").json()["materials"]
    assert [(m["name"], m["scope"], m["pages"], m["state"]) for m in listed] == [
        ("shared/cap3.pdf", "shared", 2, "ready"), ("private/foto.png", "private", 1, "ready")]

    text = client.get("/api/banks/Bank/materials/text", params={"name": "private/foto.png"}).json()
    assert text["pages"] == ["Testo di foto.png"]

    found = client.get("/api/banks/Bank/materials/search", params={"q": "gram schmidt"}).json()
    assert found["total"] == 1 and found["hits"][0]["name"] == "shared/cap3.pdf" and found["hits"][0]["page"] == 2

    assert client.delete("/api/banks/Bank/materials", params={"name": "shared/cap3.pdf"}).status_code == 200
    assert [m["name"] for m in client.get("/api/banks/Bank/materials").json()["materials"]] == ["private/foto.png"]


def test_a_file_that_cant_be_a_material_is_refused_in_plain_words(tmp_path, bank):
    client = _client(tmp_path, bank)
    response = _add(client, "programma.exe", b"MZ")
    assert response.status_code == 422 and "PDF, Word" in response.json()["detail"]
    assert client.post("/api/banks/Bank/materials", json={"filename": "a.txt", "data": "%%%"}).status_code == 422
    assert client.get("/api/banks/Nope/materials").status_code == 404


def test_a_push_github_refuses_says_nothing_changed(tmp_path, bank, monkeypatch):
    from agents import question_bank

    def refused(*args, **kwargs):
        raise RuntimeError("Command failed: git push origin main\nremote: Permission denied")

    monkeypatch.setattr(question_bank, "write_repo_files_bytes", refused)
    response = _add(_client(tmp_path, bank), "a.txt", b"note", "shared")
    assert response.status_code == 502 and "nothing changed in the bank" in response.json()["detail"]
    assert "Permission denied" not in response.text


def test_a_reply_can_point_to_a_material_and_an_unknown_one_is_refused(tmp_path, bank):
    heard = []
    client = _client(tmp_path, bank, pipeline=lambda: heard.append(input("You: ")))
    _add(client, "note.md", b"Teorema spettrale")
    sitting = _new_sitting(client)
    client.post(f"/api/sittings/{sitting}/start")
    _wait_for(client, sitting, "waiting_for_user", "chat")

    assert _command(client, sitting, "reply", "c0", text="x", materials=["private/nope.md"]).status_code == 422
    assert _command(client, sitting, "reply", "c1", text="Make a question from exercise 2",
                    materials=["private/note.md"]).status_code == 200
    assert _until(lambda: heard == [
        'Make a question from exercise 2\n\n[Material "private/note.md": read it with read_material]'])


def test_a_file_attached_in_the_chat_keeps_another_of_the_same_name(tmp_path, bank):
    """The paperclip adds a document to the materials (2026-12-28): last week's "sheet.txt" must not be written over."""
    client = _client(tmp_path, bank)

    def attach(data):
        return client.post("/api/banks/Bank/materials", json={
            "filename": "sheet.txt", "data": base64.b64encode(data).decode(), "scope": "private", "keep": True}).json()["name"]
    assert attach(b"Week one") == "private/sheet.txt"
    assert attach(b"Week two") == "private/sheet 2.txt"
    assert attach(b"Week one") == "private/sheet.txt", "the same file again is the same material"
