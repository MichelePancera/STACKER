"""
agents/keyed_form.py (drawn by ui/keyed_section_editor.py) — the INPUT/QTEST form of the "Edit by hand"
panel, where each KEY is a fixed label and only its value is editable
(Michele, 2026-09-30). The logic is plain Python; what's on guard:

- the form reads exactly what the agents' own parsers accept, and writing
  it back unchanged changes nothing they read (a form that silently
  rewrote a section would put an edit into every save);
- emptying an optional value removes its line, a required one stays;
- text the form can't represent makes it step aside (None), rather than
  being dropped.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from agents.author_fields import _parse_input_block  # noqa: E402
from agents.prt_qtest_format import parse_qtest_spec  # noqa: E402
from agents.keyed_form import (  # noqa: E402
    INPUT_OPTION_KEYS,
    add_row,
    addable_keys,
    join_rows,
    set_row,
    split_rows,
)

INPUT_BODY = """TYPE: algebraic
TANS: x_exact
ANSWERTEST: AlgEquiv
BOXSIZE: 15
FORBIDWORDS: log10, ln
FORBIDFLOAT: 0"""

QTEST_BODY = """DESCRIPTION: Common mistake - divided by a
INPUT ans1: wrong1
INPUT ans2: x_decimal
EXPECT prt_ans1: NODE1-T SCORE=0.0000000 PENALTY=0.1000000
EXPECT prt_ans2: NODE0-F"""


def test_input_rows_are_its_lines_and_round_trip_unchanged():
    rows = split_rows("INPUT", INPUT_BODY)
    assert [key for key, _ in rows] == ["TYPE", "TANS", "ANSWERTEST", "BOXSIZE", "FORBIDWORDS", "FORBIDFLOAT"]
    assert rows[4] == ("FORBIDWORDS", "log10, ln")
    joined = join_rows("INPUT", rows)
    assert _parse_input_block("ans1", joined) == _parse_input_block("ans1", INPUT_BODY)


def test_qtest_rows_round_trip_unchanged_through_the_agents_parser():
    rows = split_rows("QTEST", QTEST_BODY)
    assert [key for key, _ in rows] == [
        "DESCRIPTION", "INPUT ans1", "INPUT ans2", "EXPECT prt_ans1", "EXPECT prt_ans2",
    ]
    assert parse_qtest_spec(join_rows("QTEST", rows)) == parse_qtest_spec(QTEST_BODY)


def test_a_multi_line_qtest_value_survives():
    body = "DESCRIPTION:\nfirst line\nsecond line\nINPUT ans1: x\nEXPECT prt_ans1: T"
    rows = split_rows("QTEST", body)
    assert rows[0] == ("DESCRIPTION", "first line\nsecond line")
    assert parse_qtest_spec(join_rows("QTEST", rows)) == parse_qtest_spec(body)


def test_editing_a_value_changes_only_that_value():
    rows = split_rows("INPUT", INPUT_BODY)
    joined = join_rows("INPUT", set_row(rows, 1, "x_exact+1"))
    spec = _parse_input_block("ans1", joined)
    assert spec.tans == "x_exact+1"
    assert spec.options == _parse_input_block("ans1", INPUT_BODY).options


def test_emptying_an_option_removes_its_line_but_a_required_key_stays():
    rows = split_rows("INPUT", INPUT_BODY)
    without_forbidwords = join_rows("INPUT", set_row(rows, 4, ""))
    assert "FORBIDWORDS" not in without_forbidwords
    empty_tans = join_rows("INPUT", set_row(rows, 1, ""))
    assert "TANS:" in empty_tans.splitlines()  # kept, empty, so the check names it


def test_text_the_form_cannot_show_makes_it_step_aside():
    assert split_rows("INPUT", "TYPE: algebraic\nthis is not a key line") is None
    assert split_rows("INPUT", "TYPE: algebraic\nTYPE: numerical") is None  # a key twice
    assert split_rows("QTEST", "stray text\nINPUT ans1: x") is None
    assert split_rows("QTEST", "SOMETHING: x\nINPUT ans1: x") is None  # not a QTEST key


def test_add_puts_an_input_option_where_stack_writes_it_and_offers_only_missing_keys():
    rows = split_rows("INPUT", INPUT_BODY)
    added = add_row("INPUT", rows, "STRICTSYNTAX", "1")
    keys = [key for key, _ in added]
    assert keys.index("BOXSIZE") < keys.index("STRICTSYNTAX") < keys.index("FORBIDWORDS")
    offered = addable_keys("INPUT", rows)
    assert "BOXSIZE" not in offered and "STRICTSYNTAX" in offered and "TYPE" not in offered
    assert set(offered) <= set(INPUT_OPTION_KEYS)
    qtest_offered = addable_keys("QTEST", split_rows("QTEST", QTEST_BODY), ["ans1", "ans2", "ans3"], ["prt_ans1", "prt_ans2"])
    assert qtest_offered == ["INPUT ans3"]


def test_a_new_test_input_goes_before_the_expectations():
    rows = split_rows("QTEST", "INPUT ans1: x\nEXPECT prt_ans1: T")
    keys = [key for key, _ in add_row("QTEST", rows, "INPUT ans2", "y")]
    assert keys == ["INPUT ans1", "INPUT ans2", "EXPECT prt_ans1"]
    keys = [key for key, _ in add_row("QTEST", rows, "DESCRIPTION", "d")]
    assert keys[0] == "DESCRIPTION"


def test_choice_keys_offer_moodles_values_and_never_lose_an_unknown_one():
    from agents.keyed_form import choice_options
    assert choice_options("MUSTVERIFY", "1") == [("0", "No"), ("1", "Yes")]
    assert [v for v, _ in choice_options("SHOWVALIDATION", "")] == ["0", "1", "2", "3"]
    assert ("AlgEquiv", "AlgEquiv") in choice_options("ANSWERTEST", "AlgEquiv")
    assert choice_options("TANS", "x") == []  # free text stays a box
    # A value the list doesn't know is kept, first, rather than silently replaced.
    assert choice_options("MUSTVERIFY", "yes")[0][0] == "yes"


def test_every_choice_key_is_a_real_input_key():
    from agents.keyed_form import INPUT_CHOICES, INPUT_REQUIRED
    assert set(INPUT_CHOICES) <= set(INPUT_REQUIRED) | set(INPUT_OPTION_KEYS)


def test_every_keyed_widget_greys_out_when_read_only():
    """The editor is read-only while the Author builds (2026-09-30)."""
    import inspect
    import ui.keyed_section_editor as keyed

    source = inspect.getsource(keyed.render_keyed_section)
    widget_lines = [line for line in source.splitlines() if "key=widget_key" in line or 'key=f"{key_prefix}_' in line]
    assert len(widget_lines) >= 4, "found too few widgets - the check itself went stale"
    missing = [line.strip() for line in widget_lines if "disabled=" not in line]
    assert not missing, missing


def test_the_type_menu_offers_free_text():
    """STACK's free-text input (4.12) was missing: a question using it opened with an unknown type (2026-12-29)."""
    from agents.keyed_form import INPUT_CHOICES
    assert "freetext" in [value for value, _label in INPUT_CHOICES["TYPE"]]
