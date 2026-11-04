"""
Tests for agents/question_writer.py — the splice writer for flat fields
(step 3a, 2026-07-26). The property that matters most: editing one field
changes ONLY that field's bytes and re-escapes the new content correctly;
everything else (idnumber, the ~20 options, other fields, PRTs) is left
byte-for-byte identical — the guarantee the old lossy assembler couldn't make.
"""

import os
import re

import pytest

from agents.author_fields import InputSpec
from agents.question_model import parse_question_xml
from agents.question_views import render_prt_spec_body
from agents.question_writer import (
    insert_flat_field,
    insert_input,
    insert_input_option,
    insert_prt,
    remove_flat_field,
    remove_input,
    remove_input_option,
    remove_prt,
    set_flat_field,
    set_input_field,
    set_prt_from_spec,
    set_qtest_blocks,
)


def _example(*parts) -> str:
    path = os.path.join(os.path.dirname(__file__), "..", "reference", "examples", *parts)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _outside_element_is_unchanged(original: str, result: str, tag: str):
    """Everything before the opening tag and after the closing tag must be byte-identical."""
    assert original.split(f"<{tag}", 1)[0] == result.split(f"<{tag}", 1)[0]
    assert original.split(f"</{tag}>", 1)[1] == result.split(f"</{tag}>", 1)[1]


def test_editing_a_flat_field_touches_only_that_field():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = set_flat_field(original, "question_text", "<p>Brand new prompt.</p>")

    # The new content is read back...
    model = parse_question_xml(result)
    assert model.question_text.content == "<p>Brand new prompt.</p>"
    # ...and nothing else moved: idnumber, defaultgrade, deployedseed, PRTs.
    assert model.option("idnumber") == "TS.AL.U4.12"
    assert model.option("defaultgrade") == "5"
    assert [p.name for p in model.prts] == ["prt1", "prt2"]
    # Byte-level proof that only the questiontext element region changed.
    _outside_element_is_unchanged(original, result, "questiontext")


def test_content_with_markup_is_cdata_wrapped_but_plain_content_is_not():
    original = _example("on-demand", "quadratic_factoring.xml")
    # Content with a literal < must be CDATA-wrapped so the XML stays valid.
    wrapped = set_flat_field(original, "question_variables", "ok: is(a < b);")
    assert "<![CDATA[ok: is(a < b);]]>" in wrapped
    # Plain content (no <, >, &) stays bare — the project's minimal-XML style.
    plain = set_flat_field(original, "question_variables", "ta: x+1;")
    assert "<text>ta: x+1;</text>" in plain
    assert "CDATA" not in plain.split("</questionvariables>")[0].split("<questionvariables")[1]


def test_reading_back_an_edited_field_gives_the_de_escaped_content():
    original = _example("on-demand", "quadratic_factoring.xml")
    result = set_flat_field(original, "question_variables", "ok: is(a < b & c > d);")
    model = parse_question_xml(result)
    # Round-trips: the special characters come back as themselves, not entities.
    assert model.question_variables.content == "ok: is(a < b & c > d);"


def test_editing_an_input_field_touches_only_that_input():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = set_input_field(original, "ans2", "tans", "new_ta2")
    model = parse_question_xml(result)
    ans2 = next(i for i in model.inputs if i.name == "ans2")
    assert ans2.tans == "new_ta2"
    # ans1 is untouched.
    ans1 = next(i for i in model.inputs if i.name == "ans1")
    assert ans1.tans == "ta1"


def test_unknown_flat_field_name_fails_loudly():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError, match="Unknown flat field"):
        set_flat_field(original, "not_a_field", "x")


def test_editing_an_absent_optional_field_fails_loudly():
    # This question has no <generalfeedback>... actually it does; use one that
    # definitely lacks a field: a minimal question with no questionnote.
    minimal = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
