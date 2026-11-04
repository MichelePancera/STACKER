"""
The "Edit by hand" panel's form for the INPUT and QTEST sections: one row
per line, the KEY a fixed label, only its value editable (Michele,
2026-09-30: "le varie parti in maiuscolo che corrispondono a dei fields ...
non fossero editabili, e che fossero editabili solo i loro valori"). The
PRTs have their own, richer form (ui/prt_editor.py); this is the same idea
for the two sections that are plain `KEY: value` lines.

HOW IT FITS THE EDITOR — THE SAME CONTRACT AS ui/prt_editor.py: this module
owns no state. The panel's store keeps each section as its text, exactly as
before; every widget is drawn from that text, and every change is written
back as text through the `commit(new_body, redraw)` callback the panel
passes in — so undo, "Back to last save", automatic preview and Save work
unchanged, and the Author reads the same text it always did.

WHAT EACH SECTION ACCEPTS mirrors the parsers the agents use, so the form
never offers a line they would reject:
  INPUT — one `KEY: value` per line (agents/author_fields.py's
          _parse_input_block). TYPE, TANS and ANSWERTEST are required; every
          other key is an input option (agents/moodle_import_defaults.py's
          INPUT_DEFAULTS lists STACK's, with their defaults).
  QTEST — DESCRIPTION, `INPUT <input>` and `EXPECT <prt>` lines, a value
          possibly running over several lines (agents/prt_qtest_format.py's
          parse_qtest_spec).
Text that doesn't read that way (a half-typed line, an unknown key) makes
the form step aside: the caller shows the plain text box so it can be fixed.

CHOICES ARE DROPDOWNS (Michele, 2026-09-30): TYPE, ANSWERTEST and the
input options that take one of a fixed set of values (MUSTVERIFY and the
other yes/no ones, SHOWVALIDATION, INSERTSTARS, SYNTAXATTRIBUTE) offer
exactly Moodle's values — see INPUT_CHOICES. Free-text keys stay boxes.

REMOVING AND ADDING: emptying an optional value removes its line (for an
input option, that means STACK's default — the import-safe expansion writes
it back on save); a required one stays as an empty line, so the check names
it. "Add" offers the keys the section doesn't have yet.

The logic (split_rows, join_rows, set_row, add_row) is plain Python in
agents/keyed_form.py (moved 2026-10-07, shared with the web app);
tests/test_keyed_section_editor.py checks it there.
"""

from typing import Callable

# The logic lives in agents/keyed_form.py since 2026-10-07, shared with the web app.
from agents.keyed_form import (  # noqa: F401 - re-exported for this module's callers
    INPUT_CHOICES,
    INPUT_DEFAULT_VALUES,
    INPUT_OPTION_KEYS,
    INPUT_REQUIRED,
    _required,
    add_row,
    addable_keys,
    choice_options,
    join_rows,
    set_row,
    split_rows,
)


# --- The widgets ------------------------------------------------------------


def _on_row(kind: str, widget_key: str, position: int, get_body: Callable, commit: Callable) -> None:
    import streamlit as st  # imported here so the logic above needs no Streamlit
    rows = split_rows(kind, get_body())
    if rows is None or position >= len(rows):
        return
    body = join_rows(kind, set_row(rows, position, st.session_state[widget_key] or ""))
    # A line left out (value emptied) shifts every row below it: redraw them all fresh.
    commit(body, len(split_rows(kind, body) or []) != len(rows))


def render_keyed_section(kind: str, get_body: Callable, commit: Callable, key_prefix: str,
                         input_names: list = (), prt_names: list = (), disabled: bool = False) -> bool:
    """
    Draw the form for one INPUT or QTEST section whose text is `get_body()`.
    `commit(new_body, redraw)` writes a change back to the panel's store.
    Returns False, drawing nothing, when the text doesn't read as this kind
    of section — the caller then shows the plain text box.
    `input_names`/`prt_names` (the question's own) are what a QTEST's "Add"
    can offer. `disabled` greys every widget out (read-only while the
    Author builds — ui/app.py).
    """
    import streamlit as st

    rows = split_rows(kind, get_body())
    if rows is None:
        return False

    for position, (key, value) in enumerate(rows):
        widget_key = f"{key_prefix}_r{position}"
        default = INPUT_DEFAULT_VALUES.get(key) if kind == "INPUT" else None
        # The key is the field's LABEL — fixed text above the box, never in
        # it: it's the structure, not the content. Above rather than beside,
        # because the editor is a third of the screen wide and a key beside
        # its box wrapped mid-word ("ANSWERTES T", first browser check).
        common = dict(
            label=key, key=widget_key, disabled=disabled,
            on_change=_on_row, args=(kind, widget_key, position, get_body, commit),
        )
        options = choice_options(key, value) if kind == "INPUT" else []
        if options:
            # A choice: a dropdown, so only a value STACK accepts can be picked.
            values = [v for v, _ in options]
            st.selectbox(
                options=values, index=values.index(value) if value in values else None,
                format_func=dict(options).get, placeholder="Choose…",
                help=f"STACK's default: {dict(options).get(default, default)}." if default else "Required.",
                **common,
            )
            continue
        common["help"] = (
            (f"STACK's default: {default!r}. " if default is not None else "")
            + ("Required." if key in _required(kind) else "Empty it to remove this line.")
        )
        if "\n" in value:
            st.text_area(value=value, height=100, **common)
        else:
            st.text_input(value=value, placeholder=default or None, **common)

    choices = addable_keys(kind, rows, input_names, prt_names)
    if choices:
        pick_col, value_col = st.columns(2)
        new_key = pick_col.selectbox("Add a line", choices, index=None, placeholder="Choose a key", key=f"{key_prefix}_add_key", disabled=disabled)
        new_options = choice_options(new_key, "") if kind == "INPUT" and new_key else []
        if new_options:
            new_value = value_col.selectbox(
                "Its value", [v for v, _ in new_options], format_func=dict(new_options).get,
                index=None, placeholder="Choose…", key=f"{key_prefix}_add_choice_{new_key}", disabled=disabled,
            ) or ""
        else:
            new_value = value_col.text_input(
                "Its value", key=f"{key_prefix}_add_value", disabled=disabled,
                placeholder=INPUT_DEFAULT_VALUES.get(new_key) or "" if kind == "INPUT" and new_key else "",
            )
        if st.button("Add", key=f"{key_prefix}_add", disabled=disabled or not (new_key and new_value.strip())):
            commit(join_rows(kind, add_row(kind, rows, new_key, new_value.strip())), True)
            st.rerun(scope="fragment")
    return True
