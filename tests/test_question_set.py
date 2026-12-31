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
    for _ in range(3000):   # a minute: twelve seconds were too few on a busy computer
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


def test_said_of_one_question_only_that_one_changes_whatever_the_assistant_writes(made):
    """One request about question 2 wrote all five again as question 2 (T08, 2026-12-30)."""
    run, _ = _begun(made)
    made.answers += ["SAY: Question 2 is harder.\nSHARED: harder\n=== CHANGE all\nharder numbers\n=== REMOVE 3\n",
                     "SAY: All harder.\n=== CHANGE all\nharder numbers\n", "SAY: 1 as 2.\n=== CHANGE 1, 2\nharder\n"]
    s.say(run, made.bank, "Make the numbers harder. Change nothing else.", "q2")
    shown = _ended(run)
    assert [q["now"] for q in shown["questions"]] == [1, 2, 1] and len(_names(shown)) == 3
    assert "Only question 2 is changed" in shown["talk"][-1]["answer"]
    s.say(run, made.bank, "Harder, in all the questions", "q2")
    assert [q["now"] for q in _ended(run)["questions"]] == [2, 3, 2]
    s.say(run, made.bank, "Harder, as in question 1", "q2")
    assert [q["now"] for q in _ended(run)["questions"]] == [3, 4, 2]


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
    assert failed["state"] == "failed" and "ta1 is not defined" in failed["detail"] and shown["questions"][2]["state"] == "ready"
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
    made.bad = set()
    s.try_again(run, made.bank, "q1")   # one click, the same words
    q = _ended(run)["questions"][0]
    assert q["now"] == 2 and not q["said"] and "break it" in made.asked[-1][0] and not q["again"]
    with pytest.raises(s.SetError):
        s.try_again(run, made.bank, "q1")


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


def test_correcting_a_list_not_written_yet_neither_doubles_it_nor_starts_it(made):
    """T08 on Haiku, 2026-12-29: asked to correct five listed questions, it listed five more, and they were written without a yes."""
    run, _ = _begun(made, deep=True)
    made.answers.append("SAY: Corrected.\n=== ADD\nNAME: Sum one\nASKS: add two even numbers\n=== ADD\nNAME: Sum two\nASKS: add odd ones\n"
                        "=== ADD\nNAME: Mixed numbers\nASKS: add mixed numbers\n")
    s.say(run, made.bank, "even numbers first")
    shown = _ended(run)
    assert _names(shown) == ["Sum one", "Sum two", "Mixed numbers"] and made.asked == []
    assert shown["questions"][0]["asks"] == "add two even numbers"
    made.answers.append("=== CHANGE 3\nNAME: Halves\nASKS: add halves\n=== CHANGE 1\nno zero\n=== ADD\nNAME: Sum four\nASKS: add letters\n")
    s.say(run, made.bank, "halves, and one with letters")
    shown = _ended(run)
    assert _names(shown) == ["Sum one", "Sum two", "Halves", "Sum four"] and [q["state"] for q in shown["questions"]] == ["listed"] * 4
    assert shown["questions"][2]["asks"] == "add halves" and shown["questions"][0]["asks"] == "add two even numbers\nno zero"
    made.answers.append("SAY: They are being written.\n=== WRITE\n")
    s.say(run, made.bank, "ok, go on")
    assert [q["state"] for q in _ended(run)["questions"]] != ["listed"] * 4 and len(made.asked) >= 4


def test_replacing_one_of_the_list_keeps_the_new_one(made):
    run, _ = _begun(made, deep=True)
    made.answers.append("=== REMOVE 1\n=== ADD\nNAME: Sum one\nASKS: something else\n")
    s.say(run, made.bank, "another first question")
    shown = _ended(run)
    assert _names(shown) == ["Sum two", "Sum three", "Sum one"] and shown["questions"][-1]["asks"] == "something else"


def test_a_change_by_hand_shows_when_the_page_opens(made):
    from agents.human_edit import open_session_for_save
    from agents.question_bank import commit_progress
    run, shown = _begun(made)
    q = shown["questions"][1]
    place = guide_work._places(q["file"], shown["branch"], made.bank)[0]
    commit_progress(open_session_for_save(place, q["file"], bank_root=made.bank.path), q["file"], place.current_xml.replace("1+", "1+77+", 1), "by hand")
    assert s.view(run)["questions"][1]["now"] == 1
    s.read_again(run, made.bank)
    now = s.view(run)["questions"]
    assert [q["now"] for q in now] == [1, 2, 1] and now[1]["versions"][1]["from"] == 1


