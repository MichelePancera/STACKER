"""
agents/prt_qtest_format.py — the compact PRT/QTEST spec Reviewer writes
(2026-07-22, see PROJECT_LOG.md) and its deterministic expansion into real
STACK XML. No LLM involved anywhere in this file — pure parsing/building,
same "structural properties, not prompt-quality" scope as
tests/test_author_fields.py.
"""

import pytest

from agents.prt_qtest_format import (
    build_prt_xml,
    build_qtest_xml,
    expand_prt_qtest_spec,
    expectation_default,
    parse_prt_spec,
    parse_qtest_spec,
)


# --- parse_prt_spec() / build_prt_xml() -------------------------------------

def test_single_node_defaults_test_and_sans():
    """TEST defaults to AlgEquiv; SANS defaults to the input this PRT's own name implies."""
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1")
    assert len(spec.nodes) == 1
    assert spec.nodes[0].test == "AlgEquiv"
    assert spec.nodes[0].sans == "ans1"
    assert spec.nodes[0].tans == "ta1"


def test_node_missing_tans_raises():
    with pytest.raises(ValueError, match="missing TANS"):
        parse_prt_spec("prt_ans1", "NODE 0:\nSANS: ans1")


def test_node_can_override_test_and_sans():
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTEST: NumRelative\nSANS: ok\nTANS: ta1")
    assert spec.nodes[0].test == "NumRelative"
    assert spec.nodes[0].sans == "ok"


def test_no_node_sections_raises():
    with pytest.raises(ValueError, match="no NODE sections"):
        parse_prt_spec("prt_ans1", "FEEDBACKVARIABLES:\ntol: 0.01;")


def test_node_numbers_are_names_in_any_order_like_in_moodle():
    """
    2026-09-29 (Michele: "be as flexible as Moodle"): a node's number is its
    STACK <name>, not its position — a node added later can be node 4 while it
    sits second. Until then the spec demanded 0, 1, 2... in order, which left
    nine MOOC questions uneditable. Order and numbers both survive, and
    routing and answer notes go by the number.
    """
    from agents.prt_qtest_format import build_prt_xml
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nFALSENEXT: 4\nNODE 4:\nTANS: ta2\nNODE 1:\nTANS: ta3")
    assert [node.name for node in spec.nodes] == [0, 4, 1]
    xml = build_prt_xml(spec)
    assert xml.index("<name>4</name>") < xml.index("<name>1</name>")
    assert "<falsenextnode>4</falsenextnode>" in xml
    assert "<trueanswernote>prt_ans1-5-T</trueanswernote>" in xml  # node 4's automatic note


def test_routing_to_a_node_the_prt_does_not_have_is_refused():
    with pytest.raises(ValueError, match="has no node 2"):
        parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nFALSENEXT: 2\nNODE 4:\nTANS: ta2")


def test_a_qtest_can_expect_a_node_by_its_number_not_its_position():
    prt_text = "PRT prt_ans1:\nNODE 0:\nTANS: ta\nTRUESCORE: 1\nFALSENEXT: 4\nNODE 4:\nTANS: tb\nTRUESCORE: 1\nFALSESCORE: 0.5"
    _, qtest_xml = expand_prt_qtest_spec(prt_text, "QTEST 1:\nINPUT ans1: tb\nEXPECT prt_ans1: NODE4-F")
    assert "<expectedanswernote>prt_ans1-5-F</expectedanswernote>" in qtest_xml
    assert "<expectedscore>0.5000000</expectedscore>" in qtest_xml


def test_duplicate_node_index_raises():
    with pytest.raises(ValueError, match="appears more than once"):
        parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nNODE 0:\nTANS: ta2")


def test_unrecognized_node_field_raises():
    with pytest.raises(ValueError, match="Unrecognized field"):
        parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nBOGUS: x")


def test_feedbackvariables_is_prt_level_shared_by_all_nodes():
    spec = parse_prt_spec("prt_ans1", "FEEDBACKVARIABLES:\ntol: 0.01;\nNODE 0:\nTANS: ta1")
    assert spec.feedbackvariables == "tol: 0.01;"


def test_feedbackvariables_value_can_start_on_the_same_line_as_the_colon():
    """
    Live bug, 2026-07-22 (see PROJECT_LOG.md): Reviewer wrote
    "FEEDBACKVARIABLES: correct3: first(mcq_correct(ta3a));" with the value
    right after the colon instead of on the next line. The header rule used
    to require an exact empty-after-colon match to recognize FEEDBACKVARIABLES
    at all, so this line was silently absorbed as ordinary text rather than
    parsed as a header — feedbackvariables came back "", the PRT node
    referencing `correct3` failed with an opaque STACK-API error, and three
    consecutive self-fix rounds couldn't diagnose why, since nothing said
    the field had gone missing.
    """
    spec = parse_prt_spec(
        "prt_ans3", "FEEDBACKVARIABLES: correct3: first(mcq_correct(ta3a));\nNODE 0:\nSANS: ans3\nTANS: correct3",
    )
    assert spec.feedbackvariables == "correct3: first(mcq_correct(ta3a));"
    assert spec.nodes[0].tans == "correct3"


def test_feedbackvariables_inline_first_line_plus_continuation_lines():
    spec = parse_prt_spec(
        "prt_ans4",
        "FEEDBACKVARIABLES: sa: ans4;\ndirvec: [diff(sa[1],t)];\nans4_ok: is(dirvec=w);\n"
        "NODE 0:\nSANS: ans4_ok\nTANS: true",
    )
    assert spec.feedbackvariables == "sa: ans4;\ndirvec: [diff(sa[1],t)];\nans4_ok: is(dirvec=w);"


def test_branching_node_with_next_score_and_feedback():
    spec = parse_prt_spec(
        "prt_ans1",
        "NODE 0:\nSANS: ans1\nTANS: ta1\nFALSENEXT: 1\n"
        "NODE 1:\nTANS: ta2\nTRUESCORE: 0\nTRUEFEEDBACK: <p>Wrong function.</p>",
    )
    assert spec.nodes[0].falsenext == 1
    assert spec.nodes[1].truescore == "0"
    assert spec.nodes[1].truefeedback == "<p>Wrong function.</p>"


