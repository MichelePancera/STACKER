"""What the Guide does with a question itself (agents/guide_work.py, issue #79): write or change one, check it, try an answer."""
from types import SimpleNamespace

import pytest

from agents import guide_work
from agents.question_bank import list_question_files, read_question_file
from agents.question_banks import BankInfo
from agents.question_settings import read_setting
from tests.conftest import write_question
from tests.test_session_draft import QUESTION_XML, RELATIVE_PATH


class Stack:
    """STACK that passes everything, unless told what to say."""
    says: list = []

    def check_question(self, xml):
        return SimpleNamespace(passed=not self.says, messages=self.says or ["ok"], connection_error=None, observations=[],
                               test_response=None)

    def render(self, xml):
        return {"questionrender": "<p>What is 2+2?</p>", "questionsamplesolutiontext": "", "questioninputs": {}}, None


@pytest.fixture
def world(bank, monkeypatch, standin_github):
    said, asked = [], []
    monkeypatch.setattr(guide_work, "_client", Stack)
    monkeypatch.setattr(guide_work, "emit", lambda agent, event, text, **details: said.append((event, text, details)))
    monkeypatch.setattr("agents.show_page_tool.execute_show_page", lambda target, agent: said.append(("page", target, {})))

    def author(request, bank_info, title, old_xml="", instruction="", only_that=False, calls=3):
        asked.append((request, old_xml))
        return SimpleNamespace(succeeded=world.passes, final_xml=(old_xml or QUESTION_XML).replace("1+1", "2+2"),
                               warnings=[], observations=[], stopped_reason="exhausted_rounds", last_feedback="ta1 is not defined")
    world = SimpleNamespace(bank=BankInfo(name="Bank", path=bank, layout="native"), said=said, asked=asked, passes=True)
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    monkeypatch.setattr(guide_work, "_aside", lambda work: work())   # the practice students, here and now
    monkeypatch.setattr("agents.students.build_backends", dict)
    guide_work.use_draft_guard(lambda branch: "")
    return world


def _in_the_bank(world):
    write_question(world.bank.path, RELATIVE_PATH, QUESTION_XML)


def test_a_change_is_saved_as_a_draft_shown_and_never_in_the_bank(world):
    _in_the_bank(world)
    reply = guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 2+2"}, world.bank)
    assert reply.startswith("Done:") and "is written" in reply and "What changed" in reply
    assert "1+1" in read_question_file(RELATIVE_PATH, bank_root=world.bank.path)
    place = guide_work._places(RELATIVE_PATH, "", world.bank)[0]
    assert place.branch_name and "2+2" in place.current_xml
    assert ("page", {"page": "question", "bank_name": "Bank", "relative_path": RELATIVE_PATH, "draft": True}, {}) in world.said


def test_done_means_the_words_are_in_and_the_chat_names_the_parts(world, monkeypatch):
    """2026-12-31: as in a set, a sentence asked for in place of another is there when the chat says so, whatever the author did."""
    _in_the_bank(world)
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": 'Write "Work out" instead of "What is"'}, world.bank)
    xml = guide_work._places(RELATIVE_PATH, "", world.bank)[0].current_xml
    assert "Work out" in xml and "What is" not in xml
    told = [text for event, text, _ in world.said if event == "guide_changed"]
    assert told and told[0].startswith("What changed: ") and "the text" in told[0]


def test_the_next_change_goes_on_the_same_draft(world):
    _in_the_bank(world)
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 2+2"}, world.bank)
    first = guide_work._places(RELATIVE_PATH, "", world.bank)
    guide_work._by_the_author = lambda request, bank, title, old_xml="", instruction="", only_that=False: SimpleNamespace(
        succeeded=True, final_xml=old_xml.replace("2+2", "3+3"), warnings=[], observations=[])
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 3+3"}, world.bank)
    again = guide_work._places(RELATIVE_PATH, "", world.bank)
    assert [p.branch_name for p in again] == [p.branch_name for p in first] and "3+3" in again[0].current_xml


