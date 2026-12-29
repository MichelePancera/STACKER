"""
The "Edit by hand" store and what is built from it, with no widgets and no
Streamlit: the boxes' values, their undo history and saved values, the
edited question as fields text and XML, and Preview / Validate / Export.
The editing logic underneath is agents/human_edit.py.

In agents/ since the web app's phase 0 (2026-10-07), so the dev UI and the
web app's server share one store. The dev UI's side (its widget keys, box
heights, and where it keeps the store and the preview: st.session_state)
is ui/editor_store.py.

THE EDITOR is a plain dict (see new_editor). The functions that can put an
edit in the preview (preview_edit, after_edit, undo_field, restore_field,
restore_all_fields) RETURN the preview, {"xml", "based_on"}, or None; the
caller decides where it goes. They take `auto_preview`: whether "Automatic
preview" is on, which only the caller knows.
"""

from typing import Optional

from agents.human_edit import (
    EditableSection,
    fields_text_from_sections,
    fields_text_from_xml,
    sections_for_new_tags,
    sections_from_xml,
    xml_from_fields_text,
)
from agents.moodle_export import describe_export, export_for_moodle
from agents.stack_api_client import StackApiClient


def editor_display_order(labels: list) -> list:
    """
    The order the editor draws its boxes in, as indices into the store:
    QUESTIONVARIABLES first, then everything else in its usual order
    (Michele, 2026-09-29: the variables are defined before the text uses
    them, so they read first). Display only — the store, the undo history
    and the fields text keep the Author's own order, so nothing an agent
    sees or a save writes changes.
    """
    first = [i for i, label in enumerate(labels) if label.split(" ", 1)[0] == "QUESTIONVARIABLES"]
    return first + [i for i in range(len(labels)) if i not in first]


def new_editor(latest: dict, draft_number: int, previous: Optional[dict] = None,
               saved_message: Optional[str] = None) -> dict:
    """
    A store loaded from `latest` — the record whose XML is on screen —
    remembering what it was seeded from, so a save can graft the edit into
    exactly that XML (agents/human_edit.py) and a newer draft arriving later
    is noticed rather than silently edited over. `previous`: the store this
    one replaces, if any (its generation is carried on). `saved_message`:
    the message of a save just made, shown as the new store's status.

    THE STORE IS THE SOURCE OF TRUTH, THE TEXT BOXES ARE VIEWS OF IT —
    confirmed necessary live, first sitting (2026-08-26): the first version
    seeded the widgets' own session_state keys and read them back, and
    Michele saw every box go blank after a few seconds of waiting, or on
    any button click. Streamlit's backend does keep another fragment's
    widget state across the chat/preview fragments' timer ticks (checked
    in 1.57's stale-widget logic), so the reset is on the browser side:
    on a tick it re-draws the boxes from their `default` in the proto —
    which was "" — instead of the value it had. The sidebar sliders never
    showed it because their default IS the current value. So now every
    box is drawn with `value=<store>` on every run (a re-draw shows the
    real text), the store is updated from a box only through its
    on_change (a box that lost its value can't blank the store), and
    everything preview/validate/save builds from is the store.

    WHY A `generation`: a widget that already has state ignores a changed
    `value=`, so Reload/Save can't refresh the boxes by changing what
    they're seeded with — and writing a widget's own key programmatically
    is exactly the pattern that failed. Bumping the generation gives every
    box a brand-new key (ui/editor_store.py): fresh widgets take the
    store's new content, the old ones go stale and Streamlit drops them.

    Raises ValueError for a question whose PRT/qtest can't be offered as an
    editable spec (the same guardrail the Author is held to — see
    agents/question_fields_bridge.py); the caller shows it as "not editable
    here" rather than working around it.
    """
    sections = sections_from_xml(latest["xml"])
    values = [section.body for section in sections]
    return {
        "generation": previous["generation"] + 1 if previous else 0,
        "draft_number": draft_number,
        "labels": [section.label for section in sections],
        "values": values,
        "extra": "",
        # What every box held when the editor was loaded — "the latest
        # saved version" the restore buttons go back to (Michele,
        # 2026-09-29). A save reloads the editor, so after one it is the
        # version just saved.
        "saved_values": list(values),
        # Sections added because the question text gained a tag for them
        # (add_tag_sections): while such a box is empty it doesn't exist,
        # so "Back to last save" takes an added section away again.
        "added_labels": set(),
        # Per box (its index, or "extra"): the values it held before each
        # change, newest last — what ↶ Undo steps back through.
        "history": {},
        # Set when a save needs the person's choice first (which branch, or
        # "replace a newer version?") — see ui/editor_panel.py's _save_edit.
        "pending_save": None,
        "base_xml": latest["xml"],
        "base_fields_text": fields_text_from_xml(latest["xml"]),
        "relative_path": latest.get("relative_path"),
        "record": latest,
        "status": ("success", saved_message) if saved_message else None,
    }


