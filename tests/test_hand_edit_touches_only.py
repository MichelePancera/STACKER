"""
A hand edit changes what the person changed and nothing else (2026-12-29). Found by editing one word in every part of
the 2,599 questions of STACK's own library: pictures vanished from 119 of them, one word in a test rewrote every test,
a note written into an empty <questionnote/> made a second one, and 45 questions couldn't be edited at all.
"""

import re

import pytest

from agents.question_model import parse_question_xml
from agents.human_edit import EditableSection, fields_text_from_sections, sections_from_xml, xml_from_fields_text

QUESTION = """<?xml version="1.0" encoding="UTF-8"?>
<quiz>
<question type="stack">
<name><text>A slope</text></name>
<questiontext format="html"><text><![CDATA[<p>Read the slope.</p><img src="@@PLUGINFILE@@/line.png"> [[input:ans1]] [[validation:ans1]]]]></text>
<file name="line.png" path="/" encoding="base64">iVBORw0KGgo=</file>
</questiontext>
<generalfeedback format="html"><text/></generalfeedback>
<penalty>0.1000000</penalty>
<questionvariables><text>ta1:2;</text></questionvariables>
<specificfeedback format="html"><text>[[feedback:prt1]]</text></specificfeedback>
<questionnote><text/></questionnote>
<matrixparens/>
<input><name>ans1</name><type>algebraic</type><tans>ta1</tans></input>
<prt><name>prt1</name><value>1.0000000</value>
<node><name>0</name><answertest>AlgEquiv</answertest><sans>ans1</sans><tans>ta1</tans>
<truescore>1.0000000</truescore><truenextnode>-1</truenextnode><trueanswernote>prt1-1-T</trueanswernote>
<truefeedback format="html"><text/></truefeedback>
<falsescore>0.0000000</falsescore><falsenextnode>-1</falsenextnode><falseanswernote>prt1-1-F</falseanswernote>
<falsefeedback format="html"><text><![CDATA[<img src="@@PLUGINFILE@@/why.png">]]></text>
<file name="why.png" path="/" encoding="base64">AAAA</file>
</falsefeedback>
</node></prt>
<qtest><testcase>1</testcase><description/>
<testinput><name>ans1</name><value>ev(ta1,simp)</value></testinput>
<expected><name>prt1</name><expectedscore>1.0000000</expectedscore><expectedpenalty/><expectedanswernote>prt1-1-T</expectedanswernote></expected>
</qtest>
<qtest><testcase>4</testcase><description>Half</description>
<testinput><name>ans1</name><value>1/2</value></testinput>
<expected><name>prt1</name><expectedscore>0.0000000</expectedscore><expectedpenalty>0.1000000</expectedpenalty><expectedanswernote>[ prt1-1-F ]</expectedanswernote></expected>
</qtest>
</question>
</quiz>
"""


def edited(label: str, change, xml: str = QUESTION) -> str:
    """The question after the section `label` was changed by hand; `change` takes its text and gives the new one."""
    sections = [EditableSection(label=s.label, body=change(s.body) if s.label == label else s.body)
                for s in sections_from_xml(xml)]
    return xml_from_fields_text(xml, fields_text_from_sections(sections), "a/a.xml")


def only(before: str, after: str, *pairs) -> None:
    """`after` is `before` with each (old, new) put in, and nothing else, blank space apart."""
    for old, new in pairs:
        assert before.count(old) == 1
        before = before.replace(old, new)
    assert re.sub(r"\s+", "", after) == re.sub(r"\s+", "", before)


def test_the_pictures_of_a_text_stay_when_its_words_change():
    after = edited("QUESTIONTEXT", lambda body: body.replace("Read", "Find"))
    only(QUESTION, after, ("Read the slope", "Find the slope"))


def test_text_written_where_there_was_none_fills_the_empty_element():
    only(QUESTION, edited("QUESTIONNOTE", lambda body: "m=2"), ("<questionnote><text/>", "<questionnote><text>m=2</text>"))
    only(QUESTION, edited("GENERALFEEDBACK", lambda body: "Rise over run."),
         ('<generalfeedback format="html"><text/>', '<generalfeedback format="html"><text>Rise over run.</text>'))


def test_the_first_feedback_of_a_branch_leaves_the_tree_and_its_pictures_alone():
    after = edited("PRT prt1", lambda body: body + "\nTRUEFEEDBACK: Well read.")
    assert "<truefeedback" in after and "Well read." in after
    assert '<file name="why.png" path="/" encoding="base64">AAAA</file>' in after
    assert "<trueanswernote>prt1-1-T</trueanswernote>" in after