</question></quiz>"""
    with pytest.raises(ValueError, match="no <questionnote>"):
        set_flat_field(minimal, "question_note", "x")


def test_editing_an_absent_input_field_fails_loudly():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError, match="no <boxsize>"):
        set_input_field(original, "ans1", "boxsize", "5")


def test_editing_a_missing_input_fails_loudly():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError, match="No input named 'nope'"):
        set_input_field(original, "nope", "tans", "x")


# --- PRT write-back (3b): splice judgment, preserve plumbing --------------


def _prt(model, name):
    return next(p for p in model.prts if p.name == name)


def test_editing_a_prt_score_preserves_the_score_mode_plumbing():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    prt2 = _prt(parse_question_xml(original), "prt2")
    old_body = render_prt_spec_body(prt2)
    assert "FALSESCORE: 1" in old_body  # node 2's false score
    new_body = old_body.replace("FALSESCORE: 1", "FALSESCORE: 0.5")

    result = set_prt_from_spec(original, "prt2", new_body)
    p2 = _prt(parse_question_xml(result), "prt2")
    # The judgment change landed...
    assert p2.nodes[2].false_branch.score == "0.5"
    # ...but the plumbing the lean spec never carried is untouched.
    assert p2.nodes[2].true_branch.score_mode == "+"
    assert p2.nodes[1].false_branch.score_mode == "-"
    assert "<truescoremode>+</truescoremode>" in result
    # Nothing after the PRTs (deployedseeds, qtests) moved.
    assert original.rsplit("</prt>", 1)[1] == result.rsplit("</prt>", 1)[1]


def test_editing_a_prt_feedback_preserves_plumbing_and_other_nodes():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    prt2 = _prt(parse_question_xml(original), "prt2")
    old_body = render_prt_spec_body(prt2)
    new_body = old_body.replace(
        "La risposta è scorretta anche se confrontata con la parte precedente.",
        "Completely reworded false feedback.",
    )
    result = set_prt_from_spec(original, "prt2", new_body)
    p2 = _prt(parse_question_xml(result), "prt2")
    assert "Completely reworded false feedback." in p2.nodes[1].false_branch.feedback.content
    # The score-mode plumbing on that very node survives the feedback edit.
    assert p2.nodes[1].false_branch.score_mode == "-"


def test_editing_a_prt_with_no_changes_is_the_identity():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    prt2 = _prt(parse_question_xml(original), "prt2")
    result = set_prt_from_spec(original, "prt2", render_prt_spec_body(prt2))
    assert result == original


def test_a_structural_prt_change_falls_back_to_regenerate():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    prt2 = _prt(parse_question_xml(original), "prt2")
    old_body = render_prt_spec_body(prt2)
    # Drop the last node entirely — a change the pure splice can't express —
    # and the route that led to it (a route to a missing node is refused
    # since 2026-09-29: see test_deleting_a_node_but_not_its_route_is_refused).
    new_body = old_body.split("NODE 2:")[0].rstrip().replace("TRUENEXT: 2\n", "")

    result = set_prt_from_spec(original, "prt2", new_body)
    model = parse_question_xml(result)
    p2 = _prt(model, "prt2")
    assert len(p2.nodes) == 2                 # regenerated from the new spec
    assert model.option("idnumber") == "TS.AL.U4.12"  # the rest of the doc is intact


def test_adding_a_node_keeps_every_moodle_setting_of_the_prt():
    """
    Regression (found 2026-09-29, reading the code for the Moodle-style PRT
    editor): adding a node rebuilds the PRT from the spec, and the spec used
    to leave Moodle's settings out — so the rebuild silently turned prt2's
    "+" and "-" score modes into "=", changing how a Moodle-made question
    grades. The spec now carries them, so the rebuild keeps them.
    """
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    before = _prt(parse_question_xml(original), "prt2")
    new_body = render_prt_spec_body(before) + "\nNODE 3:\nTANS: 1\nTRUESCORE: 1\nFALSESCORE: 0"

    after = _prt(parse_question_xml(set_prt_from_spec(original, "prt2", new_body)), "prt2")
    assert len(after.nodes) == 4
    for old, new in zip(before.nodes, after.nodes):
        assert (old.true_branch.score_mode or "=") == (new.true_branch.score_mode or "=")
        assert (old.false_branch.score_mode or "=") == (new.false_branch.score_mode or "=")
        assert old.true_branch.answer_note == new.true_branch.answer_note
        assert old.false_branch.answer_note == new.false_branch.answer_note
    assert after.nodes[2].true_branch.score_mode == "+"


def test_a_rebuild_refuses_to_drop_an_element_nobody_models():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    prt2 = _prt(parse_question_xml(original), "prt2")
    # A made-up future STACK element inside prt2's first node.
    start = original.index("<name>prt2</name>")
    node_at = original.index("<node>", start) + len("<node>")
    with_unknown = original[:node_at] + "<futurefield>x</futurefield>" + original[node_at:]
    new_body = render_prt_spec_body(prt2) + "\nNODE 3:\nTANS: 1\nTRUESCORE: 1\nFALSESCORE: 0"
    with pytest.raises(ValueError, match="futurefield"):
        set_prt_from_spec(with_unknown, "prt2", new_body)


def test_a_malformed_prt_spec_raises():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    with pytest.raises(ValueError):
        set_prt_from_spec(original, "prt2", "this is not a spec")


def test_editing_a_missing_prt_fails_loudly():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    with pytest.raises(ValueError, match="No PRT named 'nope'"):
        set_prt_from_spec(original, "nope", "NODE 0:\nTANS: x")


# --- Structural edits: insert and remove (3c, 2026-07-28) -----------------
#
# These close "crack 1": the writer can now GRAFT an element into the document
# instead of the bridge regenerating the whole thing (which reset PRT plumbing).
# The placement rule under test is the one written into question_writer.py's own
# "Structural edits" notes — relative to the siblings the document actually has.


def _tag_order(xml: str) -> list:
    """The question's direct children, in document order, as a list of tag names."""
    body = xml.split("<question", 1)[1]
    return re.findall(r"^ {4}<(\w+)", body, re.MULTILINE)


