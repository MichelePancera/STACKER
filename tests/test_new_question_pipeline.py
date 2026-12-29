"""
A whole New question sitting, headless, with no model (2026-10-07, web app
phase 1 step 3): the REAL pipeline (agents/new_question.py, through
agents/planned_authoring.py: branch, plan, build, review, merge) driven by
the scripted responses and STACK check of webapp/server/scripted_sitting.py,
on a throwaway bank (tests/conftest.py's `bank`, with the stand-in GitHub
answering `gh`), with the person's side fed through the same AgentRun the
web app uses (agents/app_service.py, agents/ui_bridge.py).

What these pin down, end to end:
- main: description, Build it, review with one mark to confirm; Add to bank
  without confirming it is refused and the review keeps waiting; with it
  confirmed, the question is merged into main, the mark adopted.
- Keep as draft: the branch and its pull request stay; nothing on main.
- Discard + "yes": the branch is deleted, the pull request closed.
- Ask for changes: the Planner sends the draft back, round 2 builds a draft
  with no marks to confirm, Add to bank merges it.
- The records a front end draws from, in order, and which prompt is open
  at each step (chat / yes_no).
"""

import json
import subprocess
import time

import pytest

from agents import question_bank
from agents.app_service import AgentRun
from agents.interface_decision import InterfaceDecision
from agents.session import new_session
from webapp.server.scripted_sitting import (
    CHANGES_DESCRIPTION, CHANGES_REQUEST, DESCRIPTION, DESCRIPTION_MAIN, PLANNER_DRAFT_REPLY,
    PLANNER_OPENING, REVIEW_OPENING, REVIEW_OPENING_ROUND_2, standin_new_question_pipeline,
)
from webapp.server.standin import StandinGitHub

BANK_NAME = "Test bank"
SAVE_PATH = "algebra/factorise_monic_quadratic.xml"
# Where a new question lands in a native bank: a folder of its own (agents/question_bank.py's _nest_new_question_path).
QUESTION = "questions/algebra/factorise_monic_quadratic/factorise_monic_quadratic.xml"
THE_MARK = ("4", "prt_ans1")  # the one mark round 1 asks to confirm: test 4, the expanded form


@pytest.fixture
def sitting_bank(bank, tmp_path, monkeypatch):
    """The test bank, configured by name, with the stand-in GitHub answering every `gh` call."""
    (tmp_path / "question_banks.json").write_text(
        json.dumps([{"name": BANK_NAME, "path": bank, "layout": "native"}]), encoding="utf-8")
    github = StandinGitHub(str(tmp_path))
    real_run = question_bank._run
    monkeypatch.setattr(question_bank, "_run", lambda args, cwd: (
        github.answer(list(args[1:]), cwd, real_run) if args and args[0] == "gh" else real_run(args, cwd)))
    return bank, github


class _Sitting:
    """An AgentRun on the scripted new-question pipeline, as the web app starts one, plus the waits a test needs."""

    def __init__(self, tmp_path):
        session = new_session(log_path=str(tmp_path / "sitting.jsonl"))
        self.run = AgentRun(session, pipeline=standin_new_question_pipeline(BANK_NAME, SAVE_PATH))
        self.prompts = []  # the kind of each prompt the run opened, in order
        self.run.start()

    # The waits are generous: a step takes up to ~36 s here alone, and the whole suite in parallel (-n auto,
    # tools/affected_tests.py) pushed six of these tests past 60 s on 2026-11-26/27 with nothing wrong. They
    # only bound how long a hung run is waited for.
    def next_prompt(self, timeout: float = 240.0) -> str:
        """Wait for the run's next prompt and return its kind ("chat", "build_pause", "yes_no")."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.run.awaiting:
                self.prompts.append(self.run.prompt_kind)
                return self.run.prompt_kind
            if self.run.finished:
                raise AssertionError(f"the run ended instead of asking: {self.run.error!r}\n{self.run.traceback}")
            time.sleep(0.02)
        raise AssertionError("the run never reached its next prompt")

    def finish(self, timeout: float = 240.0):
        deadline = time.time() + timeout
        while not self.run.finished and time.time() < deadline:
            time.sleep(0.02)
        assert self.run.finished, "the run never ended"
        assert self.run.error is None, self.run.traceback
        return self.run.result

    def records(self, event: str = None, agent: str = None) -> list:
        return [r for r in self.run.records()
                if (event is None or r["event"] == event) and (agent is None or r["agent"] == agent)]

    def plan_and_build(self, description: str) -> None:
        """The person's side up to the first review: describe the question, then press Build it."""
        assert self.next_prompt() == "chat"
        assert self.run.reply(description)
        assert self.next_prompt() == "chat"
        assert self.run.build_it()
        assert self.next_prompt() == "chat"  # the first review