def test_next_must_be_a_plain_integer():
    with pytest.raises(ValueError, match="must be a plain node index"):
        parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nFALSENEXT: one")


def test_a_next_node_of_minus_one_means_the_tree_ends_there():
    """Live 2026-10-02: the Author wrote STACK's own "-1" for "end here" and lost a whole round to the refusal."""
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nTRUENEXT: -1\nFALSENEXT: -1")
    assert spec.nodes[0].truenext is None
    assert spec.nodes[0].falsenext is None


def test_a_blank_next_node_means_the_tree_ends_there():
    """Regression: a blank TRUENEXT cost rounds on 2026-10-02, 2026-10-09 and twice in the
    2026-10-13 A/B (cubic_stat_pt_classify's node 0, exactly this shape)."""
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nSANS: ok1\nTANS: true\nTRUENEXT: \nFALSENEXT: 1\n\n"
                                      "NODE 1:\nSANS: swap\nTANS: true\nTRUESCORE: 0\nTRUENEXT:")
    assert spec.nodes[0].truenext is None
    assert spec.nodes[0].falsenext == 1
    assert spec.nodes[1].truenext is None


def test_build_prt_xml_auto_derives_answer_notes():
    """TRUEANSWERNOTE/FALSEANSWERNOTE are never written by Reviewer — always mechanically derived."""
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1")
    xml = build_prt_xml(spec)
    assert "<trueanswernote>prt_ans1-1-T</trueanswernote>" in xml
    assert "<falseanswernote>prt_ans1-1-F</falseanswernote>" in xml
    assert "<name>prt_ans1</name>" in xml
    assert "<name>0</name>" in xml
    assert "<sans>ans1</sans>" in xml
    assert "<tans>ta1</tans>" in xml


def test_build_prt_xml_second_node_gets_note_number_two():
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nFALSENEXT: 1\nNODE 1:\nTANS: ta2")
    xml = build_prt_xml(spec)
    assert "<trueanswernote>prt_ans1-2-T</trueanswernote>" in xml
    assert "<falseanswernote>prt_ans1-2-F</falseanswernote>" in xml


def test_build_prt_xml_omits_optional_fields_when_not_given():
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1")
    xml = build_prt_xml(spec)
    assert "<truenextnode>" not in xml
    assert "<falsenextnode>" not in xml
    assert "<truefeedback" not in xml
    assert "<feedbackvariables>" not in xml
    # Scores are deliberately NOT on this list any more — see the next test.


def test_build_prt_xml_always_writes_both_scores_even_at_their_defaults():
    """
    Regression test, 2026-08-26: STACK 4.11.1's Moodle importer fills a
    MISSING <falsescore> with 1 (4.12's fills it with 0). Seven Unit-7
    questions written in this compact format — which until then omitted any
    score sitting at STACK's default — imported with full marks on every
    wrong branch. Moodle's importer, not STACK's engine, decides what an
    absent element means, and it has now been wrong both ways (see the
    2026-07-28 tests below): so both branches' mode and score are always
    written, defaults included.
    """
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1")
    xml = build_prt_xml(spec)
    assert "<truescoremode>=</truescoremode>\n    <truescore>1</truescore>" in xml
    assert "<falsescoremode>=</falsescoremode>\n    <falsescore>0</falsescore>" in xml


def test_build_prt_xml_pairs_an_explicit_truescore_with_absolute_scoremode():
    """
    Regression test, 2026-07-28: Moodle import does not treat a missing
    <truescoremode> as "=" (absolute) — an explicit <truescore> with no mode
    came back additive against the node's own starting score, so a
    diagnostic branch deliberately scored 0 came back as 1 after a real
    Moodle import. This compact format has no way to ask for "+"/"-" mode at
    all, so <truescoremode> must always be "=" whenever <truescore> is written.
    """
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nTRUESCORE: 0")
    xml = build_prt_xml(spec)
    assert "<truescoremode>=</truescoremode>\n    <truescore>0</truescore>" in xml


def test_build_prt_xml_pairs_an_explicit_falsescore_with_absolute_scoremode():
    """Same bug, same fix, the false branch — see the matching truescore test above."""
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nFALSESCORE: 0")
    xml = build_prt_xml(spec)
    assert "<falsescoremode>=</falsescoremode>\n    <falsescore>0</falsescore>" in xml


def test_build_prt_xml_feedbackvariables_wraps_in_text_element():
    """Confirmed against a real merged question's XML — <feedbackvariables> wraps its Maxima code in its own <text>."""
    spec = parse_prt_spec("prt_ans1", "FEEDBACKVARIABLES:\ntol: 0.01;\nNODE 0:\nTANS: ta1")
    xml = build_prt_xml(spec)
    assert "<feedbackvariables>\n    <text>tol: 0.01;</text>\n  </feedbackvariables>" in xml


def test_build_prt_xml_feedback_uses_html_text_block():
    spec = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nTRUEFEEDBACK: <p>Correct!</p>")
    xml = build_prt_xml(spec)
    assert '<truefeedback format="html">' in xml
    assert "<text><p>Correct!</p></text>" in xml


# --- parse_qtest_spec() / build_qtest_xml() ---------------------------------

def test_qtest_case_needs_at_least_one_input():
    with pytest.raises(ValueError, match="no INPUT line"):
        parse_qtest_spec("EXPECT prt_ans1: NODE0-T")


def test_a_qtest_case_may_leave_expect_out():
    """2026-10-21: the build tries it and writes the engine's outcome (agents/qtest_observation.py)."""
    spec = parse_qtest_spec("DESCRIPTION: power rule forgotten\nINPUT ans1: a*x+b")
    assert spec.expects == [] and spec.inputs == [("ans1", "a*x+b")]
    assert "<expected>" not in build_qtest_xml(1, spec)


def test_expect_syntax_must_name_a_node_and_branch():
    with pytest.raises(ValueError, match="expected T or F"):
        parse_qtest_spec("INPUT ans1: ta1\nEXPECT prt_ans1: wrong")


