"""
agents/author_scope_check.py — the deterministic, no-LLM checks that
Author's own response is a usable question: no stray XML where plain text
belongs, and no input left without the PRT that grades it.

Originally added 2026-07-18 to catch the OPPOSITE problem: back then the
Author wrote no grading at all, and any PRT/QTEST content in its response
was a scope violation to be fed back as retry feedback. That rule inverted
on 2026-07-31 when the Reviewer was retired and the grading became the
Author's own job (see agents/author.py's YOUR SCOPE) — so the tests below
inverted with it, and the ones asserting "any PRT from Author is a
violation" are gone rather than adjusted, since there is no version of the
current design in which they could be right.
"""

from agents.author_fields import AuthorFields, FIELDS_FORMAT_EXAMPLE, InputSpec, parse_author_fields
from agents.author_scope_check import (
    check_author_scope,
    find_missing_grading,
    find_stray_xml_markers,
    find_undescribed_nodes,
)

_COMPLETE_PRT = "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: Is it 2?\nTANS: ta1"
_COMPLETE_QTEST = "QTEST 1:\nINPUT ans1: ta1\nEXPECT prt_ans1: T"


def _fields(**overrides):
    base = dict(
        question_text="<p>What is \\(1+1\\)?</p> [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]",
        question_variables="ta1: 2;",
        general_feedback="<p>Add the numbers.</p>",
        question_note="\\(a=1\\)",
        inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", answertest="AlgEquiv")],
        prt_spec=_COMPLETE_PRT,
        qtest_spec=_COMPLETE_QTEST,
    )
    base.update(overrides)
    return AuthorFields(**base)


def test_the_canonical_example_is_clean():
    """Author's own prompt's worked example — a whole question, grading included — must pass."""
    fields = parse_author_fields(FIELDS_FORMAT_EXAMPLE)
    assert check_author_scope(fields) == []


# --- stray XML markers ------------------------------------------------------

def test_clean_fields_have_no_stray_xml():
    assert find_stray_xml_markers(_fields()) == []


def test_a_full_document_wrapper_in_question_text_is_caught():
    fields = _fields(question_text="<?xml version=\"1.0\"?><quiz><question type=\"stack\">bad</question></quiz>")
    found = find_stray_xml_markers(fields)
    assert found != []
    assert any("QUESTION_TEXT" in m or "question_text" in m.lower() for m in found)


def test_ordinary_html_in_question_text_is_not_flagged():
    """<p>, [[input:...]] etc. are normal CASText/HTML — must never be mistaken for a stray document."""
    assert find_stray_xml_markers(_fields()) == []


def test_a_stray_marker_in_an_input_option_is_caught():
    fields = _fields(inputs=[InputSpec(
        name="ans1", type="algebraic", tans="ta1", answertest="AlgEquiv",
        options={"forbidwords": "<quiz>"},
    )])
    assert find_stray_xml_markers(fields) != []


def test_real_prt_xml_instead_of_the_compact_spec_is_caught():
    """
    The specific way an author that knows STACK's schema goes wrong now that
    it writes grading: real <prt>/<node> XML instead of the compact spec.
    The whole-document marker list can't catch this (those tags are legal
    inside a question), and it reaches a different field, so it needs its
    own check — without one it would fail much later, as an opaque parse
    error from agents/prt_qtest_format.py.
    """
    found = find_stray_xml_markers(_fields(prt_spec="<prt><name>prt_ans1</name><node><name>0</name></node></prt>"))
    assert found != []
    assert any("compact spec format" in m for m in found)


def test_real_qtest_xml_is_caught_too():
    found = find_stray_xml_markers(_fields(
        qtest_spec="<qtest><testcase>1</testcase><expectedanswernote>prt_ans1-1-T</expectedanswernote></qtest>",
    ))
    assert found != []


def test_html_feedback_inside_a_prt_branch_is_not_mistaken_for_xml():
    """
    TRUEFEEDBACK/FALSEFEEDBACK legitimately contain HTML — the check must
    look for PRT/QTEST *schema* tags specifically, not any angle bracket,
    or every diagnostic branch the Author writes would be flagged.
    """
    fields = _fields(prt_spec=_COMPLETE_PRT + "\nFALSEFEEDBACK: <p>Check the <em>sign</em>.</p>")
    assert find_stray_xml_markers(fields) == []