def _raw_prt_blocks(xml: str) -> dict:
    """{prt name: its raw XML text} — so a test can compare a PRT byte for byte, plumbing included."""
    blocks = {}
    for match in re.finditer(r"<prt\b[^>]*>.*?</prt>", xml, re.DOTALL):
        name = re.search(r"<name>\s*(.*?)\s*</name>", match.group(0), re.DOTALL).group(1)
        blocks[name] = match.group(0)
    return blocks


def test_inserting_an_input_places_it_after_the_last_existing_input():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = insert_input(original, InputSpec(name="ans3", type="algebraic", tans="ta3", answertest="AlgEquiv"))

    order = _tag_order(result)
    assert order.count("input") == 3
    # Immediately after the last old input, i.e. before the first PRT.
    assert order.index("prt") == order.index("input") + 3
    assert [i.name for i in parse_question_xml(result).inputs] == ["ans1", "ans2", "ans3"]
    # Everything before the new block is byte-identical, PRTs included after it.
    assert original.split("</input>")[0] == result.split("</input>")[0]
    assert original.rsplit("</input>", 1)[1] == result.rsplit("</input>", 1)[1]


def test_inserting_an_input_normalises_the_options_like_the_assembler_does():
    original = _example("on-demand", "quadratic_factoring.xml")
    result = insert_input(original, InputSpec(
        name="ans2", type="numerical", tans="ta2", answertest="NumRelative",
        options={"forbidfloat": "no", "allowedwords": "sqrt"},
    ))
    ans2 = next(i for i in parse_question_xml(result).inputs if i.name == "ans2")
    options = {o.tag: o.content for o in ans2.options}
    assert options["forbidfloat"] == "0"      # "no" -> STACK's literal "0"
    assert options["allowwords"] == "sqrt"    # the key STACK actually recognises
    assert "allowedwords" not in options


def test_inserting_a_duplicate_input_fails_loudly():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError, match="already has an input named 'ans1'"):
        insert_input(original, InputSpec(name="ans1", type="algebraic", tans="ta", answertest="AlgEquiv"))