def test_qtest_input_is_wrapped_as_an_evaluated_recipe():
    """An input recipe is emitted as CT:{#...#} so it's evaluated (seed substituted) before submission."""
    xml = build_qtest_xml(1, parse_qtest_spec("INPUT ans1: round(ta1*10^d)/10^d\nEXPECT prt_ans1: T"))
    assert "<value>CT:{#round(ta1*10^d)/10^d#}</value>" in xml


def test_qtest_input_with_explicit_raw_or_ct_prefix_is_passed_through():
    """An author who deliberately wants the raw string, or their own CT:, keeps control."""
    raw = build_qtest_xml(1, parse_qtest_spec("INPUT ans1: RAW:1+2\nEXPECT prt_ans1: T"))
    assert "<value>RAW:1+2</value>" in raw
    ct = build_qtest_xml(1, parse_qtest_spec("INPUT ans1: CT:{#ta1#}\nEXPECT prt_ans1: T"))
    assert "<value>CT:{#ta1#}</value>" in ct


def test_bare_t_or_f_is_shorthand_for_node_zero():
    """A single-node PRT (the AlgEquiv-on-a-flag convention) only needs T / F."""
    xml_t = build_qtest_xml(1, parse_qtest_spec("INPUT ans1: ta1\nEXPECT prt_ans1: T"))
    assert "<expectedanswernote>prt_ans1-1-T</expectedanswernote>" in xml_t
    assert "<expectedscore>1.0000000</expectedscore>" in xml_t
    xml_f = build_qtest_xml(1, parse_qtest_spec("INPUT ans1: ta1+1\nEXPECT prt_ans1: F"))
    assert "<expectedanswernote>prt_ans1-1-F</expectedanswernote>" in xml_f
    assert "<expectedscore>0.0000000</expectedscore>" in xml_f


def test_an_invalid_input_is_tested_with_null_and_an_empty_score():
    """
    A value the input rejects makes no PRT run. STACK passes that test with the
    note NULL and an EMPTY score and penalty; the 2026-07-31 attempt that
    concluded "can't be qtested" expected score 0, which is why it failed
    (checked live on STACK 4.12 and 4.13, 2026-10-14, issue #9).
    """
    xml = build_qtest_xml(1, parse_qtest_spec("INPUT ans1: 1.79\nEXPECT prt_ans1: NULL"))
    assert "<expectedanswernote>NULL</expectedanswernote>" in xml
    assert "<expectedscore></expectedscore>" in xml
    assert "<expectedpenalty></expectedpenalty>" in xml


def test_bail_outcome_means_feedback_variable_runtime_error():
    xml = build_qtest_xml(1, parse_qtest_spec("INPUT ans1: junk\nEXPECT prt_ans1: BAIL"))
    assert "<expectedanswernote>prt_ans1-bail</expectedanswernote>" in xml


def test_every_moodle_node_and_prt_setting_is_accepted_and_reaches_the_xml():
    """
    Since 2026-09-29 the spec carries every setting Moodle's PRT form has
    (a Moodle-made question must be fully editable). TESTOPTIONS used to be
    refused with a steer to the AlgEquiv-on-a-flag convention; that steer now
    lives only in the Author's prompt (agents/author.py), since a Moodle-made
    node may genuinely have test options.
    """
    from agents.prt_qtest_format import build_prt_xml, format_prt_spec_body, parse_prt_spec
    body = (
        "VALUE: 2\nAUTOSIMPLIFY: 0\nFEEDBACKSTYLE: 2\n"
        "NODE 0:\nDESCRIPTION: rounding\nTEST: NumDecPlaces\nTANS: target\nTESTOPTIONS: 2\nQUIET: 1\n"
        "TRUESCOREMODE: +\nTRUESCORE: 0.5\nTRUEANSWERNOTE: rounded-ok\nFALSESCOREMODE: -\nFALSEANSWERNOTE: rounded-wrong"
    )
    spec = parse_prt_spec("prt_ans1", body)
    xml = build_prt_xml(spec)
    for fragment in (
        "<value>2</value>", "<autosimplify>0</autosimplify>", "<feedbackstyle>2</feedbackstyle>",
        "<description>rounding</description>", "<testoptions>2</testoptions>", "<quiet>1</quiet>",
        "<truescoremode>+</truescoremode>", "<falsescoremode>-</falsescoremode>",
        "<trueanswernote>rounded-ok</trueanswernote>", "<falseanswernote>rounded-wrong</falseanswernote>",
    ):
        assert fragment in xml
    # ...and the text form reads back to the same spec.
    assert parse_prt_spec("prt_ans1", format_prt_spec_body(spec)) == spec


@pytest.mark.parametrize("line, message", [
    ("QUIET: maybe", "'QUIET' must be one of 0, 1"),
    ("TRUESCOREMODE: *", "'TRUESCOREMODE' must be one of"),
])
def test_a_setting_outside_moodles_choices_is_refused_with_the_choices(line, message):
    from agents.prt_qtest_format import parse_prt_spec
    with pytest.raises(ValueError, match=message):
        parse_prt_spec("prt_ans1", f"NODE 0:\nTANS: ta\n{line}")


def test_a_qtest_expects_a_custom_answer_note_when_the_node_has_one():
    prt_text = "PRT prt_ans1:\nNODE 0:\nTANS: ta\nTRUEANSWERNOTE: good"
    _, qtest_xml = expand_prt_qtest_spec(prt_text, "QTEST 1:\nINPUT ans1: ta\nEXPECT prt_ans1: T")
    assert "<expectedanswernote>good</expectedanswernote>" in qtest_xml


def test_expect_defaults_to_this_projects_established_score_pattern():
    spec = parse_qtest_spec("INPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T")
    xml = build_qtest_xml(1, spec)
    assert "<expectedscore>1.0000000</expectedscore>" in xml
    assert "<expectedpenalty>0.0000000</expectedpenalty>" in xml

    spec_f = parse_qtest_spec("INPUT ans1: ta1+1\nEXPECT prt_ans1: NODE0-F")
    xml_f = build_qtest_xml(2, spec_f)
    assert "<expectedscore>0.0000000</expectedscore>" in xml_f
    assert "<expectedpenalty>0.1000000</expectedpenalty>" in xml_f


