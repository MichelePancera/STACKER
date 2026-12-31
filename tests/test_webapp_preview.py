"""
webapp/server/preview.py, the STACK preview routes (tech plan section 8.1,
2026-10-07), the bank list's title/category/layout fields, and the
stand-in server (webapp/server/standin.py). No Docker, no network: the
STACK-API is the stand-in one, recording what it was asked.
"""

import json
import os
import subprocess
import threading
import time
from types import SimpleNamespace

import pytest
import requests
from fastapi.testclient import TestClient

from agents import editor_store
from agents.app_service import BankBrowser, question_category, question_histories
from agents.question_bank import QuestionVersion
from agents.session import new_session
from tests.conftest import write_gitsync_question, write_question
from tests.test_session_draft import QUESTION_XML
from tests.test_webapp_server import FakeBrowser
from webapp.server import preview
from webapp.server.app import create_app
from webapp.server.run_host import InProcessRunHost
from webapp.server.standin import StandinStackApi, create_standin_app, stack_question

ON_THIS_MACHINE = ("127.0.0.1", 50000)

PLOT_XML = stack_question(
    "Parabola", "<p>{@plot(x^2-a,[x,-3,3])@}</p><p>[[input:ans1]] [[validation:ans1]]</p>",
    "ta1: 1+rand(4); a: ta1^2;", "ta1")

BILINGUAL_XML = stack_question(
    "Limit", "[[lang code='en']]<p>Find {@a@}.</p>[[/lang]][[lang code='it']]<p>Trova {@a@}.</p>[[/lang]]"
             "<p>[[input:ans1]] [[validation:ans1]]</p>",
    "a: 2+rand(5); ta1: a;", "ta1", seeds=[4, 9])


def _client(tmp_path, stack_api=None, loopback_only=True, client=ON_THIS_MACHINE):
    count = iter(range(1000))
    host = InProcessRunHost(pipeline=lambda: input("You: "),
                            new_session=lambda: new_session(log_path=str(tmp_path / f"s{next(count)}.jsonl")))
    app = create_app(host=host, new_browser=FakeBrowser, stack_api=stack_api or StandinStackApi(),
                     preview_loopback_only=loopback_only)
    return TestClient(app, client=client)


def _prepare(client, xml):
    response = client.post("/api/preview/prepare", json={"xml": xml})
    assert response.status_code == 200, response.text
    return response.json()


# --- prepare --------------------------------------------------------------------------------


def test_prepare_from_xml_answers_id_seeds_languages_and_title(tmp_path):
    client = _client(tmp_path)
    prepared = _prepare(client, BILINGUAL_XML)
    assert prepared == {"preview_id": __import__("hashlib").sha256(BILINGUAL_XML.encode()).hexdigest(),
                        "seeds": [4, 9], "languages": ["en", "it"], "title": "Limit"}
    assert _prepare(client, QUESTION_XML)["seeds"] == [1], "a question deploying no seed still has one to show"


def test_prepare_from_a_record_on_a_sitting(tmp_path):
    client = _client(tmp_path)
    sitting_id = client.post("/api/sittings").json()["id"]
    seq = client.post(f"/api/sittings/{sitting_id}/preview",
                      json={"bank_name": "Bank", "relative_path": "algebra/sample/sample.xml"}).json()["seq"]
    response = client.post("/api/preview/prepare", json={"reference": {"sitting_id": sitting_id, "seq": seq}})
    assert response.status_code == 200 and response.json()["title"] == "Sample"
    assert client.post("/api/preview/prepare", json={"reference": {"sitting_id": "nope", "seq": 1}}).status_code == 404
    assert client.post("/api/preview/prepare",
                       json={"reference": {"sitting_id": sitting_id, "seq": 999}}).status_code == 404
    both = client.post("/api/preview/prepare", json={"xml": QUESTION_XML,
                                                     "reference": {"sitting_id": sitting_id, "seq": seq}})
    assert both.status_code == 422 and client.post("/api/preview/prepare", json={}).status_code == 422


def test_prepare_asks_the_permission_check_for_the_referenced_sitting(tmp_path):
    """A sitting of another workspace can't be previewed by reference, even with a workspace the asker is in."""
    from webapp.server import foundations
    from webapp.server.foundations import Account, Directory, Workspace

    directory = Directory(accounts=[foundations.local_account(), Account(id="someone", name="Someone")],
                          workspaces=[foundations.local_workspace(),
                                      Workspace(id="theirs", name="Theirs", member_ids=frozenset({"someone"}))])
    host = InProcessRunHost(pipeline=lambda: None, new_session=lambda: new_session(log_path=str(tmp_path / "s.jsonl")))
    client = TestClient(create_app(host=host, directory=directory, new_browser=FakeBrowser,
                                   stack_api=StandinStackApi()), client=ON_THIS_MACHINE)
    theirs = host.create("someone", "theirs")
    response = client.post("/api/preview/prepare", json={"reference": {"sitting_id": theirs, "seq": 1}})
    assert response.status_code == 403


@pytest.mark.parametrize("xml, says", [
    ('<?xml version="1.0"?><!DOCTYPE q [<!ENTITY x SYSTEM "file:///etc/passwd">]><quiz>&x;</quiz>', "DOCTYPE"),
    ("<quiz><question type='stack'><name><text>Half</text></name>", "doesn't parse"),
    ("<quiz><question type='multichoice'></question></quiz>", "no STACK question"),
])
def test_xml_that_cant_be_previewed_is_refused_with_the_reason(tmp_path, xml, says):
    stack_api = StandinStackApi()
    response = _client(tmp_path, stack_api).post("/api/preview/prepare", json={"xml": xml})
    assert response.status_code == 422 and says in response.json()["detail"]
    assert stack_api.calls == [], "nothing reaches STACK"


# --- render, validate, grade ------------------------------------------------------------------


def test_what_was_checked_is_said_once_for_each_text_and_again_when_stack_was_down(tmp_path, monkeypatch):
    """"It passed" left lecturers asking what had been checked (2026-12-30)."""
    asked, engine = [], StandinStackApi(down=True)
    monkeypatch.setattr("agents.editor_store.StackApiClient", lambda: SimpleNamespace(
        check_question=lambda xml: asked.append(xml) or engine.check_question(xml)))
    client = _client(tmp_path)
    preview_id = _prepare(client, QUESTION_XML)["preview_id"]

    def said():
        return client.get("/api/preview/checked", params={"preview_id": preview_id}).json()
    assert said()["unreachable"] is True
    engine.down = False
    assert said()["passed"] is True and said()["tried"] == {"variants": [], "tests": []}
    assert len(asked) == 2, "an answer is kept, no answer is not"
    assert client.get("/api/preview/checked", params={"preview_id": "gone"}).status_code == 410


