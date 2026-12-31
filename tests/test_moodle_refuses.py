"""What Moodle's own form and tables refuse in a question that STACK's engine takes (agents/moodle_refuses.py)."""

import pytest

from agents import moodle_refuses
from agents.check_lists import answers_tried


def _node(name="0", *, sans="ans1", tans="ta1", score="1", after="-1", yes="prt1-1-T", no="prt1-1-F", more=""):
    return (f"<node><name>{name}</name><description></description><answertest>AlgEquiv</answertest><sans>{sans}</sans><tans>{tans}</tans>"
            f"<truescore>{score}</truescore><truepenalty></truepenalty><truenextnode>{after}</truenextnode><trueanswernote>{yes}</trueanswernote>"
            f"<falsescore>0</falsescore><falsepenalty></falsepenalty><falsenextnode>-1</falsenextnode><falseanswernote>{no}</falseanswernote>{more}</node>")


def _question(*, nodes=None, text="<p>x?</p>[[input:ans1]] [[validation:ans1]]", variables="ta1: x;", box="ans1", name="A question", tests="", more="", extra=""):
    return (f"<quiz><question type=\"stack\"><name><text>{name}</text></name><questiontext><text><![CDATA[{text}]]></text></questiontext>"
            f"<questionvariables><text><![CDATA[{variables}]]></text></questionvariables><specificfeedback><text>[[feedback:prt1]]</text></specificfeedback>"
            f"<penalty>0</penalty><input><name>{box}</name><type>algebraic</type><tans>ta1</tans>{more}</input>"
            f"<prt><name>prt1</name><value>1</value>{nodes or _node()}</prt>{extra}{tests}</question></quiz>")


def _test(value):
    return f"<qtest><testcase>7</testcase><testinput><name>ans1</name><value>{value}</value></testinput></qtest>"


def test_a_good_question_and_a_broken_file_have_nothing_said():
    assert moodle_refuses.problems(_question()) == []
    assert moodle_refuses.problems("<quiz><question") == []


@pytest.mark.parametrize("question, said", [
    (dict(nodes=_node(after="1") + _node("1", after="0", yes="b", no="c")), "go round in a circle"),
    (dict(nodes=_node() + _node("1", yes="b", no="c")), "nothing leads to node 1"),
    (dict(nodes=_node(after="4")), "node 4, which isn't there"),
    (dict(nodes=_node(score="2")), "the score when true is 2"),
    (dict(nodes=_node(tans="")), "(TANS) is empty"),
    (dict(nodes=_node(sans="ans1;")), "ends with a semicolon"),
    (dict(nodes=_node(tans="x+" * 130 + "x")), "longer than 255"),
    (dict(nodes=_node(yes="same", no="same")), "Each needs its own"),
    (dict(nodes=_node(yes="a|b")), "has a | ; or : in it"),
    (dict(nodes=_node("123456789")), "the node's name is longer than 8"),
    (dict(text="<p>x?</p>[[input:ans1]]"), "[[validation:ans1]] is missing"),
    (dict(text="<p>x?</p>[[input:ans1]] [[validation:ans1]] [[validation:ans1]]"), "2 times in the question text"),
    (dict(nodes=_node(), more="", extra="<prt><name>prt2</name><value>1</value>" + _node(yes="b", no="c") + "</prt>"), "No text has [[feedback:prt2]]"),
    (dict(box="my_ans_", text="[[input:my_ans_]] [[validation:my_ans_]]"), "letters first"),
    (dict(more=f"<forbidwords>{'word,' * 60}</forbidwords>"), "the forbidden words is longer than 255"),
    (dict(name="n" * 256), "question's name is longer than 255"),
    (dict(tests=_test("x+" * 135)), "Question test 7: what the test types is longer than 255 characters (270)"),
])
def test_what_moodle_refuses_is_said(question, said):
    assert any(said in one for one in moodle_refuses.problems(_question(**question))), moodle_refuses.problems(_question(**question))


def test_a_graphs_description_made_with_castext_is_said_wherever_the_graph_is_drawn():
    made = 'altt: castext("A line through {@a@}"); '
    drawn = _question(variables=made + "g: plot(x, [x,-1,1], [alt, altt]);")
    assert any("[alt, altt]" in one for one in moodle_refuses.problems(drawn))
    in_the_text = "{@plot(x, [x,-1,1], [alt, altt])@}[[input:ans1]] [[validation:ans1]]"   # 4.13 shows it, 4.15 doesn't
    assert any("[alt, altt]" in one for one in moodle_refuses.problems(_question(variables=made, text=in_the_text)))
    assert moodle_refuses.problems(_question(variables='altt: sconcat("A line through ", a);', text=in_the_text)) == []


def test_the_forms_the_build_tries_fit_what_moodle_keeps():
    """One of ours was 270 characters: two questions in sixty couldn't be imported (2026-12-30)."""
    from agents.qtest_observation import LONGEST_TYPED
    for label, maxima in answers_tried():
        assert len("CT:{#" + maxima.replace("{tans}", "ta1") + "#}") <= LONGEST_TYPED, label


def test_a_circle_is_named_node_by_node():
    said = moodle_refuses.problems(_question(nodes=_node(after="1") + _node("1", after="0", yes="b", no="c")))
    assert any("node 0 → node 1 → node 0" in line for line in said)