# --- every input needs the PRT that grades it -------------------------------

def test_a_complete_question_reports_nothing_missing():
    assert find_missing_grading(_fields()) == []


def test_an_input_with_no_prt_is_caught():
    """
    The failure this check exists for: the Author writes the content and
    stops, which is exactly what it was REQUIRED to do until 2026-07-31, so
    it is the most likely way for the old behaviour to resurface. Caught
    here for free rather than as a rendering complaint from the STACK API a
    round-trip later.
    """
    violations = check_author_scope(_fields(prt_spec="", qtest_spec=""))
    assert any("has no PRT" in v for v in violations)


def test_a_prt_named_off_convention_does_not_count():
    """
    `prt_<input name>` is a fixed convention the question text's own
    [[feedback:prt_ansN]] tag depends on — a PRT named anything else leaves
    that tag resolving to nothing, silently. Confirmed live once already
    (2026-07-24, U3.08), which is why a near-miss name is a failure here
    rather than a pass.
    """
    violations = find_missing_grading(_fields(prt_spec="PRT prt1:\nNODE 0:\nTANS: ta1"))
    assert any("has no PRT" in v for v in violations)


def test_only_the_input_actually_missing_a_prt_is_reported():
    fields = _fields(
        inputs=[
            InputSpec(name="ans1", type="algebraic", tans="ta1", answertest="AlgEquiv"),
            InputSpec(name="ans2", type="algebraic", tans="ta2", answertest="AlgEquiv"),
        ],
        prt_spec=_COMPLETE_PRT,
    )
    violations = find_missing_grading(fields)
    assert len(violations) == 1
    assert "ans2" in violations[0]


def test_one_prt_grading_two_inputs_counts_for_both():
    """
    Regression (2026-10-02 UI run): a point's two coordinates graded by one
    PRT is valid STACK, but the old check demanded a `prt_ans3` too, so the
    plan was refused and the Author padded it with a zero-score copy.
    """
    fields = _fields(
        inputs=[
            InputSpec(name="ans2", type="algebraic", tans="cx", answertest="AlgEquiv"),
            InputSpec(name="ans3", type="algebraic", tans="cy", answertest="AlgEquiv"),
        ],
        prt_spec=(
            "PRT prt_ans2:\nFEEDBACKVARIABLES:\non_circle: is((ans2-x1)^2+(ans3-y1)^2 = r2);\n"
            "NODE 0:\nSANS: on_circle\nTANS: true"
        ),
    )
    assert find_missing_grading(fields) == []


def test_an_input_no_prt_uses_is_still_caught():
    """Only a PRT's own body counts: a qtest line or a longer name (`ans20`) grades nothing."""
    fields = _fields(
        inputs=[
            InputSpec(name="ans1", type="algebraic", tans="ta1", answertest="AlgEquiv"),
            InputSpec(name="ans2", type="algebraic", tans="ta2", answertest="AlgEquiv"),
        ],
        prt_spec="PRT prt_ans1:\nFEEDBACKVARIABLES:\nans20: 3;\nNODE 0:\nTANS: ta1",
        qtest_spec="QTEST 1:\nINPUT ans1: ta1\nINPUT ans2: ta2\nEXPECT prt_ans1: T",
    )
    violations = find_missing_grading(fields)
    assert len(violations) == 1
    assert "INPUT ans2 has no PRT" in violations[0]


def test_a_question_with_no_qtest_at_all_is_caught():
    """Even under the "qtests are cheap probes" philosophy (agents/author.py's YOUR SCOPE), zero test cases is a question whose grading nothing checked."""
    violations = find_missing_grading(_fields(qtest_spec=""))
    assert any("QTEST" in v for v in violations)


def test_stray_xml_and_missing_grading_are_reported_together():
    """A round that has both problems should learn about both at once, not spend two retries finding out."""
    violations = check_author_scope(_fields(question_text="<quiz>", prt_spec="", qtest_spec=""))
    assert len(violations) >= 2


