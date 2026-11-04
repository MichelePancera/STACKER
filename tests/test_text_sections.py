"""
agents/text_sections.py — the shared "LABEL:\\n...content..." parsing
primitives behind agents/author_fields.py's structured fields format and
agents/prt_qtest_format.py's compact PRT/QTEST blocks.

Two of this module's functions were removed on 2026-08-10 along with their
tests here (extract_section, parse_bullet_list): they were written for the
retired Reviewer's fixed five-section response and, once it was gone, had no
caller outside this file. See that module's docstring for what they did and
the one subtlety worth keeping in mind if the shape ever returns.
"""

from agents.text_sections import iter_labeled_blocks, iter_top_level_blocks


def test_iter_labeled_blocks_splits_on_header_lines():
    text = (
        "QUESTIONTEXT:\n<p>What is 1+1?</p>\n\n"
        "QUESTIONVARIABLES:\nta1: 2;\n\n"
        "INPUT ans1:\nTYPE: algebraic\nTANS: ta1\n"
    )
    blocks = list(iter_labeled_blocks(text))
    assert blocks == [
        ("QUESTIONTEXT", "<p>What is 1+1?</p>"),
        ("QUESTIONVARIABLES", "ta1: 2;"),
        ("INPUT ans1", "TYPE: algebraic\nTANS: ta1"),
    ]


def test_iter_labeled_blocks_handles_repeated_numbered_headers():
    """The whole reason this shape exists: a variable count of same-shaped sections, unknowable in advance."""
    text = "PRT prt1:\n<prt>...</prt>\n\nPRT prt2:\n<prt>...</prt>\n"
    blocks = list(iter_labeled_blocks(text))
    assert [label for label, _ in blocks] == ["PRT prt1", "PRT prt2"]


def test_iter_labeled_blocks_ignores_colon_mid_body():
    """A colon inside a body line (Maxima code, prose) must never be mistaken for a new header."""
    text = "QUESTIONVARIABLES:\nd: if a>0 then 1 else 0;\nnote: this has a colon: right here\n"
    blocks = list(iter_labeled_blocks(text))
    assert len(blocks) == 1
    assert blocks[0][0] == "QUESTIONVARIABLES"
    assert "note: this has a colon: right here" in blocks[0][1]


def test_iter_labeled_blocks_empty_text_yields_nothing():
    assert list(iter_labeled_blocks("")) == []
    assert list(iter_labeled_blocks("just some prose, no headers at all")) == []


def test_iter_labeled_blocks_ignores_a_header_with_inline_content():
    """iter_labeled_blocks() has no `inline_ok` of its own — a same-line value is never a header here."""
    text = "QUESTIONTEXT:\nAlready-strict content.\nSOMEKEY: inline value that must not start a new block\n"
    blocks = list(iter_labeled_blocks(text))
    assert len(blocks) == 1
    assert "SOMEKEY: inline value" in blocks[0][1]


# --- iter_top_level_blocks() / inline_ok ------------------------------------
#
# Live bug, 2026-07-22 (see PROJECT_LOG.md): Reviewer wrote
# "FEEDBACKVARIABLES: correct3: first(mcq_correct(ta3a));" — value right on
# the header's own line — which the (then-unconditionally-strict) header
# rule silently failed to match at all, so the feedback variable never
# reached the assembled XML and the PRT referencing it failed with an
# opaque STACK-API error. `inline_ok` fixes this for opted-in keywords only.

def test_inline_content_is_ignored_by_default():
    """A keyword not in `inline_ok` keeps the original strict rule — same-line content isn't a header at all."""
    text = "FEEDBACKVARIABLES: correct3: first(mcq_correct(ta3a));\nNODE 0:\nTANS: correct3"
    blocks = dict(iter_top_level_blocks(text, {"FEEDBACKVARIABLES", "NODE"}))
    assert "FEEDBACKVARIABLES" not in blocks  # exactly the live-confirmed silent-drop bug