def test_how_it_is_marked_reads_the_question_s_own_trees(tmp_path):
    """A STACK expert reads the trees where the question is, not in the editor (2026-12-30)."""
    client = _client(tmp_path)
    preview_id = _prepare(client, QUESTION_XML)["preview_id"]
    answer = client.get("/api/preview/marking", params={"preview_id": preview_id}).json()
    trees = answer["trees"]
    assert answer["variables"] and answer["variables"] in QUESTION_XML.replace("&gt;", ">"), "the variables stand with the trees, as written"
    assert [t["name"] for t in trees] and all(t["nodes"] for t in trees)
    first = trees[0]["nodes"][0]
    assert first["number"] == "1" and first["test"] and first["yes"]["marks"] == "1" and first["no"]["marks"] == "0"
    assert client.get("/api/preview/marking", params={"preview_id": "gone"}).status_code == 410


def test_a_node_that_goes_on_without_a_mark_says_no_mark():
    from agents.marking_table import _branch
    from agents.question_model import NamedContent, PrtBranchModel
    on = _branch(PrtBranchModel(score_mode="+", score="0.0000000", next_node="1"), False)
    assert on == {"marks": "", "next": "2", "feedback": ""}
    less = _branch(PrtBranchModel(score_mode="-", score="0.5000000", next_node="-1"), True)
    assert less["marks"] == "- 0.5" and less["next"] is None


def test_render_validate_and_grade_send_the_prepared_question(tmp_path):
    stack_api = StandinStackApi()
    client = _client(tmp_path, stack_api)
    preview_id = _prepare(client, BILINGUAL_XML)["preview_id"]

    rendered = client.post("/api/preview/render", json={"preview_id": preview_id, "seed": 9, "language": "it"})
    assert rendered.status_code == 200, rendered.text
    route, body = stack_api.calls[-1]
    assert route == "render" and body["seed"] == 9 and body["readOnly"] is False
    assert body["renderInputs"] == preview.RENDER_INPUTS_PREFIX and body["answers"] == {}
    definition = body["questionDefinition"]
    assert definition.startswith("<quiz>\n<question type=\"stack\">") and definition.endswith("</question>\n</quiz>")
    assert definition.count("<deployedseed>") == 1 and "<deployedseed>9</deployedseed>" in definition
    assert "[[lang code='it,en']]<p>Trova" in definition, "Italian chosen: its blocks are the ones STACK shows"
    reply = rendered.json()
    assert "Trova" in reply["questionrender"] and "[[input:ans1]]" in reply["questionrender"]
    assert 'name="stackapi_input_ans1"' in reply["questioninputs"]["ans1"]["render"]
    assert reply["questionseed"] == 9

    first = client.post("/api/preview/render", json={"preview_id": preview_id}).json()
    assert stack_api.calls[-1][1]["seed"] == 4 and first["questionseed"] == 4, "no seed asked: the first deployed one"

    answer = first["questioninputs"]["ans1"]["samplesolution"]["ans1"]
    validated = client.post("/api/preview/validate", json={"preview_id": preview_id, "seed": 4,
                                                           "answers": {"ans1": answer}, "inputName": "ans1"})
    assert validated.status_code == 200 and "interpreted as follows" in validated.json()["validation"]
    assert stack_api.calls[-1][0] == "validate" and stack_api.calls[-1][1]["inputName"] == "ans1"
    assert stack_api.calls[-1][1]["answers"] == {"ans1": answer}

    graded = client.post("/api/preview/grade", json={"preview_id": preview_id, "seed": 4, "answers": {"ans1": answer}})
    assert graded.status_code == 200 and graded.json()["score"] == 1 and graded.json()["scores"]["prt1"] == 1
    assert stack_api.calls[-1][0] == "grade" and stack_api.calls[-1][1]["seed"] == 4
    wrong = client.post("/api/preview/grade", json={"preview_id": preview_id, "seed": 4, "answers": {"ans1": "1000"}})
    assert wrong.json()["score"] == 0

    assert client.post("/api/preview/render", json={"preview_id": preview_id, "language": "de"}).status_code == 422
    assert BILINGUAL_XML.count("<deployedseed>") == 2, "the kept question is never changed"


def test_an_unknown_preview_id_is_gone(tmp_path):
    client = _client(tmp_path)
    for route, body in (("render", {}), ("validate", {"seed": 1, "inputName": "ans1"}), ("grade", {"seed": 1})):
        response = client.post(f"/api/preview/{route}", json={"preview_id": "f" * 64, **body})
        assert response.status_code == 410 and response.json()["detail"] == "The preview expired: prepare it again."


def test_only_the_last_prepared_questions_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "KEPT_QUESTIONS", 2)
    client = _client(tmp_path)
    ids = [_prepare(client, QUESTION_XML.replace("Sample", f"Sample {n}"))["preview_id"] for n in range(3)]
    assert client.post("/api/preview/render", json={"preview_id": ids[0]}).status_code == 410
    assert client.post("/api/preview/render", json={"preview_id": ids[2]}).status_code == 200


def test_a_plot_is_fetched_once_and_served_from_memory(tmp_path):
    stack_api = StandinStackApi()
    client = _client(tmp_path, stack_api)
    preview_id = _prepare(client, PLOT_XML)["preview_id"]
    first = client.post("/api/preview/render", json={"preview_id": preview_id, "seed": 2}).json()
    again = client.post("/api/preview/render", json={"preview_id": preview_id, "seed": 2}).json()
    (name, url), = first["questionassets"].items()
    assert name in first["questionrender"], "the name the page replaces, as stackapicalls.js does"
    assert url.startswith("/api/preview/plots/") and url.endswith(".svg") and again["questionassets"] == {name: url}
    assert len(stack_api.plot_fetches) == 1, "fetched once"

    served = client.get(url)
    assert served.status_code == 200 and served.content.startswith(b"<svg")
    assert served.headers["content-type"] == "image/svg+xml"
    assert "immutable" in served.headers["cache-control"]
    assert "default-src 'none'" in served.headers["content-security-policy"]
    assert len(stack_api.plot_fetches) == 1, "served from memory, not fetched again"
    assert client.get("/api/preview/plots/" + "0" * 64 + ".svg").status_code == 404
    assert client.get("/api/preview/plots/..%2Fsecret").status_code == 404

    no_plot = client.post("/api/preview/render", json={"preview_id": _prepare(client, QUESTION_XML)["preview_id"]})
    assert no_plot.json()["questionassets"] == [], "PHP's empty object ([]) is passed on as it is"


