"""tools/split_moodle_export.py: a Moodle export split into a bank in gitsync's shape."""

import tools.split_moodle_export as splitter

EXPORT = """<?xml version="1.0" encoding="UTF-8"?>
<quiz>
  <question type="category">
    <category>
      <text>$course$/top/STACK for Basic Maths/A teacher's questions</text>
    </category>
  </question>
  <question type="stack">
    <name>
      <text>Add fractions (1)</text>
    </name>
    <questiontext format="html"><text>[[input:ans1]] [[validation:ans1]]</text></questiontext>
  </question>
  <question type="stack">
    <name>
      <text>Add fractions (1)</text>
    </name>
    <questiontext format="html"><text>[[input:ans1]] [[validation:ans1]]</text></questiontext>
  </question>
  <question type="multichoice">
    <name>
      <text>Pick one</text>
    </name>
  </question>
</quiz>
"""


def test_an_export_becomes_a_category_folder_with_one_file_a_question():
    files = dict(splitter.split(EXPORT))
    assert list(files) == [
        "top/STACK-for-Basic-Maths/A-teacher-s-questions/gitsync_category.xml",
        "top/STACK-for-Basic-Maths/A-teacher-s-questions/Add-fractions-1.xml",
        "top/STACK-for-Basic-Maths/A-teacher-s-questions/Add-fractions-1-2.xml",   # same name: -2, in the export's order
        "top/STACK-for-Basic-Maths/A-teacher-s-questions/Pick-one.xml"]
    marker = files["top/STACK-for-Basic-Maths/A-teacher-s-questions/gitsync_category.xml"]
    assert "<text>top/STACK for Basic Maths/A teacher's questions</text>" in marker, "the path as gitsync writes it"


def test_a_stack_question_is_written_import_safe_and_another_type_as_it_is():
    files = dict(splitter.split(EXPORT))
    stack = files["top/STACK-for-Basic-Maths/A-teacher-s-questions/Add-fractions-1.xml"]
    assert stack.startswith('<?xml version="1.0" encoding="UTF-8"?>\n<quiz>') and "<specificfeedback" in stack, \
        "Moodle's importer fills an omitted element with its own default: the bank holds it written out"
    other = files["top/STACK-for-Basic-Maths/A-teacher-s-questions/Pick-one.xml"]
    assert "<specificfeedback" not in other


def test_writing_counts_each_type(tmp_path):
    counts = splitter.write(splitter.split(EXPORT), str(tmp_path))
    assert counts == {"stack": 2, "category": 1, "multichoice": 1}
    assert (tmp_path / "top" / "STACK-for-Basic-Maths" / "A-teacher-s-questions" / "Pick-one.xml").is_file()


def test_a_category_left_out_takes_its_subcategories_and_questions_with_it():
    # Michele (2026-11-27): a category named after a person stays out of the repo, open or not.
    export = EXPORT.replace("</quiz>", """  <question type="category">
    <category><text>$course$/top/STACK for Basic Maths/A teacher's questions/Week 2</text></category>
  </question>
  <question type="stack"><name><text>Kept out too</text></name></question>
  <question type="category">
    <category><text>$course$/top/STACK for Basic Maths/Algebra</text></category>
  </question>
  <question type="stack"><name><text>Kept</text></name></question>
</quiz>""")
    paths = [p for p, _ in splitter.split(export, leave_out=["STACK for Basic Maths/A teacher's questions"])]
    assert paths == ["top/STACK-for-Basic-Maths/Algebra/gitsync_category.xml", "top/STACK-for-Basic-Maths/Algebra/Kept.xml"]