def test_in_progress_knows_which_draft_is_being_changed(world, monkeypatch):
    _in_the_bank(world)
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 2+2"}, world.bank)
    during, author = [], guide_work._by_the_author
    monkeypatch.setattr(guide_work, "_by_the_author", lambda *a, **k: (during.extend(guide_work.drafts_being_changed("Bank")), author(*a, **k))[1])
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 3+3", "name": "Other"}, world.bank)
    assert during and set(during) == {guide_work._places(RELATIVE_PATH, "", world.bank)[0].branch_name}
    assert guide_work.drafts_being_changed("Bank") == []


def test_a_name_alone_renames_with_no_model_and_a_change_can_carry_one(world):
    """A tester asked four times in plain French for a new title and never got it (2026-12-30)."""
    _in_the_bank(world)
    reply = guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "name": "Two and  two"}, world.bank)
    place = guide_work._places(RELATIVE_PATH, "", world.bank)[0]
    assert "once they press Add to bank" in reply and read_setting(place.current_xml, "name") == "Two and two" and not world.asked
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "name": "Sum", "request": "use 2+2"}, world.bank)
    place = guide_work._places(RELATIVE_PATH, "", world.bank)[0]
    assert read_setting(place.current_xml, "name") == "Sum" and "2+2" in place.current_xml


def test_a_new_question_gets_its_name_and_a_free_path(world):
    _in_the_bank(world)
    reply = guide_work.execute("write_now", {"category": "algebra", "name": "Add two numbers", "request": "add",
                                             "user_language": "Italian"}, world.bank)
    assert "'algebra/add_two_numbers.xml' is written" in reply
    assert "else in Italian" in world.asked[0][0]
    place = guide_work._places("algebra/add_two_numbers.xml", "", world.bank)[0]
    assert read_setting(place.current_xml, "name") == "Add two numbers"
    assert list_question_files(world.bank.path) == [RELATIVE_PATH], "the bank is as it was"


def test_the_top_of_the_bank_is_no_category_and_not_a_folder(world):
    """Live try, 2026-12-28: "Top", the pages' own words for no category, became a folder."""
    _in_the_bank(world)
    for number, words in enumerate(("Top", "The top of the bank (no category)")):
        reply = guide_work.execute("write_now", {"category": words, "name": f"Add {number}", "request": "add"}, world.bank)
        assert f"'add_{number}.xml' is written" in reply


def test_what_doesnt_pass_is_not_saved_and_the_guide_hears_why(world):
    _in_the_bank(world)
    world.passes = False
    reply = guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 2+2"}, world.bank)
    assert reply.startswith("Error:") and "nothing was saved" in reply and "ta1 is not defined" in reply
    assert guide_work._places(RELATIVE_PATH, "", world.bank)[0].branch_name is None


def test_a_new_question_that_doesnt_pass_is_kept_as_a_draft_that_says_so(world):
    """2026-12-29: three tries at a limit failed and the question was thrown away, with nothing for the lecturer to mend."""
    _in_the_bank(world)
    world.passes = False
    reply = guide_work.execute("write_now", {"category": "algebra", "name": "Add two numbers", "request": "add"}, world.bank)
    assert reply.startswith("It does NOT work yet") and "ta1 is not defined" in reply
    assert guide_work._places("algebra/add_two_numbers.xml", "", world.bank)[0].branch_name
    assert list_question_files(world.bank.path) == [RELATIVE_PATH], "never into the bank"


def test_a_draft_an_assistant_is_working_on_is_left_alone(world):
    _in_the_bank(world)
    guide_work.use_draft_guard(lambda branch: "The AI is working on this draft right now.")
    try:
        reply = guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "x"}, world.bank)
    finally:
        guide_work.use_draft_guard(lambda branch: "")
    assert "working on this draft" in reply and not world.asked


