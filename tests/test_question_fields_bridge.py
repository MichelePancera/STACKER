"""
Tests for agents/question_fields_bridge.py — rendering the composed fields-view
FROM the XML (step 4a, 2026-07-26). The property that matters: the rendered
view is in the exact format agents already read (parse_author_fields), carries
the de-escaped content of every editable field, and round-trips.
"""

import os
import re

import pytest

from agents.author_fields import parse_author_fields
from agents.question_model import parse_question_xml
from agents.question_fields_bridge import render_fields_view


def _example(*parts) -> str:
    path = os.path.join(os.path.dirname(__file__), "..", "reference", "examples", *parts)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def test_rendered_view_is_parseable_and_carries_the_flat_fields():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    view = render_fields_view(model)
    parsed = parse_author_fields(view)  # the very parser agents use
    assert "Factorise the following expression completely" in parsed.question_text
    assert "alpha: rand_with_prohib" in parsed.question_variables
    assert [i.name for i in parsed.inputs] == ["ans1"]
    assert parsed.inputs[0].type == "algebraic"
    assert parsed.inputs[0].tans == "ta"


def test_rendered_view_carries_input_options():
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    parsed = parse_author_fields(render_fields_view(model))
    ans1 = next(i for i in parsed.inputs if i.name == "ans1")
    assert ans1.options.get("syntaxhint") == "[x, 2*x, 5*x]"
    assert ans1.options.get("forbidfloat") == "1"


def test_rendered_view_includes_the_prt_and_qtest_specs():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    view = render_fields_view(model)
    assert "PRT prt1:" in view
    assert "QTEST 1:" in view
    assert "EXPECT prt1: NODE0-T" in view


def test_answertest_override_is_used_when_supplied():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    view = render_fields_view(model, answertests={"ans1": "NumRelative"})
    parsed = parse_author_fields(view)
    assert parsed.inputs[0].answertest == "NumRelative"


def test_answertest_is_derived_from_the_inputs_own_prt_when_named_by_convention():
    # A question whose PRT follows the prt_<input> convention: the answer test
    # is read back from the PRT node rather than defaulted.
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi [[input:ans1]] [[feedback:prt_ans1]]</text></questiontext>
<questionvariables><text>ta:1;</text></questionvariables>
<input><name>ans1</name><type>numerical</type><tans>ta</tans></input>
<prt><name>prt_ans1</name><node><name>0</name><answertest>NumRelative</answertest>
<sans>ans1</sans><tans>ta</tans><trueanswernote>prt_ans1-1-T</trueanswernote></node></prt>
</question></quiz>"""
    parsed = parse_author_fields(render_fields_view(parse_question_xml(xml)))
    assert parsed.inputs[0].answertest == "NumRelative"


def test_answertest_defaults_to_algequiv_when_nothing_supplies_it():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    # PRT is "prt1", not "prt_ans1", so nothing derives it -> benign placeholder.
    parsed = parse_author_fields(render_fields_view(model))
    assert parsed.inputs[0].answertest == "AlgEquiv"


def test_a_non_representable_prt_makes_the_view_fail_loudly():
    # Feedback that collides with the spec grammar can't round-trip (see the
    # faithfulness guardrail) — rendering a view must refuse rather than emit
    # something that would corrupt on the way back.
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
<prt><name>prt_ans1</name>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>a</tans>
<falseanswernote>prt_ans1-1-F</falseanswernote>
<falsefeedback format="html"><text>TANS: hijack
NODE 0: also this</text></falsefeedback></node></prt>
</question></quiz>"""
    with pytest.raises(ValueError, match="can't be changed here"):
        render_fields_view(parse_question_xml(xml))


def test_a_node_moodle_would_refuse_still_shows_as_editable():
    """
    The answer-test check (issue #24, 2026-10-19) refuses building a node
    without its required options, but an imported question that already has
    one (NumRelative with no options, which STACK grades at 5%) must not
    become uneditable: the view's round-trip asks about the format only.
    """
    from agents.question_views import prt_spec_is_faithful
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi [[input:ans1]] [[feedback:prt_ans1]]</text></questiontext>
<questionvariables><text>ta:1;</text></questionvariables>
<input><name>ans1</name><type>numerical</type><tans>ta</tans></input>
<prt><name>prt_ans1</name><node><name>0</name><answertest>NumRelative</answertest>
<sans>ans1</sans><tans>ta</tans><trueanswernote>prt_ans1-1-T</trueanswernote></node></prt>
</question></quiz>"""
    assert prt_spec_is_faithful(parse_question_xml(xml).prts[0])


def test_a_feedback_tag_put_beside_the_box_takes_the_place_of_the_one_below():
    """Improve failed three times over a tag its author couldn't see, in the specific feedback (tester T58, 2026-12-31)."""
    from agents import moodle_refuses
    from agents.author_fields import FIELDS_FORMAT_EXAMPLE
    from agents.moodle_import_defaults import explicit_specificfeedback, one_tag_each
    from agents.question_fields_bridge import apply_fields_to_xml
    xml = explicit_specificfeedback(apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "Worked example"))
    inline = re.search(r"\[\[feedback:\w+\]\]", re.search(r"<questiontext.*?</questiontext>", xml, re.S).group(0))
    tag = inline.group(0) if inline else re.search(r"\[\[feedback:\w+\]\]", xml).group(0)
    bare = xml.replace(tag, "")
    below = re.sub(r"<specificfeedback[^>]*>.*?</specificfeedback>", lambda _: f'<specificfeedback format="html"><text>{tag}</text></specificfeedback>', bare, flags=re.S)
    assert below.count(tag) == 1
    fields = render_fields_view(parse_question_xml(below))
    box = re.search(r"\[\[validation:\w+\]\]", fields).group(0)
    changed = apply_fields_to_xml(below, fields.replace(box, f"{box} {tag}", 1), "Worked example")
    assert changed.count(tag) == 1 and tag in re.search(r"<questiontext.*?</questiontext>", changed, re.S).group(0)
    assert not [p for p in moodle_refuses.problems(changed) if "feedback:" in p]
    two = "[[lang code='en']][[feedback:prt1]][[/lang]][[lang code='it']][[feedback:prt1]][[/lang]]"
    several = below.replace(tag, two)
    assert one_tag_each(several) == several, "each language has its own"


def test_a_page_never_shows_the_words_meant_for_the_guide():
    from types import SimpleNamespace
    from agents.guide_work import not_written_plainly
    said = not_written_plainly(SimpleNamespace(stopped_reason="", last_feedback="Moodle refuses this question.\n\n[STOPPED EARLY: Author's fields\nretry.]"))
    assert "Moodle refuses this question." in said and "nothing was changed" in said
    assert not any(word in said for word in ("STOPPED", "start_", "Author", "tool", "Offer"))