# --- One box's value, its undo history and its saved value (2026-09-29) ---
#
# Michele: "for every field we should have an undo button and also a button
# that goes back to before any edit", where "before any edit" is the latest
# saved version. A box is named by its index in editor["values"], or by
# "extra" for the new-sections box. A change is recorded when the box's
# on_change fires — when the person leaves the box (or presses Ctrl+Enter),
# not per keystroke; inside a box the browser's own Ctrl+Z still undoes
# typing. Restores go through change_field too, so ↶ Undo can take a
# restore back.


def field_value(editor: dict, field) -> str:
    return editor["extra"] if field == "extra" else editor["values"][field]


def saved_value(editor: dict, field) -> str:
    return "" if field == "extra" else editor["saved_values"][field]


def _set_field_value(editor: dict, field, value: str) -> None:
    if field == "extra":
        editor["extra"] = value
    else:
        editor["values"][field] = value
        editor.get("live", {}).pop(field, None)  # live typing (ui/live_typing.py): the box's own text wins


def change_field(editor: dict, field, value: str) -> bool:
    """Put `value` in one box's store, remembering what it held before (for ↶ Undo). False when nothing changed."""
    old = field_value(editor, field)
    if value == old:
        return False
    editor["history"].setdefault(field, []).append(old)
    _set_field_value(editor, field, value)
    return True


def redraw_boxes(editor: dict) -> None:
    """
    Make the boxes show the store again after a change made by a button,
    not by typing: a new generation gives every box a new key, and a new
    box takes its value from the store (see new_editor for why writing a
    box's own key isn't an option).
    """
    editor["generation"] += 1


def after_edit(editor: dict, auto_preview: bool) -> Optional[dict]:
    """
    Whatever follows any change to the store: with "Automatic preview" on,
    the preview follows it (returned); otherwise a problem message on
    screen is brought up to date.

    WHY THE SECOND HALF (Michele, 2026-09-30): an error from "Send to
    preview" or Validate stayed on screen, in red, after the box it was
    about had been corrected — the message was only ever replaced by the
    next button press. Now any change re-checks that the edit builds (the
    same cheap, local check those buttons start with — no STACK-API call):
    fixed, the message goes; still broken, it shows the current problem
    instead of the old one. A STACK-API verdict is dropped too, since it
    was about the text before this change; Validate gives a fresh one.
    """
    if auto_preview:
        return preview_edit(editor, automatic=True)
    status = editor.get("status")
    if not status or status[0] not in ("error", "warning"):
        return None
    try:
        edited_xml(editor)
    except ValueError as exc:
        editor["status"] = ("error", f"Can't build this edit: {exc}")
        return None
    editor["status"] = None
    return None