def test_expect_score_and_penalty_can_be_overridden_inline():
    spec = parse_qtest_spec("INPUT ans1: ta1+1\nEXPECT prt_ans1: NODE0-F SCORE=0 PENALTY=0.2")
    xml = build_qtest_xml(1, spec)
    assert "<expectedscore>0.0000000</expectedscore>" in xml
    assert "<expectedpenalty>0.2000000</expectedpenalty>" in xml


def test_expect_answer_note_matches_the_prts_own_convention():
    spec = parse_qtest_spec("INPUT ans1: ta2\nEXPECT prt_ans1: NODE1-T")
    xml = build_qtest_xml(1, spec)
    assert "<expectedanswernote>prt_ans1-2-T</expectedanswernote>" in xml


def test_qtest_supports_multiple_inputs_and_expects_in_one_case():
    """A question with two independent PRTs (one per input), tested together in one case."""
    spec = parse_qtest_spec(
        "INPUT ans1: ta_sin\nINPUT ans2: ta_cos\nEXPECT prt_ans1: NODE0-T\nEXPECT prt_ans2: NODE0-T"
    )
    xml = build_qtest_xml(1, spec)
    assert xml.count("<testinput>") == 2
    assert xml.count("<expected>") == 2


def test_qtest_description_is_optional_but_included_when_given():
    with_desc = build_qtest_xml(1, parse_qtest_spec("DESCRIPTION: Correct answer\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T"))
    assert "<description>Correct answer</description>" in with_desc

    without_desc = build_qtest_xml(1, parse_qtest_spec("INPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T"))
    assert "<description>" not in without_desc


def test_unrecognized_qtest_line_raises():
    with pytest.raises(ValueError, match="Unrecognized line in a QTEST block"):
        parse_qtest_spec("INPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T\nBOGUS: x")


# --- expand_prt_qtest_spec() — the real end-to-end entry point --------------

def test_expand_handles_multiple_prt_blocks_in_one_blob():
    prt_text = "PRT prt_ans1:\nNODE 0:\nTANS: ta1\n\nPRT prt_ans2:\nNODE 0:\nTANS: ta2"
    prt_xml, _ = expand_prt_qtest_spec(prt_text, "")
    assert prt_xml.count("<prt>") == 2
    assert "<name>prt_ans1</name>" in prt_xml
    assert "<name>prt_ans2</name>" in prt_xml


def test_expand_handles_multiple_qtest_blocks_in_one_blob():
    qtest_text = (
        "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T\n\n"
        "QTEST 2:\nINPUT ans1: ta1+1\nEXPECT prt_ans1: NODE0-F"
    )
    _, qtest_xml = expand_prt_qtest_spec("", qtest_text)
    assert qtest_xml.count("<qtest>") == 2
    assert "<testcase>1</testcase>" in qtest_xml
    assert "<testcase>2</testcase>" in qtest_xml


def test_expand_empty_specs_produce_empty_xml():
    assert expand_prt_qtest_spec("", "") == ("", "")


def test_expand_a_nodes_own_lines_never_leak_into_a_sibling_prt():
    """
    THE bug this whole nesting design exists to prevent (2026-07-22): a
    NODE's own 'KEY:' lines must stay embedded in their PRT's body, never
    mistaken for a second, sibling top-level PRT block.
    """
    prt_text = (
        "PRT prt_ans1:\nFEEDBACKVARIABLES:\ntol: 0.01;\nNODE 0:\nTANS: ta1\nTRUEFEEDBACK: <p>ok</p>\n\n"
        "PRT prt_ans2:\nNODE 0:\nTANS: ta2"
    )
    prt_xml, _ = expand_prt_qtest_spec(prt_text, "")
    assert prt_xml.count("<prt>") == 2
    assert "<tans>ta2</tans>" in prt_xml


def test_expand_raises_a_specific_error_on_garbage_prt_text():
    """Non-empty text with no real 'PRT <name>:' header must fail loudly, not silently produce empty XML."""
    with pytest.raises(ValueError, match="Could not find a 'PRT <name>:' header"):
        expand_prt_qtest_spec("not a real spec at all", "")


def test_expand_raises_a_specific_error_on_garbage_qtest_text():
    with pytest.raises(ValueError, match="Could not find a 'QTEST <n>:' header"):
        expand_prt_qtest_spec("", "not a real spec at all")


# --- Expectations derived from the PRT's own tree (2026-08-11) ---------------
#
# Regression coverage for the 2026-08-10 live sitting that lost six build
# rounds to hand-reconciled qtest expectations: the Author's partial-credit
# branches set TRUESCORE: 0, its qtests asserted score 1 (then 0 with penalty
# 0, then 1 again) — and the engine's real values (the node's own score;
# penalty 0.1 whenever below full marks) were never among the guesses. The
# expansion now reads them off the tree, so the contradiction can't be written.

# A two-node PRT with a partial-credit second node — the live question's shape.
_TWO_NODE_PRT = (
    "PRT prt_ans1:\n"
    "NODE 0:\n"
    "TANS: form_flag\n"
    "TRUESCORE: 1\n"
    "FALSENEXT: 1\n"
    "NODE 1:\n"
    "TANS: eq_flag\n"
    "TRUESCORE: 0\n"
    "FALSESCORE: 0\n"
    "TRUEFEEDBACK: <p>Equivalent, but not in the required form.</p>"
)


def test_expected_score_and_penalty_come_from_the_asserted_node_itself():
    _, qtest_xml = expand_prt_qtest_spec(
        _TWO_NODE_PRT, "QTEST 1:\nINPUT ans1: expand(ta1)\nEXPECT prt_ans1: NODE1-T"
    )
    # The node's own TRUESCORE: 0, not the old per-branch default of 1.
    assert "<expectedscore>0.0000000</expectedscore>" in qtest_xml
    # Below full marks the engine charges the question's penalty even on a
    # T branch (confirmed live 2026-08-10) — the old T default of 0 could
    # never match. No question penalty is passed here, so it is STACK's 0.1
    # for a question without a <penalty> element.
    assert "<expectedpenalty>0.1000000</expectedpenalty>" in qtest_xml