def test_checking_says_what_stack_says_of_the_banks_version_or_the_draft(world, monkeypatch):
    _in_the_bank(world)
    assert guide_work.execute("check_question", {"relative_path": RELATIVE_PATH}, world.bank).startswith("(in the bank) It works")
    monkeypatch.setattr(Stack, "says", ["The answer note is missing"])
    said = guide_work.execute("check_question", {"relative_path": RELATIVE_PATH}, world.bank)
    assert "does NOT pass" in said and "answer note is missing" in said
    assert "isn't in this bank" in guide_work.execute("check_question", {"relative_path": "nope/nope.xml"}, world.bank)


def test_the_guide_has_the_four_tools_and_its_instructions_say_when():
    from agents.concierge import build_concierge_system_prompt, build_concierge_tools
    names = {t["name"] for t in build_concierge_tools()}
    assert guide_work.TOOL_NAMES <= names
    prompt = build_concierge_system_prompt()
    assert "`write_now`" in prompt and "check_question" in prompt and "never design, write" not in prompt


def test_a_test_of_its_own_that_ends_elsewhere_goes_back_once_and_is_said_when_it_stays(world, monkeypatch):
    # Live, 2026-12-28: a wrong sum of fractions got full marks, "checked by STACK", until "add it".
    _in_the_bank(world)
    wrong = SimpleNamespace(testcase="4", description="a wrong sum", invalid=False, expected_score=0, observed_score=1)
    asked, left = [], [[wrong], []]

    def author(request, bank, title, old_xml="", instruction="", only_that=False, calls=3):
        asked.append(request)
        return SimpleNamespace(succeeded=True, final_xml=old_xml.replace("1+1", "2+2"), warnings=[], observations=left.pop(0))
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    call = {"relative_path": RELATIVE_PATH, "request": "use 2+2"}
    assert "end where they say" in guide_work.execute("write_now", call, world.bank)
    assert len(asked) == 2 and "a wrong sum" in asked[1]
    left += [[wrong], [wrong]]
    monkeypatch.setattr("agents.human_edit.describe_fields_change", lambda before, after: "something")
    monkeypatch.setattr("agents.question_bank.commit_progress", lambda *a, **k: None)
    reply = guide_work.execute("write_now", call, world.bank)
    assert "NOT right yet" in reply and "a wrong sum" in reply and "end where they say" not in reply


def test_put_back_undoes_the_last_change_then_the_one_before(world):
    _in_the_bank(world)
    call = {"relative_path": RELATIVE_PATH}
    now = lambda: guide_work._places(RELATIVE_PATH, "", world.bank)[0].current_xml  # noqa: E731
    assert "no earlier version" in guide_work.execute("put_back", call, world.bank)
    guide_work.execute("write_now", {**call, "request": "use 2+2"}, world.bank)
    guide_work._by_the_author = lambda request, bank, title, old_xml="", instruction="", only_that=False: SimpleNamespace(
        succeeded=True, final_xml=old_xml.replace("2+2", "3+3"), warnings=[], observations=[])
    guide_work.execute("write_now", {**call, "request": "use 3+3"}, world.bank)
    assert "3+3" in now()
    assert guide_work.execute("put_back", call, world.bank).startswith("Done:") and "2+2" in now()
    said = guide_work.execute("put_back", call, world.bank)
    assert said.startswith("Done:") and "1+1" in now()
    assert "nothing to add" in said   # it is the bank's own version again: never "add it" (2026-12-28)
    assert "no earlier version" in guide_work.execute("put_back", call, world.bank)
    assert "has 1 version" in guide_work.execute("put_back", {**call, "version": 4}, world.bank)


