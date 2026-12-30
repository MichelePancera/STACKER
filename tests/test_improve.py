"""agents/improve.py: Improve on one question or several: what is found is ticked, put right, and each question gets its plan."""

from types import SimpleNamespace

import pytest

from agents import analysis_fix, analysis_run as runs, bank_analysis as a, improve
from tests.test_analysis_fix import _done
from tests.test_analysis_run import XML, _ended, bank  # noqa: F401 - the fixture

PLAN = "\n".join(f"{name}: something" for name in
                 ("GOAL", "DESCRIPTION", "STRUCTURE", "RANDOMIZATION", "ANSWER TESTS", "FEEDBACK", "IMPLEMENTATION NOTES", "KEYWORDS"))
FILES = ["U1/q1/q1.xml", "U1/q2/q2.xml"]


@pytest.fixture
def pressed(bank, monkeypatch):  # noqa: F811
    """A bank where q1 is on a draft with a plan and q2 is in the bank without; the AI finds one thing in q1 and nothing in q2."""
    known = SimpleNamespace(name="Bank", path="x", layout="native")
    monkeypatch.setattr("agents.question_banks.resolve_bank", lambda name: known)
    targets = {FILES[0]: SimpleNamespace(branch_name="draft-9", current_xml=XML), FILES[1]: SimpleNamespace(branch_name=None, current_xml=XML)}
    monkeypatch.setattr("agents.human_edit.save_targets_for_questions", lambda files, **_: {f: [targets[f]] for f in files})
    monkeypatch.setattr("agents.question_bank.read_plan_at", lambda root, layout, file, ref, fetch=True: "GOAL: old" if file == FILES[0] else "")
    monkeypatch.setattr("agents.guide_work._place_to_change", lambda path, *_: targets[path])
    monkeypatch.setattr("agents.guide_work._client", lambda: None)
    monkeypatch.setattr("agents.guide_work._written", lambda request, bank, title, old_xml="", only_that=False:
                        SimpleNamespace(succeeded=True, final_xml=old_xml.replace("</quiz>", "<!--better--></quiz>")))
    monkeypatch.setattr("agents.human_edit.describe_fields_change", lambda *_: "changed")
    saved, asked = {}, []

    def ask(agent, system, message):
        asked.append(agent)
        if agent == "description_keeper":
            return PLAN.replace("GOAL:", "**GOAL:**")
        return "\n".join(f"=== {key}\nQUALITY | {3 if first else 5} | It works.\nPROBLEMS | none\n"
                         "TEACHING | \"Differentiate\" | Name the slip in the feedback | feedback names the mistake\nUNDERSTANDING | partly | x"
                         for key, first in [(k, "U1/q1" in message.split(k, 1)[1][:200]) for k in __import__("re").findall(r"^=== (A\d+)", message, 8)])
    monkeypatch.setattr(a, "ask_agent", ask)
    monkeypatch.setattr("agents.description_keeper.ask_model", lambda plan, change: {"description": plan + " and new", "why": "it changed"})
    monkeypatch.setattr("agents.human_edit.open_session_for_save", lambda place, path, **_: _Draft(place.branch_name or "draft-new", path))
    monkeypatch.setattr("agents.question_bank.commit_progress",
                        lambda session, path, xml, message, plan_content=None: saved.update({path: (session.branch_name, "better" in xml, plan_content)}))
    return SimpleNamespace(bank=known, saved=saved, asked=asked)


import dataclasses  # noqa: E402


@dataclasses.dataclass
class _Draft:
    branch_name: str
    relative_path: str


def test_what_is_found_comes_ticked_and_an_idea_for_a_good_question_does_not(pressed):
    shown = _ended(improve.begin("Bank", FILES))
    assert [p["id"] for p in shown["parts"]] == ["check", "reading"] or [p["id"] for p in shown["parts"]] == ["check", "variants", "reading"]
    assert set(pressed.asked) <= {"analysis_reviewer", "marking_judge"}, "no groups, nothing missing: it isn't a set"
    said = {q["path"]: q["decision"] for f in shown["findings"] for q in f["questions"]}
    assert said == {"U1/q1": "batch", "U1/q2": ""}
    assert shown["improve"] == {"plans": [{"path": "U1/q2", "name": "Worked example", "state": "write"}], "drafts": ["U1/q1"]}
    assert shown["chosen"] == 2, "one to change, one that only needs its plan"


