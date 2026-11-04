"""
The real-time preview follows your typing, as you type (Michele,
2026-09-30: "is there no way ... to have the live preview update more or
less in real time while we type?" — then "let's do it but I want it to be
easily reversible").

TO TURN IT OFF: set ENABLED = False below. Nothing else changes — the
preview goes back to following a box when you leave it (or press
Ctrl+Enter). TO REMOVE IT ENTIRELY: delete this file, its test
(tests/test_live_typing.py), and the lines in ui/app.py marked
"live typing (ui/live_typing.py)".

WHY NOT THE OBVIOUS WAY: a Streamlit text box hands its text to Python only
when you leave it or press Ctrl+Enter, and making the box you are typing in
hand it over mid-typing is unsafe — Streamlit then rewrites that box for an
instant, and a key pressed in that instant is overwritten or lands at the
end (ui/editor_autocommit.py, switched off for that reason: 2 runs in 3
lost or moved letters in a real browser).

HOW, INSTEAD: the box you type in is never touched. A small script in the
page copies its text, PAUSE_MS after your last keystroke, into a HIDDEN
one-line field that lives in a separate fragment of its own
(ui/editor_panel.py's _render_live_channel), and makes THAT field hand over — so
only that tiny fragment reruns, never the editor. Python keeps the copy as
a preview-only override for that box (editor["live"]) and refreshes the
preview from it. Save, Validate, Undo and "Back to last save" keep working
from the box's own text, exactly as before; the override is dropped the
moment the box's own text changes in the store, and a message that arrives
late — from before an Undo or a reload, or older than one already seen —
is ignored (the message carries the box's widget key, which holds the
editor's generation, and a timestamp).

Checked in a minimal Streamlit app before building (irregular, human-like
typing at the start of a box, 3 runs): every letter stayed where it was
typed, and the text reached Python ~40 times per run while typing. One
Streamlit detail it depends on: the hidden field accepts a simulated
"keypress" Enter, not a "keydown" one (checked). If a Streamlit upgrade
changes that, the copy simply stops arriving — the preview falls back to
following a box when you leave it; the text you type is never at risk.

Only the plain text boxes (question text, variables, feedback, note) —
the form-style INPUT/PRT/QTEST sections still update when you leave a field.
"""

import base64
import json
import re
from typing import Optional

# The switch. See the module docstring.
ENABLED = True

# How long after your last keystroke the copy is sent. The preview itself
# refreshes on its own 3s tick, so this only decides how fresh the copy is.
PAUSE_MS = 300

# The hidden field's widget key (and so its CSS class, st-key-<key>).
CHANNEL_KEY = "editor_live_channel"

# The editor's text boxes are keyed editor_field_<generation>_<index>
# (ui/editor_store.py's _editor_field_key); Streamlit puts that key on the box's
# container as the class st-key-<key>, which is how the script finds it.
_FIELD_KEY = re.compile(r"^editor_field_(\d+)_(\d+)$")

# Bumped whenever the script below changes, so a tab still running an older
# copy (the install guard keeps the first one) replaces it on the next draw.
_VERSION = "1"

CHANNEL_CSS = """
<style>
.st-key-editor_live_channel { position: absolute; left: -10000px; top: 0; height: 1px; overflow: hidden; }
</style>
"""

_SCRIPT = r"""
(function () {
  const VERSION = "__VERSION__";
  if (window.__stackLiveTyping === VERSION) return;  // already running in this tab
  if (window.__stackLiveTypingStop) window.__stackLiveTypingStop();
  window.__stackLiveTyping = VERSION;

  const setInputValue = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set;
  const timers = new WeakMap();
  let counter = 0;
  window.__stackLiveTypingSent = 0;  // for the browser test

  // The editor box's widget key, from the st-key-editor_field_<g>_<i> class
  // Streamlit puts on its container — null for any other text box (chat).
  function fieldKey(box) {
    const holder = box.closest('[class*="st-key-editor_field_"]');
    if (!holder) return null;
    const match = holder.className.match(/st-key-(editor_field_[0-9]+_[0-9]+)/);
    return match ? match[1] : null;
  }

  function send(box) {
    const key = fieldKey(box);
    const channel = document.querySelector(".st-key-__CHANNEL__ input");
    if (!key || !channel) return;
    counter = (counter + 1) % 1000;
    const message = JSON.stringify({key: key, seq: Date.now() * 1000 + counter, text: box.value});
    // Fill the hidden field the way typing would (React only notices a value
    // set through the native setter plus an input event), then hand it over
    // with Enter — a "keypress" Enter: Streamlit's one-line field ignores a
    // simulated "keydown" one (checked in the browser).
    setInputValue.call(channel, message);
    channel.dispatchEvent(new Event("input", {bubbles: true}));
    channel.dispatchEvent(new KeyboardEvent("keypress", {
      key: "Enter", code: "Enter", keyCode: 13, which: 13, charCode: 13, bubbles: true,
    }));
    window.__stackLiveTypingSent += 1;
  }

  function onInput(event) {
    const box = event.target;
    if (!event.isTrusted || !box || box.tagName !== "TEXTAREA" || !fieldKey(box)) return;
    clearTimeout(timers.get(box));
    timers.set(box, setTimeout(function () { send(box); }, __PAUSE__));
  }
  document.addEventListener("input", onInput);

  window.__stackLiveTypingStop = function () {
    document.removeEventListener("input", onInput);
    window.__stackLiveTyping = null;
  };
})();
"""


def live_typing_script() -> str:
    """The installer's JavaScript itself, with its settings filled in."""
    return (
        _SCRIPT.replace("__VERSION__", _VERSION)
        .replace("__CHANNEL__", CHANNEL_KEY)
        .replace("__PAUSE__", str(PAUSE_MS))
    )


def live_typing_html() -> str:
    """
    The <script> that installs it; draw with st.html(...,
    unsafe_allow_javascript=True). Base64 behind a loader with no `<` or
    `>`, because st.html's sanitiser silently empties a script holding a
    `<` (see ui/editor_highlight.py's editor_highlight_html).
    """
    encoded = base64.b64encode(live_typing_script().encode("utf-8")).decode("ascii")
    return (
        "<script>(function () { var bytes = Uint8Array.from(atob('" + encoded + "'), "
        "function (c) { return c.charCodeAt(0); }); "
        "(0, eval)(new TextDecoder('utf-8').decode(bytes)); })();</script>"
    )


def parse_live_message(raw: str) -> Optional[tuple]:
    """
    (generation, index, seq, text) from one message the script sent — None
    for anything that isn't one (an empty field, a malformed or foreign
    message), so a bad message is ignored rather than raised.
    """
    try:
        message = json.loads(raw or "")
        key_match = _FIELD_KEY.match(str(message["key"]))
        seq, text = int(message["seq"]), message["text"]
    except (ValueError, KeyError, TypeError):
        return None
    if not key_match or not isinstance(text, str):
        return None
    return int(key_match.group(1)), int(key_match.group(2)), seq, text


def accept_live_message(live: dict, current_generation: int, box_count: int, parsed: Optional[tuple]) -> Optional[int]:
    """
    Record one parsed message in `live` ({box index: (seq, text)}) when it
    is current, and return that box's index — None when it is ignored: from
    another generation of the editor (before an Undo, a restore or a
    reload), for a box that doesn't exist, or older than one already kept.
    """
    if parsed is None:
        return None
    generation, index, seq, text = parsed
    if generation != current_generation or not 0 <= index < box_count:
        return None
    if index in live and live[index][0] >= seq:
        return None
    live[index] = (seq, text)
    return index