# --- renders kept on disk (PreviewStore) ------------------------------------------------------


def _stored_client(tmp_path, folder, stack_api):
    """A server keeping renders in `folder`, as the desktop app keeps them in the person's data folder."""
    count = iter(range(1000))
    host = InProcessRunHost(pipeline=lambda: input("You: "),
                            new_session=lambda: new_session(log_path=str(tmp_path / f"s{next(count)}.jsonl")))
    return TestClient(create_app(host=host, new_browser=FakeBrowser, stack_api=stack_api, preview_store_dir=str(folder)),
                      client=ON_THIS_MACHINE)


def test_a_render_kept_on_disk_shows_after_a_restart_with_its_plot(tmp_path):
    """
    Michele, 2026-11-11: "i want to be able to save the preview". A render,
    plots and all, is kept on disk, and a new server (the app opened again)
    answers it without asking STACK; the plot is served from disk too.
    """
    folder = tmp_path / "previews"
    first_stack = StandinStackApi()
    before = _stored_client(tmp_path, folder, first_stack)
    preview_id = _prepare(before, PLOT_XML)["preview_id"]
    shown = before.post("/api/preview/render", json={"preview_id": preview_id, "seed": 2}).json()
    (_, url), = shown["questionassets"].items()
    assert len(list((folder / "renders").iterdir())) == 1 and len(list((folder / "plots").iterdir())) == 1

    second_stack = StandinStackApi()
    after = _stored_client(tmp_path, folder, second_stack)
    assert _prepare(after, PLOT_XML)["preview_id"] == preview_id
    again = after.post("/api/preview/render", json={"preview_id": preview_id, "seed": 2})
    assert again.status_code == 200 and again.json() == shown
    assert second_stack.calls == [] and second_stack.plot_fetches == [], "STACK not asked after the restart"
    served = after.get(url)
    assert served.status_code == 200 and served.content.startswith(b"<svg")

    # Another variant was never rendered: STACK is asked, as always.
    assert after.post("/api/preview/render", json={"preview_id": preview_id, "seed": 3}).status_code == 200
    assert len(second_stack.calls) == 1


def test_a_render_on_disk_isnt_used_for_another_stack_server_or_without_its_plot(tmp_path):
    folder = tmp_path / "previews"
    _stored_client(tmp_path, folder, StandinStackApi())
    client = _stored_client(tmp_path, folder, StandinStackApi())
    preview_id = _prepare(client, PLOT_XML)["preview_id"]
    client.post("/api/preview/render", json={"preview_id": preview_id, "seed": 2})

    other = StandinStackApi()
    other.base_url = "https://stack.elsewhere.example"
    elsewhere = _stored_client(tmp_path, folder, other)
    _prepare(elsewhere, PLOT_XML)
    elsewhere.post("/api/preview/render", json={"preview_id": preview_id, "seed": 2})
    assert len(other.calls) == 1, "another STACK server renders afresh"

    for plot in (folder / "plots").iterdir():
        plot.unlink()
    plotless = StandinStackApi()
    restarted = _stored_client(tmp_path, folder, plotless)
    _prepare(restarted, PLOT_XML)
    reply = restarted.post("/api/preview/render", json={"preview_id": preview_id, "seed": 2})
    assert reply.status_code == 200 and len(plotless.calls) == 1, "its plot gone: rendered and fetched again"
    (_, url), = reply.json()["questionassets"].items()
    assert restarted.get(url).status_code == 200


def test_the_disk_keeps_only_the_renders_used_last(tmp_path, monkeypatch):
    monkeypatch.setattr(preview, "KEPT_ON_DISK_RENDERS", 2)
    monkeypatch.setattr(preview, "_PRUNE_EVERY", 1)
    folder = tmp_path / "previews"
    client = _stored_client(tmp_path, folder, StandinStackApi())
    for n in range(4):
        preview_id = _prepare(client, QUESTION_XML.replace("Sample", f"Sample {n}"))["preview_id"]
        client.post("/api/preview/render", json={"preview_id": preview_id})
        time.sleep(0.05)   # distinct times on disk
    assert len(list((folder / "renders").iterdir())) == 2


def test_without_a_folder_nothing_is_kept_on_disk(tmp_path):
    client = _client(tmp_path)
    assert client.app.state.preview_store is None
    preview_id = _prepare(client, PLOT_XML)["preview_id"]
    assert client.post("/api/preview/render", json={"preview_id": preview_id, "seed": 2}).status_code == 200
    assert not any(tmp_path.rglob("renders"))


WIDGET_PAGE = (
    '<html><head><link href="/cors.php?name=jsxgraph.min.css" rel="stylesheet"></link>'
    '<script>const FRAME_ID = "stack-iframe-1";</script>'
    '<script type="text/javascript" src="https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-mml-chtml.js?config=X"></script>'
    '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/bootstrap@5.3.1/dist/css/bootstrap.min.css">'
    '<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/4.7.0/css/font-awesome.min.css">'
    "</head><body><script type=\"module\">import stack_js from '/cors.php?name=stackjsiframe.min.js';</script></body></html>")


class WidgetStack(StandinStackApi):
    """Answers every render, validate and grade with one JSXGraph widget, as STACK sends it (2026-10-13, measured)."""

    def post(self, route, body):
        reply = super().post(route, body)
        reply["iframes"] = [["stack-iframe-1", WIDGET_PAGE, "stack-iframe-holder-1", "STACK JSXGraph 1", False, False]]
        return reply