def test_full_marks_still_expects_no_penalty():
    _, qtest_xml = expand_prt_qtest_spec(
        _TWO_NODE_PRT, "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T"
    )
    assert "<expectedscore>1.0000000</expectedscore>" in qtest_xml
    assert "<expectedpenalty>0.0000000</expectedpenalty>" in qtest_xml


def test_a_declared_branch_penalty_is_used_below_full_marks():
    # Partial credit on node 0, full marks on node 1: some answer must be
    # able to reach full marks (2026-10-20).
    prt = (
        "PRT prt_ans1:\nNODE 0:\nTANS: flag\nTRUESCORE: 0.5\nTRUEPENALTY: 0.2\nFALSENEXT: 1\n"
        "NODE 1:\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0"
    )
    _, qtest_xml = expand_prt_qtest_spec(
        prt, "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T"
    )
    assert "<expectedscore>0.5000000</expectedscore>" in qtest_xml
    assert "<expectedpenalty>0.2000000</expectedpenalty>" in qtest_xml


def test_an_explicit_override_still_beats_the_derived_expectation():
    _, qtest_xml = expand_prt_qtest_spec(
        _TWO_NODE_PRT, "QTEST 1:\nINPUT ans1: expand(ta1)\nEXPECT prt_ans1: NODE1-T SCORE=0.5 PENALTY=0.3"
    )
    assert "<expectedscore>0.5000000</expectedscore>" in qtest_xml
    assert "<expectedpenalty>0.3000000</expectedpenalty>" in qtest_xml


def test_an_explicit_penalty_beats_a_variable_one_on_the_node():
    """2026-11-24 night (the worked examples' `lpen`): the node's penalty was read, and refused as not a
    number, before the EXPECT's own PENALTY= could say it."""
    prt = "PRT prt_ans1:\nNODE 0:\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0\nFALSEPENALTY: lpen"
    _, qtest_xml = expand_prt_qtest_spec(prt, "QTEST 1:\nINPUT ans1: ta1+1\nEXPECT prt_ans1: NODE0-F PENALTY=0.1")
    assert "<expectedscore>0.0000000</expectedscore>" in qtest_xml
    assert "<expectedpenalty>0.1000000</expectedpenalty>" in qtest_xml


def test_an_expect_on_a_branch_that_routes_onward_is_rejected():
    """Node 0's F branch continues to node 1, so the tree never ends at NODE0-F — that note can never be the outcome."""
    with pytest.raises(ValueError, match="routes on to node 1"):
        expand_prt_qtest_spec(
            _TWO_NODE_PRT, "QTEST 1:\nINPUT ans1: junk\nEXPECT prt_ans1: NODE0-F"
        )


def test_an_expect_for_a_node_the_tree_does_not_have_is_rejected():
    with pytest.raises(ValueError, match="only has node"):
        expand_prt_qtest_spec(
            _TWO_NODE_PRT, "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE5-T"
        )


def test_an_expect_for_a_prt_the_question_does_not_declare_is_rejected():
    with pytest.raises(ValueError, match="declares no 'PRT prt_bogus:'"):
        expand_prt_qtest_spec(
            _TWO_NODE_PRT, "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_bogus: T"
        )


def test_a_qtest_expanded_alone_keeps_the_per_branch_defaults():
    """
    question_views.py / question_fields_bridge.py round-trip a qtest spec
    WITHOUT its PRTs — there, values that matter arrive as explicit overrides
    (rendered from the real XML), and the per-branch defaults must stay put.
    """
    _, qtest_xml = expand_prt_qtest_spec("", "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE1-T")
    assert "<expectedscore>1.0000000</expectedscore>" in qtest_xml
    assert "<expectedpenalty>0.0000000</expectedpenalty>" in qtest_xml


# --- The question's own penalty (house rule, Michele 2026-09-25) -------------
#
# Every question the pipeline creates has <penalty>0</penalty>, so a wrong
# answer to it incurs no penalty — and its qtests must expect exactly that,
# or every wrong-answer qtest comes back from the STACK-API as a mismatch for
# the reviewer to wade through. The penalty STACK charges below full marks is
# the question's own, so it is passed in rather than fixed at 0.1.


def test_below_full_marks_expects_the_questions_own_penalty():
    no_penalty = "0.0000000"
    # A wrong answer...
    _, wrong = expand_prt_qtest_spec(
        "PRT prt_ans1:\nNODE 0:\nTANS: ta1", "QTEST 1:\nINPUT ans1: ta1+1\nEXPECT prt_ans1: F",
        question_penalty=no_penalty,
    )
    assert "<expectedpenalty>0.0000000</expectedpenalty>" in wrong
    # ...and a partial-credit TRUE branch, which is below full marks too.
    _, partial = expand_prt_qtest_spec(
        _TWO_NODE_PRT, "QTEST 1:\nINPUT ans1: expand(ta1)\nEXPECT prt_ans1: NODE1-T",
        question_penalty=no_penalty,
    )
    assert "<expectedscore>0.0000000</expectedscore>" in partial
    assert "<expectedpenalty>0.0000000</expectedpenalty>" in partial
    # The qtest-alone path (an edit's round-trip) uses it as the F default too.
    _, alone = expand_prt_qtest_spec("", "QTEST 1:\nINPUT ans1: x\nEXPECT prt_ans1: NODE0-F", question_penalty=no_penalty)
    assert "<expectedpenalty>0.0000000</expectedpenalty>" in alone


def test_a_node_penalty_and_an_override_still_beat_the_questions_penalty():
    prt = ("PRT prt_ans1:\nNODE 0:\nTANS: flag\nTRUESCORE: 0.5\nTRUEPENALTY: 0.2\nFALSENEXT: 1\n"
           "NODE 1:\nTANS: ta1\nTRUESCORE: 1\nFALSESCORE: 0")
    _, declared = expand_prt_qtest_spec(
        prt, "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: NODE0-T", question_penalty="0.0000000",
    )
    assert "<expectedpenalty>0.2000000</expectedpenalty>" in declared
    _, overridden = expand_prt_qtest_spec(
        "PRT prt_ans1:\nNODE 0:\nTANS: ta1", "QTEST 1:\nINPUT ans1: x\nEXPECT prt_ans1: F PENALTY=0.3",
        question_penalty="0.0000000",
    )
    assert "<expectedpenalty>0.3000000</expectedpenalty>" in overridden


