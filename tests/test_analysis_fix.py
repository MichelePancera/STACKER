"""agents/analysis_fix.py: what was chosen in an analysis, put right at once in one draft, and looked at a second time."""

import json
import time
from types import SimpleNamespace

import pytest

from agents import analysis_fix, analysis_run as runs, bank_analysis as a
from tests.test_analysis_run import XML, _ended, bank  # noqa: F401 - the fixture

BANK = SimpleNamespace(name="Bank", path="x", layout="native")
WRONG = "a wrong answer gets full marks"


@pytest.fixture
def chosen(bank, monkeypatch):  # noqa: F811
    """A run with one wrongly marked answer on q1 and q2, both ticked, and the author and the bank stood in for."""
    run = runs.begin("Bank")
    _ended(run)
    folder, _ = a._load(run)
    for name in ("q1", "q2"):
        a._append(f"{folder}/review.jsonl", {"path": f"U1/{name}", "by": "x", "quality": 5, "tries": [
            {"answers": [["ans1", "(x+2)^2"]], "expected": "wrong", "why": "not expanded", "outcome": "ans1 typed as (x+2)^2: full marks on all 2 variants",
             "finding": WRONG, "typed": ["(x+2)^2"], "full": 2, "variants": 2, "invalid": False}]})
    finding = next(f for f in runs.view(run)["findings"] if f["level"] == "doubt")
    a.decide(run, finding["id"], "*", "batch")
    saved, asked = [], []

    def written(request, bank, title, old_xml="", only_that=False):
        asked.append(request)
        return SimpleNamespace(succeeded=True, final_xml=old_xml.replace("</quiz>", f"<!--{len(asked)}--></quiz>"))
    monkeypatch.setattr("agents.guide_work._written", written)
    monkeypatch.setattr("agents.guide_work._client", lambda: None)
    monkeypatch.setattr("agents.guide_work._place_to_change", lambda path, *_: SimpleNamespace(current_xml=XML, branch_name=None))
    monkeypatch.setattr("agents.human_edit.describe_fields_change", lambda *_: "changed")
    monkeypatch.setattr("agents.human_edit.open_session_for_save", lambda *_, **__: _Draft("draft-1", "U1/q1"))
    monkeypatch.setattr("agents.question_bank.commit_progress", lambda session, path, xml, message: saved.append((session.branch_name, path)))
    return SimpleNamespace(run=run, folder=folder, saved=saved, asked=asked, finding=finding["id"])


import dataclasses  # noqa: E402


@dataclasses.dataclass
class _Draft:
    branch_name: str
    relative_path: str


def _done(run):
    for _ in range(200):
        if not analysis_fix.alive(run):
            return runs.view(run)
        time.sleep(0.05)
    raise AssertionError("it never ended")


def _marks(monkeypatch, *findings):
    """What STACK makes of the answer, call after call."""
    left = list(findings)
    monkeypatch.setattr(a, "try_answers", lambda xml, tries, client: [dict(t, outcome="graded", finding=left.pop(0) if left else "") for t in tries])


def test_both_go_in_one_draft_and_the_answer_is_tried_again(chosen, monkeypatch):
    _marks(monkeypatch)
    analysis_fix.fix(chosen.run, BANK)
    shown = _done(chosen.run)
    assert {branch for branch, _ in chosen.saved} == {"draft-1"} and len(chosen.saved) == 2
    assert [i["state"] for i in shown["fixes"]["items"]] == ["done", "done"]
    assert shown["fixes"]["items"][0]["checked"] == ["(x+2)^2 no longer gets full marks"]
    assert shown["chosen"] == 0 and shown["counts"]["fixed"] == 2 and shown["counts"]["doubt"] == 0
    assert "2 put right in your draft" in shown["headline"]


def test_an_answer_still_marked_wrongly_goes_back_once_and_is_then_said(chosen, monkeypatch):
    a.decide(chosen.run, chosen.finding, "U1/q2", "later")
    _marks(monkeypatch, WRONG, WRONG)
    analysis_fix.fix(chosen.run, BANK)
    item = _done(chosen.run)["fixes"]["items"][0]
    assert len(chosen.asked) == 2 and "STACK still marks these as before" in chosen.asked[1]
    assert item["checked"] == [] and "still marked as before" in item["said"]
    # Never counted as put right: it stays chosen (tester T29, 2026-12-29).
    view = runs.view(chosen.run)
    assert view["counts"]["fixed"] == 0 and view["chosen"] == 1


def test_what_the_person_said_no_to_is_told_and_asked_back(chosen, monkeypatch):
    """One fault in two findings, one ticked and one taken away: the values changed all the same (tester T29, 2026-12-29)."""
    a.decide(chosen.run, chosen.finding, "U1/q2", "later")
    words = "a: rand(5)"
    monkeypatch.setattr(analysis_fix, "_declined", lambda run, path: [(f'teaching: more variety: "{words}": try 9', words)])
    versions = [f"QUESTIONVARIABLES: {words}", "QUESTIONVARIABLES: a: rand(9)", f"QUESTIONVARIABLES: {words}; b: 1"]
    monkeypatch.setattr("agents.human_edit.fields_text_from_xml", lambda xml: versions[min(xml.count("<!--"), 2)])
    _marks(monkeypatch)
    analysis_fix.fix(chosen.run, BANK)
    item = _done(chosen.run)["fixes"]["items"][0]
    assert "said NO" in chosen.asked[0] and "Put them back word for word" in chosen.asked[1] and words in chosen.asked[1]
    assert item["said"] == ""


