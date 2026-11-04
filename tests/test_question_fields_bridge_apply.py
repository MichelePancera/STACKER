"""
Tests for apply_fields_to_xml() — the write half of the bridge (step 4b,
2026-07-26). The guarantees under test: an in-place edit splices only what
changed and preserves idnumber/options/PRT-plumbing; a new question assembles
from fields; a structural change still preserves the question-level options the
old lossy assembler used to drop.
"""

import os
import re

import pytest

from agents.author_fields import InputSpec, format_author_fields, parse_author_fields
from agents.question_model import parse_question_xml
from agents.question_fields_bridge import apply_fields_to_xml, render_fields_view


def _example(*parts) -> str:
    path = os.path.join(os.path.dirname(__file__), "..", "reference", "examples", *parts)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _prt_blocks(xml: str) -> dict:
    """
    {prt name: the PRT's raw XML text}, straight out of the document — so a test
    can compare a PRT byte for byte, plumbing (score modes, quiet, testoptions)
    and all, not just the judgment fields a model view would show.
    """
    blocks = {}
    for match in re.finditer(r"<prt\b[^>]*>.*?</prt>", xml, re.DOTALL):
        name = re.search(r"<name>\s*(.*?)\s*</name>", match.group(0), re.DOTALL).group(1)
        blocks[name] = match.group(0)
    return blocks


def test_a_no_op_edit_is_the_identity():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    view = render_fields_view(parse_question_xml(original))
    assert apply_fields_to_xml(original, view, "q") == original


@pytest.mark.parametrize("parts", [
    ("on-demand", "quadratic_factoring.xml"),
    ("on-demand", "find_subspaces_prt_example.xml"),
    ("on-demand", "minimal_valid_question.xml"),
])
def test_no_op_round_trip_is_byte_identical_on_real_questions(parts):
    # Step 5 of the redesign: read -> write-unchanged must reproduce the source
    # XML byte-for-byte, so idnumber and every option element survive by
    # construction. Proven here on the repo's tracked example questions; the
    # same check passed on all 18 real linear-algebra bank questions (see the
    # PROJECT_LOG 2026-07-26 entry — that bank isn't in this repo to test here).
    original = _example(*parts)
    view = render_fields_view(parse_question_xml(original))
    assert apply_fields_to_xml(original, view, "q") == original


def test_editing_the_questiontext_preserves_idnumber_and_options():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    view = render_fields_view(parse_question_xml(original))
    new_view = view.replace(
        "Consider the following vector subspace",
        "CONSIDER this reworded vector subspace",
    )
    assert new_view != view
    result = apply_fields_to_xml(original, new_view, "q")
    model = parse_question_xml(result)
    assert "CONSIDER this reworded vector subspace" in model.question_text.content
    assert model.option("idnumber") == "TS.AL.U4.12"
    assert model.option("defaultgrade") == "5"


def test_editing_a_prt_via_fields_preserves_score_mode_plumbing():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    view = render_fields_view(parse_question_xml(original))
    new_view = view.replace(
        "La risposta è scorretta anche se confrontata con la parte precedente.",
        "Reworded false feedback here.",
    )
    result = apply_fields_to_xml(original, new_view, "q")
    p2 = next(p for p in parse_question_xml(result).prts if p.name == "prt2")
    assert "Reworded false feedback here." in p2.nodes[1].false_branch.feedback.content
    assert p2.nodes[1].false_branch.score_mode == "-"  # plumbing untouched


def test_editing_an_input_tans_via_fields():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    view = render_fields_view(parse_question_xml(original))
    fields = parse_author_fields(view)
    for i in fields.inputs:
        if i.name == "ans2":
            i.tans = "brand_new_ta2"
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")
    model = parse_question_xml(result)
    assert next(i for i in model.inputs if i.name == "ans2").tans == "brand_new_ta2"
    assert next(i for i in model.inputs if i.name == "ans1").tans == "ta1"  # untouched
    assert model.option("idnumber") == "TS.AL.U4.12"