def test_removing_an_input_leaves_no_blank_line_and_moves_nothing_else():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = remove_input(original, "ans1")
    assert [i.name for i in parse_question_xml(result).inputs] == ["ans2"]
    # The qtest still names ans1 — remove_input() touches ONLY the <input>
    # element, on purpose (see its docstring); the qtest is a separate field.
    assert "ans1" in result
    # The bytes before and after the removed block are untouched...
    assert original.split("    <input>")[0] == result.split("    <input>")[0]
    assert original.rsplit("</input>", 1)[1] == result.rsplit("</input>", 1)[1]
    # ...and no empty line was left where it used to be.
    assert "</questionnote>\n    <input>" in result


def test_removing_a_missing_input_fails_loudly():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError, match="No input named 'nope'"):
        remove_input(original, "nope")


def test_inserting_and_removing_a_single_input_option():
    original = _example("on-demand", "quadratic_factoring.xml")
    added = insert_input_option(original, "ans1", "BOXSIZE", "15")
    ans1 = next(i for i in parse_question_xml(added).inputs if i.name == "ans1")
    options = [o.tag for o in ans1.options]
    assert options == ["forbidfloat", "boxsize"]  # appended last, after the existing ones

    back = remove_input_option(added, "ans1", "boxsize")
    assert back == original  # a round-trip on the option is the identity


def test_inserting_an_option_that_already_exists_fails_loudly():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError, match="already has a <forbidfloat>"):
        insert_input_option(original, "ans1", "forbidfloat", "0")


def test_inserting_a_boolean_option_written_as_a_word_gets_normalised():
    # The trap _normalize_option_value() exists for: STACK rejects "yes" outright.
    original = _example("on-demand", "minimal_valid_question.xml")
    result = insert_input_option(original, "ans1", "forbidfloat", "yes")
    assert "<forbidfloat>1</forbidfloat>" in result


def test_removing_a_missing_option_fails_loudly():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError, match="no <boxsize> element to remove"):
        remove_input_option(original, "ans1", "boxsize")


def test_inserting_a_prt_places_it_after_the_last_prt_and_leaves_the_others_alone():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = insert_prt(original, "prt3", "NODE 0:\nSANS: ans2\nTANS: ta2")

    assert [p.name for p in parse_question_xml(result).prts] == ["prt1", "prt2", "prt3"]
    # prt1 and prt2 are byte-identical, plumbing included — the whole point.
    before = _raw_prt_blocks(original)
    after = _raw_prt_blocks(result)
    assert after["prt1"] == before["prt1"]
    assert after["prt2"] == before["prt2"]
    assert "<truescoremode>+</truescoremode>" in after["prt2"]
    # And the deployedseeds/qtests after the PRTs didn't move.
    assert original.rsplit("</prt>", 1)[1] == result.rsplit("</prt>", 1)[1]


def test_inserting_a_duplicate_prt_fails_loudly():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    with pytest.raises(ValueError, match="already has a PRT named 'prt1'"):
        insert_prt(original, "prt1", "NODE 0:\nTANS: x")


def test_removing_a_prt_keeps_the_rest_byte_identical():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    result = remove_prt(original, "prt1")
    assert [p.name for p in parse_question_xml(result).prts] == ["prt2"]
    assert original.split("    <prt>")[0] == result.split("    <prt>")[0]
    assert original.rsplit("</prt>", 1)[1] == result.rsplit("</prt>", 1)[1]


def test_removing_a_missing_prt_fails_loudly():
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    with pytest.raises(ValueError, match="No PRT named 'nope'"):
        remove_prt(original, "nope")


def test_inserting_a_flat_field_that_was_absent_lands_in_the_conventional_place():
    original = _example("on-demand", "minimal_valid_question.xml")
    result = insert_flat_field(original, "general_feedback", "<p>Because \\(1+1=2\\).</p>")

    model = parse_question_xml(result)
    assert model.general_feedback.content == "<p>Because \\(1+1=2\\).</p>"
    assert model.general_feedback.format == "html"
    # Moodle's own order: generalfeedback right after questiontext.
    assert _tag_order(result)[:4] == ["name", "questiontext", "generalfeedback", "questionvariables"]
    # Markup content is CDATA-wrapped by the same rule the assembler uses.
    assert "<![CDATA[<p>Because \\(1+1=2\\).</p>]]>" in result


