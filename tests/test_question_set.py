"""agents/question_set.py: a set listed, written side by side in one draft, and changed from one box. The AI and STACK are stand-ins, the bank a real throwaway one."""
import time
from types import SimpleNamespace

import pytest

from agents import guide_work, question_set as s
from agents.question_bank import list_question_files, questions_changed_on_branch
from tests.test_guide_work import _in_the_bank, world  # noqa: F401 - the fixture

LIST = """SAY: Three sums, getting harder.
NAME: Sums
SHARED: whole numbers only
LANGUAGE: Italian
=== ADD
NAME: Sum one
ASKS: add two numbers
=== ADD
NAME: Sum two
ASKS: add three numbers
=== ADD
NAME: Sum three
ASKS: add fractions
"""


@pytest.fixture
def made(world, monkeypatch, tmp_path):  # noqa: F811
    _in_the_bank(world)
    monkeypatch.setenv(s.HOME_ENV, str(tmp_path / "sets"))
    world.answers, world.messages, world.bad = [LIST], [], set()
    monkeypatch.setattr(s, "ask", lambda message: (world.messages.append(message), world.answers.pop(0))[1])

    def written(request, bank, title, old_xml="", only_that=False):
        from tests.test_session_draft import QUESTION_XML
        world.asked.append((request, old_xml))
        n = len(world.asked)
        return SimpleNamespace(succeeded=title not in world.bad, final_xml=(old_xml or QUESTION_XML).replace("1+1", f"1+{n}+1") if not old_xml
                               else old_xml.replace("1+", f"1+{n}+", 1), warnings=[], observations=[], as_shown=[],
                               stopped_reason="exhausted_rounds", last_feedback="ta1 is not defined")
    monkeypatch.setattr(guide_work, "_written", written)
    return world


def _ended(run):
    for _ in range(600):
        if not s.alive(run):
            return s.view(run)
        time.sleep(0.02)
    raise AssertionError("it never ended")


def _begun(made, **more):
    run = s.begin(made.bank, "three sums", "algebra", **more)
    return run, _ended(run)


def _names(shown):
    return [q["name"] for q in shown["questions"] if not q["out"]]


def test_one_sentence_gives_the_list_and_every_question_in_one_draft(made):
    run, shown = _begun(made)
    assert shown["name"] == "Sums" and _names(shown) == ["Sum one", "Sum two", "Sum three"]
    assert [q["state"] for q in shown["questions"]] == ["ready"] * 3, [q["said"] for q in shown["questions"]]
    assert sorted(questions_changed_on_branch(shown["branch"], bank_root=made.bank.path)) == sorted(q["file"] for q in shown["questions"])
    assert not any("sum" in path for path in list_question_files(made.bank.path)), "nothing is in the bank"
    request = next(r for r, _ in made.asked if r.startswith("add three numbers"))
    assert "whole numbers only" in request and "Sum one: add two numbers" in request and "Italian" in request
    assert [q["text"] for q in shown["questions"]] == ["What is 2+2?"] * 3, "read at a glance, as STACK shows it"
    assert shown["talk"][0]["answer"] == "Three sums, getting harder." and s.listing("Bank")[0]["ready"] == 3


def test_deep_and_a_long_list_wait_for_the_teacher(made, monkeypatch):
    run, shown = _begun(made, deep=True)
    assert [q["state"] for q in shown["questions"]] == ["listed"] * 3 and made.asked == []
    s.describe(run, "q1", asks="add two big numbers")
    monkeypatch.setattr("agents.students.run_students", lambda *_a, **_k: ([], [], []))
    s.write(run, made.bank)
    shown = _ended(run)
    assert any(r.startswith("add two big numbers") for r, _ in made.asked) and all(q["tried"] for q in shown["questions"])
    made.answers.append("NAME: Many\n" + "".join(f"=== ADD\nNAME: Q{n}\nASKS: ask {n}\n" for n in range(13)))
    before = len(made.asked)
    _begun(made)
    assert len(made.asked) == before


def test_the_box_changes_one_or_all_and_says_what_it_did(made):
    run, _ = _begun(made)
    made.answers += ["SAY: Smaller now.\n=== CHANGE 2\nuse smaller numbers\n", "SAY: All of them.\n=== CHANGE all\nadd a hint\n"]
    s.say(run, made.bank, "smaller numbers", "q2")
    shown = _ended(run)
    assert "of question 2" in made.messages[-1] and [q["now"] for q in shown["questions"]] == [1, 2, 1]
    assert shown["questions"][1]["versions"][1]["changed"] and shown["talk"][-1]["answer"] == "Smaller now."
    s.say(run, made.bank, "a hint in each")
    assert [q["now"] for q in _ended(run)["questions"]] == [2, 3, 2]
    assert "Teacher: smaller numbers" in made.messages[-1]