def _git(bank: str, *args) -> str:
    return subprocess.run(["git", *args], cwd=bank, capture_output=True, text=True, encoding="utf-8").stdout


def _on_main(bank: str) -> str:
    """The question as it is on the bank's main branch (empty when it isn't there)."""
    _git(bank, "fetch", "--quiet", "--prune", "origin")
    return _git(bank, "show", f"origin/main:{QUESTION}")


def _remote_branches(bank: str) -> list:
    return [line.split("refs/heads/")[-1] for line in _git(bank, "ls-remote", "--heads", "origin").splitlines()]


def test_main_add_to_bank_needs_the_mark_confirmed_then_merges_it(sitting_bank, tmp_path, monkeypatch):
    bank, github = sitting_bank
    # Each push of the draft's branch, by its newest commit: the approval's own commits (decision,
    # description, review mark) never go up alone; the merge's one push sends them (Michele's Add to
    # bank of 2026-11-29: 41 s, most of it round trips to GitHub).
    from agents import question_bank
    pushed_tips, real_push = [], question_bank._push_branch
    monkeypatch.setattr(question_bank, "_push_branch", lambda branch, cwd: (
        pushed_tips.append(_git(cwd, "log", "-1", "--format=%s", branch).strip()), real_push(branch, cwd))[-1])
    sitting = _Sitting(tmp_path)
    sitting.plan_and_build(DESCRIPTION)

    # The first review, as data: the draft passed, with one mark to confirm.
    (ready,) = sitting.records("review_ready")
    assert ready["round"] == 1 and ready["build_passed"] is True
    assert [(o["testcase"], o["prt_name"], o["observed_score"]) for o in ready["observations"]] == [("4", "prt_ans1", "1")]

    # Add to bank without the mark confirmed: refused, and the review keeps waiting.
    assert sitting.run.send_decision(InterfaceDecision("APPROVE"), said="Add to bank")
    assert sitting.next_prompt() == "chat"
    (refused,) = sitting.records("decision_refused")
    assert "1 mark still to confirm" in refused["message"]
    assert _on_main(bank) == ""

    # With it confirmed: merged.
    assert sitting.run.send_decision(InterfaceDecision("APPROVE", {THE_MARK: "intended"}), said="Add to bank")
    result = sitting.finish()

    assert result.stopped_reason == "approved"
    merged = _on_main(bank)
    assert "Factorise" in merged and "ATFacForm" not in merged
    # The confirmed mark was adopted: test 4 now expects the full marks it gets.
    test_4 = merged[merged.index("<testcase>4</testcase>"):]
    assert "<expectedscore>1.0000000</expectedscore>" in test_4[:test_4.index("</qtest>")]
    on_main = _git(bank, "log", "origin/main", "--format=%s")
    approval = ["Planner: review decision reached", "Planner: final description written", "Reviewed: "]
    assert all(subject in on_main for subject in approval)
    assert not [tip for tip in pushed_tips if tip.startswith(tuple(approval))], pushed_tips
    assert on_main.startswith("Merge pull request #"), "merged here, GitHub's own message"
    github.notice_pushed_merges(bank)  # GitHub marks a pushed merge's PR merged on its own
    assert all(pr["state"] == "MERGED" for pr in github.prs.values())
    (ended,) = sitting.records("question_session_ended")
    assert ended["stopped_reason"] == "approved"
    assert sitting.prompts == ["chat", "chat", "chat", "chat"]

    # The transcript a front end draws from: the Planner's words, the thinking
    # with its seconds, the build, the review, the decision, in that order.
    planner_said = [r["message"] for r in sitting.records("message", agent="planner")]
    assert planner_said[:2] == [PLANNER_OPENING, PLANNER_DRAFT_REPLY]
    assert "Plan locked in — the build is starting." in planner_said
    assert REVIEW_OPENING in planner_said
    assert all(r.get("seconds") for r in sitting.records("thinking"))
    assert [r["message"] for r in sitting.records("final_description")] == [DESCRIPTION_MAIN]
    order = [(r["agent"], r["event"]) for r in sitting.run.records()
             if r["event"] in ("new_question", "question_preview", "tool_call", "draft_ready", "review_ready",
                               "decision_refused", "review_decision", "qtest_expectations_adopted",
                               "final_description", "pr_merged", "question_session_ended")]
    assert order == [
        # The Planner's two calls: save_plan_draft with its first draft, then finalize_plan. No Retriever call:
        # ours' docs desk takes its place, as ours' pipeline file says (in the app since 2026-11-26).
        ("pipeline", "new_question"), ("planner", "question_preview"), ("planner", "tool_call"), ("planner", "tool_call"),
        ("pipeline", "review_ready"), ("planner", "draft_ready"),
        ("interface", "decision_refused"), ("interface", "review_decision"),
        ("pipeline", "qtest_expectations_adopted"), ("planner", "final_description"),
        ("pipeline", "pr_merged"), ("pipeline", "question_session_ended"),
    ]