def test_a_draft_is_thrown_away_only_as_a_draft(world, monkeypatch):
    """2026-12-28: "throw this draft away" put the old version on the draft, and the page still said Draft."""
    _in_the_bank(world)
    call = {"relative_path": RELATIVE_PATH}
    assert "has no draft" in guide_work.execute("discard_draft", call, world.bank)
    guide_work.execute("write_now", {**call, "request": "use 2+2"}, world.bank)
    gone = []
    monkeypatch.setattr("agents.bank_requests.discard_draft", lambda bank, branch: gone.append(branch) or [])
    assert guide_work.execute("discard_draft", call, world.bank).startswith("Done: the draft is gone; the bank keeps")
    assert len(gone) == 1
    assert "1+1" in read_question_file(RELATIVE_PATH, bank_root=world.bank.path)


def test_a_change_is_shown_line_by_line_in_the_chat(world):
    _in_the_bank(world)
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 2+2"}, world.bank)
    shown = [details for event, _text, details in world.said if event == "guide_changed"]
    assert len(shown) == 1 and "2+2" in shown[0]["changed"]


def test_a_whole_category_is_checked_and_only_the_faulty_questions_are_listed(world, monkeypatch):
    write_question(world.bank.path, "algebra/good/good.xml", QUESTION_XML)
    write_question(world.bank.path, "algebra/bad/bad.xml", QUESTION_XML.replace("1+1", "9+9"))
    write_question(world.bank.path, "calculus/limit/limit.xml", QUESTION_XML)

    class Fussy(Stack):
        def check_question(self, xml):
            bad = "9+9" in xml
            return SimpleNamespace(passed=not bad, messages=["ta1 is not defined"], connection_error=None, observations=[],
                                   test_response=None)
    monkeypatch.setattr(guide_work, "_client", Fussy)
    reply = guide_work.execute("check_questions", {"category": "algebra"}, world.bank)
    assert reply.startswith("Checked 2 of 2 questions: 1 work, 1 don't.")
    assert "algebra/bad/bad.xml" in reply and "ta1 is not defined" in reply
    assert "good.xml" not in reply and "limit" not in reply
    assert "Checked 3 of 3" in guide_work.execute("check_questions", {}, world.bank)
    monkeypatch.setattr(guide_work, "CHECKS_PER_CALL", 2)
    assert "Not checked yet: 1. Go on with start_at 3." in guide_work.execute("check_questions", {}, world.bank)
    assert "Checked 1 of 3" in guide_work.execute("check_questions", {"start_at": 3}, world.bank)
    assert guide_work.execute("check_questions", {"category": "geometry"}, world.bank).startswith("Error: no questions in")


def test_the_banks_settings_and_description_change_only_where_asked(world):
    _in_the_bank(world)
    assert guide_work.execute("change_bank", {}, world.bank).startswith("Now: STACK version not set")
    assert not world.said, "reading changes nothing"
    reply = guide_work.execute("change_bank", {"stack_version": "4.11.1", "description": "For the first year."}, world.bank)
    assert reply.startswith("Saved: the settings and description. Now: STACK version 4.11.1; feedback next to each answer; "
                            "new questions: ask.") and "For the first year." in reply
    assert [event for event, _, _ in world.said] == ["bank_changed"]
    assert guide_work.execute("change_bank", {"stack_version": "banana"}, world.bank).startswith("Error:")


def test_restore_this_version_puts_it_on_the_draft_and_leaves_the_bank_alone(world):
    _in_the_bank(world)
    write_question(world.bank.path, RELATIVE_PATH, QUESTION_XML.replace("1+1", "5+5"))
    branch = guide_work.restore(RELATIVE_PATH, 1, world.bank)
    place = guide_work._places(RELATIVE_PATH, "", world.bank)[0]
    assert place.branch_name == branch and "1+1" in place.current_xml
    assert "5+5" in read_question_file(RELATIVE_PATH, bank_root=world.bank.path)
    with pytest.raises(ValueError, match="2 version"):
        guide_work.restore(RELATIVE_PATH, 9, world.bank)


