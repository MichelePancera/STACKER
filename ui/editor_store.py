"""
The dev UI's side of the "Edit by hand" store: its widget keys and box
heights, and where it keeps the store (st.session_state.editor) and the
unsaved preview (st.session_state.human_edit_preview). The store itself and
everything built from it is agents/editor_store.py (moved there for the web
app's phase 0, 2026-10-07); the widgets are ui/editor_panel.py.

The names below are the ones ui/editor_panel.py has always used, so the
panel didn't change with the move.
"""

import streamlit as st

from agents import editor_store as store
from agents.editor_store import (  # noqa: F401 (imported by ui/editor_panel.py under these names)
    add_tag_sections as _add_tag_sections,
    built_edit as _built_edit,
    change_field as _change_field,
    editor_display_order as _editor_display_order,
    editor_is_stale as _editor_is_stale,
    editor_problem as _editor_problem,
    export_edit as _export_edit,
    field_value as _field_value,
    redraw_boxes as _redraw_boxes,
    saved_value as _saved_value,
    validate_edit as _validate_edit,
)


def _editor_field_key(generation: int, index: int) -> str:
    return f"editor_field_{generation}_{index}"


def _editor_extra_key(generation: int) -> str:
    return f"editor_extra_{generation}"


def _editor_box_height(label: str) -> int:
    """Taller boxes for the sections that are usually long; compact ones for the rest."""
    keyword = label.split(" ", 1)[0]
    if keyword in ("QUESTIONTEXT", "QUESTIONVARIABLES"):
        return 220
    if keyword in ("PRT", "QTEST", "GENERALFEEDBACK"):
        return 160
    return 100


def _seed_editor(latest: dict, draft_number: int) -> None:
    """(Re)load the editor from `latest` — see agents/editor_store.py's new_editor for why the store, not the boxes, holds the text."""
    st.session_state.editor = store.new_editor(
        latest, draft_number,
        previous=st.session_state.get("editor"),
        saved_message=st.session_state.pop("editor_saved_message", None),
    )


def _auto_preview_on() -> bool:
    return bool(st.session_state.get("show_editor") and st.session_state.get("editor_auto_preview"))


def _show_in_preview(preview) -> None:
    """An edit that built goes to the preview panel; one that didn't leaves the last one there."""
    if preview is not None:
        st.session_state.human_edit_preview = preview


def _preview_edit(editor: dict, automatic: bool = False, live: bool = False) -> None:
    _show_in_preview(store.preview_edit(editor, automatic=automatic, live=live))


def _after_edit(editor: dict) -> None:
    _show_in_preview(store.after_edit(editor, _auto_preview_on()))


def _undo_field(editor: dict, field) -> None:
    _show_in_preview(store.undo_field(editor, field, _auto_preview_on()))


def _restore_field(editor: dict, field) -> None:
    _show_in_preview(store.restore_field(editor, field, _auto_preview_on()))


def _restore_all_fields(editor: dict) -> None:
    _show_in_preview(store.restore_all_fields(editor, _auto_preview_on()))