def test_a_sitting_started_with_a_first_message_makes_one_planner_call_not_two(sitting_bank, tmp_path, monkeypatch):
    # Michele's chat of 2026-11-30: started by the Guide's hand-over, the Planner opened on the file name alone
    # ("The path suggests a question about..."), then the hand-over arrived and it answered again. Now the
    # opening rides on the first message: one call, which reads both, after the hand-over's line.
    from agents import planning_session
    from webapp.server.conversations import GUIDE_HAND_OVER_NEW
    from webapp.server.run_host import HANDED_BY_THE_GUIDE, HANDED_OVER_LINE, InProcessRunHost
    told, real_turn = [], planning_session.plan_turn
    monkeypatch.setattr(planning_session, "plan_turn",
                        lambda backend, history, message, **kw: (told.append(message), real_turn(backend, history, message, **kw))[-1])
    host = InProcessRunHost(new_session=lambda: new_session(log_path=str(tmp_path / "sitting.jsonl")))
    sitting_id = host.create("account", "workspace", pipeline=standin_new_question_pipeline(BANK_NAME, SAVE_PATH))
    host.start(sitting_id, first_reply=GUIDE_HAND_OVER_NEW.format(request=DESCRIPTION), first_sender=HANDED_BY_THE_GUIDE)
    run = host.sitting(sitting_id).run

    deadline = time.time() + 240
    while not (run.awaiting and [r for r in run.records() if r["agent"] == "planner" and r["event"] == "message"]):
        assert not run.finished, run.traceback
        assert time.time() < deadline, "the Planner never answered"
        time.sleep(0.02)

    (call,) = told
    assert "to be saved as" in call and DESCRIPTION in call  # the opening and the person's words, together
    # What was asked is there: never "ask what the question should do", nor "confirm the name" (Michele, 2026-12-28).
    assert "Nothing is asked yet" not in call and "confirm" not in call.split(DESCRIPTION)[0]
    said = [(r["event"], r["message"]) for r in run.records()
            if r["event"] == "handed_over" or (r["agent"] == "planner" and r["event"] == "message")]
    assert said == [("handed_over", HANDED_OVER_LINE), ("message", PLANNER_DRAFT_REPLY)]
    assert not run.first_message_coming.is_set()  # sent: none on its way any more
    run.stop()


def test_keep_as_draft_leaves_the_branch_and_its_pull_request(sitting_bank, tmp_path):
    bank, github = sitting_bank
    sitting = _Sitting(tmp_path)
    sitting.plan_and_build(DESCRIPTION)

    assert sitting.run.send_decision(InterfaceDecision("PAUSE"), said="Keep as draft")
    result = sitting.finish()

    assert result.stopped_reason == "paused"
    assert _on_main(bank) == ""
    (pr,) = github.prs.values()
    assert pr["state"] == "OPEN" and pr["headRefName"] in _remote_branches(bank)
    assert sitting.records("question_session_ended")[0]["stopped_reason"] == "paused"


def test_discard_and_yes_deletes_the_branch(sitting_bank, tmp_path):
    bank, github = sitting_bank
    sitting = _Sitting(tmp_path)
    sitting.plan_and_build(DESCRIPTION)

    assert sitting.run.send_decision(InterfaceDecision("ABANDON"), said="Discard")
    assert sitting.next_prompt() == "yes_no"  # "Delete the whole branch instead?"
    assert sitting.run.answer("yes", said="Delete the draft")
    result = sitting.finish()

    assert result.stopped_reason == "abandoned_after_review"
    (pr,) = github.prs.values()
    assert pr["state"] == "CLOSED" and pr["headRefName"] not in _remote_branches(bank)
    assert _remote_branches(bank) == ["main"]
    assert [r["event"] for r in sitting.records(agent="pipeline")][-3:] == [
        "pr_closed", "branch_deleted", "question_session_ended"]