def test_stop_says_it_is_finishing_what_it_writes(made, monkeypatch):
    import threading
    go, usual = threading.Event(), guide_work._written
    monkeypatch.setattr(guide_work, "_written", lambda *a, **k: (go.wait(10), usual(*a, **k))[1])
    run = s.begin_with(made.bank, "Sums", [("Sum one", "add")])
    assert not s.view(run)["stopping"]
    s.stop(run)
    assert s.view(run)["stopping"]
    go.set()
    assert not _ended(run)["stopping"]


def test_the_guide_is_told_the_questions_by_their_numbers(made):
    from agents.app_service import screen_note
    run, _ = _begun(made)
    note = screen_note({"page": "set", "bank_name": "Bank", "run": run})
    assert "2. Sum two (written, algebra/sum_two.xml)" in note and run in note
    assert "Sum two" not in screen_note({"page": "set", "bank_name": "Other", "run": run}), "another bank's set isn't told"
    assert "a set of questions" in screen_note({"page": "set", "bank_name": "Bank", "run": "gone"})


def test_a_question_that_is_not_the_one_asked_for_is_brought_back_once(made):
    """T08 on Haiku, 2026-12-29: asked for a vertex, it wrote where the parabola crosses the axis, and nobody said so."""
    run, _ = _begun(made, deep=True)
    made.answers += ["SAY: It asks for something else.\n=== CHANGE 1\nask for the vertex\n", "SAY: Fine.", "SAY: Fine."]
    s.write(run, made.bank)
    shown = _ended(run)
    assert sorted(q["now"] for q in shown["questions"]) == [1, 1, 2]
    mended = next(request for request, old in made.asked if "ask for the vertex" in request)
    assert "What the teacher had asked for before" in mended and ("add t" in mended or "add fractions" in mended) and "whole numbers only" in mended


def test_before_the_last_change_is_put_back_not_written_again(made):
    run, _ = _begun(made)
    made.answers += ["=== CHANGE 1\nsmaller\n", "SAY: As it was.\n=== BACK 1\n", "=== BACK 2\n"]
    s.say(run, made.bank, "smaller", "q1")
    assert _ended(run)["questions"][0]["now"] == 2
    asked = len(made.asked)
    s.say(run, made.bank, "as it was before", "q1")
    assert _ended(run)["questions"][0]["now"] == 1 and len(made.asked) == asked
    s.say(run, made.bank, "undo in the second")
    assert "no version before" in _ended(run)["talk"][-1]["answer"]


def test_a_change_the_teacher_asked_for_is_tried_twice_before_saying_nothing_changed(made, monkeypatch):
    """"Remove the odd remark about sin": the card said nothing needed changing, and the remark stayed (T07, 2026-12-30)."""
    run, _ = _begun(made)
    real, asked = guide_work._written, []

    def lazy(request, bank, title, old_xml="", only_that=False):
        asked.append(request)
        return real(request, bank, title, old_xml, only_that) if s.STILL_THERE in request else SimpleNamespace(succeeded=True, final_xml=old_xml)
    monkeypatch.setattr(guide_work, "_written", lazy)
    made.answers.append("=== CHANGE 1\ndrop the remark\n")
    s.say(run, made.bank, "drop the remark", "q1")
    q = _ended(run)["questions"][0]
    assert len(asked) == 2 and q["now"] == 2 and not q["calm"]


def test_a_question_said_again_whole_goes_with_the_teachers_words_and_is_what_is_asked_from_then_on(made):
    """The new description alone, next to a question just written, read as nothing to change (T08, 2026-12-30)."""
    run, _ = _begun(made)
    made.answers += ["=== CHANGE 1\nNAME: Sum one\nASKS: add two numbers, the student picks none when there is no sum\n", "=== CHANGE 1\nsmaller\n", "=== BACK 1\n"]
    s.say(run, made.bank, "they choose none, never a blank", "q1")
    q = _ended(run)["questions"][0]
    assert "they choose none, never a blank" in made.asked[-1][0] and q["asks"].startswith("add two numbers, the student picks none")
    s.say(run, made.bank, "smaller numbers", "q1")
    q = _ended(run)["questions"][0]
    assert "the student picks none" in made.asked[-1][0] and "Changed since: smaller" in q["asks"]
    s.say(run, made.bank, "as it was before", "q1")
    q = _ended(run)["questions"][0]
    assert q["now"] == 2 and "Changed since" not in q["asks"], "what is asked goes back with the version"


