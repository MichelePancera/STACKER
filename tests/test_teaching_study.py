"""
agents/teaching_study.py (2026-12-29): the whole set studied as teaching, from what each question tells a wrong answer
to the report's first section. No model and no engine: the reader's reply is written by the test.
"""

import json
import re

import pytest

from agents import bank_analysis as a
from agents import teaching_study as t
from tests.test_bank_analysis import XML, _bank

GROUPS = [{"id": "G1", "title": "Derivatives", "goal": "Differentiate.", "kind": "sequence", "paths": ["U1/a", "U1/b"]}]
REPLY = """PICTURE | Three short exercises. The student carries out the rule each time, and only #2 asks for more
DEMAND | procedure | 1-2
DEMAND | reason | 3
LEARNS | G1 | Differentiate a polynomial | That they know when the rule applies
LEARNS | rest | Say why | How to compute
MISTAKE | Leaving the constant in | 1,2 | not answered | Only that it is wrong.
STRONG | Every question is random.
ADVICE | feedback | 1,2 | A student who keeps the constant isn't told so. | Recognise it in #1 and say which term is off.
ADVICE | balance |  | All of it is computing. | Ask for a reason once a group.
"""


@pytest.fixture
def run(tmp_path):
    home = str(tmp_path / "runs")
    bank = _bank(tmp_path / "b", {"U1/a": XML, "U1/b": XML, "U2/c": XML})
    name = re.search(r"Run `([^`]+)`", a.start(path=bank, home=home)).group(1)
    folder = tmp_path / "runs" / name
    (folder / "groups.json").write_text(json.dumps(GROUPS), encoding="utf-8")
    return name, home, folder


def _reply(folder, text):
    (folder / "teaching" / "reply.md").write_text(text, encoding="utf-8")


def test_the_reader_gets_every_question_once_with_what_a_wrong_answer_is_told(run):
    name, home, folder = run
    said = t.study_brief(name, outline="1. Derivatives.", home=home)
    assert "reply.md" in said and "`study_apply`" in said
    shown = (folder / "teaching" / "set.md").read_text(encoding="utf-8")
    assert re.findall(r"^(\d)\. (U\S+)", shown, re.M) == [("1", "U1/a"), ("2", "U1/b"), ("3", "U2/c")]
    assert "=== G1" in shown and "=== rest" in shown, "a question in no group is studied too"
    assert shown.count("a wrong answer is told:") == 3 and "THE COURSE'S OUTLINE (from the teacher):\n1. Derivatives." in shown


def test_what_stack_says_by_itself_counts_as_told_unless_the_node_is_quiet():
    from agents.group_review import _parse
    told = lambda test, quiet: t._told(_parse(  # noqa: E731
        f"<quiz><question type='stack'><prt><name>prt1</name><node><name>0</name><answertest>{test}</answertest><quiet>{quiet}</quiet>"
        "<truescore>1</truescore><truefeedback><text>Well done</text></truefeedback><falsescore>0</falsescore>"
        "<falsefeedback><text>Look at the sign</text></falsefeedback></node></prt></question></quiz>"))
    assert told("FacForm", 0) == ["(STACK itself says when it isn't factored)", "Look at the sign"]
    assert told("FacForm", 1) == told("AlgEquiv", 0) == ["Look at the sign"], "praise for a right answer isn't what a wrong one is told"


def test_the_study_opens_the_report_with_names_for_numbers_and_an_id_to_decide_on(run, monkeypatch):
    name, home, folder = run
    monkeypatch.setattr("agents.authoring_loop.check_with_engine", __import__("tests.test_bank_analysis", fromlist=["_engine"])._engine({}))
    a.check_next(name, client=None, home=home)
    t.study_brief(name, home=home)
    _reply(folder, REPLY)
    assert "2 pieces of advice, 1 usual mistakes (0 answered), 2 groups" in t.study_apply(name, home=home)
    report = a.summary(name, home)
    assert report.index("### As teaching") < report.index("### By group")
    assert "only `b` asks for more." in report and "#1" not in report
    assert "- Carry out a known method: 2 of 3" in report and "- Never asked: remember a fact; " in report
    number = re.search(r"isn't told so\. \((F\d+)\)", report).group(1)
    assert "**Balance**: All of it is computing.\n" in report, "advice about no question has nothing to decide on"
    assert "A student who does it can: Differentiate a polynomial." in report
    assert "batch for 2 question(s)" in a.decide(name, number, "*", "batch", home=home)


@pytest.mark.parametrize("line, why", [
    ("DEMAND | reason | 3", "no DEMAND line has question 3"), ("LEARNS | rest | Say why | How to compute", "no LEARNS line for rest"),
    ("PICTURE | Three short exercises. The student carries out the rule each time, and only #2 asks for more", "no PICTURE line")])
def test_an_answer_that_leaves_something_out_is_asked_again(run, line, why):
    name, home, folder = run
    t.study_brief(name, home=home)
    _reply(folder, REPLY.replace(line, ""))
    with pytest.raises(a.AnalyzeError, match=why):
        t.study_apply(name, home=home)


def test_the_app_asks_once_more_with_what_to_fix(run):
    name, home, _folder = run
    asked = []

    def ask(agent, _system, message):
        asked.append(message)
        return REPLY if len(asked) > 1 else "PICTURE | Nice."
    assert "2 pieces of advice" in t.study_in_app(name, ask=ask, home=home)
    assert len(asked) == 2 and "IT DIDN'T READ" in asked[1]


def test_a_set_too_big_to_read_is_picked_evenly_and_said(run, monkeypatch):
    name, home, folder = run
    monkeypatch.setattr(t, "MOST_QUESTIONS", 1)
    t.study_brief(name, home=home)
    assert "Too many to show" in (folder / "teaching" / "set.md").read_text(encoding="utf-8")
    assert t._some(list("abcdefghij"), 0.3) == ["a", "e", "j"] or t._some(list("abcdefghij"), 0.3)[::2] == ["a", "j"]


def test_a_group_called_by_its_name_is_that_group():
    """`Algebra` for G1 threw the whole study away, for two testers out of two (T05 and T24, 2026-12-30)."""
    lines = [l for l in REPLY.splitlines() if not l.startswith("LEARNS")]
    text = "\n".join(lines + ["LEARNS | Algebra | Expand | Why", "LEARNS | G2 calculus | Differentiate | Why", "LEARNS | derivatives | One rule | -"])
    study = t.read_study(text, 3, ["G1", "G2"], {"algebra": "G1", "calculus": "G2"})
    assert {g: said["can"] for g, said in study["learns"].items()} == {"G1": "Expand", "G2": "Differentiate"}


def test_the_second_time_a_line_that_doesnt_read_is_left_out_and_no_one_reads_the_codes_words(run):
    """T52, 2026-12-31: "the positions `none: no question uses negative numbers` aren't numbers like `3,4`" was on a teacher's page."""
    name, home, folder = run
    bad = REPLY + "\nADVICE | coverage | the last ones | x | y"
    t.study_brief(name, home=home)
    _reply(folder, bad)
    with pytest.raises(a.AnalyzeError, match="aren't numbers|isn't a kind"):
        t.study_apply(name, home=home)
    assert "2 pieces of advice" in t.study_in_app(name, ask=lambda *_: bad, home=home)
    with pytest.raises(a.AnalyzeError, match="couldn't be read, twice"):
        t.study_in_app(name, ask=lambda *_: "Nice set.", home=home)


def test_what_no_question_asks_has_no_place():
    assert t._numbers("none: no question uses negative numbers", 5) == [] and t._numbers("1, 3-4", 5) == [1, 3, 4]
