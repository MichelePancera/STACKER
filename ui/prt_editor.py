"""
The "Edit by hand" panel's PRT editor, laid out like Moodle's own STACK edit
form: the PRT's settings, then one block per node (answer test, SAns, TAns,
test options, quiet; then "when true" and "when false", each with score
mode, score, penalty, next node, answer note and feedback), "Add node",
"Delete node", "Delete PRT", and a small diagram of the tree.

WHY (Michele, 2026-09-29): the panel showed each PRT as its compact spec
text — "completely unusable for a human user; the way Moodle does it is way
more clear". The spec text stays what the Author reads and writes.

HOW IT FITS THE EDITOR: this module never owns any state. The panel's store
(ui/editor_store.py, in st.session_state.editor) keeps each PRT as its spec text,
exactly as before, so undo, "Back to last save", automatic preview and Save
all work unchanged. Every widget here is drawn from that text, and every
change is parsed, applied and written back as text through the `commit`
callback the panel passes in. The text <-> spec conversion is the one the
agents use (agents/prt_qtest_format.py), so a PRT edited here reads the same
to the Author.

The logic (add_node, delete_node, set_node_field, tree_dot, ...) is plain
Python in agents/prt_form.py (moved 2026-10-07, shared with the web app);
tests/test_prt_editor.py checks it there.
"""

from typing import Callable, Optional

# The logic lives in agents/prt_form.py since 2026-10-07, shared with the web app.
from agents.prt_form import (  # noqa: F401 - re-exported for this module's callers
    ANSWER_TESTS,
    FEEDBACK_STYLES,
    SCORE_MODES,
    add_node,
    delete_node,
    next_node_choices,
    set_node_field,
    set_prt_setting,
    tree_dot,
    unreachable_nodes,
)
from agents.prt_qtest_format import answer_note as _answer_note
from agents.prt_qtest_format import format_prt_spec_body, parse_prt_spec


# --- The widgets -----------------------------------------------------------
#
# Every widget is drawn with value= from the spec parsed out of the store's
# text on this run, and reports back through on_change — the same "store is
# the truth, widgets are views of it" rule the rest of the panel follows
# (see ui/editor_store.py's _seed_editor for the live bug that rule answers). Keys
# carry the panel's `generation`, so a structural change (a node added or
# deleted) is committed with redraw=True and every widget comes back fresh.


def _commit_change(get_body: Callable, commit: Callable, prt_name: str, change: Callable, redraw: bool) -> None:
    import streamlit as st  # imported here so the logic above needs no Streamlit
    try:
        spec = parse_prt_spec(prt_name, get_body())
        commit(format_prt_spec_body(change(spec)), redraw)
    except ValueError as exc:
        st.session_state["prt_editor_error"] = str(exc)


def _on_node_field(key: str, index: int, attr: str, get_body, commit, prt_name: str) -> None:
    import streamlit as st
    value = st.session_state[key]
    _commit_change(get_body, commit, prt_name, lambda s: set_node_field(s, index, attr, value), redraw=False)


def _on_prt_setting(key: str, attr: str, get_body, commit, prt_name: str) -> None:
    import streamlit as st
    value = st.session_state[key]
    _commit_change(get_body, commit, prt_name, lambda s: set_prt_setting(s, attr, value), redraw=False)


def _node_label(name: Optional[int]) -> str:
    """How Moodle labels a node: its number plus one ("Node 1" is <name>0</name>)."""
    return "[stop]" if name is None else f"Node {name + 1}"


