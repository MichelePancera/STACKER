"""The question-wide settings an assistant and a person can change (agents/question_settings.py, issue #85)."""
import pytest

from agents.author_fields import FIELDS_FORMAT_EXAMPLE, parse_author_fields
from agents.human_edit import fields_text_from_xml, sections_from_fields_text, fields_text_from_sections
from agents.question_fields_bridge import apply_fields_to_xml
from agents.question_settings import apply_settings, parse_settings, read_setting


def _question(settings=""):
    text = FIELDS_FORMAT_EXAMPLE + (f"\nSETTINGS:\n{settings}\n" if settings else "")
    return apply_fields_to_xml("", text, "Example")


def test_a_new_question_carries_the_settings_its_author_writes():
    xml = _question("MATRIXPARENS: (\nMULTIPLICATIONSIGN: none\nPRTCORRECT:")
    assert read_setting(xml, "matrixparens") == "(" and "<multiplicationsign>none</multiplicationsign>" in xml
    assert read_setting(xml, "prtcorrect") == "", "Correct answer, well done. is gone"
    assert "SETTINGS:\nMULTIPLICATIONSIGN: none\nMATRIXPARENS: (" in fields_text_from_xml(xml)


def test_an_ordinary_question_shows_no_settings_and_keeps_every_byte():
    xml = _question()
    assert "SETTINGS" not in fields_text_from_xml(xml)
    assert apply_fields_to_xml(xml, fields_text_from_xml(xml), "Example") == xml


def test_a_setting_left_out_of_a_rewrite_stays_and_the_default_is_written_to_go_back():
    xml = _question("MATRIXPARENS: (")
    without = fields_text_from_xml(xml).replace("SETTINGS:\nMATRIXPARENS: (", "")
    assert read_setting(apply_fields_to_xml(xml, without, "Example"), "matrixparens") == "("
    back = apply_fields_to_xml(xml, without + "\nSETTINGS:\nMATRIXPARENS: [\n", "Example")
    assert read_setting(back, "matrixparens") == "[" and "SETTINGS" not in fields_text_from_xml(back)


def test_the_name_is_the_questions_not_an_answer_boxs():
    xml = apply_settings(_question(), "NAME: Area & perimeter")
    assert xml.count("<text>Area &amp; perimeter</text>") == 1
    assert read_setting(xml, "name") == "Area & perimeter" and "<name>ans1</name>" in xml


def test_a_feedback_text_may_run_over_lines_and_go():
    xml = apply_settings(_question(), "PRTINCORRECT: <p>Not yet.</p>\n<p>Try again.</p>\nNAME: A")
    assert read_setting(xml, "prtincorrect") == "<p>Not yet.</p>\n<p>Try again.</p>"
    assert read_setting(apply_settings(xml, "PRTINCORRECT:"), "prtincorrect") == ""


@pytest.mark.parametrize("wrong, says", [("MATRIXPARENS: round", "can be"), ("COLOUR: red", "not a setting"),
                                         ("NAME:", "needs a NAME"), ("DEFAULTGRADE: two", "a number"),
                                         ("SQRTSIGN: 1\nSQRTSIGN: 0", "twice")])
def test_what_stack_would_refuse_is_said_before(wrong, says):
    with pytest.raises(ValueError, match=says):
        parse_settings(wrong)
    with pytest.raises(ValueError, match=says):
        parse_author_fields(FIELDS_FORMAT_EXAMPLE + f"\nSETTINGS:\n{wrong}\n")


def test_the_editors_boxes_hold_it_as_a_section():
    text = fields_text_from_xml(_question("MATRIXPARENS: none"))
    sections = sections_from_fields_text(text)
    assert [s.body for s in sections if s.label == "SETTINGS"] == ["MATRIXPARENS: none"]
    assert "MATRIXPARENS: none" in fields_text_from_sections(sections)