def test_a_tree_written_again_keeps_the_pictures_of_its_nodes():
    # Quiet is one of Moodle's settings: changing it rebuilds the tree, whose short form has no place for a picture.
    after = edited("PRT prt1", lambda body: body.replace("FALSESCORE", "QUIET: 1\nFALSESCORE", 1) if "QUIET" not in body else body)
    assert "<quiet>1</quiet>" in after
    assert after.count("<file ") == 2 and "why.png" in after


def test_one_tests_words_change_no_other_test_nor_the_rest_of_it():
    after = edited("QTEST 2", lambda body: body.replace("Half", "One half"))
    only(QUESTION, after, ("<description>Half<", "<description>One half<"))
    after = edited("QTEST 1", lambda body: "DESCRIPTION: The slope\n" + body)
    only(QUESTION, after, ("<testcase>1</testcase><description/>", "<testcase>1</testcase><description>The slope</description>"))


def test_a_test_taken_away_or_added_leaves_the_others_and_their_numbers():
    gone = edited("QTEST 1", lambda body: "")
    first = QUESTION[QUESTION.index("<qtest>"):QUESTION.index("</qtest>") + len("</qtest>")]
    only(QUESTION, gone, (first, ""))
    sections = sections_from_xml(QUESTION)
    new = "QTEST 3:\nINPUT ans1: 7\nEXPECT prt1: NODE0-F"
    more = xml_from_fields_text(QUESTION, fields_text_from_sections(sections, new), "a/a.xml")
    assert re.findall(r"<testcase>(\d+)</testcase>", more) == ["1", "4", "3"]
    assert "<value>ev(ta1,simp)</value>" in more and "<value>CT:{#7#}</value>" in more


def test_a_new_penalty_moves_what_the_tests_expect_and_nothing_else_in_them():
    after = edited("PENALTY", lambda body: "0.2")
    assert "<value>ev(ta1,simp)</value>" in after and "<value>1/2</value>" in after
    assert "[ prt1-1-F ]" in after


def test_a_setting_spelled_as_an_empty_element_isnt_added_twice():
    after = edited("QUESTIONVARIABLES", lambda body: body + " /* m */")
    assert len(re.findall("<matrixparens", after)) == 1


def test_two_square_brackets_and_a_greater_than_dont_break_the_file():
    after = edited("QUESTIONVARIABLES", lambda body: "l:[1,2];k:[1];\nta1:if l[k[1]]>0 then 2 else 3;")
    assert parse_question_xml(after).question_variables.content.endswith("ta1:if l[k[1]]>0 then 2 else 3;")


def test_a_question_with_nothing_to_answer_can_be_edited():
    page = """<quiz><question type="stack"><name><text>Read this</text></name>
<questiontext format="html"><text>Welcome.</text></questiontext>
<questionvariables><text>a:1;</text></questionvariables></question></quiz>"""
    only(page, edited("QUESTIONTEXT", lambda body: "Welcome all.", page), ("Welcome.", "Welcome all."))


def test_a_fault_the_tree_already_had_doesnt_block_another_change():
    low = QUESTION.replace("<truescore>1.0000000", "<truescore>0.5000000")
    after = edited("PRT prt1", lambda body: "FEEDBACKVARIABLES:\nz:1;\n" + body, low)
    assert "z:1;" in after
    with pytest.raises(ValueError, match="full marks"):   # one this edit brings is still said
        edited("PRT prt1", lambda body: "FEEDBACKVARIABLES:\nz:1;\n" + body + "\nTRUESCORE: 0.5")


def test_an_invented_element_already_there_doesnt_block_and_a_new_one_is_refused():
    odd = QUESTION.replace("<tans>ta1</tans></input>", "<tans>ta1</tans><validator>f</validator></input>")
    only(odd, edited("QUESTIONTEXT", lambda body: body.replace("Read", "Find"), odd), ("Read the slope", "Find the slope"))
    with pytest.raises(ValueError, match="HIDEANSWER"):
        edited("INPUT ans1", lambda body: body + "\nHIDEANSWER: 1", odd)


def test_a_change_that_would_lose_a_picture_is_refused_in_plain_words():
    twice = QUESTION.replace("<questionvariables><text>ta1:2;</text></questionvariables>",
                             "<questionvariables><text>ta1:2;</text></questionvariables>" * 2)
    with pytest.raises(ValueError, match="without losing 2 pictures"):
        edited("QUESTIONVARIABLES", lambda body: "ta1:3;", twice)