def test_a_widget_is_served_from_here_with_stacks_files_and_our_mathjax(tmp_path):
    """
    2026-10-13 (Michele: the preview said it couldn't show the interactive part).
    The widget's page is kept and named by address: a srcdoc frame would inherit
    the preview frame's policy and refuse the widget's own scripts.
    """
    stack_api = WidgetStack()
    client = _client(tmp_path, stack_api)
    preview_id = _prepare(client, QUESTION_XML)["preview_id"]
    replies = [client.post("/api/preview/render", json={"preview_id": preview_id}).json(),
               client.post("/api/preview/render", json={"preview_id": preview_id}).json(),   # from memory
               client.post("/api/preview/validate", json={"preview_id": preview_id, "seed": 1, "answers": {"ans1": "1"},
                                                          "inputName": "ans1"}).json(),
               client.post("/api/preview/grade", json={"preview_id": preview_id, "seed": 1, "answers": {"ans1": "1"}}).json()]
    for reply in replies:
        (frame,) = reply["iframes"]
        assert frame[0] == "stack-iframe-1" and frame[2:] == ["stack-iframe-holder-1", "STACK JSXGraph 1", False, False]
        assert frame[1] == replies[0]["iframes"][0][1] and frame[1].startswith("/stackjs/widget/")

    page = client.get(replies[0]["iframes"][0][1], headers={"Origin": "null"})
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "/cors.php" not in page.text and "/stackjs/stackjsiframe.min.js" in page.text and "/stackjs/jsxgraph.min.css" in page.text
    assert "cdn.jsdelivr" not in page.text and "cloudflare" not in page.text, "no public CDN (tech plan 8.1)"
    assert page.text.count('<link href="/preview/widget.css" rel="stylesheet">') == 1, "Bootstrap's and Font Awesome's classes, once"
    assert '<script src="/mathjax/MathJax.js?config=TeX-MML-AM_CHTML"></script>' in page.text
    policy = page.headers["content-security-policy"]
    assert "connect-src 'none'" in policy and "script-src 'self' 'unsafe-inline'" in policy and "default-src 'none'" in policy
    assert client.get("/stackjs/widget/" + "0" * 64 + ".html").status_code == 404
    assert client.get("/stackjs/widget/..%2Fsecret.html").status_code == 404


def test_stacks_widget_files_are_fetched_once_and_open_to_a_frame_with_no_origin(tmp_path):
    stack_api = StandinStackApi()
    client = _client(tmp_path, stack_api)
    for _ in range(2):
        script = client.get("/stackjs/stackjsiframe.min.js", headers={"Origin": "null"})
        assert script.status_code == 200 and script.headers["content-type"].startswith("text/javascript")
        assert script.headers["access-control-allow-origin"] == "*", "an ES module from a frame with no origin needs it"
    assert client.get("/stackjs/jsxgraph.min.css").headers["content-type"].startswith("text/css")
    assert stack_api.library_fetches == ["stackjsiframe.min.js", "jsxgraph.min.css"], "each fetched once"
    assert client.get("/stackjs/nothing.min.js").status_code == 404
    for bad in ("evil.html", "..%2Fsecret.js", "UPPER.js"):
        assert client.get(f"/stackjs/{bad}").status_code == 404, bad
    assert stack_api.library_fetches == ["stackjsiframe.min.js", "jsxgraph.min.css"], \
        "a name that isn't a plain script or style never reaches STACK"
    assert _client(tmp_path, StandinStackApi(down=True)).get("/stackjs/stackjsiframe.min.js").status_code == 503
    assert _client(tmp_path, client=("203.0.113.9", 4000)).get("/stackjs/stackjsiframe.min.js").status_code == 403


def test_a_widget_stylesheet_imports_our_classes_instead_of_public_cdns():
    """2026-10-13, measured: STACK's sortable.min.css imports Bootstrap and Font Awesome from CDNs, and Moodle's styles."""
    css = (b'@import url("https://cdn.jsdelivr.net/npm/bootstrap@5.3.1/dist/css/bootstrap.min.css");\n'
           b'@import url("../styles.css");\n.list-group-item{cursor:grab}')
    served = preview.library_file("sortable.min.css", css)
    assert served == b'@import url("/preview/widget.css");\n\n\n.list-group-item{cursor:grab}'
    assert preview.library_file("jsxgraph.min.css", b".jxgbox{}") == b".jxgbox{}"
    assert preview.library_file("stackjsiframe.min.js", b'import x from "@import y;"') == b'import x from "@import y;"'


def test_the_real_upstream_asks_cors_php_for_a_widget_file(monkeypatch):
    sent = []

    class Reply:
        status_code = 200
        content = b"export default {};"

    monkeypatch.setattr(requests, "get", lambda url, **kw: sent.append((url, kw)) or Reply())
    assert preview.StackApiUpstream(base_url="http://stack.example:3080/").library("stackjsiframe.min.js") == b"export default {};"
    assert sent == [("http://stack.example:3080/cors.php", {"params": {"name": "stackjsiframe.min.js"}, "timeout": 30})]


def test_a_render_seen_before_is_answered_from_memory(tmp_path):
    """
    2026-10-08: STACK took 2-4 s per render, and going back to a question or
    opening Edit asked again for exactly the same one. Only what changes the
    render asks STACK again: another variant, language, STACK server, answers
    sent, or a plot forgotten in the meantime.
    """
    stack_api = StandinStackApi()
    stack_api.base_url = "http://idems.example"
    client = _client(tmp_path, stack_api)
    preview_id = _prepare(client, BILINGUAL_XML)["preview_id"]
    renders = lambda: [route for route, _ in stack_api.calls].count("render")
    render = lambda **body: client.post("/api/preview/render", json={"preview_id": preview_id, **body}).json()

    first = render(seed=4, language="it")
    assert render(seed=4, language="it") == first and renders() == 1, "the same again: from memory"
    _prepare(client, BILINGUAL_XML)   # the editor prepares the same XML: the same id, still kept
    assert render(seed=4, language="it") == first and renders() == 1

    render(seed=9, language="it")
    render(seed=4, language="en")
    assert renders() == 3, "another variant, another language: STACK asked"
    render(seed=4, language="it", answers={"ans1": "3"})
    render(seed=4, language="it", answers={"ans1": "3"})
    assert renders() == 5, "answers sent: never from memory"
    stack_api.base_url = "http://my-own-stack.example"   # Settings → STACK changes it in place
    render(seed=4, language="it")
    assert renders() == 6, "another STACK server renders afresh"

    # A kept reply whose plot was forgotten would show a broken image: rendered afresh instead.
    plotted = _prepare(client, PLOT_XML)["preview_id"]
    client.post("/api/preview/render", json={"preview_id": plotted, "seed": 2})
    for memory in client.app.state.preview_memories.values():
        memory.plots = preview._Kept(preview.KEPT_PLOTS)   # as if newer plots had pushed it out
    calls = renders()
    again = client.post("/api/preview/render", json={"preview_id": plotted, "seed": 2}).json()
    assert renders() == calls + 1
    (url,) = again["questionassets"].values()
    assert client.get(url).status_code == 200