def test_nothing_to_change_is_no_failure_and_what_is_left_out_is_told(made, monkeypatch):
    run, _ = _begun(made)
    s.leave_out(run, made.bank, "q2", True)
    monkeypatch.setattr(s, "_changed", lambda old, new: "")
    made.answers.append("=== CHANGE 1\nno praise\n")
    s.say(run, made.bank, "no praise anywhere")
    q = _ended(run)["questions"][0]
    assert q["calm"] and "found nothing to change" in q["said"] and q["state"] == "ready"
    assert "LEFT OUT by the teacher, with no number: Sum two" in made.messages[-1] and "(written)" in made.messages[-1]


def test_names_and_shared_rules_are_kept_clean():
    assert s._plain_name(r"Factorise \(x^2 + bx + c\) and x^{3}, x^10") == "Factorise x² + bx + c and x³, x^10"
    assert s._rules_only("No praise. Careful mode: show the plan for each question first and wait for the user's yes before writing. Use y.") == "No praise. Use y."


def test_changes_for_several_questions_in_one_block_go_each_to_its_own():
    """T08, 2026-12-29: 4 and 5 became question 1, and all three ended with "4. NAME: Drag point to vertex"."""
    said = s.read_reply("SAY: Ok.\n=== CHANGE 1, 4, 5\nNAME: Vertex\nASKS: find the vertex\n4. NAME: Drag\nASKS: drag a point\n5. NAME: Fence\nASKS: two parts\n")
    assert [(one[1], "Drag" in one[2]) for one in said["do"]] == [([1], False), ([4], True), ([5], False)]
    assert "4." not in said["do"][0][2]
    assert s.read_reply("=== CHANGE 2, 3\n1. make it shorter\n2. add a hint\n")["do"] == [("change", [2, 3], "1. make it shorter\n2. add a hint")]


def test_labels_said_on_one_line_are_not_left_on_the_card(made):
    run, _ = _begun(made)
    s._change(run, lambda state: state["questions"][0].update(versions=[], now=0, state=s.FAILED))
    made.answers.append("SAY: Again.\n=== CHANGE 1\nWrite it again, as it failed. NAME: Sum of two. ASKS: The student adds two numbers.\n")
    s.say(run, made.bank, "write the first one again", "")
    q = _ended(run)["questions"][0]
    assert (q["name"], q["asks"]) == ("Sum of two", "The student adds two numbers.") and q["versions"]


def test_acts_without_their_signs_are_read_and_one_half_written_is_asked_again(made):
    """T08, 2026-12-29: "REMOVE: 4" and "ADD" stayed in the answer, which said it was done; nothing was."""
    read = s.read_reply("SAY: Replaced.\nREMOVE: 4\nADD")
    assert read["say"] == "Replaced." and read["do"] == [("remove", [4])] and read["lost"]
    assert not s.read_reply("SAY: Add a point.\nCHANGE the sign yourself\n")["do"], "words are not an act"
    run, _ = _begun(made)
    made.answers += ["SAY: Replaced.\nREMOVE: 3\nADD", "SAY: Replaced.\n=== REMOVE 3\n=== ADD\nNAME: Sum four\nASKS: add letters\n"]
    s.say(run, made.bank, "another one for the third", "")
    shown = _ended(run)
    assert _names(shown) == ["Sum one", "Sum two", "Sum four"] and "YOU ANSWERED" in made.messages[-1]


def test_a_change_asked_while_it_failed_to_be_written_writes_it_again_with_it(made):
    run, _ = _begun(made)
    s._change(run, lambda state: state["questions"][0].update(versions=[], now=0, state=s.WRITING, said="The reason."))   # as when it failed with the change in line
    s._queue(run, made.bank, ["q1"], s._setter({"multiplicationsign": "onum"}, "x"))
    q = _ended(run)["questions"][0]
    assert (q["state"], q["said"]) == ("failed", "The reason."), "a setting has nothing to be put on, and the reason stays"
    s._queue(run, made.bank, ["q1"], s._changer("accept none", "accept none"))
    q = _ended(run)["questions"][0]
    assert q["state"] == "ready" and "accept none" in made.asked[-1][0] and "add two numbers" in made.asked[-1][0]


def test_a_setting_said_of_one_question_is_put_on_that_one(made):
    run, _ = _begun(made)
    made.answers.append("SAY: Ok.\n=== CHANGE 2\nSETTINGS: MULTIPLICATIONSIGN: onum\n")
    asked = len(made.asked)
    s.say(run, made.bank, "2: no dot", "q2")
    assert [q["now"] for q in _ended(run)["questions"]] == [1, 2, 1] and len(made.asked) == asked


