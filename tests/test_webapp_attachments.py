"""
Images on a message in the web app (plan decision 41, 2026-10-12): /api/transcribe
reads an image into text once, and a reply or a New question carries that text
(never the image) to the agent, in agents/attachments.py's block. The reader is
a fake here: no model, nothing billed.
"""

import base64

from fastapi.testclient import TestClient

from agents.attachments import ImageRefused
from agents.session import current_session, new_session
from tests.test_attachments import JPEG_BYTES, PNG_BYTES
from tests.test_webapp_agents import _ai_client
from tests.test_webapp_server import FakeBrowser, _command, _new_sitting, _until, _wait_for
from webapp.server.app import MAX_IMAGES_PER_MESSAGE, create_app
from webapp.server.run_host import InProcessRunHost


def _client(tmp_path, transcribe, pipeline=None):
    count = iter(range(1000))
    host = InProcessRunHost(pipeline=pipeline or (lambda: input("You: ")),
                            new_session=lambda: new_session(log_path=str(tmp_path / f"s{next(count)}.jsonl")))
    return TestClient(create_app(host=host, new_browser=FakeBrowser, transcribe=transcribe,
                                 stream_seconds=0.4, keepalive_seconds=0.1))


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


# --- /api/transcribe ---------------------------------------------------------------


def test_an_image_comes_back_as_its_text_and_its_name(tmp_path):
    seen = []

    def reader(data, filename):
        seen.append((data, filename, current_session().log_path))
        return "Esercizio 1. Calcola x."

    response = _client(tmp_path, reader).post("/api/transcribe", json={"filename": "C:\\foto\\es1.jpg", "data": _b64(JPEG_BYTES)})

    assert response.status_code == 200, response.text
    assert response.json() == {"name": "es1.jpg", "text": "Esercizio 1. Calcola x."}
    # The reader got the bytes, in a session of its own that keeps no log file
    # (so nothing shows in any chat, and no stray log file is written).
    assert seen == [(JPEG_BYTES, "C:\\foto\\es1.jpg", None)]


def test_a_file_that_isnt_png_or_jpeg_is_refused_before_the_reader_runs(tmp_path):
    seen = []
    client = _client(tmp_path, lambda data, name: seen.append(name) or "x")

    response = client.post("/api/transcribe", json={"filename": "a.gif", "data": _b64(b"GIF89a....")})

    assert response.status_code == 422 and "Only PNG and JPEG" in response.json()["detail"]
    assert seen == []


def test_broken_base64_and_an_oversized_image_are_refused(tmp_path):
    client = _client(tmp_path, lambda data, name: "x")
    assert client.post("/api/transcribe", json={"data": "not base64!!"}).status_code == 422
    assert client.post("/api/transcribe", json={"data": "A" * 6_000_000}).status_code == 413


def test_the_reader_s_own_refusal_is_said_in_its_words(tmp_path):
    def reader(data, name):
        raise ImageRefused("Reading an image needs an Anthropic or an xAI key. Add one in Settings.")

    response = _client(tmp_path, reader).post("/api/transcribe", json={"data": _b64(PNG_BYTES)})
    assert response.status_code == 422 and "Add one in Settings" in response.json()["detail"]


def test_an_ai_service_failure_says_nothing_was_sent_and_leaks_no_detail(tmp_path):
    def reader(data, name):
        raise RuntimeError("401 invalid x-api-key sk-ant-SECRET")

    response = _client(tmp_path, reader).post("/api/transcribe", json={"data": _b64(PNG_BYTES)})
    assert response.status_code == 502
    assert "Nothing was sent" in response.json()["detail"] and "SECRET" not in response.text


# --- The text travels with a message ---------------------------------------------------


def test_a_reply_carries_each_image_s_text_after_the_typed_words(tmp_path):
    heard = []
    client = _client(tmp_path, lambda data, name: "x", pipeline=lambda: heard.append(input("You: ")))
    sitting = _new_sitting(client)
    client.post(f"/api/sittings/{sitting}/start")
    _wait_for(client, sitting, "waiting_for_user", "chat")

    response = _command(client, sitting, "reply", "c1", text="Make it a STACK question",
                        images=[{"name": "es1.jpg", "text": "Calcola \\(x^2\\)."}, {"name": "empty.png", "text": "  "}])

    assert response.status_code == 200, response.text
    assert _until(lambda: heard)
    assert heard == ['Make it a STACK question\n\n[Image "es1.jpg", transcribed by AI]\nCalcola \\(x^2\\).\n[End of image]']


def test_a_reply_can_be_only_an_image(tmp_path):
    heard = []
    client = _client(tmp_path, lambda data, name: "x", pipeline=lambda: heard.append(input("You: ")))
    sitting = _new_sitting(client)
    client.post(f"/api/sittings/{sitting}/start")
    _wait_for(client, sitting, "waiting_for_user", "chat")

    assert _command(client, sitting, "reply", "c1", text="", images=[{"name": "es.png", "text": "Testo"}]).status_code == 200
    assert _until(lambda: heard == ['[Image "es.png", transcribed by AI]\nTesto\n[End of image]'])


def test_too_many_images_on_one_message_are_refused(tmp_path):
    client = _client(tmp_path, lambda data, name: "x")
    sitting = _new_sitting(client)
    client.post(f"/api/sittings/{sitting}/start")
    _wait_for(client, sitting, "waiting_for_user", "chat")
    images = [{"name": f"{n}.png", "text": "t"} for n in range(MAX_IMAGES_PER_MESSAGE + 1)]
    assert _command(client, sitting, "reply", "c1", text="x", images=images).status_code == 422


def test_a_new_question_from_a_photo_alone_is_named_from_the_photo_s_text(tmp_path):
    heard = []
    client = _ai_client(tmp_path, heard)

    response = client.post("/api/new-question", json={
        "bank_name": "Bank", "category": "algebra", "description": "",
        "images": [{"name": "es1.jpg", "text": "Factorise the quadratic x^2-5x+6."}],
    })

    assert response.status_code == 201, response.text
    assert _until(lambda: heard == ['[Image "es1.jpg", transcribed by AI]\nFactorise the quadratic x^2-5x+6.\n[End of image]'])
    state = client.get(f"/api/sittings/{response.json()['id']}").json()
    assert state["conversation"]["question"]["relative_path"] == "algebra/factorise_quadratic_x_2_5x_6.xml"


def test_a_new_question_with_only_empty_image_texts_starts_nothing(tmp_path):
    client = _ai_client(tmp_path, [])
    response = client.post("/api/new-question", json={"bank_name": "Bank", "description": " ",
                                                      "images": [{"name": "a.png", "text": " "}]})
    assert response.status_code == 422
    assert client.get("/api/sittings").json()["sittings"] == []