def test_a_slip_students_would_see_goes_back_once_and_a_worse_answer_is_not_kept(world, monkeypatch):
    slip = "Variant 2: a coefficient of one: 1x^2"
    answers = []

    def author(request, bank_info, title, old_xml="", instruction="", only_that=False, calls=3):
        warnings = answers.pop(0)
        return SimpleNamespace(succeeded=True, final_xml=f"{len(answers)}", warnings=warnings, observations=[], stopped_reason="", last_feedback="")
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    monkeypatch.setattr(guide_work, "_failing_tests", lambda result: [])
    answers[:] = [[slip], []]
    assert guide_work._written("x", world.bank, "T").warnings == [] and not answers
    answers[:] = [[slip], [slip, slip]]
    assert guide_work._written("x", world.bank, "T").warnings == [slip] and not answers
    answers[:] = [["A route no test reaches"], []]
    guide_work._written("x", world.bank, "T")
    assert answers == [[]], "a warning for the reviewer alone starts no second go"


def test_a_question_that_takes_its_own_expression_back_goes_to_the_author_once(world, monkeypatch):
    # "Expand (x+4)(x-2)" gave full marks to (x+4)(x-2), twice "put right" (blind test, 2026-12-28).
    prt = "<prt><name>p</name></prt>"
    loose, asked = {"new": ["p"], "mended": []}, []

    def author(request, bank_info, title, old_xml="", instruction="", only_that=False, calls=3):
        asked.append((request, instruction))
        return SimpleNamespace(succeeded=True, final_xml=xmls.pop(0), warnings=[], observations=[], stopped_reason="", last_feedback="")
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    monkeypatch.setattr("agents.qtest_observation.as_shown_with_full_marks", lambda xml, client: loose.get(xml, ["p"]))
    xmls = ["new", "mended"]
    assert guide_work._written("x", world.bank, "T").final_xml == "mended"
    assert "typed back unchanged" in asked[1][0] and "Expanded" in asked[1][1]
    # A small change that leaves the marking alone doesn't answer for it; one that touches it does.
    asked.clear()
    xmls = [prt + "b"]
    guide_work._written("smaller numbers", world.bank, "T", prt + "a", only_that=True)
    assert len(asked) == 1
    xmls = [prt + prt, prt + prt]
    assert guide_work._written("fix the marking", world.bank, "T", prt, only_that=True).as_shown == ["p"] and len(asked) == 3


def test_a_marking_put_right_is_not_thrown_away_for_one_wrong_test_of_it(world, monkeypatch):
    # "Expand" got its check, with a test that was right on one variant only: the old marking came back, and was called good (T04).
    loose, tests, asked = {"new": ["p"]}, {"checked": ["Test 2: it expects a mark of 0, STACK gives 1."]}, []

    def author(request, bank_info, title, old_xml="", instruction="", only_that=False, calls=3):
        asked.append((old_xml, request))
        return SimpleNamespace(succeeded=True, final_xml=xmls.pop(0), warnings=[], observations=[], stopped_reason="", last_feedback="")
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    monkeypatch.setattr(guide_work, "_failing_tests", lambda result: tests.get(result.final_xml, []))
    monkeypatch.setattr("agents.qtest_observation.as_shown_with_full_marks", lambda xml, client: loose.get(xml, []))
    xmls = ["new", "checked", "tests right too"]
    assert guide_work._written("x", world.bank, "T").final_xml == "tests right too"
    assert asked[2][0] == "checked" and "Test 2" in asked[2][1]
    xmls = ["new", "checked", "checked"]                      # the test stays wrong: the marking is right all the same
    assert guide_work._written("x", world.bank, "T").final_xml == "checked" and not xmls


def test_a_question_put_right_from_a_file_shows_what_changed(world, monkeypatch):
    monkeypatch.setattr("agents.bring_in.one_of", lambda key, number: SimpleNamespace(name="Theirs", xml=QUESTION_XML))
    monkeypatch.setattr(guide_work, "check", lambda xml, client: "broken")
    reply = guide_work.execute("write_now", {"from_file": "k", "request": "put it right", "category": "algebra"}, world.bank)
    changed = [details for event, _, details in world.said if event == "guide_changed"]
    assert changed and "2+2" in changed[0]["changed"]
    assert "What changed" in reply  # the Guide said the marking was as before, and it wasn't