def test_an_exercise_given_keeps_its_numbers_or_its_card_says_so(made, monkeypatch):
    """T15, 2026-12-29: the sheet said P(-1, 4), the question P(0, 0), and the page "STACK's checks pass"."""
    assert s._lost("P(-1, 4) and Q(2, 0)", r"\(P(0, 0)\) and \(Q(3, -4)\)") == ["1", "2"] and not s._lost("half of 3,50 is 07", r"3.5 \cdot 7")
    assert not s._lost("P(3,4), Q(1, 2), 1,000 and 0,5", r"\(P\left(3 , 4\right)\), \(Q(1,2)\), \(1000\), \(0{,}5\)"), "a comma is read in every way"
    assert s._lost("P(3,4)", "P(3, 5)") == ["3,4"]
    shown = iter(["Add 3+4", "Add 12+30", "Add 12+30"])
    monkeypatch.setattr(s, "_whole_text", lambda xml: next(shown, "Add 12+30"))
    run = s.begin_with(made.bank, "Sheet", [("Sum", "exercise 1 of the sheet", "", "Work out 12 + 30.")])
    q = _ended(run)["questions"][0]
    assert not q["notes"] and s.KEEP_IT in made.asked[0][0] and "12, 30" in made.asked[1][0] and len(made.asked) == 2
    monkeypatch.setattr(s, "_whole_text", lambda xml: "Add 3+4")
    q = _ended(s.begin_with(made.bank, "Sheet", [("Sum", "exercise 1", "", "Work out 12 + 30.")]))["questions"][0]
    assert q["notes"] == ["Your exercise has 12, 30 in it, and this question doesn't: check it is still the one you gave"]


def test_the_teacher_can_change_the_data_of_an_exercise_they_gave():
    """The request held the change and "keep its data exactly", and the check put the old numbers back."""
    q = {"asks": "Solve it", "given": "Solve 3x+5=20"}
    s._said_of_the_data(q, "a shorter text", "")
    assert q["given"] == "Solve 3x+5=20"
    s._said_of_the_data(q, "use random numbers", "")
    assert not q["given"] and "Solve 3x+5=20" in q["asks"]
    s._said_of_the_data(q, "", "Solve 2x=4")
    assert q["given"] == "Solve 2x=4"


def test_a_comma_for_the_whole_set_opens_its_number_boxes_to_it():
    from agents.question_settings import read_setting
    box = "<question type=\"stack\">\n<input>\n<type>{}</type>\n{}</input>\n</question>"
    for inside in ("<forbidfloat>1</forbidfloat>\n", ""):
        xml = s._with_settings(box.format("numerical", inside), {"decimals": ","})
        assert xml.count("<forbidfloat>0</forbidfloat>") == 1 and read_setting(xml, "decimals") == ","
    assert "<forbidfloat>1<" in s._with_settings(box.format("algebraic", "<forbidfloat>1</forbidfloat>\n"), {"decimals": ","})


def test_the_page_says_what_came_of_it_whatever_the_answer_claimed(made):
    """T08 and T15, 2026-12-29: "Questions 2 and 4 now use the sheet's numbers", and one never did."""
    run, _ = _begun(made)
    made.bad = {"Sum two"}
    made.answers.append("SAY: Both are shorter now.\n=== CHANGE 1, 2\nshorter\n")
    s.say(run, made.bank, "1 and 2 shorter", "")
    assert _ended(run)["talk"][-1]["came"] == [{"what": "done", "numbers": [1], "changed": ["the text"]}, {"what": "failed", "numbers": [2], "changed": []}]


def test_done_says_which_parts_changed_and_a_first_writing_says_only_done():
    """T08, 2026-12-31: "the assistant says done and it isn't"; what changed is read from the versions, not from its sentence."""
    q = {"id": "q1", "state": "ready", "said": "", "now": 3, "versions": [
        {"changed": ""}, {"changed": "Sections changed: QUESTIONTEXT, QTEST 1.\nPRT in a line of the difference"}, {"changed": "Sections added: SETTINGS; removed: INPUT ans2."}]}
    assert s._came_of([q], {"q1": 1}) == [{"what": "done", "numbers": [1], "changed": ["the text", "the answer box", "the settings"]}]
    assert s._came_of([q], {"q1": 2})[0]["changed"] == ["the answer box", "the settings"]
    assert s._came_of([q], {"q1": 0})[0]["changed"] == []