@pytest.mark.parametrize("declared, expected", [
    ("0", "0.0000000"),
    ("0.1", "0.1000000"),
    ("0.3333333", "0.3333333"),
    (None, "0.1000000"),  # no <penalty> element: STACK's own default
    ("", "0.1000000"),
])
def test_effective_question_penalty(declared, expected):
    from agents.prt_qtest_format import effective_question_penalty
    assert effective_question_penalty(declared) == expected


def test_a_penalty_that_is_not_a_number_is_refused_by_name():
    from agents.prt_qtest_format import effective_question_penalty
    with pytest.raises(ValueError, match="<penalty> is not a number"):
        effective_question_penalty("lots")


def test_a_description_with_a_comparison_sign_builds_well_formed_xml():
    """
    Regression (2026-09-29): MOOC U15.A08/B16 have node descriptions like
    "(ignora dim(U+W) <= n)"; written into <description> unescaped, the PRT
    XML was malformed and the question became uneditable.
    """
    from xml.etree import ElementTree
    from agents.prt_qtest_format import build_prt_xml, parse_prt_spec
    spec = parse_prt_spec("prt_a", "NODE 0:\nDESCRIPTION: dim(U+W) <= n & more\nTANS: ta\nTRUEANSWERNOTE: a<b")
    prt = ElementTree.fromstring(build_prt_xml(spec))
    assert prt.find("node/description").text == "dim(U+W) <= n & more"
    assert prt.find("node/trueanswernote").text == "a<b"


def test_a_qtest_description_with_a_comparison_sign_builds_well_formed_xml():
    """
    Regression (2026-09-29): MOOC U15.B04's qtest 2 is described
    "... n-m negativo se n<m ..."; the description was written unescaped, so
    rewriting that question's qtests (any qtest edit) produced malformed XML.
    """
    from xml.etree import ElementTree
    _, qtest_xml = expand_prt_qtest_spec("", "QTEST 1:\nDESCRIPTION: 0 se n>m, negativo se n<m & co\nINPUT ans1: ta\nEXPECT prt_ans1: T")
    assert ElementTree.fromstring(qtest_xml).find("description").text == "0 se n>m, negativo se n<m & co"


# --- expectation_default(): an edited question's qtest defaults (2026-10-02) -
# What an EXPECT line of an edited question expects without SCORE=/PENALTY=.
# The node decides when it can; otherwise the old per-branch default (true 1,
# false 0) stays. See the 2026-10-02 log entry (phantom prt1).

_PENALTY = "0.1000000"
_ORDINARY = "NODE 0:\nTANS: 0\nTRUESCORE: 0\nFALSENEXT: 1\nNODE 1:\nTANS: ta1\nTRUESCORE: 0.5\nTRUEPENALTY: 0.2"


def test_an_ordinary_prt_gives_the_node_s_own_score_and_the_penalty_it_incurs():
    prt = parse_prt_spec("prt_ans1", _ORDINARY)
    assert expectation_default(prt, 0, "T", _PENALTY) == ("0.0000000", _PENALTY)
    assert expectation_default(prt, 1, "T", _PENALTY) == ("0.5000000", "0.2000000")
    assert expectation_default(prt, 1, "F", _PENALTY) == ("0.0000000", _PENALTY)


def test_a_stated_score_sets_the_penalty_default_too():
    """SCORE=1 on a branch the node scores 0: full marks, so no penalty."""
    prt = parse_prt_spec("prt_ans1", _ORDINARY)
    assert expectation_default(prt, 0, "T", _PENALTY, score="1") == ("1.0000000", "0.0000000")


def test_the_node_cannot_decide_so_the_per_branch_default_stays():
    """A branch that routes on, `+`/`-` scoring, a score that is a variable, or no PRT at all."""
    routing = parse_prt_spec("prt_ans1", _ORDINARY)
    additive = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nTRUESCORE: 0.25\nTRUESCOREMODE: +")
    variable = parse_prt_spec("prt_ans1", "NODE 0:\nTANS: ta1\nTRUESCORE: lsc")
    assert expectation_default(routing, 0, "F", _PENALTY) == ("0.0000000", _PENALTY)
    assert expectation_default(additive, 0, "T", _PENALTY) == ("1.0000000", "0.0000000")
    assert expectation_default(variable, 0, "T", _PENALTY) == ("1.0000000", "0.0000000")
    assert expectation_default(None, 0, "T", _PENALTY) == ("1.0000000", "0.0000000")


# === Any answer test, with its options (issue #24, 2026-10-19) =================

def test_a_test_that_needs_options_is_refused_without_them():
    """
    Moodle refuses to save it ("Test options are required for this test"),
    and the local STACK-API doesn't check: refused here, before the build,
    with what to write.
    """
    with pytest.raises(ValueError) as error:
        expand_prt_qtest_spec("PRT prt_ans1:\nNODE 0:\nTEST: FacForm\nTANS: ta1", "")
    assert "FacForm needs TESTOPTIONS: the variable" in str(error.value)
    assert "NODE 0" in str(error.value)


def test_a_test_with_its_options_builds():
    prt_xml, _ = expand_prt_qtest_spec("PRT prt_ans1:\nNODE 0:\nTEST: FacForm\nTESTOPTIONS: x\nTANS: ta1", "")
    assert "<answertest>FacForm</answertest>" in prt_xml
    assert "<testoptions>x</testoptions>" in prt_xml


def test_an_unknown_answer_test_is_refused_with_the_real_names():
    with pytest.raises(ValueError) as error:
        expand_prt_qtest_spec("PRT prt_ans1:\nNODE 0:\nTEST: Factored\nTANS: ta1", "")
    assert "'Factored' is not a STACK answer test" in str(error.value)
    assert "FacForm" in str(error.value)


# === Scores are never implied where they decide the mark (2026-10-20) ==========
#
# The live test of 2026-10-20: in 4 of 6 questions (Opus and Sonnet) a node
# that recognises a mistake ended the tree on its true branch with no
# TRUESCORE, so the default 1 gave the wrong answer full marks, and the
# qtests, which read the expected score off the same tree, agreed with it.