def _render_branch(st, spec, index, prefix, key, callbacks) -> None:
    node = spec.nodes[index]
    title = "true" if prefix == "true" else "false"
    st.markdown(f"<small><b>{_node_label(node.name)} when {title}</b></small>", unsafe_allow_html=True)
    mode_col, score_col, penalty_col = st.columns(3)
    mode = getattr(node, prefix + "scoremode") or "="
    mode_col.selectbox(
        "Mod", SCORE_MODES, index=SCORE_MODES.index(mode) if mode in SCORE_MODES else 0,
        disabled=callbacks.disabled, key=key(prefix + "scoremode"), on_change=callbacks.node, args=(key(prefix + "scoremode"), index, prefix + "scoremode"),
    )
    score_col.text_input(
        "Score", value=getattr(node, prefix + "score") or "", placeholder="1" if prefix == "true" else "0",
        disabled=callbacks.disabled, key=key(prefix + "score"), on_change=callbacks.node, args=(key(prefix + "score"), index, prefix + "score"),
    )
    penalty_col.text_input(
        "Penalty", value=getattr(node, prefix + "penalty") or "", placeholder="default",
        disabled=callbacks.disabled, key=key(prefix + "penalty"), on_change=callbacks.node, args=(key(prefix + "penalty"), index, prefix + "penalty"),
    )
    next_col, note_col = st.columns(2)
    choices = next_node_choices(spec, index)
    current = getattr(node, prefix + "next")
    next_col.selectbox(
        "Next", choices, index=choices.index(current) if current in choices else 0, format_func=_node_label,
        disabled=callbacks.disabled, key=key(prefix + "next"), on_change=callbacks.node, args=(key(prefix + "next"), index, prefix + "next"),
    )
    automatic_note = _answer_note(spec.name, node.name, prefix[0].upper())
    note_col.text_input(
        "Answer note", value=getattr(node, prefix + "answernote") or automatic_note,
        disabled=callbacks.disabled, key=key(prefix + "answernote"), on_change=callbacks.node, args=(key(prefix + "answernote"), index, prefix + "answernote"),
    )
    st.text_area(
        f"{_node_label(node.name)} {title} feedback", value=getattr(node, prefix + "feedback"), height=80,
        disabled=callbacks.disabled, key=key(prefix + "feedback"), on_change=callbacks.node, args=(key(prefix + "feedback"), index, prefix + "feedback"),
    )


class _Callbacks:
    """The two on_change handlers with this PRT's context bound, so each widget's args stay short."""

    def __init__(self, get_body, commit, prt_name, disabled=False):
        self.disabled = disabled
        self.node = lambda key, index, attr: _on_node_field(key, index, attr, get_body, commit, prt_name)
        self.setting = lambda key, attr: _on_prt_setting(key, attr, get_body, commit, prt_name)