def test_a_good_question_read_while_the_rest_is_ticked_is_not_ticked(pressed, monkeypatch):
    """Its reading came in between the two looks at the run, and Improve would have changed it (2026-12-30)."""
    run = improve.begin("Bank", FILES)
    _ended(run)
    ticked = []
    jsonl = a._jsonl
    monkeypatch.setattr(a, "_jsonl", lambda path: [] if path.endswith(("review.jsonl", "decisions.jsonl")) else jsonl(path))
    monkeypatch.setattr(a, "findings", lambda _: [{"id": "F1", "track": "teaching", "kind": "teaching: feedback names the mistake", "paths": ["U1/q2"]}])
    monkeypatch.setattr(a, "decide", lambda *said: ticked.append(said))
    improve.tick(run)
    assert ticked == []


def test_what_would_change_the_question_itself_is_not_ticked():
    """A lecturer who left everything as it came got other numbers in a question they liked (tester T29, 2026-12-29)."""
    assert improve.changes_the_question({"kind": "teaching: feedback names the mistake; randomisation changes the outcome"})
    assert improve.changes_the_question({"kind": "teaching: clear wording"})
    assert not improve.changes_the_question({"kind": "a wrong answer gets full marks"})
    assert not improve.changes_the_question({"kind": "teaching: feedback names the mistake"})


def test_the_change_goes_on_the_questions_own_draft_and_the_plans_with_them(pressed):
    run = improve.begin("Bank", FILES)
    _ended(run)
    analysis_fix.fix(run, pressed.bank)
    shown = _done(run)
    assert [i["state"] for i in shown["fixes"]["items"]] == ["done", "done"], shown["fixes"]
    assert pressed.saved[FILES[0]] == ("draft-9", True, "GOAL: old and new\n")
    branch, changed, plan = pressed.saved[FILES[1]]
    assert (branch, changed) == ("draft-new", False) and plan.startswith("GOAL: something")
    assert shown["chosen"] == 0 and shown["improve"]["plans"][0]["state"] == "done"


def test_what_nobody_checked_is_listed_and_left_to_the_person(pressed, monkeypatch):
    """Improve ticked "other remarks by the AI, not checked", most of them said above already (testers T29 and T32, 2026-12-30)."""
    asked = a.ask_agent
    monkeypatch.setattr(a, "ask_agent", lambda *args: asked(*args).replace(
        "PROBLEMS | none", "PROBLEMS | no feedback on a wrong answer; the title and the wording disagree"))
    shown = _ended(improve.begin("Bank", FILES))
    remark = next(f for f in shown["findings"] if f["title"].lower().startswith("other remarks"))
    assert [q["decision"] for q in remark["questions"]] == [""]
    assert "disagree" in remark["questions"][0]["detail"] and "no feedback" not in remark["questions"][0]["detail"]


def test_a_remark_another_finding_makes_is_said_once():
    reading = {"problems": ["No PRT feedback for a wrong answer", "the general feedback is empty", "easy to guess", "the plot cuts the crossing off"],
               "tries": [{"finding": "a wrong answer gets no feedback"}], "teaching": [{"rule": "randomisation changes the outcome"}]}
    assert a._not_said_already(reading) == ["the general feedback is empty", "the plot cuts the crossing off"]
    assert a._not_said_already({"problems": ["easy to guess"]}) == ["easy to guess"]


def test_the_persons_untick_holds(pressed):
    run = improve.begin("Bank", FILES)
    shown = _ended(run)
    improve.choose_plan(run, "U1/q2", False)
    a.decide(run, shown["findings"][0]["id"], "U1/q1", "later")
    improve.tick(run)
    assert runs.view(run)["chosen"] == 0


def test_a_plan_that_cannot_be_written_never_holds_back_the_change(pressed, monkeypatch):
    run = improve.begin("Bank", FILES)
    _ended(run)
    monkeypatch.setattr("agents.description_keeper.ask_model", lambda *_: (_ for _ in ()).throw(ValueError("no answer")))
    analysis_fix.fix(run, pressed.bank)
    _done(run)
    assert pressed.saved[FILES[0]] == ("draft-9", True, None)


def test_a_plan_with_a_section_missing_is_asked_for_again_then_refused():
    asked = []
    with pytest.raises(ValueError):
        improve.plan_for(XML, ask=lambda agent, system, message: asked.append(message) or "GOAL: only this")
    assert len(asked) == 2 and "missing: DESCRIPTION" in asked[1]


def test_too_many_or_none_are_refused_in_words():
    for files in ([], [f"q{n}.xml" for n in range(improve.MOST + 1)]):
        with pytest.raises(a.AnalyzeError):
            improve.begin("Bank", files)


def test_the_runs_name_of_a_file():
    assert improve.run_path("U1/q1/q1.xml", "native") == "U1/q1"
    assert improve.run_path("U1/q1.xml", "native") == "U1/q1"
    assert improve.run_path("U1/q1/q1.xml", "gitsync") == "U1/q1/q1"
