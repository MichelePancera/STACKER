"""
"Fill in correct answers" fills a matrix input's cells (2026-11-18).

The defect on guard: STACK gives a matrix cell's teacher answer under a field name relative
to its input (`_sub_0_0`, while the box is named `ans1_sub_0_0`). Both previews put only the
prefix in front, found no box, and left every matrix empty.

- The app's preview: webapp/web/public/preview/frame.js, shown a render reply in a real
  browser (Playwright, skipped without a local Chrome or Edge), its button clicked.
- The dev UI's preview: ui/interactive_preview.py, whose fill function is plain JavaScript
  in a Python string; checked by what it computes.
"""
import functools
import http.server
import os
import threading
from pathlib import Path

import pytest

from ui import interactive_preview

PUBLIC = Path(__file__).resolve().parent.parent / "webapp" / "web" / "public"

# A render reply with one 3x1 matrix input and one plain input, as the STACK-API sends them.
_CELLS = "".join(f'<tr><td><input type="text" name="ans1_sub_{r}_0"></td></tr>' for r in range(3))
REPLY = {
    "questionrender": "<p>[[input:ans1]] [[validation:ans1]]</p><p>[[input:ans2]] [[validation:ans2]]</p>",
    "questioninputs": {
        "ans1": {"render": f'<table class="matrixtable">{_CELLS}</table>',
                 "samplesolution": {"_sub_0_0": "-2", "_sub_1_0": "3", "_sub_2_0": "1", "_val": "matrix([-2],[3],[1])"},
                 "configuration": {"type": "matrix"}},
        "ans2": {"render": '<input type="text" name="ans2">', "samplesolution": {"": "7"},
                 "configuration": {"type": "algebraic"}},
    },
    "questionsamplesolutiontext": "", "questionassets": {}, "iframes": [], "questionseed": 1,
}


@pytest.fixture
def frame_page():
    sync_api = pytest.importorskip("playwright.sync_api")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(PUBLIC))
    handler.log_message = lambda *a: None
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_api.sync_playwright() as p:
        browser = None
        for channel in ("chrome", "msedge"):
            try:
                browser = p.chromium.launch(channel=channel)
                break
            except Exception:
                continue
        if browser is None:
            server.shutdown()
            pytest.skip("no local Chrome or Edge for Playwright")
        page = browser.new_page()
        # The parent page the frame talks to: the frame only listens to window.parent.
        page.route("**/harness.html", lambda route: route.fulfill(
            content_type="text/html",
            body='<iframe id="f" src="/preview/frame.html" style="width:800px;height:900px"></iframe>'))
        page.goto(f"http://127.0.0.1:{server.server_address[1]}/harness.html")
        page.wait_for_function("() => document.getElementById('f').contentWindow.document.readyState === 'complete'")
        yield page
        browser.close()
    server.shutdown()


def test_fill_in_correct_answers_fills_every_cell_of_a_matrix(frame_page):
    frame_page.evaluate("(r) => document.getElementById('f').contentWindow.postMessage("
                        "{type: 'show', reply: r, seed: 1, showId: 1, prefix: ''}, '*')", REPLY)
    frame = frame_page.frame_locator("#f")
    frame.locator("[data-do=fill]").click()
    cells = [frame.locator(f'input[name="ans1_sub_{r}_0"]').input_value() for r in range(3)]
    assert cells == ["-2", "3", "1"], "every cell of the matrix is filled"
    assert frame.locator('input[name="ans2"]').input_value() == "7", "a plain input still fills"


def _say(page, message):
    page.evaluate("(m) => document.getElementById('f').contentWindow.postMessage(m, '*')", message)


def test_stacks_reading_of_an_answer_never_moves_check_from_under_the_pointer(frame_page):
    """Two testers' first click fell beside Check, pushed down as "Your last answer was interpreted as" arrived (2026-12-29 and 30)."""
    _say(frame_page, {"type": "show", "reply": REPLY, "seed": 1, "showId": 1, "prefix": ""})
    frame = frame_page.frame_locator("#f")
    frame.locator('input[name="ans2"]').fill("7")
    check, slot = frame.locator("[data-do=check]"), frame.locator('[data-validation="ans2"]')
    check.hover()
    before = check.bounding_box()["y"]
    _say(frame_page, {"type": "validated", "showId": 1, "inputName": "ans2", "reply": {"validation": "<p>Read as 7</p>"}})
    frame_page.wait_for_timeout(200)
    assert slot.is_hidden() and check.bounding_box()["y"] == before
    check.click()
    assert frame.locator(".mark").inner_text() == "Checking…" and slot.inner_text() == "Read as 7", "it shows once the click is in"


def test_what_was_typed_comes_back_in_the_questions_next_version(frame_page):
    """The build moved on to the review while a tester typed, and the answers were gone (T31, 2026-12-30)."""
    typed = {"ans1_sub_1_0": "5", "ans2": "x+1", "ans9": "a box it no longer has"}
    _say(frame_page, {"type": "show", "reply": REPLY, "seed": 1, "showId": 1, "prefix": "stackapi_", "typed": typed})
    frame = frame_page.frame_locator("#f")
    frame.locator("[data-seed]").wait_for()
    assert frame.locator('input[name="ans2"]').input_value() == "", "another prefix: no box of this question"
    _say(frame_page, {"type": "show", "reply": REPLY, "seed": 1, "showId": 2, "prefix": "", "typed": typed})
    frame_page.wait_for_timeout(300)
    assert [frame.locator(f'input[name="{n}"]').input_value() for n in ("ans1_sub_1_0", "ans2", "ans1_sub_0_0")] == ["5", "x+1", ""]


def test_a_mark_is_said_to_be_the_last_answers_once_the_answer_changes(frame_page):
    _say(frame_page, {"type": "show", "reply": REPLY, "seed": 1, "showId": 1, "prefix": ""})
    frame = frame_page.frame_locator("#f")
    box, question = frame.locator('input[name="ans2"]'), frame.locator("[data-seed]")
    box.fill("7")
    frame.locator("[data-do=check]").click()
    _say(frame_page, {"type": "graded", "showId": 1, "reply": {"isgradable": True, "score": 1, "prts": {}, "scoreweights": {"total": 1}}})
    frame.locator(".mark b").wait_for()
    assert "is-before" not in (question.get_attribute("class") or "")
    box.fill("8")
    assert "is-before" in question.get_attribute("class")
    frame.locator("[data-do=check]").click()
    assert "is-before" not in question.get_attribute("class")


def test_the_dev_previews_fill_puts_the_input_name_before_a_matrix_field():
    script = interactive_preview._FILL_CORRECT_RESPONSES_JS
    assert "name + field" in script, "a relative field (_sub_0_0) needs its input's name in front"
    assert "field === '' ? name" in script, "an empty field is still the input itself"
