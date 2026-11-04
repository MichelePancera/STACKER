"""
agents/author_fields.py — parsing (and, for tests, formatting) the Author's
structured-fields output.
"""

import pytest

from agents.author_fields import (
    AuthorFields,
    FIELDS_FORMAT_EXAMPLE,
    InputSpec,
    format_author_fields,
    parse_author_fields,
)
from agents.prt_qtest_format import expand_prt_qtest_spec


def test_parses_the_canonical_example_cleanly():
    """The exact example shown in Author's own prompt must parse without error."""
    fields = parse_author_fields(FIELDS_FORMAT_EXAMPLE)
    assert "Differentiate" in fields.question_text
    assert fields.question_variables.strip().startswith("a: rand_with_prohib")
    assert len(fields.inputs) == 1
    assert fields.inputs[0] == InputSpec(
        name="ans1", type="algebraic", tans="ta1", answertest="AlgEquiv", options={"forbidwords": "diff"},
    )


def test_parses_multiple_inputs_and_prts_reviewer_writes():
    """
    The parser itself must still support PRT/QTEST sections — Reviewer
    writes these as its own real authorship (agents/author_scope_check.py
    is what stops AUTHOR from doing the same, not the parser).
    """
    text = (
        "QUESTIONTEXT:\nPart (a): [[input:ans1]] [[validation:ans1]] [[feedback:prt1]]\n"
        "Part (b): [[input:ans2]] [[validation:ans2]] [[feedback:prt2]]\n\n"
        "QUESTIONVARIABLES:\na: 1;\n\n"
        "GENERALFEEDBACK:\n\n\n"
        "QUESTIONNOTE:\n\n\n"
        "INPUT ans1:\nTYPE: algebraic\nTANS: a\nANSWERTEST: AlgEquiv\n\n"
        "INPUT ans2:\nTYPE: numerical\nTANS: a+1\nANSWERTEST: NumRelative\nBOXSIZE: 5\n\n"
        "PRT prt1:\n<prt><name>prt1</name></prt>\n\n"
        "PRT prt2:\n<prt><name>prt2</name></prt>\n"
    )
    fields = parse_author_fields(text)
    assert [i.name for i in fields.inputs] == ["ans1", "ans2"]
    assert fields.inputs[1].answertest == "NumRelative"
    assert fields.inputs[1].options == {"boxsize": "5"}
    assert "prt1" in fields.prt_spec and "prt2" in fields.prt_spec


def test_deviations_section_captured():
    text = FIELDS_FORMAT_EXAMPLE + "\nDEVIATIONS:\nChanged the input type per Reviewer's note.\n"
    fields = parse_author_fields(text)
    assert fields.deviations == "Changed the input type per Reviewer's note."


def test_no_recognized_headers_raises():
    with pytest.raises(ValueError, match="any recognized"):
        parse_author_fields("just some prose, not the fields format at all")


def test_missing_required_section_raises():
    text = "QUESTIONTEXT:\n<p>hi</p>\n\nINPUT ans1:\nTYPE: algebraic\nTANS: 1\nANSWERTEST: AlgEquiv\n"
    with pytest.raises(ValueError, match="QUESTIONVARIABLES"):
        parse_author_fields(text)


def test_no_input_section_raises():
    text = "QUESTIONTEXT:\n<p>hi</p>\n\nQUESTIONVARIABLES:\nta1: 2;\n"
    with pytest.raises(ValueError, match="INPUT"):
        parse_author_fields(text)


def test_input_missing_tans_raises():
    text = "QUESTIONTEXT:\n<p>hi</p>\n\nQUESTIONVARIABLES:\nta1: 2;\n\nINPUT ans1:\nTYPE: algebraic\nANSWERTEST: AlgEquiv\n"
    with pytest.raises(ValueError, match="TANS"):
        parse_author_fields(text)