def test_a_brand_new_question_is_assembled_from_the_fields():
    fields_text = """QUESTIONTEXT:
<p>What is \\(1+1\\)? [[input:ans1]] [[validation:ans1]]</p>

QUESTIONVARIABLES:
ta1: 2;

GENERALFEEDBACK:

QUESTIONNOTE:

INPUT ans1:
TYPE: numerical
TANS: ta1
ANSWERTEST: NumRelative
"""
    result = apply_fields_to_xml("", fields_text, "one plus one")
    model = parse_question_xml(result)
    assert model.title == "one plus one"
    assert "What is" in model.question_text.content
    assert model.inputs[0].tans == "ta1"


def test_a_structural_change_still_preserves_the_question_options():
    # Removing an input is a structural change. UPDATED 2026-07-28: it used to
    # fall back to regenerating the document; it is now a surgical remove, so
    # keeping idnumber/defaultgrade is no longer "the fallback did its job" but
    # "nothing outside the removed element was touched at all".
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.inputs = [i for i in fields.inputs if i.name != "ans2"]
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")
    model = parse_question_xml(result)
    assert [i.name for i in model.inputs] == ["ans1"]      # the structural change landed
    assert model.option("idnumber") == "TS.AL.U4.12"        # ...and options survived it
    assert model.option("defaultgrade") == "5"
    assert "<input>\n      <name>ans2</name>" not in result  # the block is really gone
    assert _prt_blocks(original) == _prt_blocks(result)      # ...and the PRTs never moved


def test_editing_a_qtest_preserves_other_content():
    original = _example("on-demand", "quadratic_factoring.xml")
    view = render_fields_view(parse_question_xml(original))
    new_view = view.replace("DESCRIPTION: Correct answer", "DESCRIPTION: The correct answer")
    assert new_view != view
    result = apply_fields_to_xml(original, new_view, "q")
    model = parse_question_xml(result)
    assert model.qtests[0].description == "The correct answer"
    assert len(model.qtests) == 2  # the other case still there
    assert "alpha: rand_with_prohib" in model.question_variables.content  # untouched


# --- Structural changes are grafts now, not regenerations (2026-07-28) ----
#
# THE test of this work: the "crack 1" case. find_subspaces_prt_example.xml is a
# real question with rich PRT plumbing the lean spec never carries — prt2 has a
# `<falsescoremode>-</falsescoremode>` on node 1 and a `<truescoremode>+</truescoremode>`
# on node 2. Adding an input used to regenerate the whole document from the lean
# fields, which silently reset exactly those. Now it must not.


def _add_an_input_and_its_prt(original: str) -> str:
    """Add ans3 (+ its own PRT) through the fields interface, the way an agent would."""
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.inputs.append(InputSpec(
        name="ans3", type="algebraic", tans="ta3", answertest="AlgEquiv",
        options={"forbidfloat": "yes"},  # written the way a model writes it, not "1"
    ))
    fields.prt_spec += (
        "\n\nPRT prt_ans3:\nNODE 0:\nSANS: ans3\nTANS: ta3\n"
        "FALSEFEEDBACK: <p>Not the right expression.</p>"
    )
    return apply_fields_to_xml(original, format_author_fields(fields), "q")


def test_adding_an_input_leaves_every_untouched_prt_byte_for_byte_identical():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = _add_an_input_and_its_prt(original)

    # The PRTs nobody touched are IDENTICAL text — not "equivalent", identical.
    before, after = _prt_blocks(original), _prt_blocks(result)
    assert set(before) == {"prt1", "prt2"}
    for name in before:
        assert after[name] == before[name], f"{name} was rewritten by an unrelated edit"
    # Spelled out, because these are the exact fields the old fallback reset:
    assert "<falsescoremode>-</falsescoremode>" in result
    assert "<truescoremode>+</truescoremode>" in result


def test_adding_an_input_preserves_idnumber_and_the_question_level_options():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = _add_an_input_and_its_prt(original)
    model = parse_question_xml(result)
    assert model.option("idnumber") == "TS.AL.U4.12"
    assert model.option("defaultgrade") == "5"
    # Repeated elements survive as repeats, in order — the old assembler's blind spot.
    assert [o.content for o in model.options if o.tag == "deployedseed"] == ["303094308", "836680574"]


