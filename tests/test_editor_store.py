"""
agents/editor_store.py — the "Edit by hand" store, out of ui/ since the web
app's phase 0 (2026-10-07) so the dev UI and the server share it. The
contract the move added: no Streamlit, and the functions that can put an
edit in the preview return it rather than storing it somewhere themselves.
"""

import subprocess
import sys

from agents import editor_store as store
from tests.test_session_draft import QUESTION_XML, RELATIVE_PATH

LATEST = {"xml": QUESTION_XML, "relative_path": RELATIVE_PATH}


def _text_box(editor: dict) -> int:
    return editor["labels"].index("QUESTIONTEXT")


def test_the_store_imports_no_streamlit():
    """The web app's server imports this; it must not drag Streamlit in."""
    code = "import sys, agents.editor_store; print('streamlit' in sys.modules)"
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert result.stdout.strip() == "False"


def test_a_new_editor_carries_the_generation_on_and_shows_the_save_message():
    first = store.new_editor(LATEST, draft_number=1)
    second = store.new_editor(LATEST, draft_number=2, previous=first, saved_message="Saved.")
    assert (first["generation"], second["generation"]) == (0, 1)
    assert first["status"] is None and second["status"] == ("success", "Saved.")
    assert second["saved_values"] == second["values"]


def test_preview_edit_returns_the_edit_and_the_draft_it_is_based_on():
    editor = store.new_editor(LATEST, draft_number=3)
    store.change_field(editor, _text_box(editor), "What is 2+2? [[input:ans1]] [[validation:ans1]]")
    preview = store.preview_edit(editor)
    assert preview["based_on"] == 3 and "What is 2+2?" in preview["xml"]


def test_after_edit_returns_a_preview_only_when_automatic_preview_is_on():
    editor = store.new_editor(LATEST, draft_number=1)
    store.change_field(editor, _text_box(editor), "What is 2+2? [[input:ans1]] [[validation:ans1]]")
    assert store.after_edit(editor, auto_preview=False) is None
    assert "What is 2+2?" in store.after_edit(editor, auto_preview=True)["xml"]


def test_undo_and_restore_go_back_and_redraw_the_boxes():
    editor = store.new_editor(LATEST, draft_number=1)
    box = _text_box(editor)
    original = editor["values"][box]
    store.change_field(editor, box, "changed [[input:ans1]] [[validation:ans1]]")
    store.restore_field(editor, box, auto_preview=False)
    assert editor["values"][box] == original and editor["generation"] == 1
    store.undo_field(editor, box, auto_preview=False)  # the restore is undoable
    assert editor["values"][box].startswith("changed") and editor["generation"] == 2