def test_a_question_given_up_by_mistake_can_be_kept(sitting_bank, tmp_path):
    """The Planner misread "leave it" as giving up: both answers threw the work away (2026-12-29)."""
    bank, github = sitting_bank
    sitting = _Sitting(tmp_path)
    sitting.plan_and_build(DESCRIPTION)

    assert sitting.run.send_decision(InterfaceDecision("ABANDON"), said="Discard")
    assert sitting.next_prompt() == "yes_no"
    assert sitting.run.reply("Keep the draft")
    result = sitting.finish()

    assert result.stopped_reason == "paused"
    (pr,) = github.prs.values()
    assert pr["state"] == "OPEN" and pr["headRefName"] in _remote_branches(bank)
    assert not sitting.records("abandoned")


def test_ask_for_changes_builds_a_second_round_then_adds_it(sitting_bank, tmp_path):
    bank, _ = sitting_bank
    sitting = _Sitting(tmp_path)
    # The word "changes" in the description picks this script ("auto", as on the stand-in server).
    sitting.plan_and_build(CHANGES_DESCRIPTION)

    assert sitting.run.reply(CHANGES_REQUEST)
    assert sitting.next_prompt() == "chat"  # the second review

    first, second = sitting.records("review_ready")
    assert len(first["observations"]) == 1
    assert second["round"] == 2 and second["build_passed"] is True and second["observations"] == []
    assert REVIEW_OPENING_ROUND_2 in [r["message"] for r in sitting.records("message", agent="planner")]

    assert sitting.run.send_decision(InterfaceDecision("APPROVE"), said="Add to bank")
    result = sitting.finish()

    assert result.stopped_reason == "approved" and result.rounds_used == 2
    assert "ATFacForm" in _on_main(bank)
    assert sitting.prompts == ["chat", "chat", "chat", "chat"]


# --- Through the API on the stand-in server (the UI restructure, 2026-10-30) ---------------------------


@pytest.fixture
def standin(tmp_path, monkeypatch):
    """The stand-in server (its New question runs this same scripted pipeline), its globals put back after."""
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from agents import editor_store
    from webapp.server.standin import create_standin_app
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    folder = tmp_path / "standin"
    folder.mkdir()
    app = create_standin_app(str(folder))
    return SimpleNamespace(client=TestClient(app, client=("127.0.0.1", 50000)), app=app,
                           github=app.state.standin_github, bank=str(folder / "native" / "bank"))


def _until(condition, timeout=120.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.05)
    return False


def test_without_an_ai_key_the_ai_road_is_refused_and_nothing_starts(standin):
    """Found reading the code for the UI restructure: the page preselected the AI road, and nothing here checked."""
    from agents.new_question import NO_AI_KEY
    standin.app.state.has_ai_key = lambda: False
    answer = standin.client.post("/api/new-question", json={"bank_name": "Stand-in bank", "description": DESCRIPTION})
    assert answer.status_code == 422 and answer.json()["detail"] == NO_AI_KEY
    assert "write it yourself" in NO_AI_KEY
    assert standin.client.get("/api/sittings").json()["sittings"] == []
    assert [b for b in _remote_branches(standin.bank) if b != "main"] == [], "no draft was made"


def test_change_with_the_ai_drafts_the_bank_question_itself_and_files_no_issue(standin):
    client, host = standin.client, standin.app.state.host
    path = "algebra/sum_of_two_integers/sum_of_two_integers.xml"
    issues_before = len(standin.github.issues)
    answer = client.post("/api/new-question", json={"bank_name": "Stand-in bank", "change_path": path,
                                                    "description": "Say why a wrong answer is wrong."})
    assert answer.status_code == 201, answer.text
    sitting = answer.json()["id"]

    def said(text):
        return any(text in str(e.data.get("message", "")) for e in host.events_after(sitting, 0))

    # The sitting names its question once its own thread has written its first record, which can be
    # after the answer to the POST: wait for it (it raced on GitHub, 2026-12-01).
    assert _until(lambda: host.state(sitting)["conversation"]["question"].get("relative_path"))
    question = host.state(sitting)["conversation"]["question"]
    assert question["relative_path"] == path and question["change"] is True, "the page says Changing:, not New:"

    assert _until(lambda: said(f"Starting an editing session for {path}")), "the bank's question, on a fresh draft"
    assert _until(lambda: said("Say why a wrong answer is wrong.")), "the change reaches the Planner first"
    assert _until(lambda: (host.state(sitting)["conversation"]["question"].get("branch_name") or "").startswith(
        "question-edit/")), "the Planner works on the draft of that question"
    assert host.state(sitting)["conversation"]["question"]["change"] is True
    assert not said("Starting a new question"), "not a new question"
    assert len(standin.github.issues) == issues_before, "no issue filed, as + New question files none"
    client.post(f"/api/sittings/{sitting}/commands", json={"type": "stop", "client_id": "stop-1"})


