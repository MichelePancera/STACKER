"""
Several questions asked of the Guide (agents/several_now.py): a set on its page (agents/question_set.py), what is said of
it in the chat, and one question left out of a draft that holds others. The bank is a real throwaway one.
"""

import pytest

from agents import guide_work, question_set, several_now
from agents.question_bank import questions_changed_on_branch, read_question_file_on_branch
from tests.test_guide_work import _in_the_bank, world  # noqa: F401 - the fixture
from tests.test_question_set import _ended, made  # noqa: F401 - the fixture
from tests.test_session_draft import RELATIVE_PATH


def _asked_for(made, **more):  # noqa: F811
    return guide_work.execute("write_several", {
        "name": "Sums", "category": "algebra", "shared": "for first-year students", "user_language": "Italian",
        "questions": [{"name": f"Sum {n}", "request": f"add {n}"} for n in ("one", "two", "three")], **more}, made.bank)


def _the_set(made):  # noqa: F811
    return question_set.listing("Bank")[0]["run"]


def test_the_chat_opens_the_sets_page_and_what_is_said_next_goes_there(made):  # noqa: F811
    assert _asked_for(made).startswith("The set's page is open, with 3 questions")
    run = _the_set(made)
    assert ("page", {"page": "set", "bank_name": "Bank", "run": run}, {}) in made.said
    shown = _ended(run)
    assert [q["state"] for q in shown["questions"]] == ["ready"] * 3
    request = next(r for r, _ in made.asked if r.startswith("add two"))
    assert "for first-year students" in request and "Sum one: add one" in request and "in Italian" in request
    made.answers[:] = ["SAY: Smaller.\n=== CHANGE 2\nsmaller numbers"]
    assert "Said to the set" in guide_work.execute("change_set", {"words": "make the second one easier"}, made.bank)
    assert [q["now"] for q in _ended(run)["questions"]] == [1, 2, 1]


def test_the_same_questions_again_start_from_them(made):  # noqa: F811
    """Blind test, 2026-12-28: "the same three in French" came back as three other questions."""
    again = [{"name": "Somme", "request": "translate it", "like": "nope.xml"}]
    assert _asked_for(made, questions=again).startswith("Error:") and made.asked == [], "said before anything is paid"
    _asked_for(made, shared="in French", questions=[{**again[0], "like": RELATIVE_PATH}])
    _ended(_the_set(made))
    request, old = made.asked[0]
    assert request == "translate it\n\nin French" and "1+1" in old


def test_what_cant_be_made_is_said_before_anything_is_paid(made):  # noqa: F811
    assert _asked_for(made, questions=[]).startswith("Error:")
    assert "up to 30" in _asked_for(made, questions=[{"name": f"Q{n}", "request": "x"} for n in range(31)])
    assert guide_work.execute("change_set", {"words": "easier"}, made.bank).startswith("Error: there is no set")
    assert made.asked == []


def test_a_drafts_question_named_by_its_folder_twice_is_found_and_one_is_left_out(made):  # noqa: F811
    """Regression, 2026-12-29: "simplifying/simplifying.xml" for "simplifying.xml" was refused, and the Guide spent a minute guessing."""
    _asked_for(made)
    branch = _ended(_the_set(made))["branch"]
    for loose in ("algebra/sum_two/sum_two.xml", "sum_two", "algebra/sum_two.xml"):
        place, = guide_work._places(loose, branch, made.bank)
        assert place.current_xml.strip(), loose
    reply = guide_work.execute("discard_draft", {"relative_path": "algebra/sum_two.xml"}, made.bank)
    assert reply.startswith("Done: it is left out"), reply
    assert sorted(questions_changed_on_branch(branch, bank_root=made.bank.path)) == ["algebra/sum_one.xml", "algebra/sum_three.xml"]
    assert read_question_file_on_branch("algebra/sum_one.xml", branch, bank_root=made.bank.path)
    several_now.take_out(branch, "algebra/sum_three.xml", made.bank)
    with pytest.raises(ValueError, match="the only question"):
        several_now.take_out(branch, "algebra/sum_one.xml", made.bank)


def test_what_is_said_of_an_earlier_set_goes_to_that_one(made):  # noqa: F811
    first = question_set.begin_with(made.bank, "First", [("Sum one", "add")])
    _ended(first)
    _ended(question_set.begin_with(made.bank, "Second", [("Sum two", "add")]))
    made.answers = ["SAY: Fine.\n"]
    guide_work.execute("change_set", {"bank_name": "Bank", "words": "is it hard?", "set": first}, made.bank)
    assert _ended(first)["talk"][-1]["answer"] == "Fine."
    with pytest.raises(ValueError, match="there is no set"):
        several_now.change_set({"words": "x", "set": "nowhere"}, made.bank)


def test_a_set_made_for_an_exam_knows_its_quiz_in_order(made):  # noqa: F811
    """T45, 2026-12-30: "a 5-question exam, use the ones I have" took three messages to be made, once the new ones were in the bank."""
    exam = {"name": "Friday", "questions": ["sum two", RELATIVE_PATH, "Sum one"], "marks": [2, 3], "grade": 10}
    assert _asked_for(made, quiz={**exam, "questions": ["nope.xml"]}).startswith("Error:") and made.asked == [], "before anything is paid"
    assert "Make the quiz: all 4 questions" in _asked_for(made, quiz=exam)
    run = _the_set(made)
    shown = _ended(run)
    files = {q["name"]: q["file"] for q in shown["questions"]}
    assert shown["quiz"]["questions"] == [files["Sum two"], RELATIVE_PATH, files["Sum one"], files["Sum three"]], "the one not named goes last"
    assert (shown["quiz"]["marks"], shown["quiz"]["grade"]) == ([2, 3, 3, 3], 10)
    assert "For the quiz “Friday”" in question_set.described(run, "Bank")
    question_set.leave_out(run, made.bank, shown["questions"][2]["id"], True)
    assert files["Sum three"] not in question_set.view(run)["quiz"]["questions"]
