"""
ui/editor_highlight.py — the live colours in the "Edit by hand" boxes
(2026-09-29). The defects on guard:

- Streamlit's st.html sanitiser silently empties a <script> whose text has
  a `<` in it (found in a real browser: the colours never appeared, no
  error anywhere). The installer must reach the page as base64 behind a
  loader with no `<`/`>` of its own.
- Maxima's `a<b and b>a` in QUESTIONVARIABLES was coloured as an HTML tag
  in the first browser check.

The colouring rules are the real JavaScript, run under Node with a stub
page — skipped where Node isn't installed, since nothing else here needs it.
"""
import json
import shutil
import subprocess
import sys
import os

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui.editor_highlight import editor_highlight_html, editor_highlight_script  # noqa: E402

NODE = shutil.which("node")


def test_the_loader_has_nothing_for_the_sanitiser_to_strip():
    html = editor_highlight_html()
    assert html.startswith("<script>") and html.endswith("</script>")
    inner = html[len("<script>"):-len("</script>")]
    assert "<" not in inner and ">" not in inner, "st.html would silently drop this script"


# A stub page: just enough for the script to install itself without a browser.
_STUB = """
globalThis.window = globalThis;
globalThis.document = {
  createElement: function () { return {remove: function () {}}; },
  head: {appendChild: function () {}},
  querySelectorAll: function () { return []; },
};
globalThis.setInterval = function () { return 0; };
"""


def _highlight(texts: list) -> list:
    """Runs the script's own highlight() on each text, with colours named after their kind."""
    program = (
        _STUB + editor_highlight_script()
        + "\nconst colours = {block: 'BLOCK', math: 'MATH', cas: 'CAS', tag: 'TAG'};"
        + f"\nconsole.log(JSON.stringify({json.dumps(texts)}.map(function (t) {{ return window.__stackEditorHighlightFn(t, colours); }})));"
    )
    result = subprocess.run([NODE, "-e", program], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(result.stdout)


def _kind(kind: str, html: str) -> str:
    return f'<span style="color:{kind}">{html}</span>'


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_each_kind_of_markup_gets_its_colour():
    blocks, math, cas, tag = _highlight([
        "[[input:ans1]] [[/lang]]",
        r"\( x^2 \) and \[ y \]",
        "{@a@} {#b#}",
        '<p>, </b>, <br/>, <span style="x">',
    ])
    assert blocks == _kind("BLOCK", "[[input:ans1]]") + " " + _kind("BLOCK", "[[/lang]]")
    assert math == _kind("MATH", r"\( x^2 \)") + " and " + _kind("MATH", r"\[ y \]")
    assert cas == _kind("CAS", "{@a@}") + " " + _kind("CAS", "{#b#}")
    assert tag.count('<span style="color:TAG">') == 4


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_a_cas_injection_inside_maths_keeps_its_own_colour():
    (html,) = _highlight([r"\( {@a@} x \)"])
    assert html == _kind("MATH", r"\( " + _kind("CAS", "{@a@}") + r" x \)")


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_maxima_comparisons_are_not_html_tags_and_text_is_escaped():
    comparison, plain = _highlight(["ok : is(a<b and b>a);", "a & b < c"])
    assert "TAG" not in comparison
    assert comparison == "ok : is(a&lt;b and b&gt;a);"
    assert plain == "a &amp; b &lt; c"


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_a_trailing_newline_keeps_its_line():
    (html,) = _highlight(["x\n"])
    assert html == "x\n "