def test_what_replaces_a_question_left_out_stands_where_it_stood(made):
    """T08, 2026-12-31: "replace the question I left out" put the new one last."""
    run, _ = _begun(made)
    s.leave_out(run, made.bank, "q2", True)
    made.answers.append("SAY: Question 2 will subtract.\n=== ADD\nNAME: Take away\nASKS: subtract two numbers\n")
    s.say(run, made.bank, "Replace the question I left out with a subtraction", "")
    assert _names(_ended(run)) == ["Sum one", "Take away", "Sum three"]
    made.answers.append("SAY: One more.\n=== ADD\nNAME: Last one\nASKS: multiply\n")
    s.say(run, made.bank, "one more, on multiplying", "")
    assert _names(_ended(run))[-1] == "Last one"


def test_the_number_of_a_question_just_left_out_is_not_the_next_ones(made):
    """T08, 2026-12-31: question 4 left out by hand, then "question 4 takes too long, replace it": the one that had become 4 went."""
    run, _ = _begun(made)
    s.leave_out(run, made.bank, "q2", True)
    made.answers.append("SAY: Question 2 will subtract.\n=== REMOVE 2\n=== ADD\nNAME: Take away\nAFTER: 2\nASKS: subtract two numbers\n")
    s.say(run, made.bank, "Question 2 takes too long: replace it with a subtraction", "")
    state = _ended(run)
    assert _names(state) == ["Sum one", "Take away", "Sum three"]
    assert "question 2 until a moment before these words" in made.messages[-1]
    assert "was out already" in s._read(run)["talk"][-1]["answer"]
    made.answers.append("SAY: Out.\n=== REMOVE 2\n")
    s.say(run, made.bank, "Take question 2 out", "")
    assert _names(_ended(run)) == ["Sum one", "Sum three"], "said later, a number is the list's"


def test_a_sentence_asked_for_in_place_of_another_is_put_in():
    """T08, 2026-12-31: the author left the sentence and added a hint, and the page said done."""
    old = "<text><![CDATA[<p>Find two factors. Enter the product of the two factors.</p>]]></text>"
    hinted = old.replace("</p>", "</p>[[hint]]x[[/hint]]")
    asked = 'The last sentence reads "Enter the factorised form." instead of "Enter the product of the two factors." Everything else stays.'
    assert s._words_put_in(asked, old, hinted) == old.replace("Enter the product of the two factors.", "Enter the factorised form.") or "Enter the factorised form." in s._words_put_in(asked, old, hinted)
    said = 'The text says "Enter the product of the two factors", which is wrong. Say "Enter the factorised form". Change nothing else.'
    assert s._words_put_in(said, old, hinted) == old.replace("Enter the product of the two factors", "Enter the factorised form")
    done = old.replace("Enter the product of the two factors", "Enter the factorised form")
    assert s._words_put_in(said, old, done) == "" and s._words_put_in("make it shorter", old, hinted) == ""


def test_the_card_and_the_assistant_know_what_other_students_get(made, monkeypatch):
    """T08, 2026-12-31: seeing one variant, a teacher asked three times for numbers that change; they did already."""
    texts = {"1": "Factorise \\(x^2+x-30\\) in \\(x\\).", "2": "Factorise \\(x^2-9x+18\\) in \\(x\\).", "3": "Factorise \\(x^2+x-30\\) in \\(x\\)."}
    from agents.stack_api_client import _DEPLOYED_SEED
    monkeypatch.setattr(s, "_whole_text", lambda xml: texts[_DEPLOYED_SEED.findall(xml)[0]])
    xml = "<question>" + "".join(f"<deployedseed>{n}</deployedseed>" for n in (1, 2, 3)) + "</question>"
    assert s._others(xml, texts["1"]) == ["\\(x^2-9x+18\\)"]
    assert s._others("<question></question>", texts["1"]) == []


def test_a_question_can_be_put_first():
    assert s.read_reply("=== ADD\nNAME: A\nAFTER: 0\nASKS: b\n")["do"][0][1]["after"] == s.FIRST
    assert s.read_reply("=== ADD\nNAME: A\nAFTER: first\nASKS: b\n")["do"][0][1]["after"] == s.FIRST
    assert s.read_reply("=== ADD\nNAME: A\nASKS: b\n")["do"][0][1]["after"] == 0