def test_inline_content_is_captured_for_an_opted_in_keyword():
    text = "FEEDBACKVARIABLES: correct3: first(mcq_correct(ta3a));\nNODE 0:\nTANS: correct3"
    blocks = dict(iter_top_level_blocks(text, {"FEEDBACKVARIABLES", "NODE"}, inline_ok={"FEEDBACKVARIABLES"}))
    assert blocks["FEEDBACKVARIABLES"] == "correct3: first(mcq_correct(ta3a));"
    assert blocks["NODE 0"] == "TANS: correct3"


def test_inline_content_spanning_multiple_lines_is_reassembled_in_order():
    text = "FEEDBACKVARIABLES: sa: ans4;\ndirvec: [diff(sa[1],t)];\nNODE 0:\nTANS: check_val"
    blocks = dict(iter_top_level_blocks(text, {"FEEDBACKVARIABLES", "NODE"}, inline_ok={"FEEDBACKVARIABLES"}))
    assert blocks["FEEDBACKVARIABLES"] == "sa: ans4;\ndirvec: [diff(sa[1],t)];"


def test_inline_ok_does_not_affect_the_strict_next_line_form():
    """The original 'colon alone, content on the next line' form must keep working unchanged."""
    text = "FEEDBACKVARIABLES:\ntol: 0.01;\nNODE 0:\nTANS: is(abs(sa1-ta1)<tol)"
    blocks = dict(iter_top_level_blocks(text, {"FEEDBACKVARIABLES", "NODE"}, inline_ok={"FEEDBACKVARIABLES"}))
    assert blocks["FEEDBACKVARIABLES"] == "tol: 0.01;"


def test_inline_ok_is_per_keyword_not_global():
    """Only the keyword actually named in `inline_ok` gets the relaxed rule — NODE still needs its own line."""
    text = "FEEDBACKVARIABLES: tol: 0.01;\nNODE 0: TANS: ta1\nTEST: AlgEquiv"
    blocks = dict(iter_top_level_blocks(text, {"FEEDBACKVARIABLES", "NODE"}, inline_ok={"FEEDBACKVARIABLES"}))
    assert "NODE 0" not in blocks  # inline "NODE 0: TANS: ta1" isn't recognized — NODE wasn't opted in


def test_an_unrelated_nested_field_reusing_the_same_shape_never_collides():
    """
    The exact collision this design avoids: a QTEST case's own inline
    "INPUT ans1: <value>" line must never be mistaken for a second
    top-level "INPUT ans1:" field header, even though both match the same
    'KEY name: value' surface shape — confirmed the hard way (a first,
    unconditionally-broadened version of this fix produced "'INPUT ans1'
    appears more than once" once QTEST's own inline INPUT lines started
    being read as top-level field boundaries).
    """
    text = (
        "INPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "QTEST 1:\nINPUT ans1: ta1+1\nEXPECT prt_ans1: NODE0-F\n"
    )
    blocks = dict(iter_top_level_blocks(text, {"INPUT", "QTEST"}))
    assert list(blocks.keys()) == ["INPUT ans1", "QTEST 1"]
    assert "INPUT ans1: ta1+1" in blocks["QTEST 1"]


def test_a_tests_empty_input_line_stays_in_its_test():
    """
    The walk round (2026-10-30): "Add a question test" in the editor writes the new
    test's "INPUT ans1:" with no value yet, which has a field header's exact shape;
    it was read as a second top-level INPUT ans1, and the question went red with
    "'INPUT ans1' appears more than once". Inside a QTEST, an INPUT already
    declared is the test's own line.
    """
    text = (
        "INPUT ans1:\nTYPE: algebraic\nTANS: ta1\n\n"
        "QTEST 1:\nDESCRIPTION: \nINPUT ans1:\nEXPECT prt_ans1: NODE0-T\n\n"
        "QTEST 2:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T\n\n"
        "INPUT ans2:\nTYPE: algebraic\nTANS: ta2\n"
    )
    blocks = list(iter_top_level_blocks(text, {"INPUT", "QTEST"}))
    assert [label for label, _ in blocks] == ["INPUT ans1", "QTEST 1", "QTEST 2", "INPUT ans2"]
    assert dict(blocks)["QTEST 1"].splitlines()[1:] == ["INPUT ans1:", "EXPECT prt_ans1: NODE0-T"]