# --- questions got ready before they are opened (/ready; the page's preview/readyQueue.ts) ----------


class ReadyBrowser(FakeBrowser):
    """
    FakeBrowser with questions by path: two versions on main each, and above them, for a path in
    `drafted`, an open draft's commit; read the way the page opens them (opened_first: the bank's
    newest). A path not in `xmls` has no version in the bank.
    """

    def __init__(self, xmls, drafted=()):
        super().__init__()
        self.xmls = xmls
        self.drafted = set(drafted)

    def versions(self, bank_name, relative_path):
        if relative_path not in self.xmls:
            return []
        on_main = [QuestionVersion(commit=f"new-{relative_path}", date="2026-11-10T10:00:00+01:00", subject="Fix", ref_label="main"),
                   QuestionVersion(commit=f"old-{relative_path}", date="2026-11-01T10:00:00+01:00", subject="Add", ref_label="main")]
        draft = [QuestionVersion(commit=f"draft-{relative_path}", date="2026-11-11T09:00:00+01:00", subject="Edit",
                                 ref_label="question-edit/x")] if relative_path in self.drafted else []
        return draft + on_main

    def opened_first(self, bank_name, relative_path):
        versions = self.versions(bank_name, relative_path)
        in_bank = [v for v in versions if v.ref_label == "main"]
        if not in_bank:
            raise ValueError(f"{relative_path} has no version in the bank yet.")
        return versions, in_bank[0], self.xmls[relative_path]


class DownStackApi(StandinStackApi):
    """The stand-in STACK-API switched off, counting the calls it refused."""

    def __init__(self):
        super().__init__(down=True)
        self.refused = 0

    def post(self, route, body):
        self.refused += 1
        return super().post(route, body)


class SlowStackApi(StandinStackApi):
    """The stand-in STACK-API, taking `seconds` per render and noting how many renders ran at once."""

    def __init__(self, seconds=0.2):
        super().__init__()
        self.base_url = "http://idems.example"
        self.seconds = seconds
        self.running = 0
        self.most_at_once = 0
        self.lock = threading.Lock()

    def post(self, route, body):
        with self.lock:
            self.running += 1
            self.most_at_once = max(self.most_at_once, self.running)
        try:
            time.sleep(self.seconds)
            return super().post(route, body)
        finally:
            with self.lock:
                self.running -= 1


def _ready_client(tmp_path, xmls, stack_api, client=ON_THIS_MACHINE, drafted=()):
    count = iter(range(1000))
    host = InProcessRunHost(pipeline=lambda: input("You: "),
                            new_session=lambda: new_session(log_path=str(tmp_path / f"s{next(count)}.jsonl")))
    app = create_app(host=host, new_browser=lambda: ReadyBrowser(xmls, drafted), stack_api=stack_api)
    return TestClient(app, client=client)


def _ready(client, paths, language=None):
    response = client.post("/api/banks/Bank/ready", json={"paths": paths, "language": language})
    assert response.status_code == 200, response.text
    return response.json()


def _renders(stack_api):
    return [body for route, body in stack_api.calls if route == "render"]


def _wait(condition, seconds=10):
    deadline = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < deadline, "timed out"
        time.sleep(0.02)


def test_a_question_got_ready_is_what_opening_it_shows(tmp_path):
    """
    Michele, 2026-11-11: questions got ready before they are opened, so opening
    one waits on no request. /ready gives what the question's page would read
    and open: its versions as /versions lists them, the commit it opens first
    (the bank's newest, never a draft), the same preview id, and its first
    variant rendered in the language the page shows first (the one chosen in
    Settings, else English). Opening it then answers from memory.
    """
    stack_api = SlowStackApi(seconds=0)
    client = _ready_client(tmp_path, {"limits/limit.xml": BILINGUAL_XML, "algebra/sample.xml": QUESTION_XML}, stack_api,
                           drafted={"algebra/sample.xml"})

    made = _ready(client, ["limits/limit.xml", "algebra/sample.xml", "limits/limit.xml"], "it")
    assert set(made["questions"]) == {"limits/limit.xml", "algebra/sample.xml"} and len(_renders(stack_api)) == 2, "each once"
    limit = made["questions"]["limits/limit.xml"]
    assert limit["versions"] == client.get("/api/banks/Bank/versions", params={"path": "limits/limit.xml"}).json()["versions"]
    assert limit["commit"] == "new-limits/limit.xml" == next(v["commit"] for v in limit["versions"] if v["latest"])
    sample = made["questions"]["algebra/sample.xml"]
    assert sample["versions"][0]["draft"] and sample["commit"] == "new-algebra/sample.xml", "the bank's version, not the draft"
    assert limit["prepared"] == _prepare(client, BILINGUAL_XML)
    assert limit["render"]["seed"] == limit["prepared"]["seeds"][0] == 4 and limit["render"]["language"] == "it"
    assert "Trova" in limit["render"]["reply"]["questionrender"]

    # The page opens it: answered from memory, STACK not asked again.
    reply = client.post("/api/preview/render", json={"preview_id": limit["prepared"]["preview_id"], "seed": 4, "language": "it"})
    assert reply.status_code == 200 and len(_renders(stack_api)) == 2
    # A preferred language the question isn't in: English, as the page shows it.
    assert _ready(client, ["limits/limit.xml"], "de")["questions"]["limits/limit.xml"]["render"]["language"] == "en"