def _tried(world, monkeypatch, findings, silent=()):
    monkeypatch.setattr("agents.students.run_students", lambda xml, client, backends: (findings, [], list(silent)))
    reply = guide_work.execute("write_now", {"category": "algebra", "name": "Add two", "request": "add"}, world.bank)
    return reply, [(text, details) for event, text, details in world.said if event == "students_tried"]


def test_a_new_question_is_tried_by_the_students_after_it_is_on_the_screen(world, monkeypatch):
    """Michele, 2026-12-28: the answer in seconds, then the checks. What they found is for the person to judge."""
    from agents.students import StudentFinding
    reply, [(text, details)] = _tried(world, monkeypatch, [StudentFinding("F1", "breaker", "It got 0.", "It is right.", answers={"ans1": "4"}, about="marking")])
    events = [event for event, *_ in world.said]
    assert events.index("page") < events.index("students_trying") < events.index("students_tried")
    assert "doubt some of the marking" in text and "you decide" in text
    assert details["findings"][0]["what_happened"] == "It got 0." and details["relative_path"] == "algebra/add_two.xml"
    assert "don't announce a result" in reply


def test_students_that_found_nothing_and_students_that_never_finished_are_not_the_same(world, monkeypatch):
    from agents.students import StudentFinding
    assert "found nothing wrong" in _tried(world, monkeypatch, [])[1][0][0]
    world.said.clear()
    assert "no fault in the marking" in _tried(world, monkeypatch, [StudentFinding("F1", "student", "A hint", "It is long", about="feedback")])[1][0][0]
    world.said.clear()
    assert "couldn't finish" in _tried(world, monkeypatch, [], ["- it stopped"])[1][0][0]


def test_no_students_for_a_change_or_when_they_are_switched_off(world, monkeypatch):
    _in_the_bank(world)
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 2+2"}, world.bank)
    monkeypatch.setattr("agents.students.students_on", list)
    reply, tried = _tried(world, monkeypatch, [])
    assert not tried and "start_work_on_question" in reply


def test_the_same_answer_from_both_students_is_said_once(world, monkeypatch):
    from agents.students import StudentFinding
    same = [StudentFinding(f"F{n}", who, "Full marks.", "Not reduced.", answers={"ans1": "14/72"}, about="marking")
            for n, who in enumerate(("breaker", "student"), start=1)]
    assert len(_tried(world, monkeypatch, same)[1][0][1]["findings"]) == 1


def test_a_repair_that_only_takes_the_failing_test_out_is_not_kept(world, monkeypatch):
    # "The right value, but not reduced" failed, the author deleted it, and 14/72 got full marks (live try, 2026-12-28).
    test, built = "<qtest><description>not reduced</description></qtest>", "<qtest><description>0 (tried by the build)</description></qtest>"
    monkeypatch.setattr(guide_work, "_failing_tests", lambda result: ["not reduced"] if test in result.final_xml and "good" not in result.final_xml else [])
    monkeypatch.setattr(guide_work, "_loose", lambda *args: [])

    def author(request, bank_info, title, old_xml="", instruction="", only_that=False, calls=3):
        return SimpleNamespace(succeeded=True, final_xml=xmls.pop(0), warnings=[], observations=[], stopped_reason="", last_feedback="")
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    xmls = [test, built]
    assert guide_work._written("x", world.bank, "T").final_xml == test, "its failing test is said, not hidden"
    xmls = [test, "good" + test]
    assert guide_work._written("x", world.bank, "T").final_xml.startswith("good")


