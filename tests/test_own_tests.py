"""
A question's own tests, run on the version that would go into the bank
(agents/own_tests.py; Michele, 2026-11-02). No engine: a fake check that
records what it was given.
"""
from dataclasses import asdict
from types import SimpleNamespace

from agents import own_tests
from agents.stack_api_client import QtestObservation

MARK = QtestObservation(testcase="2", prt_name="prt1", entered="ans1=0", expected_score="0", expected_penalty="0",
                        expected_note="prt1-1-F", observed_score="1", observed_penalty="0", observed_note="prt1-1-T",
                        description="0 is never the answer")


class Check:
    """A STACK check stood in: answers `result`, keeps every XML it was given."""

    def __init__(self, passed=True, messages=(), observations=(), down=False):
        self.seen = []
        self.result = SimpleNamespace(connection_error="Could not reach STACK" if down else None, passed=passed,
                                      messages=list(messages), observations=list(observations))

    def check_question(self, xml):
        self.seen.append(xml)
        return self.result


def test_each_failing_test_is_one_line_in_words_and_a_failed_check_comes_first():
    assert own_tests.in_words(Check().result) == []
    invalid = QtestObservation(**{**asdict(MARK), "testcase": "4", "description": "", "invalid": True})
    lines = own_tests.in_words(Check(passed=False, messages=["Test 1 failed on seed 7."], observations=[MARK, invalid]).result)
    assert lines == ["Test 1 failed on seed 7.",
                     "Test 2 (“0 is never the answer”): it expects a mark of 0, STACK gives 1.",
                     "Test 4: the answer it enters isn't accepted by its box."]


def test_the_marks_kept_are_written_in_before_the_check(monkeypatch):
    """The live test of 2026-11-01: one variant's mark kept in a test made it fail on the others, unchecked."""
    monkeypatch.setattr(own_tests, "apply_confirmed_expectations",
                        lambda xml, marks: xml + "|kept " + ",".join(m.testcase for m in marks))
    check = Check(observations=[QtestObservation(**{**asdict(MARK), "testcase": "3"})])
    assert own_tests.failing("<q/>", check, [MARK], {("2", "prt1"): "intended"}) == [
        "Test 3 (“0 is never the answer”): it expects a mark of 0, STACK gives 1."]
    assert check.seen == ["<q/>|kept 2"]
    own_tests.failing("<q/>", check, [MARK], {("2", "prt1"): "bug"})
    assert check.seen[-1] == "<q/>", "only the marks kept as STACK gave them are written in"


def test_stack_not_answering_is_none_and_a_mark_that_cant_be_written_is_said():
    assert own_tests.failing("<q/>", Check(down=True)) is None
    problem = own_tests.failing("<q/>", Check(), [MARK], {("2", "prt1"): "intended"})
    assert len(problem) == 1 and problem[0].startswith("A confirmed mark couldn't be written into its test")


def test_the_guides_merge_refusal_names_each_question_and_says_nothing_when_all_pass():
    assert own_tests.merge_refusal([("a/a.xml", "<a/>")], Check()) == ""
    assert own_tests.merge_refusal([], Check(observations=[MARK])) == "", "a branch with no question to check"
    refusal = own_tests.merge_refusal([("a/a.xml", "<a/>"), ("b/b.xml", "<b/>")], Check(observations=[MARK]))
    assert refusal.startswith("Error: not merged. " + own_tests.REFUSAL)
    assert "\n- a/a.xml: Test 2" in refusal and "\n- b/b.xml: Test 2" in refusal
    assert own_tests.merge_refusal([("a/a.xml", "<a/>")], Check(down=True)).startswith("Error: STACK isn't answering")


def test_the_review_holds_its_draft_for_the_button_and_reads_it_as_it_is_now():
    review = own_tests.ReviewTests()
    assert review.failing({}) == [], "no review open: the other checks stand"
    draft = ["<v1/>"]
    check = Check(observations=[MARK])
    review.open(lambda: draft[0], [], check)
    draft[0] = "<v2/>"
    assert review.failing({}) and check.seen == ["<v2/>"]
    review.open(lambda: "<v3/>", [], None)
    assert review.failing({}) == [], "no engine to check against"


def test_the_tests_are_listed_as_typed_and_marked():
    """What the Guide tells who asks "which tests ran, with which inputs?" (a tester, 2026-12-29: it couldn't)."""
    xml = ("<quiz><question><qtest><testcase>1</testcase><description>Right</description>"
           "<testinput><name>ans1</name><value>ta1</value></testinput>"
           "<expected><name>prt1</name><expectedscore>1</expectedscore></expected></qtest></question></quiz>")
    assert own_tests.listed(xml) == ["Test 1 (Right): ans1 = ta1; expected prt1 1"]
    assert own_tests.listed(xml, most=0) == ["and 1 more tests"]
    assert own_tests.listed("not xml") == []


def _observed(**changed):
    route = {"expected_score": "1.0000000", "observed_score": "1", "expected_penalty": "0.0", "observed_penalty": "0",
             "expected_note": "[ ATInt_true. | 1-0-T ]", "observed_note": "ATInt_true. | 1-0-T", "testcase": "1", "description": ""}
    return own_tests.in_words(Check(observations=[QtestObservation(**{**asdict(MARK), **route, **changed})]).result)


def test_a_route_only_a_newer_stack_can_read_isn_t_a_failing_test():
    """STACK 4.12 failed most of STACK's own samples, told as "it expects a mark of 1, STACK gives 1" (2026-12-29)."""
    assert _observed() == []
    assert _observed(observed_score="0") == ["Test 1: it expects a mark of 1.0000000, STACK gives 0."]


def test_a_test_whose_mark_is_right_says_what_does_differ():
    assert _observed(expected_note="prt1-1-T", observed_note="prt1-2-T") == [
        "Test 1: its mark is as expected, but it expects the answer note prt1-1-T and STACK gives prt1-2-T."]
    assert _observed(observed_penalty="0.1") == [
        "Test 1: its mark is as expected, but it expects a penalty of 0.0 and STACK gives 0.1."]


def test_a_test_that_types_what_nobody_types_is_worked_out_and_a_way_round_the_marking_still_fails():
    """"The expression entered unchanged" typed x^2+(-1)*x+(-6), and the question couldn't go into the bank (T08, 2026-12-30)."""
    xml = ("<question><qtest><testcase>1</testcase><testinput><value>CT:{#x+q#}</value></testinput></qtest>"
           "<qtest><testcase>2</testcase><testinput><value>CT:{#x^2+b*x+c#}</value></testinput></qtest></question>")
    asked = []

    def stack(left):
        return SimpleNamespace(check_question=lambda sent: asked.append(sent) or SimpleNamespace(passed=True, connection_error=None, observations=left))
    odd = QtestObservation(**{**asdict(MARK), "testcase": "2", "entered": "ans1='x^2+(-1)*x+(-6)'"})
    mended, left = own_tests.typed_as_a_student(xml, [odd], stack([]))
    assert left == [] and "CT:{#ev(x^2+b*x+c,simp)#}" in mended and "CT:{#x+q#}" in mended
    assert own_tests.typed_as_a_student(xml, [odd], stack([odd])) == (xml, [odd])   # it fails all the same: the marking is what is wrong
    asked.clear()
    plain = QtestObservation(**{**asdict(MARK), "testcase": "2", "entered": "ans1='1/7+1/5'"})
    assert own_tests.typed_as_a_student(xml, [plain], stack([])) == (xml, [plain]) and not asked