def test_change_with_the_ai_is_refused_for_a_question_not_in_the_bank_or_with_a_draft_open(standin):
    client = standin.client
    nowhere = client.post("/api/new-question", json={"bank_name": "Stand-in bank", "change_path": "algebra/nope/nope.xml",
                                                     "description": "Make it harder."})
    assert nowhere.status_code == 422 and "isn't in your bank" in nowhere.json()["detail"]
    # A draft already open on the question (an issue's Start working on this): a second couldn't go in beside it.
    path = "algebra/sum_of_two_integers/sum_of_two_integers.xml"
    number = next(r["number"] for r in client.get("/api/banks/Stand-in bank/requests").json()["requests"]
                  if r["title"].startswith("Sum of two integers"))
    assert client.post(f"/api/banks/Stand-in bank/requests/{number}/start", json={"mode": "EDIT", "path": path}).status_code == 201
    busy = client.post("/api/new-question", json={"bank_name": "Stand-in bank", "change_path": path,
                                                  "description": "Make it harder."})
    assert busy.status_code == 409 and "already has a draft" in busy.json()["detail"]
    empty = client.post("/api/new-question", json={"bank_name": "Stand-in bank", "change_path": path, "description": " "})
    assert empty.status_code == 422 and empty.json()["detail"] == "Say what to change first."
    assert client.get("/api/sittings").json()["sittings"] == []


def test_the_students_try_the_passing_draft_in_the_runs_context_and_a_note_ends_with_its_question(
        sitting_bank, tmp_path, monkeypatch):
    """
    T6 and B4 of the review of 2026-10-22, on the real pipeline: tests/conftest.py's
    no_students_unless_asked switches the students off everywhere else, so nothing
    checked that a passing build really runs them, with the run's own context in
    their thread, and that their findings reach the review. And a note still
    waiting when the question's session ends is closed, so the next question's
    agents never read it.
    """
    from agents import agent_notes, run_context, students
    from agents.session import current_session
    from tests.conftest import FakeResponse
    # Its scripted student reports at once: the report's floor has its own tests (tests/test_students.py).
    monkeypatch.setattr(students, "_report_refusal", lambda *args: "")

    seen = {}

    class Breaker:
        def generate(self, **kwargs):
            seen["context"] = (agent_notes.current_box(), run_context.current_run(), current_session())
            seen["tools"] = [tool["name"] for tool in kwargs["tools"]]
            kwargs["tool_executor"]("report_findings", {"findings": [
                {"variant": 1, "answers": {}, "what_happened": "the hint names the method", "why_wrong": "gives it away"}]})
            return FakeResponse(text="", agent_label=kwargs["agent_label"])

    monkeypatch.setattr(students, "build_backends", lambda: {"breaker": Breaker()})
    sitting = _Sitting(tmp_path)
    sitting.plan_and_build(DESCRIPTION)

    (ready,) = sitting.records("review_ready")
    assert [(f["number"], f["student"], f["why_wrong"]) for f in ready["findings"]] == [("F1", "breaker", "gives it away")]
    box, run, session = seen["context"]
    assert box is sitting.run.notes and session is sitting.run.session, "the run's notes and session in its thread"
    assert run is not None and run.question.endswith("factorise_monic_quadratic.xml"), "the question's run, for the cap"
    assert seen["tools"] == ["show_question", "check_answer", "submit_answers", "report_findings"]

    sitting.run.post_note("author", "Use (x-a)(x-b) in the feedback.")  # after the Author's last step
    assert sitting.run.send_decision(InterfaceDecision("PAUSE"), said="Keep as draft")
    assert sitting.finish().stopped_reason == "paused"
    assert [note.closed for note in sitting.run.notes.notes()] == [True], "the next question's Author never reads it"