def test_the_added_input_and_prt_land_in_the_right_place_and_are_normalised():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = _add_an_input_and_its_prt(original)
    model = parse_question_xml(result)

    # Placement rule: a new input goes after the last existing input, a new PRT
    # after the last existing PRT (so the deployedseeds/qtests don't move).
    assert [i.name for i in model.inputs] == ["ans1", "ans2", "ans3"]
    assert [p.name for p in model.prts] == ["prt1", "prt2", "prt_ans3"]
    assert result.index("<name>prt_ans3</name>") < result.index("<deployedseed>")

    ans3 = next(i for i in model.inputs if i.name == "ans3")
    assert ans3.tans == "ta3"
    # "yes" became STACK's literal "1" — the graft goes through the assembler's
    # own option normalisation, exactly as a from-scratch question would.
    assert ("forbidfloat", "1") in [(o.tag, o.content) for o in ans3.options]
    # ...and the document is still well-formed XML after the graft.
    assert parse_question_xml(result).title == "Find subspaces (prt example)"


def test_adding_a_question_note_that_did_not_exist_lands_after_the_variables():
    # A flat field appearing is the other half of "crack 1": no <questionnote>
    # element to splice into, so it has to be created.
    original = _example("on-demand", "minimal_valid_question.xml")
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    assert not fields.question_note.strip()
    fields.question_note = "seed check {@ta1@}"
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    model = parse_question_xml(result)
    assert model.question_note.content == "seed check {@ta1@}"
    assert model.question_note.format == "moodle_auto_format"  # same as a fresh question's
    # Placement: after <questionvariables>, before the first <input>.
    assert result.index("</questionvariables>") < result.index("<questionnote")
    assert result.index("<questionnote") < result.index("<input>")
    # The PRT wasn't rebuilt on the way.
    assert _prt_blocks(original) == _prt_blocks(result)


def test_removing_an_optional_flat_field_deletes_its_element_and_nothing_else():
    original = _example("on-demand", "quadratic_factoring.xml")
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    assert fields.general_feedback.strip()
    fields.general_feedback = ""
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    model = parse_question_xml(result)
    assert model.general_feedback is None
    assert "<generalfeedback" not in result
    assert model.question_note.content == "\\({@ta@}\\)"  # its neighbour is untouched
    assert _prt_blocks(original) == _prt_blocks(result)
    # No blank line left where the element used to be.
    assert "\n\n" not in result.split("<questionvariables")[0].split("</questiontext>")[1]


def test_adding_and_removing_a_single_input_option():
    original = _example("on-demand", "quadratic_factoring.xml")
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    ans1 = fields.inputs[0]
    assert set(ans1.options) == {"forbidfloat"}
    del ans1.options["forbidfloat"]          # drop the one it has...
    ans1.options["boxsize"] = "20"           # ...and add one it doesn't
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    model = parse_question_xml(result)
    options = {o.tag: o.content for o in model.inputs[0].options}
    assert options == {"boxsize": "20"}
    assert _prt_blocks(original) == _prt_blocks(result)   # PRT untouched
    assert model.question_note.content == "\\({@ta@}\\)"  # and so is everything else


def test_removing_a_prt_leaves_the_other_prts_identical():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    view = render_fields_view(parse_question_xml(original))
    fields = parse_author_fields(view)
    # Keep only prt1's section — dropping prt2, plumbing and all.
    fields.prt_spec = fields.prt_spec.split("PRT prt2:")[0].rstrip()
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    after = _prt_blocks(result)
    assert set(after) == {"prt1"}
    assert after["prt1"] == _prt_blocks(original)["prt1"]
    assert parse_question_xml(result).option("idnumber") == "TS.AL.U4.12"