def test_getting_ready_asks_stack_one_question_at_a_time_and_each_once(tmp_path):
    """Two tabs asking at once, and a question opened meanwhile: STACK sees one extra request at a time (IDEMS's server too)."""
    xmls = {f"q{n}.xml": QUESTION_XML.replace("Sample", f"Sample {n}") for n in range(4)}
    stack_api = SlowStackApi(seconds=0.3)
    client = _ready_client(tmp_path, xmls, stack_api)

    answers = {}
    first = threading.Thread(target=lambda: answers.__setitem__("first", _ready(client, ["q0.xml", "q1.xml", "q3.xml"])))
    second = threading.Thread(target=lambda: answers.__setitem__("second", _ready(client, ["q2.xml", "q3.xml"])))
    first.start()
    _wait(lambda: stack_api.running == 1)
    second.start()
    # The page opens q3 once it is ready: answered from memory, not rendered a second time.
    q3 = _prepare(client, xmls["q3.xml"])
    _wait(lambda: any("Sample 3" in b["questionDefinition"] for b in _renders(stack_api)))
    assert client.post("/api/preview/render", json={"preview_id": q3["preview_id"], "seed": q3["seeds"][0]}).status_code == 200
    first.join(10)
    second.join(10)

    assert set(answers["first"]["questions"]) == {"q0.xml", "q1.xml", "q3.xml"}
    assert set(answers["second"]["questions"]) == {"q2.xml", "q3.xml"}
    assert len(_renders(stack_api)) == 4, "each question rendered once"
    assert stack_api.most_at_once == 1


def test_getting_ready_leaves_out_what_cant_be_shown_and_stops_when_stack_is_down(tmp_path):
    stack_api = SlowStackApi(seconds=0)
    xmls = {"q.xml": QUESTION_XML, "broken.xml": "<quiz><question type='stack'>"}   # doesn't parse
    made = _ready(_ready_client(tmp_path, xmls, stack_api), ["missing.xml", "broken.xml", "q.xml"])
    assert set(made["questions"]) == {"q.xml"} and made["stack_failed"] is False, "left out; the rest go on"

    # STACK not answering: asked once, then nothing more in this request; the page pauses (readyQueue.ts).
    down = DownStackApi()
    xmls = {f"q{n}.xml": QUESTION_XML.replace("Sample", f"Sample {n}") for n in range(3)}
    made = _ready(_ready_client(tmp_path, xmls, down), ["q0.xml", "q1.xml", "q2.xml"])
    assert made["questions"] == {} and made["stack_failed"] is True
    assert down.refused == 1


def test_getting_ready_is_for_this_machine_and_a_known_bank_and_says_where_stack_runs(tmp_path):
    stack_api = SlowStackApi(seconds=0)   # at http://idems.example: a shared server, not this machine
    away = _ready_client(tmp_path, {"q.xml": QUESTION_XML}, stack_api, client=("203.0.113.9", 50000))
    assert away.post("/api/banks/Bank/ready", json={"paths": ["q.xml"]}).status_code == 403
    client = _ready_client(tmp_path, {"q.xml": QUESTION_XML}, stack_api)
    assert client.post("/api/banks/Nope/ready", json={"paths": ["q.xml"]}).status_code == 404
    assert _renders(stack_api) == []

    # No paths: only where STACK runs, which decides whether the page goes on to the whole bank.
    assert _ready(client, []) == {"stack_local": False, "questions": {}, "stack_failed": False}
    stack_api.base_url = "http://localhost:3080"
    assert _ready(client, [])["stack_local"] is True
    assert _renders(stack_api) == []
    for address, local in [("http://127.0.0.1:3080", True), ("http://[::1]:3080", True), ("http://localhost", True),
                           ("https://stackapi-1-43834256136.europe-west1.run.app", False),
                           ("https://stack-api.maths.ed.ac.uk", False), ("", False)]:
        stack_api.base_url = address
        assert preview.stack_is_local(stack_api) is local, address


def test_the_latest_xml_is_what_the_page_opens_by_default(bank, tmp_path, monkeypatch):
    """
    BankBrowser.latest_xml, and opened_first (a question got ready ahead, /ready),
    read the same bytes preview_version records for the version a page opens
    first, so the ids match; opened_first names that version among them.
    """
    import agents.question_banks as question_banks
    from agents.app_service import AgentRun

    write_question(bank, "algebra/sum/sum.xml", stack_question("Sum", "<p>1+1</p>", "ta1: 2;", "ta1"))
    write_question(bank, "algebra/sum/sum.xml", stack_question("Sum v2", "<p>1+1</p>", "ta1: 2;", "ta1"))
    config = tmp_path / "question_banks.json"
    config.write_text(json.dumps([{"name": "Bank", "path": bank}]), encoding="utf-8")
    monkeypatch.setattr(question_banks, "_config_path", lambda: str(config))

    browser = BankBrowser()
    browser.open_session_branches = lambda bank_name: {}   # no draft open (that lookup asks GitHub)
    run = AgentRun(new_session(log_path=str(tmp_path / "s.jsonl")))
    browser.preview_version(run, "Bank", "algebra/sum/sum.xml", browser.versions("Bank", "algebra/sum/sum.xml"), 0)
    recorded = run.records()[-1]
    assert browser.latest_xml("Bank", "algebra/sum/sum.xml") == recorded["xml"]
    assert "Sum v2" in recorded["xml"]
    versions, first, xml = browser.opened_first("Bank", "algebra/sum/sum.xml")
    assert xml == recorded["xml"] and first is versions[0] and len(versions) == 2
    with pytest.raises(ValueError):
        browser.opened_first("Bank", "algebra/none/none.xml")


def test_stack_down_is_503_and_a_stack_error_is_502(tmp_path):
    client = _client(tmp_path, StandinStackApi(down=True))
    preview_id = _prepare(client, QUESTION_XML)["preview_id"]
    down = client.post("/api/preview/render", json={"preview_id": preview_id})
    assert down.status_code == 503 and down.json()["detail"] == "STACK isn't answering."

    class Failing(StandinStackApi):
        def post(self, route, body):
            raise preview.StackFailed("The question variables have a Maxima error.")

    client = _client(tmp_path, Failing())
    preview_id = _prepare(client, QUESTION_XML)["preview_id"]
    failed = client.post("/api/preview/grade", json={"preview_id": preview_id, "seed": 1, "answers": {}})
    assert failed.status_code == 502 and "Maxima error" in failed.json()["detail"]