def _in_two_goes(world, monkeypatch, between=lambda: None):
    """An Author whose first go passes with a slip students would see, and whose second puts it right; `between` is what the person does meanwhile."""
    slip = "Variant 2: a coefficient of one: 1x^2"
    goes = [("2+2", [slip]), ("3+3", [])]

    def author(request, bank_info, title, old_xml="", instruction="", only_that=False, calls=3):
        if len(goes) == 1:
            between()
        what, warnings = goes.pop(0)
        return SimpleNamespace(succeeded=True, final_xml=QUESTION_XML.replace("1+1", what), warnings=warnings, observations=[], stopped_reason="", last_feedback="")
    monkeypatch.setattr(guide_work, "_by_the_author", author)
    monkeypatch.setattr(guide_work, "_failing_tests", lambda result: [])
    monkeypatch.setattr(guide_work, "_loose", lambda *args: [])
    return lambda: guide_work.execute("write_now", {"name": "Sums", "category": "algebra", "request": "a sum"}, world.bank)


def _draft(world):
    path = next(target["relative_path"] for event, target, _ in world.said if event == "page")
    return path, guide_work._places(path, "", world.bank)[0]


def test_a_question_is_there_to_use_before_its_second_look(world, monkeypatch):
    """It passed after 40 s and came on the screen after 55 (T17, 2026-12-30): the screen comes first now, and moves once."""
    seen = []
    reply = _in_two_goes(world, monkeypatch, lambda: seen.append("2+2" in _draft(world)[1].current_xml))()
    assert seen == [True] and "3+3" in _draft(world)[1].current_xml and reply.startswith("Done:")
    events = [event for event, *_ in world.said]
    assert events.index("page") < events.index("touching_up") < events.index("touched_up") and events.count("page") == 1
    assert "guide_changed" in events and events.count("students_trying") == 1


def test_a_second_look_never_writes_over_what_the_person_did_meanwhile(world, monkeypatch):
    from agents.human_edit import open_session_for_save
    from agents.question_bank import commit_progress

    def by_hand():
        path, place = _draft(world)
        commit_progress(open_session_for_save(place, path, bank_root=world.bank.path, layout="native"), path, QUESTION_XML.replace("1+1", "9+9"), "by hand")
    reply = _in_two_goes(world, monkeypatch, by_hand)()
    assert "9+9" in _draft(world)[1].current_xml and "left as they have it" in reply


NO_TAG = QUESTION_XML.replace("[[validation:ans1]]", "")


def _their_file(monkeypatch, xml):
    monkeypatch.setattr("agents.bring_in.one_of", lambda key, number: SimpleNamespace(name="Theirs", xml=xml))
    monkeypatch.setattr(guide_work, "check", lambda xml, client: "broken")


def test_a_file_lacking_only_its_validation_tag_gets_it_with_no_ai(world, monkeypatch):
    """T04, 2026-12-31: the AI rewrote the numbers, the marking and the solution of a question that lacked one tag."""
    assert NO_TAG != QUESTION_XML
    _their_file(monkeypatch, NO_TAG)
    reply = guide_work.execute("write_now", {"from_file": "k", "request": "make it work", "category": "algebra"}, world.bank)
    assert not world.asked and reply.startswith("Only [[validation:ans1]] was missing")
    [xml] = [details["xml"] for event, _, details in world.said if event == "question_preview"]
    assert "[[input:ans1]] [[validation:ans1]]" in xml and "1+1" in xml


def test_doing_it_again_begins_from_the_file_and_not_from_the_draft(world, monkeypatch):
    """"Do it again, touch nothing else" was answered "done" twice over the same rewritten draft (T04, 2026-12-31)."""
    _in_the_bank(world)
    guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "request": "use 2+2"}, world.bank)
    world.asked.clear()
    _their_file(monkeypatch, NO_TAG)
    reply = guide_work.execute("write_now", {"relative_path": RELATIVE_PATH, "from_file": "k", "request": "only what is broken"}, world.bank)
    [place] = guide_work._places(RELATIVE_PATH, "", world.bank)
    assert not world.asked and "1+1" in place.current_xml and "[[validation:ans1]]" in place.current_xml
    assert reply.startswith("The draft was begun again from the user's file")
