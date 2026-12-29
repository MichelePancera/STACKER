"""
Several questions at once (agents/several_now.py, 2026-12-28): one draft that holds them, one that fails left out, one
left out by hand. On the real throwaway git bank; the AI author, STACK and the students are stand-ins.
"""

from types import SimpleNamespace

import pytest

from agents import guide_work, several_now
from agents.question_bank import list_question_files, questions_changed_on_branch, read_question_file_on_branch
from tests.test_guide_work import _in_the_bank, world  # noqa: F401 - the fixture


@pytest.fixture
def three(world, monkeypatch):  # noqa: F811
    _in_the_bank(world)
    write = guide_work._by_the_author

    def author(request, bank, title, *rest, **named):
        done = write(request, bank, title)
        return SimpleNamespace(**{**vars(done), "succeeded": title not in world.bad})
    world.bad = set()
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    monkeypatch.setattr(several_now, "emit", lambda agent, event, text, **details: world.said.append((event, text, details)))
    world.write = lambda **more: guide_work.execute("write_several", {
        "category": "algebra", "shared": "for first-year students", "user_language": "Italian",
        "questions": [{"name": f"Sum {n}", "request": f"add {n}"} for n in ("one", "two", "three")], **more}, world.bank)
    return world


def _branch(world):  # noqa: F811
    return guide_work._places("algebra/sum_one.xml", "", world.bank)[0].branch_name


def test_the_questions_are_together_in_one_draft_and_the_first_one_ready_opens(three):
    reply = three.write()
    assert reply.startswith("Done: 3 of 3 questions, in one draft"), reply
    held = questions_changed_on_branch(_branch(three), bank_root=three.bank.path)
    assert sorted(held) == ["algebra/sum_one.xml", "algebra/sum_three.xml", "algebra/sum_two.xml"]
    assert "algebra/sum_one.xml" not in list_question_files(three.bank.path), "nothing is in the bank"
    pages = [text for event, text, _ in three.said if event == "page"]
    assert len(pages) == 1, "the screen moves once"
    assert [t for e, t, _ in three.said if e == "bank_changed"][-1].endswith("as a draft (3 of 3).")
    tried = [d["relative_path"] for e, _, d in three.said if e == "students_tried"]
    assert sorted(tried) == sorted(held)


def test_each_author_knows_the_set_and_the_other_questions(three):
    three.write()
    request = next(request for request, _ in three.asked if request.startswith("add two"))
    assert "for first-year students" in request and "Sum one: add one" in request and "Sum two" not in request
    assert "else in Italian" in request


def test_one_that_does_not_pass_is_left_out_and_named(three):
    three.bad = {"Sum two"}
    reply = three.write()
    assert "Done: 2 of 3" in reply and "“Sum two”: NOT written" in reply
    three.bad = {"Sum one", "Sum two", "Sum three"}
    assert three.write().startswith("Error: none could be written")


def test_the_chat_hears_each_authors_work_under_its_questions_name(three, monkeypatch):
    """Regression, 2026-12-29: the work was kept aside, and minutes of it showed as one line."""
    from agents.progress_log import emit
    from agents.session import current_session
    write = guide_work._by_the_author

    def author(request, bank, title, *rest, **named):
        emit("author", "proposing", "writing", console=False)
        return write(request, bank, title, *rest, **named)
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    three.write()
    heard = [r["of_set"] for r in current_session().events.records_from() if r["event"] == "proposing"]
    assert sorted(heard) == ["Sum one", "Sum three", "Sum two"]
    for event in ("guide_working", "guide_worked"):
        assert sorted(d["of_set"] for e, _, d in three.said if e == event and d.get("of_set")) == sorted(heard), "a card each, and its end"


def test_what_cant_be_written_is_said_before_anything_is_paid(three):
    assert three.write(questions=[]).startswith("Error:")
    assert "up to 8" in three.write(questions=[{"name": f"Q{n}", "request": "x"} for n in range(9)])
    assert three.asked == []


def test_a_drafts_question_named_by_its_folder_twice_is_found(three):
    """Regression, 2026-12-29: "simplifying/simplifying.xml" for "simplifying.xml" was refused, and the Guide spent a minute guessing."""
    three.write()
    branch = _branch(three)
    for loose in ("algebra/sum_two/sum_two.xml", "sum_two", "algebra/sum_two.xml"):
        place, = guide_work._places(loose, branch, three.bank)
        assert place.current_xml.strip(), loose


def test_one_of_the_set_is_left_out_and_the_others_stay(three, monkeypatch):
    three.write()
    branch = _branch(three)
    reply = guide_work.execute("discard_draft", {"relative_path": "algebra/sum_two.xml"}, three.bank)
    assert reply.startswith("Done: it is left out"), reply
    assert sorted(questions_changed_on_branch(branch, bank_root=three.bank.path)) == ["algebra/sum_one.xml", "algebra/sum_three.xml"]
    assert read_question_file_on_branch("algebra/sum_one.xml", branch, bank_root=three.bank.path)
    several_now.take_out(branch, "algebra/sum_three.xml", three.bank)
    with pytest.raises(ValueError, match="the only question"):
        several_now.take_out(branch, "algebra/sum_one.xml", three.bank)


def test_the_same_questions_again_with_something_changed_start_from_them(three):
    """Blind test, 2026-12-28: "the same three in French" came back as three other questions."""
    three.write(shared="in French", questions=[{"name": "Somme", "request": "translate it", "like": "nope.xml"}])
    assert three.asked == [], "one that isn't there is said before anything is paid"
    from tests.test_guide_work import QUESTION_XML, RELATIVE_PATH
    seen = []
    write = guide_work._by_the_author
    guide_work._by_the_author = lambda request, bank, title, old_xml="", instruction="", only_that=False, calls=3: (
        seen.append((request, old_xml, only_that)), write(request, bank, title))[1]
    reply = three.write(shared="in French", questions=[{"name": "Somme", "request": "translate it", "like": RELATIVE_PATH}])
    assert "Done: 1 of 1" in reply, reply
    request, old_xml, only_that = seen[0]
    assert only_that and "1+1" in old_xml and request == "translate it\n\nin French"
    assert QUESTION_XML and "1+1" in guide_work._question({"relative_path": RELATIVE_PATH}, three.bank)[0], "the original stays"


def test_the_page_hears_the_order_they_were_asked_in(three):
    three.write()
    last = [d["set"] for e, _, d in three.said if e == "bank_changed"][-1]
    assert last == ["algebra/sum_one.xml", "algebra/sum_two.xml", "algebra/sum_three.xml"]