# --- dangling feedback tags (the DELETE direction, 2026-09-17) --------------

def test_a_feedback_tag_whose_prt_is_gone_is_caught():
    """
    A colleague deleting a PRT (2026-09-17) found the pipeline could not do
    it — the graft path could, but nothing told Author how, and the first
    thing forgotten when a PRT section goes is the [[feedback:...]] tag in
    the question text still pointing at it. That is now reported for free,
    before any STACK-API round-trip, phrased as what to do about it.
    """
    from agents.author_scope_check import find_dangling_feedback_tags

    fields = _fields(
        question_text="[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]] [[feedback:prt_old]]",
    )
    violations = find_dangling_feedback_tags(fields)
    assert len(violations) == 1
    assert "[[feedback:prt_old]]" in violations[0]
    assert "PRT prt_old:" in violations[0]
    assert "EXPECT prt_old:" in violations[0]


def test_feedback_tags_that_resolve_are_not_flagged():
    from agents.author_scope_check import find_dangling_feedback_tags

    assert find_dangling_feedback_tags(_fields()) == []


def test_a_dangling_tag_is_reported_once_and_through_the_aggregate_check():
    """The same tag twice in the text is one problem to fix, not two; and check_author_scope() carries it."""
    fields = _fields(
        question_text="[[feedback:prt_old]] ... [[feedback:prt_old]] [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]",
    )
    violations = check_author_scope(fields)
    assert sum("prt_old" in v for v in violations) == 1


def test_a_node_without_a_description_is_named_through_the_aggregate_check():
    """Michele's rule (2026-10-06): every node says what it checks, for the PRT diagram. Only the bare node is flagged."""
    prt = "PRT prt_ans1:\nNODE 0:\nDESCRIPTION: Is it 2?\nTANS: ta1\nFALSENEXT: 1\nNODE 1:\nTANS: 3"
    violations = check_author_scope(_fields(prt_spec=prt))
    assert len(violations) == 1
    assert "PRT prt_ans1, NODE 1 has no DESCRIPTION" in violations[0]


def test_a_blank_description_counts_as_none_and_an_unparseable_prt_is_left_to_the_parser():
    assert find_undescribed_nodes(_fields(prt_spec="PRT prt_ans1:\nNODE 0:\nDESCRIPTION:   \nTANS: ta1"))
    assert find_undescribed_nodes(_fields(prt_spec="PRT prt_ans1:\nNODE 0:\nBOGUS: x")) == []


def test_feedback_inside_a_hidden_element_is_flagged_but_a_hidden_input_is_not():
    """Live 2026-10-09: the per-coordinate feedback sat in the display:none paragraph with the bound input."""
    from agents.author_scope_check import find_hidden_feedback_tags

    hidden_all = _fields(question_text=(
        '<p>Drag the point.</p><p style="display:none">[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>'
    ))
    assert len(find_hidden_feedback_tags(hidden_all)) == 1
    assert any("hidden element" in v for v in check_author_scope(hidden_all))

    hidden_input_only = _fields(question_text=(
        '<p style="display: none">[[input:ans1]] [[validation:ans1]]</p><p>[[feedback:prt_ans1]]</p>'
    ))
    assert find_hidden_feedback_tags(hidden_input_only) == []


def test_an_elseif_block_is_caught_before_the_stack_api():
    """Regression (round of 2026-10-12): diagonalisability_2x2 shipped [[elseif test=...]],
    which neither the render nor the qtests catch, so its feedback never shows."""
    from agents.author_scope_check import find_misspelt_castext_blocks

    fields = AuthorFields(
        question_text='[[if test="a"]]x[[elif test="b"]]y[[/if]]', question_variables="",
        general_feedback="[[if test=\"c\"]]z[[endif]]", question_note="",
        prt_spec='PRT prt1:\nNODE 0:\nFALSEFEEDBACK: [[if test="d"]]u[[ElseIf test="e"]]v[[elseif test="f"]]w[[/if]]',
    )
    assert find_misspelt_castext_blocks(fields) == [
        "[[endif]] is not a STACK block, so it never shows: write [[/if]].",
        '[[elseif]] is not a STACK block, so it never shows: write [[elif test="..."]].',
    ]