# The shape of every case that day: node 0 checks the answer, node 1 a mistake.
_MISTAKE_NODE_NO_SCORE = (
    "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: Right height\nTANS: ta1\nTRUESCORE: 1\nFALSENEXT: 1\n"
    "NODE 1:\nDESCRIPTION: Forgot h0\nTANS: hw\nTRUEFEEDBACK: <p>Add the starting height.</p>"
)


def test_a_mistake_branch_with_no_score_is_refused_with_what_to_write():
    with pytest.raises(ValueError) as error:
        expand_prt_qtest_spec(_MISTAKE_NODE_NO_SCORE, "")
    message = str(error.value)
    assert "NODE 1: the true branch ends the tree, so it must state TRUESCORE" in message
    assert "NODE 1: the false branch ends the tree, so it must state FALSESCORE" in message


def test_a_node_that_only_gives_feedback_needs_no_score_on_the_branch_nobody_takes():
    """1 compared with 1: a build was turned back for the false branch's score (evals t1 and t2, found 2026-12-30)."""
    prt = ("PRT prt_ans1:\nNODE 0:\nTANS: ta1\nTRUENEXT: 1\nFALSESCORE: 0\n"
           "NODE 1:\nSANS: 1\nTANS: 1\nTRUESCORE: 1\nTRUEFEEDBACK: <p>Yes.</p>")
    expand_prt_qtest_spec(prt, "")
    with pytest.raises(ValueError, match="FALSESCORE"):
        expand_prt_qtest_spec(prt.replace("SANS: 1", "SANS: ans1"), "")


def test_the_same_tree_with_its_scores_written_builds_and_its_qtest_expects_0():
    prt = _MISTAKE_NODE_NO_SCORE.replace("TANS: hw\n", "TANS: hw\nTRUESCORE: 0\nFALSESCORE: 0\n")
    _, qtest_xml = expand_prt_qtest_spec(prt, "QTEST 1:\nINPUT ans1: hw\nEXPECT prt_ans1: NODE1-T")
    assert "<expectedscore>0.0000000</expectedscore>" in qtest_xml


def test_a_one_node_prt_keeps_its_defaults():
    """True right (1), false wrong (0): a lone node can't hide the mistake, so no score is required."""
    prt_xml, _ = expand_prt_qtest_spec("PRT prt_ans1:\nNODE 0:\nTANS: ta1", "")
    assert "<truescore>1</truescore>" in prt_xml and "<falsescore>0</falsescore>" in prt_xml


@pytest.mark.parametrize("prt", [
    "PRT prt_ans1:\nNODE 0:\nTANS: hw\nTRUESCORE: 0",                       # a lone mistake node
    "PRT prt_ans1:\nNODE 0:\nTANS: flag\nTRUESCORE: 0.5",                   # partial credit only
    "PRT prt_ans1:\nNODE 0:\nTANS: ta1\nTRUESCORE: 0\nFALSENEXT: 1\n"
    "NODE 1:\nTANS: hw\nTRUESCORE: 0\nFALSESCORE: 0",                        # every ending below 1
])
def test_a_prt_no_answer_can_get_full_marks_on_is_refused(prt):
    with pytest.raises(ValueError, match="no answer can reach full marks"):
        expand_prt_qtest_spec(prt, "")


def test_an_adding_up_prt_states_a_score_on_every_branch():
    """
    With +/- (a style a person may ask for in their rules) every branch on the
    way counts, not only the last one, so a branch that goes on still states its score.
    """
    prt = ("PRT prt_ans1:\nNODE 0:\nTANS: ta1\nTRUESCOREMODE: +\nTRUESCORE: 0.5\nTRUENEXT: 1\n"
           "FALSESCORE: 0\nNODE 1:\nTANS: tb\nTRUESCOREMODE: +\nTRUESCORE: 0.5\nFALSESCOREMODE: +\nFALSESCORE: 0")
    expand_prt_qtest_spec(prt, "")   # every branch states it: builds
    with pytest.raises(ValueError, match="NODE 0: the false branch adds|NODE 0: the false branch ends"):
        expand_prt_qtest_spec(prt.replace("FALSESCORE: 0\nNODE 1", "NODE 1"), "")


def test_routes_add_up_set_and_stay_between_0_and_1():
    from agents.prt_qtest_format import score_routes
    spec = parse_prt_spec("prt_ans1", (
        "NODE 0:\nTANS: ta1\nTRUESCOREMODE: +\nTRUESCORE: 0.5\nTRUENEXT: 1\nFALSESCORE: 0\n"
        "NODE 1:\nTANS: tb\nTRUESCOREMODE: +\nTRUESCORE: 0.75\nFALSESCOREMODE: -\nFALSESCORE: 0.75"
    ))
    scores = {tuple((n.name, b) for n, b in r.steps): r.score for r in score_routes(spec)}
    assert scores[((0, "T"), (1, "T"))] == 1.0     # 0.5 + 0.75, kept at 1
    assert scores[((0, "T"), (1, "F"))] == 0.0     # 0.5 - 0.75, kept at 0
    assert scores[((0, "F"),)] == 0.0


def test_a_score_that_is_a_variable_skips_the_full_marks_check():
    """Known only when the question runs (`lsc`, a Linear Algebra question): no false refusal."""
    expand_prt_qtest_spec("PRT prt_ans1:\nNODE 0:\nTANS: ta1\nTRUESCORE: lsc\nFALSESCORE: 0", "")


def test_the_root_is_the_node_nothing_points_to_whatever_the_order():
    """As STACK finds it on save: a Moodle-made PRT may list node 1 before node 0."""
    from agents.prt_qtest_format import score_routes
    spec = parse_prt_spec("prt_ans1", (
        "NODE 1:\nTANS: hw\nTRUESCORE: 0\nFALSESCORE: 0\n"
        "NODE 0:\nTANS: ta1\nTRUESCORE: 1\nFALSENEXT: 1"
    ))
    assert {r.steps[0][0].name for r in score_routes(spec)} == {0}


