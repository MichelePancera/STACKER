"""
Each question shows whether it is reviewed (issue #28): agents/question_review.py's fingerprint and
status, and the bank's marks (agents/question_bank.py: commit_review_mark, commit_review_marks_on_branch,
read_all_review_marks) on a real throwaway bank.
"""

from agents.question_bank import (
    commit_review_mark, commit_review_marks_on_branch, fetch_bank, read_all_review_marks, start_editing_session,
)
from agents.question_review import fingerprint, mark_path, new_mark, read_mark, status
from tests.conftest import _git, write_question

_Q = ("<quiz><question type=\"stack\"><name><text>Roots</text></name>"
      "<questiontext format=\"html\"><text><![CDATA[<p>Solve x^2=4.</p>]]></text></questiontext>"
      "<idnumber>R.1</idnumber><tags><tag><text>algebra</text></tag></tags>"
      "<input><name>ans1</name><tans>[-2,2]</tans></input></question></quiz>")


# --- the fingerprint ---------------------------------------------------------------------------------------


def test_layout_alone_does_not_change_the_fingerprint():
    # A Moodle export round trip: indentation, attribute order, CDATA written as escaped text, siblings reordered.
    reformatted = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<quiz>\n  <question type=\"stack\">\n"
                   "    <input>\n      <tans>[-2,2]</tans>\n      <name>ans1</name>\n    </input>\n"
                   "    <questiontext format=\"html\">\n      <text>&lt;p&gt;Solve x^2=4.&lt;/p&gt;</text>\n    </questiontext>\n"
                   "    <name>\n      <text>Roots</text>\n    </name>\n  </question>\n</quiz>\n")
    assert fingerprint(reformatted) == fingerprint(_Q)


def test_tags_and_idnumber_do_not_count_but_anything_a_student_sees_does():
    assert fingerprint(_Q.replace("R.1", "R.2").replace("algebra", "roots")) == fingerprint(_Q)
    assert fingerprint(_Q.replace("x^2=4", "x^2=9")) != fingerprint(_Q)
    assert fingerprint(_Q.replace("[-2,2]", "[2,-2]")) != fingerprint(_Q)


def test_the_order_of_same_named_siblings_counts():
    # The independent review of 2026-11-11: sorting every sibling let two swapped hints keep "Reviewed".
    hints = _Q.replace("</question>", "<hint><text>Factor first.</text></hint><hint><text>Use the formula.</text></hint></question>")
    swapped = _Q.replace("</question>", "<hint><text>Use the formula.</text></hint><hint><text>Factor first.</text></hint></question>")
    assert fingerprint(hints) != fingerprint(swapped)


def test_no_question_no_fingerprint():
    assert fingerprint("not xml") is None and fingerprint("<quiz/>") is None


# --- the status --------------------------------------------------------------------------------------------


def test_reviewed_changed_and_never():
    mark = new_mark(_Q, ["person", "planner"], when="2026-11-11T10:00:00Z")
    assert mark == {"fingerprint": fingerprint(_Q), "by": ["planner", "person"], "when": "2026-11-11T10:00:00Z"}
    assert status(_Q, mark) == {"state": "reviewed", "by": ["planner", "person"], "when": "2026-11-11T10:00:00Z"}
    assert status(_Q.replace("x^2=4", "x^2=9"), mark)["state"] == "changed"
    assert status(_Q, None) == {"state": "never", "by": [], "when": None}


def test_a_mark_file_that_cannot_be_read_counts_as_none():
    assert read_mark("{not json") is None and read_mark('{"by": []}') is None and read_mark(None) is None
    assert mark_path("algebra/roots/roots.xml") == "reviews/algebra/roots/roots.xml.json"


# --- the marks in the bank ---------------------------------------------------------------------------------


def _merge_into_main(bank, branch):
    _git(["checkout", "main"], cwd=bank)
    _git(["merge", "--no-edit", f"origin/{branch}"], cwd=bank)
    _git(["push", "origin", "main"], cwd=bank)
    fetch_bank(bank_root=bank)


def test_a_mark_goes_on_the_draft_branch_and_into_main_with_it(bank):
    write_question(bank, "algebra/roots/roots.xml", _Q)
    session, _ = start_editing_session("algebra/roots/roots.xml", bank_root=bank)
    assert commit_review_mark(session, "algebra/roots/roots.xml", ["planner", "person"]) is True
    fetch_bank(bank_root=bank)
    assert read_all_review_marks(bank_root=bank) == {}            # on the branch only, until it's merged
    _merge_into_main(bank, session.branch_name)
    marks = read_all_review_marks(bank_root=bank)
    assert list(marks) == ["algebra/roots/roots.xml"]
    assert status(_Q, read_mark(marks["algebra/roots/roots.xml"]))["state"] == "reviewed"


def test_marks_for_a_draft_with_no_session_open(bank):
    # In progress's Add to bank: the marks are committed on the branch from a scratch clone.
    write_question(bank, "a/one.xml", _Q)
    _git(["checkout", "-b", "edit/two"], cwd=bank)
    _git(["push", "origin", "edit/two"], cwd=bank)
    _git(["checkout", "main"], cwd=bank)
    written = commit_review_marks_on_branch("edit/two", {"a/one.xml": _Q, "a/broken.xml": "not xml"}, ["person"],
                                            bank_root=bank)
    assert written == 1                                             # an unreadable question gets no mark
    fetch_bank(bank_root=bank)
    _merge_into_main(bank, "edit/two")
    assert read_mark(read_all_review_marks(bank_root=bank)["a/one.xml"])["by"] == ["person"]


def test_a_bank_with_no_marks_reads_as_none(bank):
    write_question(bank, "a/one.xml", _Q)
    fetch_bank(bank_root=bank)
    assert read_all_review_marks(bank_root=bank) == {}


# --- Mark as reviewed, for a question already in the bank (the follow-up of 2026-11-11) ---------------------


def _bank_named(monkeypatch, bank):
    from agents import app_service
    from agents.question_banks import BankInfo
    monkeypatch.setattr(app_service, "resolve_bank", lambda name: BankInfo(name=name, path=bank))


def test_mark_as_reviewed_puts_the_mark_on_main(bank, monkeypatch):
    from agents.app_service import mark_reviewed
    _bank_named(monkeypatch, bank)
    write_question(bank, "a/one.xml", _Q)
    done = mark_reviewed("B", "a/one.xml", seen_versions=1)
    assert done["state"] == "reviewed" and done["by"] == ["person"]
    fetch_bank(bank_root=bank)
    assert read_mark(read_all_review_marks(bank_root=bank)["a/one.xml"])["fingerprint"] == fingerprint(_Q)


def test_mark_as_reviewed_refuses_a_version_the_person_did_not_see(bank, monkeypatch):
    import pytest
    from agents.app_service import ReviewChanged, mark_reviewed
    _bank_named(monkeypatch, bank)
    write_question(bank, "a/one.xml", _Q)
    write_question(bank, "a/one.xml", _Q.replace("x^2=4", "x^2=9"))   # a second version came meanwhile
    with pytest.raises(ReviewChanged):
        mark_reviewed("B", "a/one.xml", seen_versions=1)
    with pytest.raises(ValueError):
        mark_reviewed("B", "a/missing.xml", seen_versions=1)
    fetch_bank(bank_root=bank)
    assert read_all_review_marks(bank_root=bank) == {}                  # nothing written