def test_input_without_answertest_defaults_to_algequiv():
    """
    2026-10-02 (cleanup review C7): the grading test lives on the PRT's
    nodes, so the Author's prompt stopped asking for it; an input without the line must
    parse, as AlgEquiv, not fail the round.
    """
    text = "QUESTIONTEXT:\n<p>hi</p>\n\nQUESTIONVARIABLES:\nta1: 2;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: 1\n"
    assert parse_author_fields(text).inputs[0].answertest == "AlgEquiv"


def test_duplicate_input_name_raises():
    text = (
        "QUESTIONTEXT:\n<p>hi</p>\n\nQUESTIONVARIABLES:\nta1: 2;\n\n"
        "INPUT ans1:\nTYPE: algebraic\nTANS: 1\nANSWERTEST: AlgEquiv\n\n"
        "INPUT ans1:\nTYPE: numerical\nTANS: 2\nANSWERTEST: AlgEquiv\n"
    )
    with pytest.raises(ValueError, match="more than once"):
        parse_author_fields(text)


def test_unrecognized_header_raises():
    """
    A stray header-shaped line that ISN'T one of this format's known
    top-level keywords (2026-07-22: QUESTIONTEXT/QUESTIONVARIABLES/
    GENERALFEEDBACK/QUESTIONNOTE/INPUT/PRT/QTEST/DEVIATIONS — see
    _TOP_LEVEL_KEYWORDS) is no longer treated as a NEW top-level boundary
    at all — deliberately, since a PRT's own NODE/FEEDBACKVARIABLES lines
    use this exact same shape and must stay embedded in their PRT's body
    (see iter_top_level_blocks()'s own docstring). So 'BOGUS:' here is
    swallowed into the still-open INPUT block instead, where it is
    refused as an unknown input key (since 2026-10-13; before that, one
    line later, as an unparseable line).
    """
    text = (
        "QUESTIONTEXT:\n<p>hi</p>\n\nQUESTIONVARIABLES:\nta1: 2;\n\n"
        "INPUT ans1:\nTYPE: algebraic\nTANS: 1\nANSWERTEST: AlgEquiv\n\nBOGUS:\nsomething\n"
    )
    with pytest.raises(ValueError, match="'INPUT ans1' has an unknown key BOGUS:"):
        parse_author_fields(text)


def test_format_and_reparse_round_trip():
    """
    format_author_fields() is a test/fixture helper — confirm it round-trips
    through the parser. prt_spec/qtest_spec must include their own
    'PRT <name>:'/'QTEST <n>:' header inline (2026-07-22) — see
    AuthorFields' own docstring for why: it's what lets a blob holding more
    than one block still know which name each belongs to.
    """
    original = AuthorFields(
        question_text="<p>What is \\(1+1\\)?</p> [[input:ans1]] [[validation:ans1]] [[feedback:prt1]]",
        question_variables="ta1: 2;",
        general_feedback="<p>Add the numbers.</p>",
        question_note="\\(a=1\\)",
        inputs=[InputSpec(name="ans1", type="algebraic", tans="ta1", answertest="AlgEquiv", options={"forbidwords": "diff"})],
        prt_spec="PRT prt1:\nNODE 0:\nSANS: true\nTANS: true",
        qtest_spec="QTEST 1:\nINPUT ans1: ta1\nEXPECT prt1: NODE0-T",
    )
    reparsed = parse_author_fields(format_author_fields(original))
    assert reparsed.question_text == original.question_text
    assert reparsed.question_variables == original.question_variables
    assert reparsed.general_feedback == original.general_feedback
    assert reparsed.question_note == original.question_note
    assert reparsed.inputs == original.inputs
    assert reparsed.prt_spec == original.prt_spec
    assert reparsed.qtest_spec == original.qtest_spec