def test_the_score_table_reads_like_the_mistake_it_would_have_caught():
    from agents.prt_qtest_format import describe_score_routes
    spec = parse_prt_spec("prt_ans1", _MISTAKE_NODE_NO_SCORE.split("\n", 1)[1])
    table = describe_score_routes(spec)
    # Read with STACK's defaults, as the reviewer would have seen that day.
    assert "prt_ans1: node 0 false → node 1 true (Forgot h0): 1" in table
    assert "prt_ans1: node 0 true (Right height): 1" in table


def test_the_score_table_names_each_nodes_answer_test_first():
    """
    2026-10-20 (afternoon): an Author swapped the plan's Diff for AlgEquiv
    and the Planner passed it. The table now says which test each node runs.
    """
    from agents.prt_qtest_format import describe_score_routes
    spec = parse_prt_spec("prt_ans2", (
        "NODE 0:\nTEST: Diff\nSANS: ans2\nTANS: ta2\nTESTOPTIONS: x\nTRUESCORE: 1\nFALSENEXT: 1\n"
        "NODE 1:\nDESCRIPTION: Forgot minus\nSANS: ans2\nTANS: nosign\nTRUESCORE: 0\nFALSESCORE: 0"
    ))
    table = describe_score_routes(spec)
    first = table.splitlines()[0]
    assert first == "  prt_ans2 tests: node 0: Diff(ans2, ta2; options x); node 1: AlgEquiv(ans2, nosign)"


def test_a_recipe_keeping_its_zeros_is_sent_as_written():
    """
    2026-10-21: STACK's own test-input path turns dispdp(8.3, 2) into 8.30, but
    CT:{#...#} printed it as `displaydp(8.3,2)`, which the input refused as a
    forbidden function (four failed checks, blamed on STACK's docs). A recipe
    using dispdp/dispsf, or a question variable holding one, goes unwrapped.
    """
    _, qtests = expand_prt_qtest_spec(
        "", "QTEST 1:\nINPUT ans1: dispdp(ta, 2)\nINPUT ans2: ta_s\nINPUT ans3: ta+1\nEXPECT prt_ans1: T",
        question_variables="ta: 8.3;\nta_s: dispdp(ta, 2);\nn: dispsf(ta, 3);",
    )
    assert "<value>dispdp(ta, 2)</value>" in qtests
    assert "<value>ta_s</value>" in qtests
    assert "<value>CT:{#ta+1#}</value>" in qtests, "every other recipe is still evaluated as before"


def test_a_hint_repeated_along_a_route_is_shown_once_and_never_lost():
    """Found by the practice students, 2026-12-28: "Not quite" three times over, once for each failed node."""
    from agents.prt_qtest_format import drop_repeated_hints, parse_prt_spec
    body = ("NODE 0:\nTANS: ta1\nTRUESCORE: 1\nFALSENEXT: 1\nFALSEFEEDBACK: <p>Not quite.</p>\n"
            "NODE 1:\nTANS: w1\nTRUESCORE: 0\nTRUEFEEDBACK: {own}\nFALSENEXT: 2\nFALSEFEEDBACK: Not quite.\n"
            "NODE 2:\nTANS: w2\nTRUESCORE: 0\nTRUEFEEDBACK: Divide first.\nFALSESCORE: 0\nFALSEFEEDBACK: Not quite.\n")
    spec = parse_prt_spec("prt_ans1", body.replace("{own}", "Mind the sign."))
    drop_repeated_hints(spec)
    assert [n.falsefeedback.strip() for n in spec.nodes] == ["", "", "Not quite."]
    # Node 1's own mistake says nothing: node 0's words are all that student reads there, so they stay.
    spec = parse_prt_spec("prt_ans1", body.replace("TRUEFEEDBACK: {own}\n", ""))
    drop_repeated_hints(spec)
    assert [bool(n.falsefeedback.strip()) for n in spec.nodes] == [True, False, True]


@pytest.mark.parametrize("word", ["none", "None", "stop", "end", "-"])
def test_a_branch_that_says_in_words_that_the_tree_ends_there(word):
    """T17 on Haiku, 2026-12-29: "TRUENEXT: none" cost a whole round."""
    spec = parse_prt_spec("prt_ans1", f"NODE 0:\nTANS: ta1\nTRUENEXT: {word}\nFALSENEXT: -1")
    assert spec.nodes[0].truenext is None


def test_a_fraction_not_reduced_and_a_decimal_reach_the_box_as_a_student_types_them():
    """`2*num(ta1)/(2*denom(ta1))` reached it as (2*12)/(2*5), which STACK calls reduced, and `ev(ta1, numer)` as 12/5: two wrong
    tests of a right question, and five builds (tester T20, 2026-12-30; tried on STACK that day)."""
    from agents.prt_qtest_format import _qtest_input_value
    from agents.question_model import _unwrap_ct_recipe
    typed = "CT:({#ev(2*num(ta1),simp)#})/({#ev(2*denom(ta1),simp)#})"
    # The question's own names too, when top and bottom share a factor; a plain quotient stays as it was (T20 again, that night).
    assert _qtest_input_value("2*p/(2*q)") == "CT:({#ev(2*p,simp)#})/({#ev(2*q,simp)#})"
    assert _qtest_input_value("p/q") == "CT:{#p/q#}" and _qtest_input_value("a*x/(b)") == "CT:{#a*x/(b)#}"
    assert _qtest_input_value("2*num(ta1)/(2*denom(ta1))") == _qtest_input_value("(2*num(ta1))/(2*denom(ta1))") == typed
    assert _qtest_input_value(typed) == typed == _unwrap_ct_recipe(typed)
    assert _unwrap_ct_recipe("CT:{#a#}/{#b#}") == "CT:{#a#}/{#b#}", "two wrappers are no one recipe"
    assert _qtest_input_value("ev(ta1, numer)") == "CT:{#float(ta1)#}"
    for as_it_is in ("(9-7)/63", "x*(x+1)/(x-1)", "ta1/(2*a)", "ev(2*ta1,simp)"):
        assert _qtest_input_value(as_it_is) == f"CT:{{#{as_it_is}#}}"
