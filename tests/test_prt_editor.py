"""
Tests for agents/prt_form.py (the logic behind ui/prt_editor.py) — the Moodle-style PRT editor's
operations on a PRT spec (add/delete node, set a field, the tree diagram).
The widgets themselves are drawn by Streamlit; what matters here is that
every change comes back as spec text the agents read the same way.
"""

import pytest

from agents.prt_qtest_format import format_prt_spec_body, parse_prt_spec
from agents.prt_form import (
    add_node,
    delete_node,
    next_node_choices,
    set_node_field,
    set_prt_setting,
    tree_dot,
    unreachable_nodes,
)

THREE_NODES = """NODE 0:
TANS: ta
FALSENEXT: 1
NODE 1:
TANS: tb
TRUENEXT: 2
NODE 2:
TANS: tc
FALSEFEEDBACK: <p>no</p>"""


def _spec(body=THREE_NODES):
    return parse_prt_spec("prt_ans1", body)


def _roundtrip(spec):
    """What the panel's store would hold after the change — and what the Author would read."""
    return parse_prt_spec(spec.name, format_prt_spec_body(spec))


def test_add_node_appends_an_unconnected_copy_of_the_last_comparison():
    spec = _roundtrip(add_node(_spec()))
    assert len(spec.nodes) == 4
    assert spec.nodes[3].tans == "tc"
    assert spec.nodes[3].truenext is None and spec.nodes[3].falsefeedback == ""
    assert unreachable_nodes(spec) == [3]


def test_a_new_node_starts_with_its_scores_written_like_moodles_form():
    """Since 2026-10-20 a branch that ends a multi-node tree must state its score, so a new node can't start without."""
    spec = _roundtrip(add_node(_spec()))
    assert (spec.nodes[3].truescore, spec.nodes[3].falsescore) == ("1", "0")


def test_delete_node_keeps_routing_pointing_at_the_same_nodes():
    spec = _roundtrip(delete_node(_spec(), 1))
    assert [n.tans for n in spec.nodes] == ["ta", "tc"]
    # Node 0's false branch went to the deleted node: it now stops.
    assert spec.nodes[0].falsenext is None


def test_delete_node_keeps_the_other_nodes_numbers_like_moodle():
    body = "NODE 0:\nTANS: ta\nFALSENEXT: 2\nNODE 1:\nTANS: tb\nNODE 2:\nTANS: tc"
    spec = _roundtrip(delete_node(_spec(body), 1))
    assert [n.name for n in spec.nodes] == [0, 2]
    assert spec.nodes[0].falsenext == 2 and spec.nodes[1].tans == "tc"


def test_add_node_after_out_of_order_numbers_takes_the_next_free_number():
    spec = _roundtrip(add_node(_spec("NODE 0:\nTANS: ta\nFALSENEXT: 4\nNODE 4:\nTANS: tb")))
    assert [n.name for n in spec.nodes] == [0, 4, 5]
    assert next_node_choices(spec, 0) == [None, 4, 5]
    assert unreachable_nodes(spec) == [5]


def test_the_last_node_cannot_be_deleted():
    with pytest.raises(ValueError, match="delete the PRT instead"):
        delete_node(_spec("NODE 0:\nTANS: ta"), 0)


@pytest.mark.parametrize("attr, value, expected", [
    ("truescoremode", "=", None),            # "=" is the default: not written
    ("truescoremode", "+", "+"),
    ("falsescore", "  ", None),              # emptied: back to STACK's default
    ("falsepenalty", "0", "0"),
    ("trueanswernote", "prt_ans1-1-T", None),  # the automatic note stays automatic
    ("trueanswernote", "custom", "custom"),
    ("quiet", True, "1"),
    ("quiet", False, None),
    ("sans", "", "ans1"),                    # an empty SAns falls back to the PRT's own input
])
def test_set_node_field_normalises_like_the_spec_text(attr, value, expected):
    spec = _roundtrip(set_node_field(_spec(), 0, attr, value))
    assert getattr(spec.nodes[0], attr) == expected


def test_set_prt_settings_store_defaults_as_not_stated():
    spec = set_prt_setting(set_prt_setting(_spec(), "autosimplify", "1"), "feedbackstyle", "3")
    spec = _roundtrip(set_prt_setting(spec, "value", "2"))
    assert (spec.autosimplify, spec.feedbackstyle, spec.value) == (None, "3", "2")


def test_next_choices_are_stop_or_any_other_node():
    assert next_node_choices(_spec(), 1) == [None, 0, 2]


def test_tree_dot_draws_routing_and_the_score_where_branches_stop():
    dot = tree_dot(_roundtrip(set_node_field(_spec(), 2, "truescoremode", "+")))
    assert 'n0 -> n1 [label="F"' in dot
    assert 'n1 -> n2 [label="T"' in dot
    assert 's2T [shape=plaintext, label="+1"]' in dot
    assert 's2F [shape=plaintext, label="=0"]' in dot


def test_tree_dot_shows_each_nodes_description_or_else_its_test():
    """Michele, 2026-10-06: beside each node, what it checks."""
    spec = set_node_field(_spec(), 0, "description", 'Is it "factorised"? \\ really')
    dot = tree_dot(_roundtrip(spec))
    assert 'xlabel="Is it \\"factorised\\"? \\\\ really"' in dot
    assert 'n1 [label="2", xlabel="AlgEquiv(ans1, tb)"]' in dot


def test_every_prt_widget_greys_out_when_read_only():
    """The editor is read-only while the Author builds (2026-09-30): every
    widget the PRT form draws — each carries a key — must take `disabled`."""
    import inspect
    import ui.prt_editor as prt_editor

    source = inspect.getsource(prt_editor._render_branch) + inspect.getsource(prt_editor.render_prt_editor)
    widget_lines = [line for line in source.splitlines() if "key=key(" in line or 'key=f"{key_prefix}_' in line]
    assert widget_lines, "found no widgets - the check itself went stale"
    missing = [line.strip() for line in widget_lines if "disabled=" not in line]
    assert not missing, missing
