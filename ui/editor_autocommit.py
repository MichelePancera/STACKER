"""
The automatic preview follows your typing, not only your clicks
(Michele, 2026-09-30: "it does not update while I'm typing. But when I
click out of the box, it does update").

WHY IT DIDN'T: a Streamlit text box hands its text to Python only when you
leave it or press Ctrl+Enter — so the editor's store, and with it the
automatic preview, never saw text still being typed.

WHAT THIS DOES: while the real-time preview is on, a small script in the
app's page presses Ctrl+Enter for you — on the editor box you are typing
in, once you PAUSE typing for PAUSE_MS, only if its text changed since the
last time. That is exactly the key Streamlit's own box listens for, so the
text goes through the usual door (the box's on_change, _capture_field in
ui/app.py): into the store, one ↶ Undo step, and the preview. Checked in a
real browser (Streamlit 1.57): a simulated Ctrl+Enter commits the box and
keeps the focus.

WHY ON A PAUSE, NOT ON A CLOCK — FOUND IN THE BROWSER, 2026-09-30: after a
Ctrl+Enter, Streamlit briefly writes the box's OLD text back and then the
new one (plain Streamlit does it too, checked in a minimal app), and
rewriting a box's text puts the cursor at its end. The first version handed
over every 2 seconds in mid-typing: letters typed at the start of a box
then went on at its end. Traced with every cursor-moving call logged: the
rewrite goes through React's own internals, so it can't be intercepted
cleanly. So the hand-over waits until the person's hands are still, and
keepCaret below puts the cursor (and the box's scroll) back where it was.

WHICH BOXES: the editor's, picked by label exactly as the live colours pick
them (ui/editor_highlight.py's EDITOR_LABEL_PREFIXES) — never the chat's
reply box, where Ctrl+Enter could mean "send".

Same delivery as the live colours: st.html with JavaScript allowed, the
script sent as base64 behind a tiny loader (DOMPurify drops a script with
a `<` in it), installed once per tab; drawing it again is harmless. Turning
the automatic preview off draws the stop instead.
"""

import base64
import json

from ui.editor_highlight import EDITOR_LABEL_PREFIXES

# A pause this long hands the box's text over; with the preview panel's 3s
# tick and ~1s of rendering, a pause shows up in the preview within ~2-5s.
PAUSE_MS = 1200
# How often the script looks for a pause.
_CHECK_EVERY_MS = 250

# Bumped whenever the script below changes, so a tab still running an older
# copy (the install guard keeps the first one) replaces it on the next draw.
_VERSION = "6"