def add_tag_sections(editor: dict) -> None:
    """
    Moodle's behaviour (Michele, 2026-09-30): a [[input:X]] or
    [[feedback:Y]] tag in the question text with no section for it gets one
    — see agents/human_edit.py's sections_for_new_tags. Appended at the end
    of the store with "" as their saved value; no redraw needed (their
    boxes are new, with new keys), so the box being typed in keeps its
    cursor.
    """
    current = [EditableSection(label=label, body=body) for label, body in zip(editor["labels"], editor["values"])]
    added = sections_for_new_tags(current)
    if not added:
        return
    for section in added:
        editor["labels"].append(section.label)
        editor["values"].append(section.body)
        editor["saved_values"].append("")
        editor["added_labels"].add(section.label)
    names = ", ".join(section.label for section in added)
    editor["status"] = (
        "info",
        f"The question text now mentions {names} — added below, as Moodle does. "
        f"Fill in the model answer (TANS) before it can be previewed.",
    )


def undo_field(editor: dict, field, auto_preview: bool) -> Optional[dict]:
    """↶ Undo on one box: back to what it held before its latest change."""
    history = editor["history"].get(field)
    if not history:
        return None
    _set_field_value(editor, field, history.pop())
    redraw_boxes(editor)
    return after_edit(editor, auto_preview)


def restore_field(editor: dict, field, auto_preview: bool) -> Optional[dict]:
    """One box back to the latest saved version — undoable like any other change."""
    if change_field(editor, field, saved_value(editor, field)):
        redraw_boxes(editor)
        return after_edit(editor, auto_preview)
    return None


def restore_all_fields(editor: dict, auto_preview: bool) -> Optional[dict]:
    """Every box back to the latest saved version; each box's ↶ Undo can take it back for that box."""
    fields = list(range(len(editor["values"]))) + ["extra"]
    changed = [field for field in fields if change_field(editor, field, saved_value(editor, field))]
    if not changed:
        editor["status"] = ("info", "Nothing to restore — every box already holds the latest saved version.")
        return None
    redraw_boxes(editor)
    editor["status"] = (
        "info",
        f"{len(changed)} box(es) back to the latest saved version (#{editor['draft_number']}). "
        f"↶ Undo on a box takes it back for that box.",
    )
    return after_edit(editor, auto_preview)


def edited_fields_text(editor: dict, live: bool = False) -> str:
    """
    The fields text the store currently holds — what preview/validate/save
    all build from. `live`: for the preview only, with the text still being
    typed in a box in place of that box's stored text (live typing (ui/live_typing.py)).
    """
    added = editor.get("added_labels", set())
    values = list(editor["values"])
    if live:  # live typing (ui/live_typing.py)
        for index, (_, text) in editor.get("live", {}).items():
            if 0 <= index < len(values):
                values[index] = text
    sections = [
        EditableSection(label=label, body=body)
        for label, body in zip(editor["labels"], values)
        # An added section emptied again (e.g. by "Back to last save") is gone.
        if not (label in added and not body.strip())
    ]
    return fields_text_from_sections(sections, extra_text=editor["extra"])


def _with_details(editor: dict) -> str:
    """What the edit is grafted onto: the question opened, with its tags, ID number... as the person changed them (agents/question_details.py)."""
    from agents.question_details import with_details
    return with_details(editor["base_xml"], editor.get("details") or {})


def edited_xml(editor: dict, live: bool = False) -> str:
    """The edited question as XML — or ValueError, with the same message the Author would get."""
    return xml_from_fields_text(_with_details(editor), edited_fields_text(editor, live=live), editor["relative_path"])


def preview_edit(editor: dict, automatic: bool = False, live: bool = False) -> Optional[dict]:
    """
    The edit for the preview panel, unsaved: {"xml", "based_on"}, or None
    when it doesn't build (the reason in the status). `automatic`: called by
    "Automatic preview" after a change rather than by the Preview button —
    same work, quieter wording, and an edit that doesn't build yet (a PRT
    half-typed) leaves the last one that did on screen instead of blanking
    the preview. `live`: with the text still being typed (live typing (ui/live_typing.py)),
    and silent — a half-typed tag mid-sentence shouldn't blink a warning;
    the box's own hand-over, when you leave it, reports as usual.
    """
    try:
        xml = edited_xml(editor, live=live)
    except ValueError as exc:
        if live:  # live typing (ui/live_typing.py)
            return None
        if automatic:
            editor["status"] = (
                "warning",
                f"Preview not updated — this edit doesn't build yet: {exc}\n\n"
                f"The preview still shows your last edit that did.",
            )
        else:
            editor["status"] = ("error", f"Can't build this edit: {exc}")
        return None
    if automatic:
        editor["status"] = ("info", "Preview updated with your edit — not saved yet.")
    else:
        editor["status"] = ("info", "Your edit is in the preview panel (it refreshes within a few seconds) — not saved yet.")
    return {"xml": xml, "based_on": editor["draft_number"]}


