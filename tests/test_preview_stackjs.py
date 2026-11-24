"""
webapp/web/public/preview/stackjs.js — where the preview puts a question's interactive graphs.

The defect on guard (2026-11-18, "Lines making a square" in the Trieste lesson's category):
STACK numbers the graph holders afresh on every call, so a graph in the feedback arrives
with the same holder id as the question's own ("stack-iframe-holder-1"). The preview took
the first match, the question's: the feedback's graph replaced the question's graph and
the feedback stayed empty.

The real script runs under Node with a stub page just big enough for StackJs.create() and
one STACK-JS message; skipped where Node isn't installed.
"""
import json
import os
import shutil
import subprocess

import pytest

NODE = shutil.which("node")
SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      "webapp", "web", "public", "preview", "stackjs.js")
PAGE = "/stackjs/widget/" + "a" * 64 + ".html"
FEEDBACK_PAGE = "/stackjs/widget/" + "b" * 64 + ".html"

# A stub page: holders are plain objects; a frame's content window records what it is sent.
_STUB = """
var listeners = [];
globalThis.window = globalThis;
window.addEventListener = function (type, fn) { listeners.push(fn); };
globalThis.CSS = {escape: function (s) { return s; }};
var onPage = [];
function frame() {
  var f = {tag: 'iframe', style: {}, attrs: {}, parentElement: null, sent: []};
  f.setAttribute = function (k, v) { f.attrs[k] = v; };
  f.contentWindow = {postMessage: function (m) { f.sent.push(JSON.parse(m)); }};
  return f;
}
function holder(id, where) {
  var h = {id: id, where: where, children: [], style: {}};
  h.querySelector = function (sel) { return sel === 'iframe' ? (h.children.filter(function (c) { return c.tag === 'iframe'; })[0] || null) : null; };
  h.contains = function (el) { return h.children.indexOf(el) >= 0; };
  h.replaceChildren = function (el) { h.children.forEach(function (c) { onPage.splice(onPage.indexOf(c), 1); });
                                      h.children = [el]; el.parentElement = h; onPage.push(el); };
  return h;
}
var holders = [];
var root = {querySelectorAll: function (sel) { var id = sel.replace(/^#/, ''); return holders.filter(function (h) { return h.id === id; }); }};
globalThis.document = {
  createElement: function () { return frame(); },
  contains: function (el) { return onPage.indexOf(el) >= 0; },
};
function shown() { return holders.map(function (h) { return {where: h.where, src: h.children.length ? h.children[0].src : null}; }); }
function ping(from, src) {
  listeners.forEach(function (fn) { fn({data: JSON.stringify({version: 'STACK-JS:1.1.0', type: 'ping', src: src}), source: from.contentWindow}); });
}
"""


def _run(steps: str) -> dict:
    program = _STUB + open(SCRIPT, encoding="utf-8").read() + "\n" + steps
    result = subprocess.run([NODE, "-e", program], capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(result.stdout)


def _reply(page: str) -> str:
    return json.dumps([["stack-iframe-1", page, "stack-iframe-holder-1", "STACK JSXGraph 1", False, False]])


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_a_feedback_graph_goes_in_the_feedback_and_the_question_keeps_its_own():
    out = _run(f"""
holders.push(holder('stack-iframe-holder-1', 'question'));
StackJs.create({_reply(PAGE)}, root);
var questionFrame = holders[0].children[0];
holders.push(holder('stack-iframe-holder-1', 'feedback'));   // the grade reply's feedback, same id
StackJs.create({_reply(FEEDBACK_PAGE)}, root);
ping(questionFrame, 'stack-iframe-1');                        // the question's graph still gets answers
console.log(JSON.stringify({{shown: shown(), questionAnswered: questionFrame.sent.length}}));
""")
    assert out["shown"] == [{"where": "question", "src": PAGE}, {"where": "feedback", "src": FEEDBACK_PAGE}]
    assert out["questionAnswered"] == 1, "a bound question graph must keep talking to its answer boxes"


@pytest.mark.skipif(NODE is None, reason="Node isn't installed")
def test_the_same_reply_drawn_again_replaces_the_graph_where_it_was():
    out = _run(f"""
holders.push(holder('stack-iframe-holder-1', 'question'));
StackJs.create({_reply(PAGE)}, root);
var first = holders[0].children[0];
StackJs.forget();
StackJs.create({_reply(PAGE)}, root);                         // Start again: one holder, already full
console.log(JSON.stringify({{shown: shown(), replaced: holders[0].children[0] !== first}}));
""")
    assert out == {"shown": [{"where": "question", "src": PAGE}], "replaced": True}