_SCRIPT = r"""
(function () {
  const VERSION = "__VERSION__";
  if (window.__stackAutoCommit === VERSION) return;  // already running in this tab
  if (window.__stackAutoCommitStop) window.__stackAutoCommitStop();
  window.__stackAutoCommit = VERSION;

  const PREFIXES = __PREFIXES__;
  const sent = new WeakMap();  // box -> the text last handed over

  function isEditorBox(el) {
    if (!el || el.tagName !== "TEXTAREA") return false;
    const label = el.getAttribute("aria-label") || "";
    return PREFIXES.some(prefix => label.startsWith(prefix));
  }

  // What a box held when the cursor went in: Streamlit already has that.
  function onFocus(event) {
    if (isEditorBox(event.target)) sent.set(event.target, event.target.value);
  }
  document.addEventListener("focusin", onFocus);

  // When the person last typed in (or moved around) an editor box.
  let lastTyped = 0;
  function onTyping(event) {
    if (event.isTrusted && isEditorBox(event.target)) lastTyped = performance.now();
  }
  document.addEventListener("input", onTyping);
  document.addEventListener("keydown", onTyping);

  // After a Ctrl+Enter, Streamlit (1.57) puts the cursor at the END of the
  // text — plain Streamlit does it too, checked in a minimal app. Typing
  // at the start of a box would then continue at its end: seen in the
  // first browser check. So, for a moment after each hand-over, a cursor
  // that jumped to the end on its own is put back where it was, with the
  // box's scroll position. "On its own" = no key or click from the person
  // just before — their own moves (arrows, End, a click) are never undone.
  window.__stackCaretRestores = window.__stackCaretRestores || 0;  // for the browser test

  function keepCaret(box) {
    let saved = [box.selectionStart, box.selectionEnd, box.scrollTop];
    let lastUserAction = 0;
    const remember = () => { saved = [box.selectionStart, box.selectionEnd, box.scrollTop]; };
    // isTrusted: only the person's own keys and clicks — not the Ctrl+Enter
    // this script itself dispatches right after.
    const acted = (event) => { if (!event.isTrusted) return; lastUserAction = performance.now(); setTimeout(remember, 0); };
    box.addEventListener("keydown", acted);
    box.addEventListener("mousedown", acted);
    box.addEventListener("input", remember);
    const until = performance.now() + 2500;
    const check = () => {
      const atEnd = box.selectionStart === box.value.length && box.selectionEnd === box.value.length;
      const jumped = atEnd && saved[0] !== box.value.length && performance.now() - lastUserAction > 60;
      if (jumped && document.activeElement === box) {
        box.setSelectionRange(Math.min(saved[0], box.value.length), Math.min(saved[1], box.value.length));
        box.scrollTop = saved[2];
        window.__stackCaretRestores += 1;
      }
      if (performance.now() < until) requestAnimationFrame(check);
      else {
        box.removeEventListener("keydown", acted);
        box.removeEventListener("mousedown", acted);
        box.removeEventListener("input", remember);
      }
    };
    requestAnimationFrame(check);
  }

  function tick() {
    const box = document.activeElement;
    if (!isEditorBox(box)) return;
    if (performance.now() - lastTyped < __PAUSE__) return;  // still typing
    if (sent.get(box) === box.value) return;
    sent.set(box, box.value);
    keepCaret(box);
    box.dispatchEvent(new KeyboardEvent("keydown", {
      key: "Enter", code: "Enter", ctrlKey: true, bubbles: true, cancelable: true,
    }));
  }
  const timer = setInterval(tick, __CHECK__);

  window.__stackAutoCommitStop = function () {
    clearInterval(timer);
    document.removeEventListener("focusin", onFocus);
    document.removeEventListener("input", onTyping);
    document.removeEventListener("keydown", onTyping);
    window.__stackAutoCommit = null;
  };
})();
"""

_STOP = "if (window.__stackAutoCommitStop) { window.__stackAutoCommitStop(); }"


def _loader(script: str) -> str:
    """The script as base64 behind a loader with no `<` or `>` — see ui/editor_highlight.py's editor_highlight_html."""
    encoded = base64.b64encode(script.encode("utf-8")).decode("ascii")
    return (
        "<script>(function () { var bytes = Uint8Array.from(atob('" + encoded + "'), "
        "function (c) { return c.charCodeAt(0); }); "
        "(0, eval)(new TextDecoder('utf-8').decode(bytes)); })();</script>"
    )


def editor_autocommit_script() -> str:
    """The installer's JavaScript itself, with its settings filled in."""
    return (
        _SCRIPT.replace("__VERSION__", _VERSION)
        .replace("__PREFIXES__", json.dumps(list(EDITOR_LABEL_PREFIXES)))
        .replace("__PAUSE__", str(PAUSE_MS))
        .replace("__CHECK__", str(_CHECK_EVERY_MS))
    )


# SWITCHED OFF, 2026-09-30 — LETTERS CAN BE LOST. In a real browser, with
# irregular, human-like typing (gaps of 0.08-0.45 s plus the odd 1.3-1.6 s
# thinking pause), 2 runs in 3 ended with letters moved to the end of the
# box and one letter gone — at PAUSE_MS 300 and at 1200 alike (cleaner
# typing patterns had passed 3/3, which is why this shipped briefly).
# Cause: after each hand-over Streamlit writes the box's OLD text back and
# then the new one, and a key pressed in that instant is overwritten or
# lands at the end. A shorter pause only makes it more frequent. The fix
# that would make it safe — hold keystrokes back during that instant and
# insert them afterwards — is not built. Until it is, the real-time preview
# follows a box when you leave it (or press Ctrl+Enter yourself).
ENABLED = False


def editor_autocommit_html(on: bool) -> str:
    """Draw with st.html(..., unsafe_allow_javascript=True): installs the auto-commit when `on` (and ENABLED), stops it otherwise."""
    return _loader(editor_autocommit_script() if (on and ENABLED) else _STOP)