def validate_edit(editor: dict) -> None:
    """One real STACK-API check of the edited question — the same check_question() a build round runs."""
    try:
        xml = edited_xml(editor)
    except ValueError as exc:
        editor["status"] = ("error", f"Can't build this edit: {exc}")
        return
    result = StackApiClient().check_question(xml)
    if result.connection_error:
        editor["status"] = ("warning", f"Couldn't reach the STACK API: {result.connection_error}")
    elif result.passed:
        note = (
            f" ({len(result.observations)} qtest observation(s) — the Planner review explains those.)"
            if result.observations else ""
        )
        editor["status"] = ("success", "STACK API check passed." + note)
    else:
        editor["status"] = ("warning", "STACK API check FAILED:\n\n" + "\n\n".join(result.messages))


def built_edit(editor: dict):
    """(xml, fields text) of the edit — or None, with the reason already in the editor's status."""
    try:
        new_fields_text = edited_fields_text(editor)
        xml = xml_from_fields_text(_with_details(editor), new_fields_text, editor["relative_path"])
    except ValueError as exc:
        editor["status"] = ("error", f"Can't build this edit: {exc}")
        return None
    if xml == editor["base_xml"] and not editor.get("a_copy"):
        editor["status"] = ("info", "Nothing changed — nothing to save.")
        return None
    return xml, new_fields_text


def editor_is_stale(editor: dict, latest: dict) -> bool:
    """
    True when the editor's boxes hold a DIFFERENT question than the one the
    preview panel now follows — as opposed to a newer draft of the same one.
    The two cases get opposite treatment (see ui/editor_panel.py's
    _render_editor_fragment): a newer draft of the question being edited
    must never reseed over unsaved edits, but boxes still holding question
    A once the session has moved on to question B aren't protecting
    anything — question A's text under question B's preview is only ever a
    trap.

    relative_path is what identifies a question everywhere else in this file
    (the export button, human_edit's branch lookup), so it's the identity
    here too. A record without one (tolerated — see export_edit) compares
    as None, which still errs the
    right way: it differs from any real path, so the editor reloads rather
    than keeps showing the wrong question.
    """
    return editor["relative_path"] != latest.get("relative_path")


def editor_problem(editor: dict):
    """The editor's current error or warning as (kind, message), or None when there is none."""
    status = editor.get("status")
    return status if status and status[0] in ("error", "warning") else None


def export_edit(editor: dict) -> None:
    """
    "Save locally": the question as edited, saved or not, written out as a
    Moodle-importable file — agents/moodle_export.py's export_for_moodle(),
    the same one the Concierge uses when asked in chat, so the two can't
    drift apart. In the editor since 2026-09-30 (it was the preview panel's
    button), so it exports what you are working on.
    """
    try:
        xml = edited_xml(editor)
    except ValueError as exc:
        editor["status"] = ("error", f"Can't build this edit: {exc}")
        return
    if not editor.get("relative_path"):
        editor["status"] = ("warning", "This question doesn't say which file it is, so it can't be exported.")
        return
    try:
        export = export_for_moodle(editor["relative_path"], xml)
    except (ValueError, OSError) as exc:
        editor["status"] = ("warning", f"Couldn't export this question: {exc}")
        return
    # "info", never "success": nothing has reached Moodle yet and the person
    # still has a step to do (agents/moodle_export.py hands off, never pushes).
    editor["status"] = ("info", describe_export(export))