def test_the_real_upstream_sends_its_own_language_never_the_browsers(monkeypatch):
    sent = []

    class Reply:
        status_code = 200
        content = b"<svg/>"
        headers = {"Content-Type": "image/svg+xml"}

        def json(self):
            return {"questionrender": "x"}

    monkeypatch.setattr(requests, "post", lambda url, **kw: sent.append((url, kw)) or Reply())
    monkeypatch.setattr(requests, "get", lambda url, **kw: sent.append((url, kw)) or Reply())
    upstream = preview.StackApiUpstream(base_url="http://stack.example:3080/")
    assert upstream.post("render", {"seed": 1}) == {"questionrender": "x"}
    assert upstream.plot("p.svg") == (b"<svg/>", "image/svg+xml")
    assert [url for url, _ in sent] == ["http://stack.example:3080/render", "http://stack.example:3080/plot.php/p.svg"]
    assert all(kw["headers"] == {"Accept-Language": "en"} for _, kw in sent)

    def unreachable(url, **kw):
        raise requests.exceptions.ConnectionError("refused")

    monkeypatch.setattr(requests, "post", unreachable)
    with pytest.raises(preview.StackUnreachable):
        upstream.post("render", {})


def test_plots_come_from_where_each_stack_version_serves_them(monkeypatch):
    # 2026-11-02: STACK 4.13 (ours, Edinburgh's) serves plots at plot.php/<name> and
    # answers 405 at plots/<name>; IDEMS's older STACK the other way round (404). Only
    # plots/ was asked, so on 4.13 every question with a plot failed to show.
    serves = {"http://new.example": "plot.php", "http://old.example": "plots"}
    asked = []

    class Reply:
        def __init__(self, url):
            server, route = url.split("/")[0] + "//" + url.split("/")[2], url.split("/")[3]
            self.status_code = 200 if serves[server] == route else (405 if serves[server] == "plot.php" else 404)
            self.content = b"<svg/>" if self.status_code == 200 else b"{}"
            self.headers = {"Content-Type": "image/svg+xml"}

    monkeypatch.setattr(requests, "get", lambda url, **kw: asked.append(url) or Reply(url))
    for server in serves:
        upstream = preview.StackApiUpstream(base_url=server)
        assert upstream.plot("a.svg") == (b"<svg/>", "image/svg+xml")
        assert upstream.plot("b.svg") == (b"<svg/>", "image/svg+xml")
    assert asked == ["http://new.example/plot.php/a.svg", "http://new.example/plot.php/b.svg",
                     # the older server: tried once at plot.php, then always at plots
                     "http://old.example/plot.php/a.svg", "http://old.example/plots/a.svg",
                     "http://old.example/plots/b.svg"]


def test_a_plot_neither_route_has_is_reported_with_the_first_answer(monkeypatch):
    class Missing:
        status_code = 404
        content = b""
        headers = {}

    monkeypatch.setattr(requests, "get", lambda url, **kw: Missing())
    with pytest.raises(preview.StackFailed, match=r"gone\.svg \(status 404\)"):
        preview.StackApiUpstream(base_url="http://stack.example").plot("gone.svg")


def test_the_browsers_language_is_not_forwarded(tmp_path):
    stack_api = StandinStackApi()
    client = _client(tmp_path, stack_api)
    preview_id = _prepare(client, BILINGUAL_XML)["preview_id"]
    reply = client.post("/api/preview/render", json={"preview_id": preview_id, "seed": 4},
                        headers={"Accept-Language": "it-IT,it;q=0.9"}).json()
    assert "Find" in reply["questionrender"] and "Trova" not in reply["questionrender"]


# --- a bank question opened in one request (2026-11-10) ----------------------------------------


def _open(client, sitting_id, **extra):
    """What a question's page sends: the version put on the sitting, prepared and rendered (api.openVersion)."""
    return client.post(f"/api/sittings/{sitting_id}/preview",
                       json={"bank_name": "Bank", "relative_path": "algebra/sample/sample.xml", "prepare": True, **extra})


def test_opening_a_version_prepares_it_and_renders_its_first_variant_in_one_request(tmp_path):
    """
    2026-11-10 (Michele: a question's preview took 70 s): opening a question was four requests in a row
    (versions, the sitting, prepare, render), each waiting for one of the browser's six connections while
    slower reads held them. The last three are one request now, answering what the three would have.
    """
    stack_api = StandinStackApi()
    client = _client(tmp_path, stack_api)
    sitting_id = client.post("/api/sittings").json()["id"]
    opened = _open(client, sitting_id)
    assert opened.status_code == 200, opened.text
    body = opened.json()
    by_reference = client.post("/api/preview/prepare", json={"reference": {"sitting_id": sitting_id, "seq": body["seq"]}})
    assert body["prepared"] == by_reference.json(), "the same as /prepare answers for that record"

    first = body["render"]
    prepared = body["prepared"]
    assert first["seed"] == prepared["seeds"][0]
    assert first["language"] == preview.shown_language(prepared["languages"], None), "what the page shows first"
    asked = client.post("/api/preview/render", json={"preview_id": prepared["preview_id"], "seed": first["seed"],
                                                     "language": first["language"]})
    assert asked.json() == first["reply"]
    assert [route for route, _ in stack_api.calls].count("render") == 1, "a page asking for it anyway: from memory"

    plain = client.post(f"/api/sittings/{sitting_id}/preview",
                        json={"bank_name": "Bank", "relative_path": "algebra/sample/sample.xml"}).json()
    assert set(plain) == {"seq"}, "without prepare: the record alone, as the editor asks"


def test_opening_a_version_with_stack_down_says_so_in_its_answer(tmp_path):
    """The page shows STACK's trouble from the answer, without asking STACK a second time (a 30 s timeout, twice)."""
    client = _client(tmp_path, StandinStackApi(down=True))
    sitting_id = client.post("/api/sittings").json()["id"]
    body = _open(client, sitting_id).json()
    assert (body["render"]["status"], body["render"]["detail"]) == (503, "STACK isn't answering.")
    assert body["prepared"]["preview_id"], "still prepared: the page's Try again renders it"


def test_opening_and_preparing_answers_only_this_machine(tmp_path):
    elsewhere = _client(tmp_path, client=("203.0.113.9", 4000))
    sitting_id = elsewhere.post("/api/sittings").json()["id"]
    assert _open(elsewhere, sitting_id).status_code == 403, "the preview's own rule, as /prepare's"
    assert elsewhere.post(f"/api/sittings/{sitting_id}/preview",
                          json={"bank_name": "Bank", "relative_path": "algebra/sample/sample.xml"}).status_code == 200