def test_a_setting_for_the_whole_set_reaches_every_question_without_the_ai(made):
    """T08, 2026-12-29: "no praise" and "9x, not 9·x", asked at five visits, never reached any."""
    run, _ = _begun(made)
    asked = len(made.asked)
    made.answers.append("SAY: Done.\nSETTINGS: MULTIPLICATIONSIGN: onum\nPRTCORRECT: Correct.\nSPEED: 3\nNAME: Hacked\n")
    s.say(run, made.bank, "no praise, no dot", "")
    shown = _ended(run)
    assert len(made.asked) == asked and [q["now"] for q in shown["questions"]] == [2] * 3
    for q in shown["questions"]:
        xml = s.question(run, made.bank, q["id"])
        assert "<multiplicationsign>onum<" in xml and "<![CDATA[Correct.]]>" in xml
    made.answers.append("=== ADD\nNAME: Sum four\nASKS: add letters\n")
    s.say(run, made.bank, "one more", "")
    last = _ended(run)["questions"][-1]
    assert "<multiplicationsign>onum<" in s.question(run, made.bank, last["id"]), "a new one gets them too"


def test_what_stack_has_no_setting_for_is_left_out():
    assert s.read_settings("MULTIPLICATIONSIGN: star; PRTCORRECT: Right.; NAME: X") == {"prtcorrect": "Right."}
    assert s.read_settings("") == {}


def test_an_answer_note_s_name_isn_t_told_to_the_teacher(monkeypatch):
    monkeypatch.setattr(guide_work, "_failing_tests", lambda _r: ["Test 2: its mark is as expected, but it expects the answer note a and STACK gives b.",
                                                                  "Test 3: expected 0, got 1."])
    assert s._notes(SimpleNamespace(as_shown=[])) == ["Look at its marking: Test 3: expected 0, got 1."]


def test_no_praise_among_the_rules_is_the_setting_too():
    """T08, 2026-12-29: Haiku kept "no praise" as a rule of the set, and every question still said "well done"."""
    assert s._praise_off("Feedback short, no exclamation marks, no praise.", "English") == {"prtcorrect": "Correct."}
    assert s._praise_off("Senza troppi complimenti.", "Italian") == {"prtcorrect": "Giusto."}
    assert s._praise_off("Don't praise a right answer", "") == s._praise_off("never say 'Correct answer, well done'", "") == {"prtcorrect": "Correct."}
    assert s._praise_off("No decimals, praise the right answers", "") == s._praise_off("Do not forget to praise a right answer", "") == {}
    assert s._praise_off("Praise a right answer. No decimals.", "") == {} == s._praise_off("Bravo is the name in the text", "")


def test_an_exercise_given_with_its_text_alone_is_added():
    """Haiku, live, 2026-12-29: "GIVEN: Solve 3x+5=20." with no ASKS; two exercises of a sheet's three were dropped."""
    (kind, item), = s.read_reply("SAY: One.\n=== ADD\nNAME: An equation\nGIVEN: Solve \\(3x+5=20\\).")["do"]
    assert kind == "add" and item["given"] == item["asks"] == "Solve \\(3x+5=20\\)."


def _merge(made, branch):
    """The draft added to the bank, as the page's button does."""
    from agents.question_bank import merge_pr, resume_editing_session
    session, _ = resume_editing_session(branch, bank_root=made.bank.path)
    merge_pr(session, bank_root=made.bank.path)


def test_one_question_goes_into_the_bank_by_itself_and_the_others_wait(made):
    """A set was all or nothing (T08, 2026-12-30)."""
    run, shown = _begun(made)
    held = lambda branch: sorted(questions_changed_on_branch(branch, bank_root=made.bank.path))
    s.alone(run, made.bank, "q2")
    q1, q2, q3 = s.view(run)["questions"]
    assert q2["alone"] and held(q2["alone"]) == [q2["file"]] and held(shown["branch"]) == sorted([q1["file"], q3["file"]])
    own = q2["alone"]
    s.alone(run, made.bank, "q2")
    assert s.view(run)["questions"][1]["alone"] == own, "asked again after a refusal: the same draft"
    _merge(made, own)
    s.added(run, "q2")
    assert q2["file"] in list_question_files(made.bank.path) and q1["file"] not in list_question_files(made.bank.path)
    assert [q["in_bank"] for q in s.view(run)["questions"]] == [0, 1, 0]
    made.answers += ["=== CHANGE 2\nsmaller\n"]
    s.say(run, made.bank, "smaller", "q2")
    now = _ended(run)
    q2 = now["questions"][1]
    assert q2["now"] == 2 and held(q2["alone"]) == [q2["file"]] and q2["file"] not in held(now["branch"]), "its changes go their own way too"
    _merge(made, now["branch"])
    s.added(run)
    assert [q["in_bank"] for q in s.view(run)["questions"]] == [1, 1, 1], "its second version waits still"
    _merge(made, q2["alone"])
    s.added(run, "q2")
    assert s.view(run)["questions"][1]["in_bank"] == 2


