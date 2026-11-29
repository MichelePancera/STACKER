"""
A bank's own settings (agents/bank_settings.py): the STACK version of the
Moodle its questions go to, stamped on each question, and where each part's
feedback shows. Pure string work on small questions, and the save on the real
throwaway git bank (as tests/test_bank_overview.py does for the description).
"""

import json
import os

import pytest

from agents import bank_settings, question_bank
from tests.conftest import _git


def _question(questiontext: str, specific: str = "<text></text>", extra: str = "") -> str:
    """A small STACK question as Moodle exports it: idnumber-less unless `extra` adds one."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<quiz>\n'
        '  <question type="stack">\n'
        '    <name>\n      <text>Q</text>\n    </name>\n'
        f'    <questiontext format="html">\n      <text>{questiontext}</text>\n    </questiontext>\n'
        f'{extra}'
        '    <questionvariables>\n      <text>a:2;</text>\n    </questionvariables>\n'
        f'    <specificfeedback format="html">\n      {specific}\n    </specificfeedback>\n'
        '  </question>\n</quiz>\n'
    )


TWO_PARTS = "<![CDATA[<p>Part a: [[input:ans1]] [[validation:ans1]]</p><p>[[feedback:prt1]]</p>" \
            "<p>Part b: [[input:ans2]] [[validation:ans2]] [[feedback:prt2]]</p>]]>"


# --- clean() --------------------------------------------------------------------------------------


def test_clean_keeps_good_values_and_puts_bad_ones_back_to_their_default():
    assert bank_settings.clean({"stack_version": "2026010500", "feedback_placement": "end", "colour": "red"}) == \
        {"stack_version": "2026010500", "feedback_placement": "end", "sharing": "ask"}
    assert bank_settings.clean({"stack_version": " 2026010500 "})["stack_version"] == "2026010500"
    for bad in ("4.11.1", "202601050", "20260105000", "abc", None, 2026010500.5):
        assert bank_settings.clean({"stack_version": bad})["stack_version"] == ""
    assert bank_settings.clean({"feedback_placement": "middle"})["feedback_placement"] == "inline"
    assert bank_settings.clean(None) == bank_settings.DEFAULTS
    assert bank_settings.clean(["not", "a", "dict"]) == bank_settings.DEFAULTS


def test_every_listed_release_has_a_ten_digit_number_in_order():
    numbers = [n for _, n in bank_settings.STACK_RELEASES]
    assert all(len(n) == 10 and n.isdigit() for n in numbers)
    assert numbers == sorted(numbers)
    assert bank_settings.release_name("2026010500") == "4.11.1"
    assert bank_settings.release_name("1999010100") == ""


# --- the STACK version stamp ---------------------------------------------------------------------


def test_a_question_without_a_stamp_gets_one_before_its_question_variables():
    xml = bank_settings.stamp_stack_version(_question("<p>Hi</p>"), "2026010500")
    assert "    <stackversion>\n      <text>2026010500</text>\n    </stackversion>\n    <questionvariables>" in xml
    assert bank_settings.stamped_version(xml) == "2026010500"


def test_the_stamp_goes_after_the_idnumber_where_moodle_puts_it():
    xml = _question("<p>Hi</p>", extra="    <idnumber>q-1</idnumber>\n")
    stamped = bank_settings.stamp_stack_version(xml, "2026062900")
    assert "    <idnumber>q-1</idnumber>\n    <stackversion>\n      <text>2026062900</text>\n    </stackversion>\n" in stamped
    assert stamped.count("<stackversion>") == 1


def test_an_existing_stamp_is_replaced_in_place_and_not_repeated():
    xml = _question("<p>Hi</p>", extra="    <stackversion>\n      <text>2025073100</text>\n    </stackversion>\n")
    stamped = bank_settings.stamp_stack_version(xml, "2026101500")
    assert stamped == xml.replace("2025073100", "2026101500")
    assert bank_settings.stamp_stack_version(stamped, "2026101500") == stamped
    # A malformed one is rewritten whole.
    broken = _question("<p>Hi</p>", extra="    <stackversion>oops</stackversion>\n")
    assert "<stackversion><text>2026101500</text></stackversion>" in bank_settings.stamp_stack_version(broken, "2026101500")


def test_a_question_with_no_idnumber_and_no_question_variables_is_still_stamped():
    xml = ('<quiz><question type="stack"><name><text>Q</text></name><questiontext format="html"><text>Q</text>'
           '</questiontext><input><name>ans1</name></input></question></quiz>')
    assert bank_settings.stamped_version(bank_settings.stamp_stack_version(xml, "2026010500")) == "2026010500"


def test_no_version_stamps_nothing():
    xml = _question("<p>Hi</p>")
    assert bank_settings.stamp_stack_version(xml, "") == xml
    assert bank_settings.stamped_version(xml) == ""


def test_every_stack_question_of_a_quiz_is_stamped_and_nothing_else():
    one = _question("<p>A</p>")
    quiz = one.replace("</quiz>", '  <question type="category"><category><text>$course$/top</text></category></question>\n</quiz>')
    quiz = quiz.replace("</quiz>", one.split("<quiz>\n")[1])   # a second STACK question, then </quiz>
    stamped = bank_settings.stamp_stack_version(quiz, "2026010500")
    assert stamped.count("<text>2026010500</text>") == 2
    assert '<question type="category"><category><text>$course$/top</text></category></question>' in stamped


def test_whole_routes_are_checked_from_stack_4_13():
    def stamped(version):
        return bank_settings.stamp_stack_version(_question("<p>Hi</p>"), version)
    assert not bank_settings.checks_full_routes(_question("<p>Hi</p>"))
    assert not bank_settings.checks_full_routes(stamped("2026010500"))   # 4.11.1
    assert not bank_settings.checks_full_routes(stamped("2026042200"))   # 4.12.0
    assert bank_settings.checks_full_routes(stamped("2026062900"))       # 4.13.0
    assert bank_settings.checks_full_routes(stamped("2026111800"))       # 4.15.0


# --- feedback at the end --------------------------------------------------------------------------


def test_feedback_moves_from_the_text_into_an_empty_specific_feedback_in_order():
    moved = bank_settings.move_feedback_to_end(_question(TWO_PARTS))
    text = moved.split("<questiontext")[1].split("</questiontext>")[0]
    assert "[[feedback:" not in text
    assert "<p></p>" not in text, "the paragraph the tag stood in alone goes too"
    assert "[[input:ans2]] [[validation:ans2]]" in text
    assert "<![CDATA[<p>[[feedback:prt1]]</p><p>[[feedback:prt2]]</p>]]>" in moved


def test_feedback_joins_a_cdata_specific_feedback_without_repeating_a_tag_already_there():
    xml = _question(TWO_PARTS, specific="<text><![CDATA[<p>Well done.</p>[[feedback:prt2]]]]></text>")
    moved = bank_settings.move_feedback_to_end(xml)
    assert "<text><![CDATA[<p>Well done.</p>[[feedback:prt2]]<p>[[feedback:prt1]]</p>]]></text>" in moved
    assert moved.count("[[feedback:prt2]]") == 1


def test_feedback_joins_an_escaped_specific_feedback_escaped():
    escaped_text = "&lt;p&gt;Part a: [[input:ans1]] [[validation:ans1]] [[feedback:prt1]]&lt;/p&gt;"
    xml = _question(escaped_text, specific="<text>&lt;p&gt;Done.&lt;/p&gt;</text>")
    moved = bank_settings.move_feedback_to_end(xml)
    assert "<text>&lt;p&gt;Done.&lt;/p&gt;&lt;p&gt;[[feedback:prt1]]&lt;/p&gt;</text>" in moved
    assert "[[feedback:prt1]]" not in moved.split("<questiontext")[1].split("</questiontext>")[0]


@pytest.mark.parametrize("specific", ["self-closing", "missing"])
def test_feedback_is_never_lost_when_there_is_no_specific_feedback_text_to_move_it_to(specific):
    xml = _question(TWO_PARTS, specific="<text/>")
    if specific == "missing":
        xml = xml[:xml.index("    <specificfeedback")] + xml[xml.index("  </question>"):]
    moved = bank_settings.move_feedback_to_end(xml)
    assert "[[feedback:prt1]]" in moved and "[[feedback:prt2]]" in moved


def test_moving_twice_is_moving_once_and_a_question_without_tags_is_untouched():
    once = bank_settings.move_feedback_to_end(_question(TWO_PARTS))
    assert bank_settings.move_feedback_to_end(once) == once
    plain = _question("<p>No parts here.</p>")
    assert bank_settings.move_feedback_to_end(plain) == plain


# --- apply() --------------------------------------------------------------------------------------


def test_apply_stamps_and_moves_as_the_settings_say_and_the_defaults_change_nothing():
    xml = _question(TWO_PARTS)
    assert bank_settings.apply(xml, bank_settings.DEFAULTS) == xml
    assert bank_settings.apply(xml, {}) == xml
    stamped_only = bank_settings.apply(xml, {"stack_version": "2026010500"})
    assert bank_settings.stamped_version(stamped_only) == "2026010500" and "[[feedback:prt1]]</p><p>Part b" in stamped_only
    both = bank_settings.apply(xml, {"stack_version": "2026010500", "feedback_placement": "end"})
    assert bank_settings.stamped_version(both) == "2026010500"
    assert "<![CDATA[<p>[[feedback:prt1]]</p><p>[[feedback:prt2]]</p>]]>" in both
    # A bad value is the default: nothing stamped.
    assert bank_settings.apply(xml, {"stack_version": "4.11.1"}) == xml


# --- the suggestion from the bank's own questions --------------------------------------------------


def test_the_suggestion_is_the_newest_version_the_bank_s_questions_carry(tmp_path):
    folder = tmp_path / "questions"
    folder.mkdir()
    old = bank_settings.stamp_stack_version(_question("<p>A</p>"), "2025073100")
    new = bank_settings.stamp_stack_version(_question("<p>B</p>"), "2026010500")
    for i, xml in enumerate([old, new, new]):
        (folder / f"q{i}.xml").write_text(xml, encoding="utf-8")
    (folder / "notes.txt").write_text("<stackversion><text>2099010100</text></stackversion>", encoding="utf-8")
    assert bank_settings.suggested_stack_version(str(tmp_path)) == {"stack_version": "2026010500", "release": "4.11.1",
                                                                    "questions": 2}


def test_no_stamped_question_means_no_suggestion(tmp_path):
    (tmp_path / "q.xml").write_text(_question("<p>A</p>"), encoding="utf-8")
    assert bank_settings.suggested_stack_version(str(tmp_path)) is None


# --- reading and saving on the bank ---------------------------------------------------------------


def test_a_bank_without_settings_has_the_defaults_and_outside_a_bank_too(bank, tmp_path):
    assert bank_settings.read_settings(bank) == bank_settings.DEFAULTS
    assert bank_settings.settings_for(None) == bank_settings.DEFAULTS
    assert bank_settings.settings_for(str(tmp_path / "nowhere")) == bank_settings.DEFAULTS


def test_saving_writes_one_commit_to_main_and_reads_back(bank):
    wanted = {"stack_version": "2026010500", "feedback_placement": "end", "sharing": "ask"}
    after = bank_settings.save_settings(wanted, bank, opened_as=bank_settings.DEFAULTS)
    assert after == wanted
    assert json.loads(question_bank.read_repo_file(bank_settings.SETTINGS_FILE, bank_root=bank)) == wanted
    assert _git(["log", "origin/main", "-1", "--format=%s"], cwd=bank) == "Set this bank's settings"
    assert bank_settings.settings_for(bank) == wanted


def test_a_save_over_someone_else_s_change_is_refused_and_writes_nothing(bank):
    bank_settings.save_settings({"stack_version": "2026062900"}, bank, opened_as=bank_settings.DEFAULTS)
    commits = _git(["rev-list", "--count", "origin/main"], cwd=bank)
    with pytest.raises(bank_settings.SettingsChanged):
        # Opened before theirs was saved.
        bank_settings.save_settings({"feedback_placement": "end"}, bank, opened_as=bank_settings.DEFAULTS)
    assert bank_settings.read_settings(bank)["stack_version"] == "2026062900"
    assert _git(["rev-list", "--count", "origin/main"], cwd=bank) == commits


def test_the_same_settings_again_make_no_commit(bank):
    same = {"stack_version": "2026010500", "feedback_placement": "inline", "sharing": "ask"}
    bank_settings.save_settings(same, bank, opened_as=bank_settings.DEFAULTS)
    commits = _git(["rev-list", "--count", "origin/main"], cwd=bank)
    assert bank_settings.save_settings(same, bank, opened_as=same) == same
    assert _git(["rev-list", "--count", "origin/main"], cwd=bank) == commits


def test_a_bad_value_is_refused_before_anything_is_read_or_written(bank):
    commits = _git(["rev-list", "--count", "origin/main"], cwd=bank)
    with pytest.raises(ValueError, match="10-digit"):
        bank_settings.save_settings({"stack_version": "4.11.1"}, bank, opened_as=bank_settings.DEFAULTS)
    with pytest.raises(ValueError):
        bank_settings.save_settings({"feedback_placement": "middle"}, bank, opened_as=bank_settings.DEFAULTS)
    assert _git(["rev-list", "--count", "origin/main"], cwd=bank) == commits


def test_a_hand_edited_file_is_read_cleaned(bank):
    question_bank.write_repo_files_bytes(
        {bank_settings.SETTINGS_FILE: b'{"stack_version": "4.11", "feedback_placement": "end", "x": 1}'},
        "By hand", bank_root=bank)
    assert bank_settings.read_settings(bank) == {"stack_version": "", "feedback_placement": "end", "sharing": "ask"}
    question_bank.write_repo_files_bytes({bank_settings.SETTINGS_FILE: b"not json"}, "Broken", bank_root=bank)
    assert bank_settings.read_settings(bank) == bank_settings.DEFAULTS
    assert os.path.isdir(bank)


def test_moving_leaves_the_question_text_s_own_empty_paragraphs_and_adds_after_the_last_cdata():
    """2026-11-24 (the Overview agent's review): only a paragraph the tags alone filled goes with them;
    in a specific feedback written in two CDATA sections, the tags go after everything already there."""
    xml = _question("<p></p><p>Find it.</p><p>[[input:ans1]] [[validation:ans1]]</p><p>[[feedback:prt1]]</p>",
                    specific="<text><![CDATA[<p>a</p>]]><![CDATA[<p>b</p>]]></text>")
    moved = bank_settings.move_feedback_to_end(xml)
    assert "<p></p><p>Find it.</p>" in moved and "[[feedback:prt1]]</p>]]></text>" not in moved.split("specificfeedback")[0]
    assert "<p>b</p><p>[[feedback:prt1]]</p>]]></text>" in moved


def test_saving_settings_offline_is_a_connection_error_not_someone_else_s_change(monkeypatch):
    """2026-11-24 (the same review): a failed fetch read as the defaults, and a save then said "changed"."""
    def no_connection(*args, **kwargs):
        raise RuntimeError("git fetch failed: could not resolve host")
    monkeypatch.setattr(bank_settings.question_bank, "read_repo_file", no_connection)
    monkeypatch.setattr(bank_settings.question_bank, "_resolve_bank_root", lambda root: root)
    with pytest.raises(RuntimeError):
        bank_settings.save_settings({"stack_version": "2026010500"}, "somewhere", opened_as={"stack_version": "2026010500"})
