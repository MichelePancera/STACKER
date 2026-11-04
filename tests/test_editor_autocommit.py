"""
ui/editor_autocommit.py — the real-time preview follows typing, not only
leaving a box (Michele, 2026-09-30: "it does not update while I'm typing").
The behaviour itself was checked in a real browser (see PROJECT_LOG.md);
these guard the contracts that made it safe.
"""

import base64
import re

from ui.editor_autocommit import ENABLED, PAUSE_MS, editor_autocommit_html, editor_autocommit_script
from ui.editor_highlight import EDITOR_LABEL_PREFIXES
from tests.test_ui_app import ui_source



def _decoded(html: str) -> str:
    return base64.b64decode(re.search(r"atob\('([^']*)'\)", html).group(1)).decode("utf-8")


def test_the_script_hands_over_only_after_a_pause_in_typing():
    """Handing over mid-typing sent the cursor to the end of the box (Streamlit
    rewrites the text after a Ctrl+Enter): letters typed at the start went on
    at the end. So it waits for a pause, and puts the cursor back."""
    script = editor_autocommit_script()
    assert f"performance.now() - lastTyped < {PAUSE_MS}" in script
    assert "keepCaret(box);" in script and "setSelectionRange" in script
    # Only the person's own keys count as typing or as moving the cursor —
    # not the Ctrl+Enter this script dispatches itself.
    assert script.count("isTrusted") >= 2


def test_it_only_ever_touches_the_editors_boxes_never_the_chat():
    script = editor_autocommit_script()
    for prefix in EDITOR_LABEL_PREFIXES:
        assert prefix in script
    assert 'getAttribute("aria-label")' in script


def test_it_stays_off_until_keystrokes_are_held_back_during_the_rewrite():
    """2026-09-30, browser: with human-like typing, letters moved to the end
    of the box or were lost in 2 runs of 3, at a 0.3 s and a 1.2 s pause
    alike. Switched off until the proper fix exists; turning it back on
    must come with that fix and a browser run of irregular typing."""
    assert ENABLED is False
    assert "__stackAutoCommitStop()" in _decoded(editor_autocommit_html(True))


def test_on_installs_off_stops_and_neither_carries_a_raw_angle_bracket(monkeypatch):
    """st.html's sanitiser silently drops a <script> whose text holds a `<`
    (ui/editor_highlight.py) — hence base64 behind a loader."""
    import ui.editor_autocommit as autocommit
    monkeypatch.setattr(autocommit, "ENABLED", True)
    on, off = editor_autocommit_html(True), editor_autocommit_html(False)
    assert "__stackAutoCommit = VERSION" in _decoded(on)
    assert "__stackAutoCommitStop()" in _decoded(off) and "setInterval" not in _decoded(off)
    for html in (on, off):
        inner = html[len("<script>"):-len("</script>")]
        assert "<" not in inner and ">" not in inner


def test_the_editor_draws_it_right_after_the_real_time_preview_toggle():
    source = ui_source()
    toggle_at = source.find('key="editor_auto_preview"')
    hook_at = source.find("st.html(editor_autocommit_html(auto_preview), unsafe_allow_javascript=True)")
    assert toggle_at != -1 and hook_at != -1 and toggle_at < hook_at
