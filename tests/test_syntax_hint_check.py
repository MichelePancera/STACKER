"""
agents/syntax_hint_check.py: a syntax hint that is itself a correct answer is
refused (live test of 2026-10-20, afternoon: a merged question opened with
`(n+1)^2`, the answer, already in its box; PROJECT_LOG.md of that day).
"""
from agents.author_fields import parse_author_fields
from agents.question_assembler import assemble_xml
from agents.stack_api_client import StackApiClient
from agents.syntax_hint_check import (
    as_test_value, hint_problems, hinted_inputs, latex_hint_problems, xml_submitting_hints,
)


def _question(hint: str = "(n+1)^2") -> str:
    fields = parse_author_fields(
        "QUESTIONTEXT:\n<p>[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]</p>\n"
        "<p>[[input:ans10]] [[validation:ans10]] [[feedback:prt_ans10]]</p>\n\n"
        "QUESTIONVARIABLES:\nta1: (n+1)^2;\nta10: 3;\n\n"
        f"INPUT ans1:\nTYPE: algebraic\nTANS: ta1\nSYNTAXHINT: {hint}\n\n"
        "INPUT ans10:\nTYPE: algebraic\nTANS: ta10\n\n"
        "PRT prt_ans1:\nNODE 0:\nTEST: FacForm\nSANS: ans1\nTANS: ta1\nTESTOPTIONS: n\nTRUESCORE: 1\nFALSESCORE: 0\n\n"
        "PRT prt_ans10:\nNODE 0:\nSANS: ans10\nTANS: ta10\nTRUESCORE: 1\nFALSESCORE: 0\n\n"
        "QTEST 1:\nINPUT ans1: ta1\nINPUT ans10: ta10\nEXPECT prt_ans1: NODE0-T\nEXPECT prt_ans10: NODE0-T\n"
    )
    return assemble_xml(fields, "q")


def test_a_hinted_input_is_found_with_the_prts_that_read_it():
    # prt_ans10 reads ans10, not ans1: a whole word, not a prefix.
    assert hinted_inputs(_question()) == [("ans1", "(n+1)^2", ["prt_ans1"])]


def test_a_question_without_hints_has_nothing_to_check():
    xml = _question().replace("<syntaxhint>(n+1)^2</syntaxhint>", "<syntaxhint></syntaxhint>")
    assert hinted_inputs(xml) == []


def test_the_hint_is_submitted_in_place_of_the_questions_own_tests():
    xml = xml_submitting_hints(_question("x<2"), [("ans1", "x<2", ["prt_ans1"])])
    assert xml.count("<qtest>") == 1
    assert "<testcase>9001</testcase>" in xml
    assert "<value>x&lt;2</value>" in xml  # escaped, so the XML stays valid
    assert "<name>prt_ans1</name>" in xml and "<expectedscore>0</expectedscore>" in xml


def test_a_castext_hint_is_submitted_as_the_value_the_box_shows():
    # STACK puts {#ta1#}'s value in the box; submitted as typed it was invalid,
    # so a hint giving the answer away passed (2026-10-20; checked on 4.13).
    assert as_test_value("{#ta1#}") == "(ta1)"
    assert as_test_value("{#a#}*x^2+?") == "(a)*x^2+?"
    xml = xml_submitting_hints(_question("{#ta1#}"), [("ans1", "{#ta1#}", ["prt_ans1"])])
    assert "<value>(ta1)</value>" in xml


def test_a_hint_with_latex_castext_is_refused():
    # {@ta1@} puts `\({{\left(n+1\right)}^2}\)` in the box (STACK-API 4.13, 2026-10-22).
    problems = latex_hint_problems([("ans1", "{@ta1@}", ["prt_ans1"]), ("ans10", "{#ta10#}", ["prt_ans10"])])
    assert problems == [
        "Input ans1: its syntax hint `{@ta1@}` uses {@...@}, which puts LaTeX source into the box. "
        "Use {#...#} for a value, or plain text."
    ]


def _reply(score):
    return {"results": {"1": {"fails": 1, "outcomes": {"9001": {"passed": False, "outcomes": {
        "prt_ans1": {"score": score, "expectedscore": 0},
    }}}}}}


def test_a_hint_given_full_marks_is_refused_with_what_to_do():
    problems = hint_problems(_reply(1), [("ans1", "(n+1)^2", ["prt_ans1"])])
    assert len(problems) == 1
    assert "Input ans1: its syntax hint `(n+1)^2` is itself a correct answer (prt_ans1 gives it full marks)" in problems[0]
    assert "Leave SYNTAXHINT empty" in problems[0]


def test_a_hint_that_scores_less_or_is_invalid_is_fine():
    hinted = [("ans1", "(?)^2", ["prt_ans1"])]
    assert hint_problems(_reply(0), hinted) == []
    assert hint_problems(_reply(None), hinted) == []  # invalid: the PRT didn't run


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload
        self.status_code = 200

    def json(self):
        return self._payload


def _client(monkeypatch, hint_score):
    """The question's own tests all pass; the hint's case scores `hint_score`."""
    def fake_post(url, json, timeout):
        route = url.rsplit("/", 1)[-1]
        if route == "render":
            # As STACK renders it: each box stays `[[input:ansN]]` (agents/display_check.py reads them).
            return _FakeResponse({"questionrender": "<p>[[input:ans1]]</p><p>[[input:ans10]]</p>",
                                  "questionsamplesolutiontext": ""})
        if "<testcase>9001</testcase>" in json["questionDefinition"]:
            return _FakeResponse(_reply(hint_score))
        return _FakeResponse({"results": {"1": {"fails": 0, "outcomes": {"1": {"passed": True}}}}})

    monkeypatch.setattr("agents.stack_api_client.requests.post", fake_post)
    return StackApiClient(base_url="http://fake-stack-api")


def test_check_question_refuses_a_hint_that_is_the_answer(monkeypatch):
    result = _client(monkeypatch, hint_score=1).check_question(_question())
    assert result.passed is False
    assert any("its syntax hint `(n+1)^2` is itself a correct answer" in m for m in result.messages)


def test_check_question_passes_a_hint_that_is_only_syntax(monkeypatch):
    result = _client(monkeypatch, hint_score=0).check_question(_question("(?)^2"))
    assert result.passed is True