def test_scattered_qtests_are_replaced_in_place_without_regenerating():
    # The rarest layout: something that isn't a qtest sitting BETWEEN two qtest
    # cases. This used to be refused outright and sent to the regenerate
    # fallback; now the new run takes the first case's place, the intervening
    # element is preserved (it ends up after the run — see set_qtest_blocks),
    # and the PRT survives untouched.
    original = _example("on-demand", "quadratic_factoring.xml").replace(
        "    <qtest>\n      <testcase>2</testcase>",
        "    <deployedseed>12345</deployedseed>\n    <qtest>\n      <testcase>2</testcase>",
    )
    assert "<deployedseed>12345</deployedseed>" in original

    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.qtest_spec = fields.qtest_spec.replace(
        "DESCRIPTION: Correct answer", "DESCRIPTION: The correct answer"
    )
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    model = parse_question_xml(result)
    assert [q.description for q in model.qtests] == [
        "The correct answer", "Wrong answer — sign error on both roots",
    ]
    assert model.option("deployedseed") == "12345"        # the intervening element survived
    assert result.rindex("</qtest>") < result.index("<deployedseed>")  # ...just after the run now
    assert _prt_blocks(original) == _prt_blocks(result)   # ...and no regenerate happened


def test_a_document_the_grafts_refuse_still_goes_through_the_regenerate_fallback():
    # _regenerate_preserving_options() must stay REACHABLE, not just present.
    # A document with two <questionvariables> elements is exactly what it's for:
    # the splice writer refuses to guess which one to edit, so the whole graft
    # gives up and the fallback produces a valid question anyway.
    original = _example("on-demand", "minimal_valid_question.xml").replace(
        "    <questionvariables>\n      <text>ta1:2;</text>\n    </questionvariables>",
        "    <questionvariables>\n      <text>ta1:2;</text>\n    </questionvariables>\n"
        "    <questionvariables>\n      <text>ta1:2;</text>\n    </questionvariables>",
    )
    assert original.count("<questionvariables>") == 2

    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.question_variables = "ta1:3;"
    result = apply_fields_to_xml(original, format_author_fields(fields), "regenerated")

    model = parse_question_xml(result)
    assert model.question_variables.content == "ta1:3;"
    assert result.count("<questionvariables>") == 1  # the regenerate path deduplicated it
    assert [p.name for p in model.prts] == ["prt1"]
    # It keeps the question's own name; the title made from the path is only for a question with none
    # (2026-10-30: this path renamed questions after their file).
    assert model.title == parse_question_xml(original).title != "regenerated"


def test_a_flat_field_filled_into_an_empty_element_keeps_the_graft_and_the_name(monkeypatch):
    """
    The web app's blank form (2026-10-30): its question has an empty <questionvariables>, which the
    fields view doesn't show. Filling it was taken for a field appearing, the insert refused the
    element already there, and the whole edit fell to the regenerate path, which named the question
    after its file: "Triple a number" went into the bank as "Triple number".
    """
    from agents import new_question
    from agents.human_edit import EditableSection, fields_text_from_sections, xml_from_fields_text
    from agents.question_assembler import assemble_xml

    original = assemble_xml(parse_author_fields(new_question._SEED_FIELDS), "Triple a number")
    assert "<questionvariables>" in original
    sections = [EditableSection(label=label, body=body) for label, body in new_question.BLANK_SECTIONS]
    sections = [EditableSection(label=s.label, body="ta1: 3*x;") if s.label == "QUESTIONVARIABLES"
                else EditableSection(label=s.label, body="<p>Triple x.</p>" + s.body) if s.label == "QUESTIONTEXT"
                else s for s in sections]
    # Grafted, not regenerated: the last resort isn't reached at all.
    def no_fallback(*args, **kwargs):
        raise AssertionError("fell back to the regenerate path")
    monkeypatch.setattr("agents.question_fields_bridge._regenerate_preserving_options", no_fallback)
    result = xml_from_fields_text(original, fields_text_from_sections(sections), "algebra/triple_number/triple_number.xml")

    model = parse_question_xml(result)
    assert model.title == "Triple a number"
    assert model.question_variables.content == "ta1: 3*x;"
    assert result.count("<questionvariables>") == 1