def test_add_remove_and_order_keep_the_numbers_the_assistant_saw(made):
    run, _ = _begun(made)
    made.answers.append("SAY: Done.\n=== ORDER 3, 1, 2\n=== REMOVE 1\n=== ADD\nNAME: Sum four\nAFTER: 3\nASKS: add letters\n")
    s.say(run, made.bank, "do it")
    shown = _ended(run)
    assert _names(shown) == ["Sum three", "Sum four", "Sum two"]
    held = questions_changed_on_branch(shown["branch"], bank_root=made.bank.path)
    assert len(held) == 3 and not any("sum_one" in path for path in held)
    s.leave_out(run, made.bank, "q1", False)
    assert any("sum_one" in p for p in questions_changed_on_branch(s.view(run)["branch"], bank_root=made.bank.path)), "back, as it was"


def test_a_change_by_hand_is_a_version_and_any_version_comes_back(made):
    from agents.human_edit import open_session_for_save
    from agents.question_bank import commit_progress
    run, shown = _begun(made)
    q = shown["questions"][0]
    place = guide_work._places(q["file"], shown["branch"], made.bank)[0]
    by_hand = place.current_xml.replace("1+", "1+77+", 1)
    commit_progress(open_session_for_save(place, q["file"], bank_root=made.bank.path), q["file"], by_hand, "by hand")
    assert "+77" in s.question(run, made.bank, "q1")
    assert s.view(run)["questions"][0]["versions"][-1]["what"] == "Changed by hand"
    s.back_to(run, made.bank, "q1", 1)
    assert "+77" not in guide_work._places(q["file"], shown["branch"], made.bank)[0].current_xml
    s.back_to(run, made.bank, "q1", 2)
    assert "+77" in guide_work._places(q["file"], shown["branch"], made.bank)[0].current_xml


def test_one_that_fails_says_why_and_is_tried_again(made):
    made.bad = {"Sum two"}
    run, shown = _begun(made)
    failed = shown["questions"][1]
    assert failed["state"] == "failed" and "ta1 is not defined" in failed["said"] and shown["questions"][2]["state"] == "ready"
    made.bad = set()
    s.write(run, made.bank)
    assert [q["state"] for q in _ended(run)["questions"]] == ["ready"] * 3


def test_a_change_that_fails_leaves_the_question_as_it_was(made):
    run, _ = _begun(made)
    made.bad = {"Sum one"}
    made.answers.append("=== CHANGE 1\nbreak it\n")
    s.say(run, made.bank, "break it", "q1")
    q = _ended(run)["questions"][0]
    assert q["state"] == "ready" and q["now"] == 1 and "as it was" in q["said"]


def test_what_the_students_doubt_is_put_right_once_in_deep(made, monkeypatch):
    from agents.students import StudentFinding
    doubt = StudentFinding("F1", "breaker", "2 was marked wrong.", "It is right.", 1, {"ans1": "2"}, "Mark: 0", "marking")
    monkeypatch.setattr("agents.students.run_students", lambda *_a, **_k: ([doubt], [], []))
    run, _ = _begun(made, deep=True)
    s.write(run, made.bank)
    shown = _ended(run)
    assert [q["now"] for q in shown["questions"]] == [2] * 3
    assert "2 was marked wrong." in made.asked[-1][0] and "They can be wrong" in made.asked[-1][0]


def test_a_no_answer_and_an_empty_reply_are_said_under_the_words(made):
    made.answers = ["I can't make questions on that."]
    run, shown = _begun(made)
    assert shown["talk"][0]["state"] == "failed" and "can't make questions" in shown["talk"][0]["answer"]
    made.answers = [LIST]
    s.say(run, made.bank, "three sums then")
    assert len(_ended(run)["questions"]) == 3, "the box starts it again"
    with pytest.raises(s.SetError, match="Say which"):
        s.begin(made.bank, "  ")


def test_a_set_added_to_the_bank_and_changed_again_gets_a_new_draft(made):
    from agents import bank_requests, question_bank
    run, shown = _begun(made)
    first = shown["branch"]
    question_bank._run(["git", "merge", "--no-edit", first], cwd=made.bank.path)
    question_bank._run(["git", "push", "origin", "main"], cwd=made.bank.path)
    bank_requests.discard_draft(made.bank, first)
    made.answers.append("=== CHANGE 1, 2\nsmaller\n")
    s.say(run, made.bank, "smaller")
    shown = _ended(run)
    assert [q["now"] for q in shown["questions"]] == [2, 2, 1], [q["said"] for q in shown["questions"]]
    assert shown["branch"] != first
    assert len(questions_changed_on_branch(shown["branch"], bank_root=made.bank.path)) == 2, "both in one draft"


def test_a_card_reads_as_text_with_a_blank_for_each_answer():
    from agents.question_set import _read_at_a_glance
    assert _read_at_a_glance(r"Solve \({x^2-x-2}=0\): [[input:ans1]] [[validation:ans1]] [[feedback:prt1]]") == r"Solve \(x^2-x-2=0\): ____"
    assert _read_at_a_glance(r"\(\frac{1}{2}x^{10}\)") == r"\(\frac{1}{2}x^{10}\)"
