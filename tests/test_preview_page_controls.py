"""
The live preview page's own controls, borrowed from Moodle's preview
(Michele, 2026-09-30): "Start again", the Correct / Partially correct /
Incorrect verdict beside the score, and a message instead of a blank when
the STACK-API fails to render a variant.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui import interactive_preview  # noqa: E402

ASSETS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ui", "preview_assets")


def test_start_again_sits_beside_fill_in_correct_responses():
    assert "startAgain('q1_')" in interactive_preview._FILL_BUTTON_HTML
    assert "fillCorrectResponses('q1_')" in interactive_preview._FILL_BUTTON_HTML
    assert "function startAgain(qprefix)" in interactive_preview._FILL_CORRECT_RESPONSES_JS


def test_the_verdict_label_only_writes_when_it_changes():
    """It runs on every change to the page, its own included: an
    unconditional write would re-trigger it for ever."""
    js = interactive_preview._FILL_CORRECT_RESPONSES_JS
    assert "if (label.innerText !== verdict[0]) { label.innerText = verdict[0]; }" in js
    assert "'Correct'" in js and "'Partially correct'" in js and "'Incorrect'" in js


def test_a_failed_render_says_so_instead_of_leaving_a_blank():
    js = open(os.path.join(ASSETS, "stackapicalls.js"), encoding="utf-8").read()
    send = js[js.index("function send("):js.index("function validate(")]
    assert "http.responseText ||" in send and "STACK couldn't render this variant" in send
    assert "stackapi_qtext'}`).style.display = 'none'" in send


def test_both_page_builders_carry_the_controls():
    assert "startAgain('q1_')" in interactive_preview.build_live_preview_host_html()


def test_new_example_button_joins_the_actions_row_on_both_pages():
    """Michele, 2026-09-30: the buttons sat at three left edges in two sizes.
    The vendored "Show new example question" is moved into the one row."""
    assert 'id="stack-preview-actions"' in interactive_preview._FILL_BUTTON_HTML
    assert "function arrangePreviewButtons()" in interactive_preview._FILL_CORRECT_RESPONSES_JS
    for page in (interactive_preview.build_live_preview_host_html(),
                 interactive_preview.build_interactive_preview_html("<quiz><question type=\"stack\"></question></quiz>")):
        assert "stackSetup();\n    arrangePreviewButtons();" in page