def test_an_unapplicable_edit_still_falls_back_to_the_regenerate_path():
    # The last resort must still be reachable: a PRT spec the writer can't parse
    # makes every graft give up, and the fallback then reports the real problem
    # rather than producing a half-edited document.
    original = _example("on-demand", "quadratic_factoring.xml")
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.prt_spec = "PRT prt1:\nNODE 0:\nNOSUCHFIELD: x"
    with pytest.raises(ValueError):
        apply_fields_to_xml(original, format_author_fields(fields), "q")


def test_malformed_fields_text_raises():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError):
        apply_fields_to_xml(original, "this is not fields", "q")


def test_deleting_a_whole_part_by_diff_passes_the_scope_check_and_removes_it_everywhere():
    """
    The DELETE direction end to end, the way Author actually does it
    (2026-09-17): diff edits against the rendered view that drop one part —
    its tags, INPUT, PRT and the QTEST lines naming them — then the scope
    check, then the graft. The other part's PRT must survive byte for byte
    and nothing of the deleted part may remain in the XML.
    """
    from agents.author_scope_check import check_author_scope
    from agents.edit_apply import Edit, apply_edits
    from agents.question_assembler import assemble_xml

    full = "\n".join([
        "QUESTIONTEXT:",
        "<p>Part a: [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>",
        "<p>Part b: [[input:ans2]] [[validation:ans2]] [[feedback:prt_ans2]]</p>",
        "", "QUESTIONVARIABLES:", "ta1: 2;", "ta2: 3;",
        "", "INPUT ans1:", "TYPE: algebraic", "TANS: ta1", "ANSWERTEST: AlgEquiv",
        "", "INPUT ans2:", "TYPE: algebraic", "TANS: ta2", "ANSWERTEST: AlgEquiv",
        "", "PRT prt_ans1:", "NODE 0:", "DESCRIPTION: Is it 2?", "TANS: ta1",
        "", "PRT prt_ans2:", "NODE 0:", "DESCRIPTION: Is it 3?", "TANS: ta2",
        "", "QTEST 1:", "INPUT ans1: ta1", "INPUT ans2: ta2", "EXPECT prt_ans1: T", "EXPECT prt_ans2: T", "",
    ])
    original = assemble_xml(parse_author_fields(full), "q")
    view = render_fields_view(parse_question_xml(original))
    # Cut from the view, not typed out: the assembler adds house defaults
    # (INSERTSTARS since 2026-10-23) that the rendered block then shows.
    input2_section = view[view.index("INPUT ans2:\nTYPE"):view.index("PRT prt_ans1:")]
    prt2_section = view[view.index("PRT prt_ans2:"):view.index("QTEST 1:")]
    edits = [
        Edit("<p>Part b: [[input:ans2]] [[validation:ans2]] [[feedback:prt_ans2]]</p>\n", ""),
        Edit(input2_section, ""),
        Edit(prt2_section, ""),
        Edit("INPUT ans2: ta2\n", ""),
        Edit("EXPECT prt_ans2: NODE0-T\n", ""),
    ]
    applied = apply_edits(view, edits)
    assert applied.succeeded, applied.failures

    assert check_author_scope(parse_author_fields(applied.resulting_text)) == []

    result = apply_fields_to_xml(original, applied.resulting_text, "q")
    assert "ans2" not in result
    assert set(_prt_blocks(result)) == {"prt_ans1"}
    assert _prt_blocks(result)["prt_ans1"] == _prt_blocks(original)["prt_ans1"]


# --- The question's penalty (house rule, Michele 2026-09-25) -------------
#
# A new question carries <penalty>0</penalty> and its wrong-answer qtests
# expect penalty 0. An EDIT never changes an existing question's penalty —
# converting the bank is a separate job — and the qtests it writes keep
# expecting the penalty that question really has: its own <penalty>, or
# STACK's 0.1 when it has none. A wrong default here would turn every
# wrong-answer qtest into a STACK-API mismatch at review.

_ONE_PART_FIELDS = "\n".join([
    "QUESTIONTEXT:", "<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>",
    "", "QUESTIONVARIABLES:", "ta1: 2;",
    "", "INPUT ans1:", "TYPE: algebraic", "TANS: ta1", "ANSWERTEST: AlgEquiv",
    "", "PRT prt_ans1:", "NODE 0:", "TANS: ta1",
    "", "QTEST 1:", "INPUT ans1: ta1", "EXPECT prt_ans1: T",
    "", "QTEST 2:", "INPUT ans1: ta1+1", "EXPECT prt_ans1: F", "",
])