def test_one_alone_and_not_added_can_be_left_out_and_put_back(made):
    run, shown = _begun(made)
    s.alone(run, made.bank, "q1")
    file = shown["questions"][0]["file"]
    s.leave_out(run, made.bank, "q1", True)
    s.leave_out(run, made.bank, "q1", False)
    q = s.view(run)["questions"][0]
    assert not q["alone"] and not q["out"] and file in questions_changed_on_branch(s.view(run)["branch"], bank_root=made.bank.path)


def test_what_was_taken_out_is_said_by_name_and_why_one_was_not_written_in_plain_words(made):
    made.bad.add("Sum three")
    run, shown = _begun(made)
    q = shown["questions"][2]
    assert "ta1" not in q["said"] and q["said"].startswith("Not written") and q["detail"] == "ta1 is not defined"
    made.answers.append("SAY: I took out the fractions.\n=== REMOVE 2\n")
    s.say(run, made.bank, "a question with a drawing instead of the last")
    assert _ended(run)["talk"][-1]["taken_out"] == ["Sum two"]


def test_undo_with_no_version_before_is_done_in_the_teachers_words(made):
    """What to undo had come in while it was being written: "undo that" was refused, and asked for three times (T08, 2026-12-30)."""
    run, _ = _begun(made)
    s._change(run, lambda state: state["talk"].append({"you": "any b", "about": "", "answer": "Any b.", "state": "done", "on": {"q1": 0}}))
    made.answers.append("=== BACK 1\n")
    s.say(run, made.bank, "I was wrong, undo that: b must be even", "q1")
    shown = _ended(run)
    assert "b must be even" in made.asked[-1][0] and shown["questions"][0]["now"] == 2 and "no version" not in shown["talk"][-1]["answer"]


def test_a_teachers_own_answer_that_is_wrong_is_said(monkeypatch):
    """T51, 2026-12-30: one of five answers was wrong, the question had the right one, and the set said "kept exactly"."""
    from agents import bank_analysis, guide_work
    (kind, item), = s.read_reply("SAY: One.\n=== ADD\nNAME: Root\nASKS: f'(x)\nGIVEN: f(x) = sqrt(1+x^2) ANSWER: 1/(2*sqrt(1+x^2))\n".replace(" ANSWER", "\nANSWER"))["do"]
    assert item["answer"] == "1/(2*sqrt(1+x^2))" and "ANSWER" not in item["given"]
    q = s._new(item["name"], item["asks"], given=item["given"], answer=item["answer"])
    assert "Work it out yourself" in s._request({"questions": [q], "shared": "", "language": ""}, q)
    xml = ("<question type=\"stack\"><input><name>ans1</name><type>algebraic</type><tans>x/sqrt(1+x^2)</tans></input></question>")
    monkeypatch.setattr(guide_work, "_client", lambda: None)
    asked = []
    monkeypatch.setattr(bank_analysis, "try_answers", lambda xml, tries, client: asked.append(tries) or [{"finding": finding}])
    finding = "a right answer is marked wrong"
    assert "is not the one this question marks as right" in s._their_answer(q, xml)[0] and asked[0][0]["answers"] == [("ans1", item["answer"])]
    finding = ""
    assert s._their_answer(q, xml) == []
    assert s._their_answer({**q, "answer": "1; 2"}, xml) == [] and s._their_answer({**q, "answer": ""}, xml) == []


def test_one_taken_out_in_the_same_message_as_a_setting_stays_out_of_the_draft(made):
    """T08, 2026-12-30: "replace it, and no praise" put the set's settings on the one just taken out too, which saved it back into the draft."""
    run, shown = _begun(made)
    gone = shown["questions"][1]["file"]
    made.answers.append("SAY: Replaced.\nSETTINGS: PRTCORRECT: Right.\n=== CHANGE all\nshorter\n=== REMOVE 2\n=== ADD\nNAME: Sum four\nASKS: add letters\n")
    s.say(run, made.bank, "replace the second, and no praise")
    shown = _ended(run)
    held = questions_changed_on_branch(shown["branch"], bank_root=made.bank.path)
    assert gone not in held and len(held) == 3 and _names(shown) == ["Sum one", "Sum four", "Sum three"]
    assert next(q for q in shown["questions"] if q["out"])["now"] == 1, "nothing was done to it"


