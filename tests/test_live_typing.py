"""
ui/live_typing.py — the real-time preview follows text still being typed,
through a hidden field of its own so the box being typed in is never
touched (Michele, 2026-09-30). The typing behaviour itself is checked in a
real browser (PROJECT_LOG.md); these guard the rules that keep it safe and
the switch that makes it reversible.
"""

import base64
import json
import re

from ui import live_typing
from ui.live_typing import accept_live_message, parse_live_message
from tests.test_ui_app import store_source, ui_source



def _message(key="editor_field_3_1", seq=100, text="hello"):
    return json.dumps({"key": key, "seq": seq, "text": text})


def test_a_message_names_its_box_by_widget_key_generation_and_index():
    assert parse_live_message(_message()) == (3, 1, 100, "hello")


def test_anything_that_is_not_a_message_is_ignored_not_raised():
    for raw in ("", "not json", json.dumps({"key": "chat_box", "seq": 1, "text": "x"}),
                json.dumps({"key": "editor_field_1_0", "seq": "soon", "text": "x"}), json.dumps([1, 2])):
        assert parse_live_message(raw) is None


def test_only_the_current_newest_message_for_a_real_box_is_kept():
    live = {}
    assert accept_live_message(live, 3, 5, parse_live_message(_message(seq=100))) == 1
    # older than one already kept: a late arrival
    assert accept_live_message(live, 3, 5, parse_live_message(_message(seq=99, text="old"))) is None
    assert live[1] == (100, "hello")
    # another generation (from before an Undo, a restore or a reload)
    assert accept_live_message(live, 4, 5, parse_live_message(_message(seq=200))) is None
    # a box that doesn't exist
    assert accept_live_message(live, 3, 1, parse_live_message(_message(seq=300))) is None


def test_the_script_never_writes_to_the_box_being_typed_in():
    """The whole point (the earlier approach lost letters by making that box
    hand over): the script only READS the box and writes the hidden field."""
    script = live_typing.live_typing_script()
    assert "box.value" in script
    assert "setInputValue.call(channel" in script and "setInputValue.call(box" not in script
    assert "box.dispatchEvent" not in script
    # A simulated keypress Enter hands the hidden field over; keydown doesn't (browser-checked).
    assert '"keypress"' in script
    assert "event.isTrusted" in script


def test_the_loader_carries_no_raw_angle_bracket():
    html = live_typing.live_typing_html()
    inner = html[len("<script>"):-len("</script>")]
    assert "<" not in inner and ">" not in inner
    decoded = base64.b64decode(re.search(r"atob\('([^']*)'\)", html).group(1)).decode("utf-8")
    assert decoded == live_typing.live_typing_script()


def test_one_switch_turns_it_off_and_every_hook_in_the_app_is_marked():
    """Michele: "easily reversible". ENABLED gates the only thing that
    starts it; every line it adds to the page carries the marker, so
    removing it is a search."""
    source = ui_source()
    store = store_source()  # agents/editor_store.py, the store out of ui/ (2026-10-07)
    assert "if live_typing.ENABLED:  # live typing (ui/live_typing.py)" in source
    # the box's own text change drops the override — it never outlives a real edit
    assert 'editor.get("live", {}).pop(field, None)' in store
    # Save / Validate never build from the live copy: only the preview asks for it
    assert "edited_xml(editor, live=live)" in store
    assert (source + store).count("live=True") == 1