# The three shapes a bank question can have: the pipeline's own (0), an
# explicit 0.1, and no element at all (older questions — STACK charges 0.1).
_PENALTY_CASES = pytest.mark.parametrize("penalty, wrong_answer_penalty", [
    ("0", "0.0000000"), ("0.1", "0.1000000"), (None, "0.1000000"),
], ids=["penalty 0", "penalty 0.1", "no penalty element"])


def _one_part_question(penalty) -> str:
    """A small question as it would sit in a bank with this <penalty> (None: no element)."""
    from agents.question_assembler import assemble_xml
    return assemble_xml(parse_author_fields(_ONE_PART_FIELDS), "q", penalty=penalty)


def _expected_penalties(xml: str) -> list:
    return [expected.penalty for qtest in parse_question_xml(xml).qtests for expected in qtest.expected]


def test_a_new_question_has_no_penalty_and_its_wrong_answer_qtest_expects_none():
    result = apply_fields_to_xml("", _ONE_PART_FIELDS, "q")
    assert result.count("<penalty>") == 1
    assert parse_question_xml(result).option("penalty") == "0"
    assert _expected_penalties(result) == ["0.0000000", "0.0000000"]


@_PENALTY_CASES
def test_a_no_op_round_trip_is_byte_identical_whatever_the_penalty(penalty, wrong_answer_penalty):
    """The fields view shows no PENALTY= where a qtest expects the question's own penalty, and writes back the same bytes."""
    original = _one_part_question(penalty)
    assert _expected_penalties(original) == ["0.0000000", wrong_answer_penalty]
    view = render_fields_view(parse_question_xml(original))
    assert "PENALTY=" not in view
    assert apply_fields_to_xml(original, view, "q") == original


@_PENALTY_CASES
def test_an_edit_keeps_the_questions_penalty_and_a_new_wrong_answer_qtest_expects_it(penalty, wrong_answer_penalty):
    original = _one_part_question(penalty)
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.qtest_spec += "\n\nQTEST 3:\nINPUT ans1: 0\nEXPECT prt_ans1: F"
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    assert parse_question_xml(result).option("penalty") == penalty  # unchanged (None: still no element)
    assert result.count("<penalty>") == (0 if penalty is None else 1)
    assert _expected_penalties(result) == ["0.0000000", wrong_answer_penalty, wrong_answer_penalty]


@pytest.mark.parametrize("penalty", ["0.1", None], ids=["penalty 0.1", "no penalty element"])
def test_the_regenerate_fallback_keeps_the_old_penalty_without_doubling_it(penalty):
    # Same trick as the fallback test above: two <questionvariables> make every
    # graft give up. The rebuilt question must keep the old penalty (or its
    # absence) once — not add the new-question 0, and not carry two elements.
    original = _one_part_question(penalty).replace(
        "<questionvariables>\n<text>ta1: 2;</text>\n</questionvariables>",
        "<questionvariables>\n<text>ta1: 2;</text>\n</questionvariables>\n"
        "<questionvariables>\n<text>ta1: 2;</text>\n</questionvariables>",
    )
    assert original.count("<questionvariables>") == 2
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.question_variables = "ta1: 3;"
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    assert result.count("<questionvariables>") == 1  # the fallback really ran
    assert parse_question_xml(result).option("penalty") == penalty
    assert result.count("<penalty>") == (0 if penalty is None else 1)
    assert _expected_penalties(result) == ["0.0000000", "0.1000000"]


def test_deleting_only_the_prt_is_refused_by_the_scope_check_with_the_tag_named():
    """What a colleague naturally tried first (2026-09-17): drop the PRT section, nothing else. Refused twice over — the input has no PRT, and the tag dangles — before anything is built."""
    from agents.author_scope_check import check_author_scope

    original = _example("on-demand", "find_subspaces_prt_example.xml")
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.prt_spec = fields.prt_spec.split("PRT prt2:")[0].rstrip()
    violations = check_author_scope(fields)
    assert any("[[feedback:prt2]]" in v for v in violations)