# --- The canonical example is now a WHOLE question ---------------------------
#
# build_trivial_prt_qtest_text() and its tests lived here until 2026-07-31.
# It stapled a placeholder PRT/qtest onto the Author's fields so a draft with
# no grading in it could still get past the STACK-API's render gate, because
# the Author was forbidden to write grading and the Reviewer hadn't had its
# turn yet. Both of those are gone (see agents/author.py's YOUR SCOPE): there
# is no round in which a question legitimately has no grading, so there is
# nothing left for a placeholder to stand in for. What replaced those tests
# is below — the format example the Author is shown must itself be a complete,
# working question, since it is the one worked example the prompt gives.


def test_the_format_example_includes_real_grading_not_just_content():
    """
    The example in the Author's own prompt is what it copies the SHAPE of.
    Until 2026-07-31 it stopped after the INPUT block, which was correct then
    (the Author wrote no grading) and would now be teaching it to omit exactly
    the half of the question it was just given.
    """
    fields = parse_author_fields(FIELDS_FORMAT_EXAMPLE)
    assert fields.prt_spec.strip(), "the example must show a real PRT"
    assert fields.qtest_spec.strip(), "the example must show real qtest cases"


def test_the_format_examples_grading_expands_into_working_xml():
    """
    A worked example that doesn't actually assemble would be worse than none:
    the Author copies its shape, so a mistake in it becomes a mistake in every
    question built from it.
    """
    fields = parse_author_fields(FIELDS_FORMAT_EXAMPLE)
    prt_xml, qtest_xml = expand_prt_qtest_spec(fields.prt_spec, fields.qtest_spec)
    assert "<name>prt_ans1</name>" in prt_xml
    assert "<answertest>AlgEquiv</answertest>" in prt_xml
    # Since 2026-10-21 the build tries the model answer and 0 itself
    # (agents/qtest_observation.py): the example keeps a correct answer in an
    # unusual form, with its EXPECT, and a mistake with none, for the build
    # to record.
    assert qtest_xml.count("<qtest>") == 2
    # Since 2026-10-22 neither carries EXPECT: the build records both outcomes.
    assert qtest_xml.count("<expected>") == 0


def test_the_format_examples_prt_name_matches_its_question_texts_feedback_tag():
    """
    The `[[feedback:prt_ansN]]` tag and the PRT's own name are joined by a
    fixed convention, and a mismatch between them is silent — the tag just
    resolves to nothing. Confirmed live once already (2026-07-24, U3.08),
    which is exactly why the example must not model the mistake.
    """
    fields = parse_author_fields(FIELDS_FORMAT_EXAMPLE)
    for input_spec in fields.inputs:
        assert f"[[feedback:prt_{input_spec.name}]]" in fields.question_text
        assert f"PRT prt_{input_spec.name}:" in fields.prt_spec


_ONE_INPUT = "QUESTIONTEXT:\n[[input:ans1]] [[validation:ans1]]\n\nQUESTIONVARIABLES:\nta: 1;\n\nINPUT ans1:\nTYPE: algebraic\nTANS: ta\n{extra}\n"


def test_an_invented_input_key_is_refused_with_where_extra_options_go():
    """Regression (round of 2026-10-12): 'VALIDATOR:' and 'ALLOWEMPTY:' became XML elements
    STACK ignores, shipping a validator that never ran."""
    with pytest.raises(ValueError, match=r"unknown key VALIDATOR:.*OPTIONS: allowempty, validator:fn"):
        parse_author_fields(_ONE_INPUT.format(extra="VALIDATOR: validate_pt"))
    fields = parse_author_fields(_ONE_INPUT.format(extra="OPTIONS: allowempty, validator:validate_pt\nBOXSIZE: 5"))
    assert fields.inputs[0].options == {"options": "allowempty, validator:validate_pt", "boxsize": "5"}


def test_a_question_already_holding_an_invented_key_can_still_be_read():
    fields = parse_author_fields(_ONE_INPUT.format(extra="VALIDATOR: validate_pt"), known_keys_only=False)
    assert fields.inputs[0].options == {"validator": "validate_pt"}
