"""agents/tests_tried.py: what a check tried, for the table under Check with STACK (2026-12-30)."""
from agents.tests_tried import passing
from agents.tests_tried import tests_tried as read   # not test_...: pytest would run it as a test

_XML = """<question type="stack"><qtest><testcase>1</testcase><description><![CDATA[Another <b>form</b>]]></description></qtest>
<qtest><testcase>10</testcase></qtest></question>"""


def _case(mark, expected, passed, answer="2*x", status="Score", feedback=""):
    return {"passed": passed, "inputs": {"ans1": {"inputentered": answer, "inputstatus": status}},
            "outcomes": {"prt_ans1": {"score": mark, "expectedscore": expected, "penalty": 0, "expectedpenalty": 0, "feedback": feedback,
                                      "expectedanswernote": "prt_ans1-1-T", "answernotes": ["ATLogic_True.", "prt_ans1-1-T" if passed else "prt_ans1-1-F"]}}}


def test_every_test_on_every_variant_with_what_was_typed_the_mark_and_the_way():
    reply = {"results": {"10": {"outcomes": {"1": _case(1, 1, True), "10": _case(0, 1, False, "1/3", feedback="<p>Look at \\(x^2\\)</p>")}},
                         "2": {"outcomes": {"10": _case(0.6666667, 0.6666667, True), "1": _case(1, 1, True)}}}}
    found = read(_XML, reply)
    assert found["variants"] == [2, 10] and [test["number"] for test in found["tests"]] == ["1", "10"], "in number order, not as words"
    assert found["tests"][0]["what"] == "Another form" and found["tests"][1]["what"] == ""
    fine, wrong = found["tests"][1]["on"]
    assert (fine["seed"], fine["as_expected"], fine["marks"][0]["mark"]) == (2, True, "0.67")
    assert wrong == {"seed": 10, "as_expected": False, "typed": [["ans1", "1/3"]], "refused": [], "marks": [
        {"tree": "prt_ans1", "mark": "0", "expected": "1", "as_expected": False, "route": ["prt_ans1-1-F"], "feedback": "Look at \\(x^2\\)"}]}


def test_the_page_can_say_how_many_of_its_tests_pass():
    """T27, 2026-12-31: two tests written, "Checked, ready to add", and never a word on whether they had passed."""
    reply = {"results": {"2": {"outcomes": {"1": _case(1, 1, True), "10": _case(1, 1, True)}},
                         "10": {"outcomes": {"1": _case(1, 1, True), "10": _case(0, 1, False)}}}}
    assert passing(read(_XML, reply)) == [1, 2], "one that fails on a variant doesn't pass"
    assert passing(read(_XML, None)) == passing(None) == [0, 0]
    # One STACK made up for a question with none: "its test passes" stood over "Question tests (0)" (T26, 2026-12-31).
    assert passing(read("<question/>", reply), "<question/>") == [0, 0]


def test_an_answer_stack_refused_is_said_and_no_test_is_an_empty_table():
    refused = read(_XML, {"results": {"1": {"outcomes": {"1": _case(None, None, True, "1.5", "invalid")}}}})["tests"][0]["on"][0]
    assert refused["refused"] == ["ans1"] and refused["marks"][0]["mark"] == ""
    for nothing in (None, {}, {"results": []}):
        assert read(_XML, nothing) == {"variants": [], "tests": []}