# --- an edit's new qtest expects what its node scores (2026-10-02) ----------
# Until then an edit wrote every qtest back with the per-branch default (true
# = 1, false = 0), while the Author is told scores come from the tree. In the
# 2026-10-02 UI run `EXPECT prt_ans2: NODE0-T`, on a branch scoring 0 ("that
# is point B, choose another"), expected 1, so a correct question failed its
# own tests three times over.

_DIAGNOSTIC_FIELDS = "\n".join([
    "QUESTIONTEXT:", "<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>",
    "", "QUESTIONVARIABLES:", "ta1: 2;",
    "", "INPUT ans1:", "TYPE: algebraic", "TANS: ta1",
    "", "PRT prt_ans1:", "NODE 0:", "TANS: 0", "TRUESCORE: 0", "FALSENEXT: 1",
    "NODE 1:", "TANS: ta1", "TRUESCORE: 1", "FALSESCORE: 0",
    "", "QTEST 1:", "INPUT ans1: ta1", "EXPECT prt_ans1: NODE1-T", "",
])


def _diagnostic_question(extra_fields: str = "", penalty=None) -> str:
    from agents.question_assembler import assemble_xml
    return assemble_xml(parse_author_fields(_DIAGNOSTIC_FIELDS + extra_fields), "q", penalty=penalty)


def test_a_new_qtest_in_an_edit_expects_the_score_its_node_gives():
    original = _diagnostic_question()
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.qtest_spec += "\n\nQTEST 2:\nINPUT ans1: 0\nEXPECT prt_ans1: NODE0-T"
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    new_case = parse_question_xml(result).qtests[1].expected[0]
    # The node scores 0; below full marks STACK charges the question's
    # penalty (none stated here, so its 0.1).
    assert (float(new_case.score), float(new_case.penalty)) == (0.0, 0.1)


def test_an_existing_qtest_on_a_zero_scoring_branch_round_trips_without_a_score():
    """Rendered against the same default the write-back uses: no SCORE= shown, the same bytes back."""
    original = _diagnostic_question("\nQTEST 2:\nINPUT ans1: 0\nEXPECT prt_ans1: NODE0-T\n", penalty="0")
    view = render_fields_view(parse_question_xml(original))
    assert "SCORE=" not in view
    assert apply_fields_to_xml(original, view, "q") == original


def test_an_existing_qtest_contradicting_its_node_keeps_its_own_score():
    """A qtest expecting 1 where its node scores 0 (a hand-written one) is shown as SCORE=1 and kept, not 'corrected'."""
    original = _diagnostic_question("\nQTEST 2:\nINPUT ans1: 0\nEXPECT prt_ans1: NODE0-T SCORE=1\n", penalty="0")
    view = render_fields_view(parse_question_xml(original))
    assert "EXPECT prt_ans1: NODE0-T SCORE=1" in view
    assert apply_fields_to_xml(original, view, "q") == original


def test_an_additive_prt_keeps_the_per_branch_default():
    """
    With `+`/`-` score modes the outcome is a sum along the path, not the last
    node's score, so the node can't decide: a new qtest without SCORE= keeps
    the per-branch default, as before.
    """
    original = _diagnostic_question().replace(
        "<truescoremode>=</truescoremode>\n    <truescore>0</truescore>",
        "<truescoremode>+</truescoremode>\n    <truescore>0</truescore>",
    )
    assert "<truescoremode>+</truescoremode>" in original
    fields = parse_author_fields(render_fields_view(parse_question_xml(original)))
    fields.qtest_spec += "\n\nQTEST 2:\nINPUT ans1: 0\nEXPECT prt_ans1: NODE0-T"
    result = apply_fields_to_xml(original, format_author_fields(fields), "q")

    new_case = parse_question_xml(result).qtests[1].expected[0]
    assert (float(new_case.score), float(new_case.penalty)) == (1.0, 0.0)


# === The penalty is a setting either author can change (Michele, 2026-10-09) ===