def test_a_doubt_on_the_marking_can_be_put_right_from_the_card(made):
    """T08, 2026-12-30: "it expects a mark of 0, STACK gives 1" had nothing to press, and at the end the bank refused all five for it."""
    run, _ = _begun(made)
    s._put(run, "q2", notes=["Look at its marking: Test 2: it expects a mark of 0, STACK gives 1"])
    s.mend(run, made.bank, "q2")
    q2 = _ended(run)["questions"][1]
    assert "expects a mark of 0, STACK gives 1" in made.asked[-1][0] and q2["now"] == 2 and q2["notes"] == []


def test_go_back_with_no_version_before_does_what_they_say_it_should_be(made):
    run, _ = _begun(made)
    made.answers.append("=== BACK 1\n")
    s.say(run, made.bank, "Go back to question 1 as it was. It should say: add two numbers below ten, typed in one box, with no drawing.", "q1")
    assert "no drawing" in made.asked[-1][0] or _ended(run) and "no drawing" in made.asked[-1][0]


def test_a_change_by_hand_noticed_twice_at_once_is_one_version(made, monkeypatch):
    """The page asked twice at once: two versions of one change, and "Undo the last change" undid nothing (T08, 2026-12-31)."""
    import threading
    from agents.human_edit import open_session_for_save
    from agents.question_bank import commit_progress
    run, shown = _begun(made)
    q = shown["questions"][0]
    place = guide_work._places(q["file"], shown["branch"], made.bank)[0]
    commit_progress(open_session_for_save(place, q["file"], bank_root=made.bank.path), q["file"], place.current_xml.replace("1+", "1+77+", 1), "by hand")
    usual = s._changed
    monkeypatch.setattr(s, "_changed", lambda *a: (time.sleep(0.2), usual(*a))[1])
    both = [threading.Thread(target=s.question, args=(run, made.bank, "q1")) for _ in range(2)]
    [t.start() for t in both], [t.join() for t in both]
    assert [v["what"] for v in s.view(run)["questions"][0]["versions"]] == ["Written", "Changed by hand"]


def test_a_doubted_marking_is_asked_twice_and_the_teacher_can_say_it_is_fine(made, monkeypatch):
    """"Put it right" did nothing on "as a single fraction" that takes a/n + c/n, and there was no way out (T41, 2026-12-31)."""
    run, _ = _begun(made)
    note = "The expression it shows, `a/n+c/n`, typed back unchanged gets full marks on some variant"
    s._put(run, "q1", notes=[note, "Something else"])
    asked = []

    def unmoved(request, bank, title, old_xml="", only_that=False):
        asked.append(request)
        return SimpleNamespace(succeeded=True, final_xml=old_xml, warnings=[], observations=[], as_shown=[], stopped_reason="", last_feedback="")
    monkeypatch.setattr(guide_work, "_written", unmoved)
    s.mend(run, made.bank, "q1")
    q = _ended(run)["questions"][0]
    assert len(asked) == 2 and "SingleFrac" in asked[0] and "once already" in asked[1]
    assert q["calm"] and "It's fine as it is" in q["said"] and note in q["notes"]
    s.fine(run, "q1")
    q = s.view(run)["questions"][0]
    assert q["notes"] == ["Something else"] and not q["said"]


def test_the_assistant_reads_the_feedback_when_that_is_what_is_asked(made):
    """T08, 2026-12-31: asked for shorter feedback in all five, it answered that it can't see the feedback texts."""
    run, _ = _begun(made)
    made.answers += ["SAY: Fine.\n", "SAY: Fine.\n"]
    s.say(run, made.bank, "Is the feedback short everywhere?")
    _ended(run)
    s.say(run, made.bank, "Easier numbers everywhere?")
    _ended(run)
    assert "Its feedback:" in made.messages[-2] and "Its feedback:" not in made.messages[-1]


def test_a_line_says_how_much_stack_is_trying():
    from agents.written_list import in_words
    said = {"agent": "stack_api", "event": "checking"}
    assert in_words({**said, "answers": 6, "variants": 10}) == "STACK is trying 6 answers on 10 variants"
    assert in_words({**said, "answers": 1, "variants": 1}) == "STACK is trying 1 answer on 1 variant" and in_words(said) == "STACK is running its tests"
