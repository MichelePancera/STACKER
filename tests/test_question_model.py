"""
Tests for agents/question_model.py — the XML->model reader that makes the
.xml the single source of truth (see that module's docstring and
PROJECT_LOG.md, 2026-07-26).

The load-bearing property this suite protects is the guardrail: the reader
must NEVER silently drop anything. Every test that asserts idnumber /
defaultgrade / a repeated deployedseed / a PRT score-mode / an unknown
passthrough element survives exists because the OLD assembler dropped exactly
that class of thing on every rebuild.
"""

import os

import pytest

from agents.question_model import parse_question_xml


def _example(*parts) -> str:
    """Load one of the repo's real reference example questions, by path under reference/examples/."""
    path = os.path.join(os.path.dirname(__file__), "..", "reference", "examples", *parts)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# --- Reading against the two real reference questions --------------------


def test_reads_flat_fields_de_escaped_from_a_real_question():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    # The CDATA markers are gone and the real HTML content is exposed directly.
    assert "Factorise the following expression completely" in model.question_text.content
    assert "<![CDATA[" not in model.question_text.content
    assert model.question_text.format == "html"
    assert "alpha: rand_with_prohib" in model.question_variables.content
    assert model.question_note.format == "moodle_auto_format"


def test_carries_question_level_options_that_the_old_assembler_dropped():
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    # idnumber and defaultgrade are exactly the elements the lossy assembler dropped.
    assert model.option("idnumber") == "TS.AL.U4.12"
    assert model.option("defaultgrade") == "5"


def test_repeated_option_elements_are_all_preserved():
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    seeds = [opt.content for opt in model.options if opt.tag == "deployedseed"]
    assert seeds == ["303094308", "836680574"]


def test_reads_inputs_with_their_extra_options_carried_through():
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    assert [i.name for i in model.inputs] == ["ans1", "ans2"]
    ans1 = model.inputs[0]
    assert ans1.type == "matrix"
    assert ans1.tans == "ta1"
    carried = {opt.tag: opt.content for opt in ans1.options}
    assert carried["syntaxhint"] == "[x, 2*x, 5*x]"
    assert carried["forbidfloat"] == "1"
    assert carried["showvalidation"] == "3"


def test_models_a_prt_completely_including_score_mode_and_branches():
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    prt2 = next(p for p in model.prts if p.name == "prt2")
    assert [n.index for n in prt2.nodes] == ["0", "1", "2"]

    node0 = prt2.nodes[0]
    assert node0.answer_test == "AlgEquiv"
    assert node0.sans == "ok"
    assert node0.true_branch.next_node == "2"
    assert node0.false_branch.next_node == "1"

    # The "mod" column (score mode): "-" on node 1's false branch, "+" on
    # node 2's true branch — the field the compact spec never modelled.
    assert prt2.nodes[1].false_branch.score_mode == "-"
    assert prt2.nodes[1].false_branch.score == "0"
    assert prt2.nodes[2].true_branch.score_mode == "+"

    # Multilingual feedback content comes through de-escaped, format intact.
    fb = prt2.nodes[1].false_branch.feedback
    assert fb.format == "html"
    assert "[[lang code='it']]" in fb.content
    assert "incorrect even when compared" in fb.content


def test_reads_prt_level_feedback_variables():
    model = parse_question_xml(_example("on-demand", "find_subspaces_prt_example.xml"))
    prt1 = next(p for p in model.prts if p.name == "prt1")
    assert "prop_test:" in prt1.feedback_variables
    assert prt1.nodes[0].sans == "prop_test"


def test_reads_qtest_cases():
    model = parse_question_xml(_example("on-demand", "quadratic_factoring.xml"))
    assert [q.testcase for q in model.qtests] == ["1", "2"]
    case1 = model.qtests[0]
    assert case1.description == "Correct answer"
    assert case1.inputs == [("ans1", "ta")]
    assert case1.expected[0].prt_name == "prt1"
    assert case1.expected[0].score == "1.0000000"
    assert case1.expected[0].answer_note == "prt1-1-T"


def test_qtest_input_ct_wrapper_is_unwrapped_to_the_bare_recipe():
    """
    The model holds the recipe the author wrote, not the assembler's CT:{#...#}
    construction — so parse/build stay inverse and a round-trip stays faithful.
    A RAW: value is left exactly as-is.
    """
    from agents.question_model import _unwrap_ct_recipe
    assert _unwrap_ct_recipe("CT:{#round(ta1*10^d)/10^d#}") == "round(ta1*10^d)/10^d"
    assert _unwrap_ct_recipe("ta1") == "ta1"
    assert _unwrap_ct_recipe("RAW:1+2") == "RAW:1+2"


# --- The guardrail: unknown elements survive; malformed input fails loud --


def test_an_unrecognized_question_level_element_is_carried_through_verbatim():
    # A tag this reader has never heard of must still appear in .options — the
    # guardrail is "carry the unknown through", not "enumerate every known tag".
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables>
<somefuturestackoption>keep me</somefuturestackoption>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
</question></quiz>"""
    model = parse_question_xml(xml)
    assert model.option("somefuturestackoption") == "keep me"


def test_an_unrecognized_prt_node_field_is_carried_through_verbatim():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
<prt><name>prt1</name>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>a</tans>
<somenewnodefield>held</somenewnodefield></node>
</prt>
</question></quiz>"""
    model = parse_question_xml(xml)
    other = model.prts[0].nodes[0].other
    assert [(o.tag, o.content) for o in other] == [("somenewnodefield", "held")]


def test_entity_escaped_content_is_de_escaped_on_read():
    # Content written with &lt;/&amp; entities (not CDATA) must read back as the
    # real characters, exactly as CDATA content does.
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<quiz><question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>ok: is(a &lt; b &amp; c &gt; d);</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
</question></quiz>"""
    model = parse_question_xml(xml)
    assert model.question_variables.content == "ok: is(a < b & c > d);"


def test_accepts_a_bare_question_element_without_a_quiz_wrapper():
    xml = """<question type="stack">
<name><text>q</text></name>
<questiontext format="html"><text>hi</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables>
<input><name>ans1</name><type>algebraic</type><tans>a</tans></input>
</question>"""
    model = parse_question_xml(xml)
    assert model.title == "q"
    assert model.inputs[0].name == "ans1"


def test_malformed_xml_raises_a_specific_valueerror():
    with pytest.raises(ValueError, match="Not well-formed XML"):
        parse_question_xml("<quiz><question>oops</quizz>")


def test_a_document_with_no_question_element_raises():
    with pytest.raises(ValueError, match="No <question> element"):
        parse_question_xml("<quiz></quiz>")


def test_raw_xml_is_retained_exactly_for_the_splice_writer():
    source = _example("on-demand", "quadratic_factoring.xml")
    model = parse_question_xml(source)
    assert model.raw_xml == source