def test_penalty_defaults_to_0_shows_in_the_fields_and_can_be_set_on_an_edit():
    """
    Live 2026-10-09: asked for penalty 0 on an edit, the Author had no field
    for it and wrote "PENALTY: 0" into the question note. The fields now
    carry the question's penalty; setting it rewrites the qtests to match.
    """
    from agents.author_fields import FIELDS_FORMAT_EXAMPLE
    from agents.question_fields_bridge import apply_fields_to_xml, render_fields_view
    from agents.question_model import parse_question_xml

    # A wrong answer with its EXPECT (the worked example's has none since 2026-10-21).
    fields = FIELDS_FORMAT_EXAMPLE.replace("INPUT ans1: a*x+b", "INPUT ans1: a*x+b\nEXPECT prt_ans1: F")
    new = apply_fields_to_xml("", fields, "T")
    assert "<penalty>0</penalty>" in new
    view = render_fields_view(parse_question_xml(new))
    assert "PENALTY:\n0\n" in view
    assert apply_fields_to_xml(new, view, "T") == new, "an edit that leaves it alone changes nothing"

    edited = apply_fields_to_xml(new, view.replace("PENALTY:\n0\n", "PENALTY:\n0.2\n"), "T")
    assert edited.count("<penalty>") == 1 and "<penalty>0.2</penalty>" in edited
    assert "<expectedpenalty>0.2000000</expectedpenalty>" in edited, "the wrong-answer qtest follows the new penalty"


def test_penalty_is_added_to_a_question_that_had_none():
    from agents.author_fields import FIELDS_FORMAT_EXAMPLE
    from agents.question_fields_bridge import apply_fields_to_xml, render_fields_view
    from agents.question_model import parse_question_xml

    old = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "T").replace("<penalty>0</penalty>", "")
    view = render_fields_view(parse_question_xml(old))
    assert "\nPENALTY:\n" not in view, "no element, nothing shown: the question keeps STACK's default"
    edited = apply_fields_to_xml(old, view.replace("QUESTIONNOTE:", "PENALTY:\n0\n\nQUESTIONNOTE:"), "T")
    assert edited.count("<penalty>0</penalty>") == 1


def test_a_bank_question_with_an_invented_input_element_can_still_be_edited():
    """lines_complanar_or_skew (2026-10-12) holds <validator>; editing it must not fail on the old copy."""
    original = _example("on-demand", "minimal_valid_question.xml")
    broken = re.sub(r"(<input>.*?</tans>)", r"\1\n<validator>validate_pt</validator>", original, count=1, flags=re.S)
    assert "<validator>" in broken
    view = render_fields_view(parse_question_xml(broken))
    fixed_view = re.sub(r"VALIDATOR: validate_pt", "OPTIONS: validator:validate_pt", view)
    result = apply_fields_to_xml(broken, fixed_view, "q")
    assert "<validator>" not in result and "validator:validate_pt" in result


def test_an_edit_keeps_a_numerical_inputs_decimals_allowed():
    """
    2026-10-21: assembling gives an input a numerical test grades
    `forbidfloat` 0; re-applying the very same fields (an edit, a revision
    round) took it away when they left FORBIDFLOAT out, so 8.30 became invalid.
    """
    fields = (
        "QUESTIONTEXT:\n<p>Round \\({@ta@}\\).</p> [[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]\n\n"
        "QUESTIONVARIABLES:\nta: 8.3;\n\n"
        "INPUT ans1:\nTYPE: numerical\nTANS: ta\n\n"
        "PRT prt_ans1:\nNODE 0:\nTEST: NumDecPlaces\nTESTOPTIONS: 2\nTANS: ta\nTRUESCORE: 1\nFALSESCORE: 0\n"
    )
    new = apply_fields_to_xml("", fields, "dp")
    edited = apply_fields_to_xml(new, fields.replace("Round", "Round off"), "dp")
    assert re.findall(r"<forbidfloat>(.*?)</forbidfloat>", new) == ["0"]
    assert re.findall(r"<forbidfloat>(.*?)</forbidfloat>", edited) == ["0"]
