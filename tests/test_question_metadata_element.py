"""
STACK 4.14 gave a question two new elements, <metadata> (JSON: author, licence, scope) and <prescribedmetadata>.
Our code doesn't read them; an edit in STACKER must not lose them (2026-12-29).
"""

from agents.author_fields import FIELDS_FORMAT_EXAMPLE
from agents.bank_settings import stamp_stack_version
from agents.moodle_import_defaults import make_import_safe
from agents.question_fields_bridge import apply_fields_to_xml
from agents.question_model import parse_question_xml

_METADATA = """    <prescribedmetadata>{&quot;id&quot;:&quot;atlas-1&quot;}</prescribedmetadata>
    <metadata>{&quot;license&quot;:&quot;cc-by&quot;,&quot;language&quot;:[&quot;en&quot;]}</metadata>
"""


def _question() -> str:
    xml = apply_fields_to_xml("", FIELDS_FORMAT_EXAMPLE, "Worked example")
    return xml.replace("<questionvariables>", _METADATA + "<questionvariables>", 1)


def test_an_edit_and_a_save_keep_the_questions_metadata():
    before = _question()
    assert before.count("<metadata>") == 1
    edited = apply_fields_to_xml(before, FIELDS_FORMAT_EXAMPLE.replace("TRUESCORE: 1", "TRUESCORE: 0.9", 1), "Worked example")
    saved = stamp_stack_version(make_import_safe(edited), "2026111800")
    assert edited != before
    for line in _METADATA.strip().splitlines():
        assert saved.count(line.strip()) == 1, line


def test_a_question_with_metadata_still_reads():
    assert parse_question_xml(_question()).inputs