def test_inserting_a_flat_field_never_re_indents_its_own_multi_line_content():
    # Whitespace INSIDE <text> is the question's content, not layout. An earlier
    # version of the graft indented every line of the block it inserted, which
    # silently rewrote the second and later lines of a multi-line feedback.
    original = _example("on-demand", "minimal_valid_question.xml")
    content = "<p>First line.</p>\n<pre>  two spaces matter here</pre>\n<p>Third line.</p>"
    result = insert_flat_field(original, "general_feedback", content)

    assert parse_question_xml(result).general_feedback.content == content
    assert "\n<pre>  two spaces matter here</pre>\n" in result  # not pushed right
    assert "\n      <text>" in result                            # ...but the <text> line IS aligned


def test_inserting_a_prt_never_re_indents_its_feedback_variables():
    # Same guarantee one level down: a PRT's feedbackvariables is multi-line Maxima.
    original = _example("on-demand", "minimal_valid_question.xml")
    code = "tol: 0.01;\nhelper: 3;"
    result = insert_prt(original, "prt2", f"FEEDBACKVARIABLES:\n{code}\nNODE 0:\nSANS: ans1\nTANS: ta1")
    prt2 = next(p for p in parse_question_xml(result).prts if p.name == "prt2")
    assert prt2.feedback_variables == code


def test_inserting_a_flat_field_that_already_exists_fails_loudly():
    original = _example("on-demand", "quadratic_factoring.xml")
    with pytest.raises(ValueError, match="already has a <generalfeedback>"):
        insert_flat_field(original, "general_feedback", "x")


def test_a_flat_field_insert_then_remove_is_the_identity():
    original = _example("on-demand", "minimal_valid_question.xml")
    added = insert_flat_field(original, "question_note", "seed {@ta1@}")
    assert "<questionnote" in added
    assert remove_flat_field(added, "question_note") == original


def test_removing_an_absent_flat_field_fails_loudly():
    original = _example("on-demand", "minimal_valid_question.xml")
    with pytest.raises(ValueError, match="no <questionnote> element to remove"):
        remove_flat_field(original, "question_note")


def test_setting_qtests_on_a_question_that_has_none_appends_them_after_the_prt():
    original = _example("on-demand", "minimal_valid_question.xml")
    qtest_xml = (
        "<qtest>\n  <testcase>1</testcase>\n"
        "  <testinput>\n    <name>ans1</name>\n    <value>ta1</value>\n  </testinput>\n"
        "  <expected>\n    <name>prt1</name>\n    <expectedscore>1.0000000</expectedscore>\n"
        "    <expectedpenalty>0.0000000</expectedpenalty>\n"
        "    <expectedanswernote>prt1-1-T</expectedanswernote>\n  </expected>\n</qtest>"
    )
    result = set_qtest_blocks(original, qtest_xml)
    model = parse_question_xml(result)
    assert len(model.qtests) == 1
    assert model.qtests[0].inputs == [("ans1", "ta1")]
    assert _tag_order(result)[-1] == "qtest"          # last child, after the PRT
    assert original.split("<prt>")[0] == result.split("<prt>")[0]


def test_deleting_a_node_but_not_its_route_is_refused():
    """
    Before 2026-09-29 this edit went through and wrote a PRT whose node 0
    routed to a node 2 that no longer existed. Now it is refused, naming the
    route, so neither a person nor the Author can save a broken tree.
    """
    original = _example("on-demand", "find_subspaces_prt_example.xml")
    old_body = render_prt_spec_body(_prt(parse_question_xml(original), "prt2"))
    with pytest.raises(ValueError, match="has no node 2"):
        set_prt_from_spec(original, "prt2", old_body.split("NODE 2:")[0].rstrip())
