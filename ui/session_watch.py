"""
The page's one lookout: a tiny timered fragment in ui/app.py
(_watch_session) that redraws the chat or the preview only when something
they show has actually changed — instead of each of them redrawing itself
on a timer, whether or not anything changed.

WHY (measured 2026-09-30, Michele: "the UI is not running smooth"): five
fragments ticked on their own timers (chat 1s, the Concierge<->Planner
watcher 1s, the Author's on/off checkbox 1s, the editor's watcher 2s, the
preview 3s), even before any agent had started. Every tick makes
Streamlit's browser code redraw the page, and that cost grows with the
page: with the editor and preview open, the browser was busy ~30% of the
time sitting idle and ~60% while typing, almost all of it Streamlit's own
drawing code — not the page's own scripts (highlighter, preview
crossfade), which measured negligible.

HOW A WATCHER REDRAWS ANOTHER PANEL: Streamlit (1.57) has no way for one
fragment to rerun another — st.rerun's scopes are "this fragment" or "the
whole page", and a whole-page rerun repaints the editor's boxes, losing
anything typed but not yet handed over (see _render_editor_fragment). But
clicking a widget inside a fragment reruns exactly that fragment. So the
chat and the preview each carry a hidden button (POKE_KEYS), and when the
watcher sees a change it draws a one-line script that clicks the right
one. Checked in a real browser before building this: one redraw per
change, none while idle.

WHAT COUNTS AS A CHANGE is a small "stamp" of cheap facts (see
watch_stamp): how many records the session's event stream holds, the
agent thread's three states, the thinking in flight, the unsaved edit on
preview, the agents' on/off settings. Only when the stamp moves does the
watcher read the records at all.
While you type a reply the stamp stays still, so nothing redraws — which
is what "slow ticks while waiting on you" needed to achieve, with no
second timer.

THE OLD RACE STAYS COVERED (2026-07-14): the chat's 1s tick existed
because the agent thread can flag "waiting for you" a moment before its
reply reaches the log. The stamp holds both facts separately, so whichever
lands second moves the stamp again and brings one more redraw.
"""

import hashlib
from typing import Optional

# The hidden button inside each panel the watcher can redraw. Its key is
# also the CSS class Streamlit gives its container (st-key-<key>), which is
# how POKE_CSS hides it and the poke script finds it.
POKE_KEYS = {"chat": "poke_chat", "preview": "poke_preview"}

POKE_CSS = "<style>" + " ".join(f".st-key-{key} {{ display: none; }}" for key in POKE_KEYS.values()) + "</style>"


def edit_preview_stamp(human_edit_preview: Optional[dict]) -> Optional[str]:
    """A short fingerprint of the unsaved edit on preview (None when there is none)."""
    if not human_edit_preview:
        return None
    text = f"{human_edit_preview.get('based_on')}\n{human_edit_preview.get('xml', '')}"
    return hashlib.sha1(text.encode("utf-8")).hexdigest()


def watch_stamp(events, started: bool, awaiting: bool, finished: bool, crashed: bool,
                human_edit_preview: Optional[dict], enabled: tuple) -> dict:
    """
    Everything the watcher compares from one tick to the next — all cheap
    to read. `events` is the session's live stream (agents/event_stream.py):
    two counters in memory, where this used to stat the log file and the
    live-thinking file on disk (until 2026-10-02, cleanup review D5).
    """
    return {
        "log": events.record_count(),
        "started": started,
        "awaiting": awaiting,
        "finished": finished,
        "crashed": crashed,
        "thinking": events.live_version,
        "edit": edit_preview_stamp(human_edit_preview),
        "enabled": enabled,  # the on/off setting of each agent that has one (the sidebar's checkboxes)
    }


# The stamp's parts the chat panel shows something of.
_CHAT_PARTS = ("log", "started", "awaiting", "finished", "crashed", "thinking")


def panels_to_poke(before: Optional[dict], now: dict, previews_before: Optional[int], previews_now: int) -> list:
    """
    Which of the chat and the preview need a redraw, going from stamp
    `before` to stamp `now` — [] when nothing they show changed.
    `previews_*` count the log's records carrying a question (the ones the
    preview shows), so a new log line that isn't a question leaves the
    preview alone. The chat only while an agent has been started: before
    that it shows the two start buttons, which nothing here changes.
    """
    if before is None:
        return []  # first look: the page was just drawn, nothing is stale yet
    panels = []
    if now["started"] and any(before.get(part) != now[part] for part in _CHAT_PARTS):
        panels.append("chat")
    if previews_before != previews_now or before.get("edit") != now["edit"]:
        panels.append("preview")
    return panels


def poke_html(panels: list, nonce: int) -> str:
    """
    The script that clicks the hidden buttons of `panels`; draw it with
    st.html(..., unsafe_allow_javascript=True). `nonce` makes each poke's
    HTML different from the last, so the browser runs it again rather than
    keeping the previous copy. Written without `<` or `>` in the script
    body: st.html's sanitiser silently empties a script holding one (see
    ui/editor_highlight.py).
    """
    selectors = ", ".join(f".st-key-{POKE_KEYS[panel]} button" for panel in panels)
    # WHY THE CLICK IS STOPPED AT #root — CONFIRMED REAL (Michele, 2026-09-30:
    # "if I click on a drop-down like the answer test, it closes automatically
    # while I try to look at it", editing by hand while the Planner thought).
    # An open dropdown closes on ANY click that reaches the document — its
    # "clicked outside me" check — and a scripted click counts too (measured
    # in a real browser: a plain .click() on the page's title closed it, a
    # focus change didn't). While an agent streams its thinking, the chat is
    # poked about once a second, so every open dropdown closed within a
    # second. Streamlit's own click handling sits on the #root element (the
    # button still fires, the panel still redraws); a listener on #root
    # stops the click there, before it bubbles up to the document.
    return (
        f"<script>/* poke {nonce} */(function () {{ "
        f"var root = document.getElementById('root'); "
        f"var stop = function (e) {{ e.stopPropagation(); }}; "
        f"if (root) root.addEventListener('click', stop); "
        f"try {{ document.querySelectorAll('{selectors}').forEach(function (b) {{ b.click(); }}); }} "
        f"finally {{ if (root) root.removeEventListener('click', stop); }} "
        f"}})();</script>"
    )