def test_a_hint_nobody_ticked_is_taken_out():
    old, hint = "<p>Expand.</p>", '\n[[hint title="Hint"]]<p>Write it as a product.</p>[[/hint]]'
    assert analysis_fix._no_hint_unasked(old, old + hint, ["feedback names the mistake: drops 2ax"]) == old
    assert analysis_fix._no_hint_unasked(old, old + hint, ["teaching: add a hint on the first step"]) == old + hint
    assert analysis_fix._no_hint_unasked(old + hint, old + hint, []) == old + hint


def test_one_that_fails_says_why_and_stays_chosen(chosen, monkeypatch):
    _marks(monkeypatch)
    monkeypatch.setattr("agents.guide_work._place_to_change", lambda path, *_: (_ for _ in ()).throw(ValueError("it has several drafts")) if "q1" in path
                        else SimpleNamespace(current_xml=XML, branch_name=None))
    analysis_fix.fix(chosen.run, BANK)
    shown = _done(chosen.run)
    assert {i["path"]: (i["state"], i["said"]) for i in shown["fixes"]["items"]} == {
        "U1/q1": ("failed", "it has several drafts"), "U1/q2": ("done", "")}
    assert shown["chosen"] == 1


def test_said_to_be_fine_it_is_no_longer_counted(chosen):
    a.decide(chosen.run, chosen.finding, "*", "skipped")
    shown = runs.view(chosen.run)
    assert (shown["counts"]["doubt"], shown["counts"]["fine"], shown["chosen"]) == (0, 3, 0)
    with pytest.raises(a.AnalyzeError, match="Nothing is chosen"):
        analysis_fix.fix(chosen.run, BANK)


def test_left_running_by_a_restart_it_is_not_shown_as_running(chosen):
    with open(f"{chosen.folder}/{analysis_fix.FILE}", "w", encoding="utf-8") as f:
        json.dump({"branch": "", "items": [{"key": "U1/q1", "path": "U1/q1", "file": "", "title": "q1", "new": False, "state": "writing", "said": "", "checked": []}]}, f)
    assert analysis_fix.view(chosen.run)["items"][0]["state"] == "failed"


def test_a_missing_question_is_asked_for_in_the_sets_language(chosen):
    assert analysis_fix._like_the_set(chosen.run).startswith("Write everything the student reads in the language of the set. One of its questions reads:\n")


def test_a_change_to_the_question_itself_is_told():
    """Other numbers or other words are said on the line; a new variable, or a box moved in the text, isn't one (tester T29, 2026-12-29)."""
    def changed(*parts):
        return {"parts": [{"name": name, "how": "changed", "lines": lines} for name, lines in parts], "others": []}
    slip = ("Question variables", [["=", "a: 1+rand(6); ta1: x^2;"], ["+", "slip: x^2+a^2;"]])
    box = ("Question text", [["-", "<p>Solve it.</p><p>[[input:ans1]]</p>"], ["+", "<p>Solve it.</p> <p>[[input:ans1]] [[feedback:prt1]]</p>"]])
    assert analysis_fix._itself(changed(slip, box)) == []
    numbers = ("Question variables", [["-", "a: 2+rand(5); c: a*(1+rand(4));"], ["+", "a: 2+rand(5);"], ["+", "c: a*(1+rand(4))+1;"]])
    words = ("Question text", [["-", "<p>Solve it.</p>"], ["+", "<p>Solve it in lowest terms.</p>"]])
    assert analysis_fix._itself(changed(numbers, words)) == ["what students read", "its numbers"]
    same = ("Question variables", [["-", "a: 2+rand(5); c: 3;"], ["+", "a: 2 + rand(5);"], ["+", "c: 3;"]])
    assert analysis_fix._itself(changed(same)) == [], "laid out otherwise, the same numbers"


def test_feedback_alone_never_changes_the_question_and_what_it_changed_is_asked_back(chosen, monkeypatch):
    """"Name the mistake... consider a non-integer c": the draft came with other numbers and was thrown away (tester T29, 2026-12-31)."""
    named = "teaching: feedback names the mistake: say why a*c is wrong. Consider a non-integer c"
    assert analysis_fix._feedback_only([named, "a wrong answer gets no feedback: 2*8"])
    assert not analysis_fix._feedback_only([named, "a wrong answer gets full marks: (x+2)^2"])
    assert not analysis_fix._feedback_only(["teaching: one step a part: split it"]), "asked for by its own name, it may"
    a.decide(chosen.run, chosen.finding, "U1/q2", "later")
    monkeypatch.setattr(analysis_fix, "_feedback_only", lambda what: True)
    touched = [["its numbers"], []]
    monkeypatch.setattr(analysis_fix, "_itself", lambda changes: touched.pop(0) if touched else [])
    _marks(monkeypatch)
    analysis_fix.fix(chosen.run, BANK)
    item = _done(chosen.run)["fixes"]["items"][0]
    assert "stays exactly as it is" in chosen.asked[0] and "its numbers changed, and nobody asked for that" in chosen.asked[1]
    assert item["said"] == "" and item["state"] == "done"