def render_prt_editor(prt_name: str, get_body: Callable, commit: Callable, key_prefix: str,
                      disabled: bool = False) -> bool:
    """
    Draw the Moodle-style editor for PRT `prt_name`, whose spec text is
    `get_body()`. `commit(new_body, redraw)` writes a change back to the
    panel's store (redraw=True after a structural change). Returns False,
    drawing nothing, when the text doesn't parse — the caller then shows the
    plain text box so the person can repair it. `disabled` greys every
    widget out (read-only while the Author builds — ui/app.py).
    """
    import streamlit as st

    body = get_body()
    if not body.strip():
        st.info(f"PRT {prt_name} is deleted. ↶ Undo below brings it back; Save makes it final.")
        return True
    try:
        spec = parse_prt_spec(prt_name, body)
    except ValueError:
        return False

    error = st.session_state.pop("prt_editor_error", None)
    if error:
        st.error(error)
    callbacks = _Callbacks(get_body, commit, prt_name, disabled)

    # PRT settings — Moodle's top rows.
    value_col, simplify_col, style_col = st.columns(3)
    value_col.text_input(
        "Question value", value=spec.value or "", placeholder="1", disabled=disabled, key=f"{key_prefix}_value",
        on_change=callbacks.setting, args=(f"{key_prefix}_value", "value"),
    )
    simplify = spec.autosimplify or "1"
    simplify_col.selectbox(
        "Auto-simplify", ["1", "0"], index=0 if simplify == "1" else 1, format_func=lambda v: "Yes" if v == "1" else "No",
        disabled=disabled, key=f"{key_prefix}_autosimplify", on_change=callbacks.setting, args=(f"{key_prefix}_autosimplify", "autosimplify"),
    )
    style_values = [v for v, _ in FEEDBACK_STYLES]
    style = spec.feedbackstyle or "1"
    style_col.selectbox(
        "Feedback style", style_values, index=style_values.index(style) if style in style_values else 1,
        format_func=dict(FEEDBACK_STYLES).get,
        disabled=disabled, key=f"{key_prefix}_feedbackstyle", on_change=callbacks.setting, args=(f"{key_prefix}_feedbackstyle", "feedbackstyle"),
    )
    st.text_area(
        "Feedback variables", value=spec.feedbackvariables, height=100, disabled=disabled, key=f"{key_prefix}_feedbackvariables",
        on_change=callbacks.setting, args=(f"{key_prefix}_feedbackvariables", "feedbackvariables"),
    )
    st.graphviz_chart(tree_dot(spec))
    unreachable = unreachable_nodes(spec)
    if unreachable:
        st.warning(
            "Not reached from the first node: " + ", ".join(_node_label(i) for i in unreachable)
            + " — set a 'Next' to it, or delete it."
        )

    test_codes = [code for code, _ in ANSWER_TESTS]
    for index, node in enumerate(spec.nodes):
        key = lambda field, i=index: f"{key_prefix}_n{i}_{field}"  # noqa: E731 - one key per node field
        with st.container(border=True):
            head_col, delete_col = st.columns([3, 1], vertical_alignment="center")
            head_col.markdown(f"**{_node_label(node.name)}**")
            if delete_col.button("Delete node", key=key("delete"), disabled=disabled or len(spec.nodes) == 1,
                                 help="Remove this node. Branches that led to it now stop."):
                _commit_change(get_body, commit, prt_name, lambda s, i=index: delete_node(s, i), redraw=True)
                st.rerun(scope="fragment")
            test_col, sans_col, tans_col = st.columns(3)
            codes = test_codes if node.test in test_codes else test_codes + [node.test]
            test_col.selectbox(
                "Answer test", codes, index=codes.index(node.test), format_func=lambda c: dict(ANSWER_TESTS).get(c, c),
                disabled=disabled, key=key("test"), on_change=callbacks.node, args=(key("test"), index, "test"),
            )
            sans_col.text_input("SAns", value=node.sans, disabled=disabled, key=key("sans"),
                                on_change=callbacks.node, args=(key("sans"), index, "sans"))
            tans_col.text_input("TAns", value=node.tans, disabled=disabled, key=key("tans"),
                                on_change=callbacks.node, args=(key("tans"), index, "tans"))
            description_col, options_col, quiet_col = st.columns([2, 1, 1], vertical_alignment="bottom")
            description_col.text_input("Description", value=node.description, disabled=disabled, key=key("description"),
                                       on_change=callbacks.node, args=(key("description"), index, "description"))
            options_col.text_input("Test options", value=node.testoptions, disabled=disabled, key=key("testoptions"),
                                   on_change=callbacks.node, args=(key("testoptions"), index, "testoptions"))
            quiet_col.checkbox("Quiet", value=node.quiet == "1", disabled=disabled, key=key("quiet"),
                               on_change=callbacks.node, args=(key("quiet"), index, "quiet"))
            _render_branch(st, spec, index, "true", key, callbacks)
            _render_branch(st, spec, index, "false", key, callbacks)

    add_col, delete_prt_col, confirm_col = st.columns([1, 1, 1], vertical_alignment="center")
    if add_col.button("Add node", disabled=disabled, key=f"{key_prefix}_add"):
        _commit_change(get_body, commit, prt_name, add_node, redraw=True)
        st.rerun(scope="fragment")
    confirm = confirm_col.checkbox("Confirm", disabled=disabled, key=f"{key_prefix}_confirm_delete",
                                   help="Tick to enable 'Delete PRT' — as Moodle asks you to confirm.")
    if delete_prt_col.button("Delete PRT", key=f"{key_prefix}_delete_prt", disabled=disabled or not confirm):
        commit("", True)
        st.rerun(scope="fragment")
    return True