def test_the_preview_answers_only_this_machine(tmp_path):
    elsewhere = _client(tmp_path, client=("203.0.113.9", 4000))
    assert elsewhere.post("/api/preview/prepare", json={"xml": QUESTION_XML}).status_code == 403
    assert elsewhere.get("/api/me").status_code == 200, "only the preview routes are loopback-only"
    assert _client(tmp_path, client=("::1", 4000)).post("/api/preview/prepare", json={"xml": QUESTION_XML}).status_code == 200
    opened = _client(tmp_path, loopback_only=False, client=("testclient", 50000))
    assert opened.post("/api/preview/prepare", json={"xml": QUESTION_XML}).status_code == 200


def test_preview_ids_belong_to_a_workspace(tmp_path):
    client = _client(tmp_path)
    preview_id = _prepare(client, QUESTION_XML)["preview_id"]
    client.app.state.preview_memories.clear()
    assert client.post("/api/preview/render", json={"preview_id": preview_id}).status_code == 410
    _prepare(client, QUESTION_XML)
    assert list(client.app.state.preview_memories) == ["local"]


# --- the bank list's new fields ------------------------------------------------------------------


@pytest.mark.parametrize("path, layout, category", [
    ("algebra/sum/sum.xml", "native", "algebra"),
    ("calculus/derivatives/poly/poly.xml", "native", "calculus / derivatives"),
    ("algebra/old_flat.xml", "native", "algebra"),
    ("sample/sample.xml", "native", ""),
    ("top_level.xml", "native", ""),
    ("Geometry/Rectangles/perimeter.xml", "gitsync", "Geometry / Rectangles"),
    ("area/area.xml", "gitsync", "area"),
])
def test_a_questions_category_comes_from_its_folder(path, layout, category):
    assert question_category(path, layout) == category


def test_title_category_and_history_are_read_from_a_real_bank(bank, tmp_path, monkeypatch):
    """One pass for identity, title and category; one git call for every question's version count and last change."""
    import agents.question_banks as question_banks

    write_question(bank, "algebra/sum/sum.xml", stack_question("Sum", "<p>1+1</p>", "ta1: 2;", "ta1", idnumber="S.1"))
    write_question(bank, "algebra/sum/sum.xml", stack_question("Sum v2", "<p>1+1</p>", "ta1: 2;", "ta1"))
    write_question(bank, "calculus/derivatives/poly/poly.xml", stack_question("", "<p>d</p>", "ta1: 2;", "ta1"))
    config = tmp_path / "question_banks.json"
    config.write_text(json.dumps([{"name": "Bank", "path": bank}]), encoding="utf-8")
    monkeypatch.setattr(question_banks, "_config_path", lambda: str(config))

    browser = BankBrowser()
    assert browser.details("Bank") == {"algebra/sum/sum.xml": {"title": "Sum v2", "category": "algebra", "variants": None},
                                       "calculus/derivatives/poly/poly.xml": {"title": "", "category": "calculus / derivatives", "variants": None}}
    assert browser.identities("Bank")["algebra/sum/sum.xml"] == ("", []), "identities keep their shape"
    histories = browser.histories("Bank")
    assert histories["algebra/sum/sum.xml"][0] == 2 and histories["calculus/derivatives/poly/poly.xml"][0] == 1
    newest = subprocess.run(["git", "log", "-1", "--format=%cI", "--", "questions/algebra/sum/sum.xml"], cwd=bank,
                            capture_output=True, text=True).stdout.strip()
    assert histories["algebra/sum/sum.xml"][1] == newest
    assert browser.layout("Bank") == "native"


def test_a_gitsync_banks_history_is_read_under_top(bank):
    write_gitsync_question(bank, "Geometry/gitsync_category.xml", "<quiz/>")
    write_gitsync_question(bank, "Geometry/area.xml", "<quiz/>")
    assert question_histories(bank, "gitsync")["Geometry/area.xml"][0] == 1


# --- the stand-in server ------------------------------------------------------------------------


def test_the_standin_server_lists_its_banks_previews_and_runs_a_sitting(tmp_path, monkeypatch):
    """The stand-in browser tests use: real git banks, the stand-in STACK-API, a scripted sitting. Nothing real is touched."""
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)  # restored after the test
    from agents import question_bank
    monkeypatch.setattr(question_bank, "_run", question_bank._run)  # the stand-in GitHub wraps it: put back after
    folder = tmp_path / "standin"
    folder.mkdir()
    client = TestClient(create_standin_app(str(folder)), client=ON_THIS_MACHINE)

    assert client.get("/api/banks").json()["banks"] == [{"name": "Stand-in bank", "layout": "native"},
                                                         {"name": "Stand-in gitsync bank", "layout": "gitsync"}]
    listed = {q["title"]: q for q in client.get("/api/banks/Stand-in bank/questions").json()["questions"]}
    assert len(listed) == 6
    assert {q["category"] for q in listed.values()} == {"algebra", "calculus", "calculus / derivatives"}
    assert listed["Sum of two integers"]["version_count"] == 3 and listed["Sum of two integers"]["tags"] == ["algebra", "warm-up"]
    assert listed["Solve a linear equation"]["idnumber"] == ""
    gitsync = client.get("/api/banks/Stand-in gitsync bank/questions").json()["questions"]
    assert sorted(q["category"] for q in gitsync) == ["Geometry", "Geometry / Rectangles"]

    path = listed["Limit of a rational function"]["path"]
    versions = client.get("/api/banks/Stand-in bank/versions",
                          params={"path": listed["Sum of two integers"]["path"]}).json()["versions"]
    assert len(versions) == 3
    sitting_id = client.post("/api/sittings").json()["id"]
    seq = client.post(f"/api/sittings/{sitting_id}/preview", json={"bank_name": "Stand-in bank", "relative_path": path}).json()["seq"]
    prepared = client.post("/api/preview/prepare", json={"reference": {"sitting_id": sitting_id, "seq": seq}}).json()
    assert prepared["languages"] == ["en", "it"] and prepared["title"] == "Limit of a rational function"
    rendered = client.post("/api/preview/render", json={"preview_id": prepared["preview_id"], "language": "it"}).json()
    assert "Calcola" in rendered["questionrender"] and "[[input:ans1]]" in rendered["questionrender"]

    client.post(f"/api/sittings/{sitting_id}/start")
    from tests.test_webapp_server import _command, _wait_for
    _wait_for(client, sitting_id, "waiting_for_user", "chat")
    assert _command(client, sitting_id, "reply", "c1", text="bye").status_code == 200
    _wait_for(client, sitting_id, "finished")
    assert os.listdir(folder / "logs") == ["sitting0.jsonl"], "the sitting's log is in the stand-in's folder"
