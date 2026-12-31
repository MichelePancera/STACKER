"""
A request run as a batch (session 5 of docs/batch_work_plan.md, 2026-10-22):
agents/batch.py (the batch on disk, the status from code, the scheduler, the
no spending cap since 2026-11-01), agents/orchestrator.py (the agent's tools and its talk), the
Concierge's hand-over, the run host's marked messages, the notes a
conversation keeps, the journal row for a call cut short by Stop, and the
whole road on the stand-in server.
"""

import json
import os
import threading
import time
from types import SimpleNamespace

import anthropic
import pytest

from agents import agent_registry, batch as batches, orchestrator, pipeline_usage_log, planner_verdict, question_bank
from agents.agent_notes import NoteBox, as_kept, listening_for_notes
from agents.app_service import MESSAGE_FROM
from agents.backend import AgentResponse, AnthropicBackend, stopped_usage
from agents.progress_log import emit
from agents.run_context import current_run, use_run
from agents.run_control import RunStopped, stoppable
from agents.session import current_session, new_session, use_session

BANK = SimpleNamespace(name="Bank", path="/nowhere/bank", layout="native")


# --- A world with no GitHub: requests, sub-issues and drafts in memory ------------------------------


class World:
    """The bank's requests and every GitHub write the batch makes, in memory."""

    def __init__(self):
        self.requests = {10: {"title": "Unit 8: eigenvalues", "body": "By hand.",
                              "sub_requests": [{"number": 11, "title": "Eigenvalues of a 2x2", "state": "OPEN"},
                                               {"number": 12, "title": "Eigenvectors", "state": "OPEN"},
                                               {"number": 13, "title": "Old one", "state": "CLOSED"}]},
                         11: {"title": "Eigenvalues of a 2x2", "body": "Integer entries."},
                         12: {"title": "Eigenvectors", "body": ""}}
        self.made_issues, self.edits, self.reserved = [], [], []
        self.next_issue = 20
        self.pr_states, self.merged, self.pr_asks = {}, [], 0  # each draft's PR on GitHub: OPEN unless set
        self.discarded, self.left = [], {}  # drafts thrown away; what discarding a branch would leave

    def pr_state(self, branch, bank_root=None):
        self.pr_asks += 1
        return self.pr_states.get(branch, "OPEN")

    def merge(self, branch, bank_root=None):
        self.merged.append(branch)
        self.pr_states[branch] = "MERGED"

    def discard(self, branch, bank_root=None):
        self.discarded.append(branch)
        return list(self.left.get(branch, []))

    def read(self, bank, number):
        return dict(self.requests.get(number, {"title": f"#{number}", "body": ""}))

    def create_issue(self, title, body, parent=None, bank_root=None):
        self.next_issue += 1
        self.made_issues.append((self.next_issue, title, parent))
        self.requests[self.next_issue] = {"title": title, "body": body}
        return self.next_issue

    def edit_issue(self, number, bank_root=None, **change):
        self.edits.append((number, change))
        if change.get("body") is not None:
            self.requests.setdefault(number, {"title": "", "body": ""})["body"] = change["body"]

    def reserve(self, bank, issue, mode, path, closes):
        self.reserved.append((issue, mode, path, closes))
        return f"question-edit/q{issue}", path


@pytest.fixture
def world(monkeypatch):
    w = World()
    monkeypatch.setattr(batches, "_bank", lambda name: BANK)
    monkeypatch.setattr(batches, "_read_request", w.read)
    monkeypatch.setattr(question_bank, "create_issue", w.create_issue)
    monkeypatch.setattr(question_bank, "edit_issue", w.edit_issue)
    monkeypatch.setattr(question_bank, "pr_state", w.pr_state)
    monkeypatch.setattr(question_bank, "merge_branch_to_main", w.merge)
    monkeypatch.setattr(question_bank, "discard_draft", w.discard)
    monkeypatch.setattr(question_bank, "view_issue", lambda number, bank_root=None: {"branches": [], "title": f"#{number}"})
    monkeypatch.setattr(question_bank, "list_question_files", lambda bank_root=None, layout="native", fetch=True: ["algebra/old.xml"])
    monkeypatch.setattr(question_bank, "question_file_exists",
                        lambda path, bank_root=None, layout="native": path == "algebra/old.xml")
    from agents import planned_authoring
    monkeypatch.setattr(planned_authoring, "reserve_branch_for_issue", w.reserve)
    return w


def _record(event, **fields):
    return {"event": event, "timestamp": "2026-10-22T10:00:00", **fields}


class FakeHost(batches.PlannerHost):
    """Planners as plain dicts: a test moves each one along by hand."""

    def __init__(self):
        self.views, self.started, self.sent, self.built, self.told = {}, [], [], [], []

    def start_planner(self, start):
        sitting = f"s{len(self.started) + 1}"
        self.started.append(SimpleNamespace(path=start.path, branch=start.branch, first=start.first_message,
                                            run_id=start.run_id, sender=start.sender))
        if start.before_start is not None:
            start.before_start(sitting)
        self.views[sitting] = {"state": "working", "prompt_kind": None, "records": [], "person_commands": 0,
                               "conversation": {"phase": "planning", "review": None, "outcome": None, "added": False}}
        return sitting

    def planner(self, sitting_id):
        return self.views.get(sitting_id)

    def send(self, sitting_id, text):
        how = "message" if self.views[sitting_id]["state"] == "waiting_for_user" else "note"
        self.sent.append((sitting_id, text, how))
        return how

    def approve_plan(self, sitting_id, by="person"):
        view = self.views[sitting_id]
        if view["state"] != "waiting_for_user":
            return False
        self.built.append(sitting_id)
        self.pressed_by = getattr(self, "pressed_by", []) + [(sitting_id, by)]
        view["state"] = "working"
        return True

    def answer_alone(self, sitting_id, text):
        self.answered = getattr(self, "answered", []) + [(sitting_id, text)]
        self.views[sitting_id].update(state="working", prompt_kind=None)
        return True

    def stop_planner(self, sitting_id):
        """Asked to stop: it ends only when a test says so (ended), as a real one finishes its step first."""
        self.stopped = getattr(self, "stopped", []) + [sitting_id]

    # --- moving a Planner along ---
    def plan_drafted(self, sitting):
        view = self.views[sitting]
        view["records"].append(_record("plan_saved", plan="GOAL: draft", locked=False))
        view["state"], view["prompt_kind"] = "waiting_for_user", "chat"

    def first_message_waits(self, sitting):
        """The real host: a Planner starts at a chat prompt with the batch's first message, before it has said anything."""
        view = self.views[sitting]
        view["records"].append(_record("orchestrator_message", agent="orchestrator", message="Issue #11: ..."))
        view["state"], view["prompt_kind"] = "waiting_for_user", "chat"

    def asked(self, sitting):
        """It answered with a question for the person and saved no plan."""
        view = self.views[sitting]
        view["records"].append(_record("message", agent="planner", message="Does that match what you want?"))
        view["state"], view["prompt_kind"] = "waiting_for_user", "chat"

    def person_replied(self, sitting):
        view = self.views[sitting]
        view["records"].append(_record("message", agent="user", message="Yes, go on."))
        view["state"], view["prompt_kind"] = "working", None

    def plan_locked(self, sitting, plan="GOAL: locked plan"):
        view = self.views[sitting]
        view["records"].append(_record("plan_saved", plan=plan, locked=True))
        view["records"].append(_record("round_start", round=1))
        view["conversation"]["phase"] = "building"
        view["state"], view["prompt_kind"] = "working", None

    def reviewed(self, sitting, passed=True):
        view = self.views[sitting]
        view["records"].append(_record("review_ready", build_passed=passed))
        view["conversation"].update(phase="review", review={"build_passed": passed, "observations": [], "findings": []})
        view["state"], view["prompt_kind"] = "waiting_for_user", "chat"

    def ended(self, sitting, added=True, outcome="approved", state="finished"):
        view = self.views[sitting]
        view["records"].append(_record("question_session_ended", stopped_reason=outcome))
        view["conversation"].update(phase="ended", added=added, outcome=outcome, review=None)
        view["state"], view["prompt_kind"] = state, None

    # --- the review's comments, and the orchestrator's chat (the cross-check) ---
    def review_said(self, sitting, text, round=1, findings=None, still_writing=False):
        """A build's review, and what its Planner said at it; `still_writing`: its turn isn't over yet."""
        view = self.views[sitting]
        view["records"].append(_record("round_start", round=round))
        view["records"].append(_record("review_ready", round=round, build_passed=True, observations=[],
                                       findings=findings or []))
        view["records"].append(_record("message", agent="planner", message=text))
        view["conversation"].update(phase="review", review={"build_passed": True, "observations": [],
                                                            "findings": [dict(f) for f in findings or []],
                                                            "planner_says": planner_verdict.says(text)})
        view["state"], view["prompt_kind"] = ("working", None) if still_writing else ("waiting_for_user", "chat")

    def new_round(self, sitting, round=2):
        view = self.views[sitting]
        view["records"].append(_record("round_start", round=round))
        view["conversation"].update(phase="building", review=None)
        view["state"], view["prompt_kind"] = "working", None

    def tell_as_person(self, sitting_id, text):
        view = self.views[sitting_id]
        if view["state"] != "waiting_for_user":
            return False
        self.said = getattr(self, "said", []) + [(sitting_id, text)]
        view["state"] = "working"
        return True

    def fix_found(self, sitting_id, text):
        view = self.views[sitting_id]
        if view["state"] != "waiting_for_user" or view["conversation"]["phase"] != "review":
            return False
        self.fixed = getattr(self, "fixed", []) + [(sitting_id, text)]
        view["state"] = "working"
        return True

    def add_to_bank(self, sitting_id):
        refusal = getattr(self, "refusals", {}).get(sitting_id, "")
        if not refusal:
            self.adding = getattr(self, "adding", []) + [sitting_id]
            self.views[sitting_id]["state"] = "working"
        return refusal

    def tell_orchestrator(self, batch_id, text, event="batch_cross_check", line=""):
        # busy: the orchestrator's chat is open but not waiting for the person (it is taking a turn).
        if batches.talk_session(batch_id) is None or getattr(self, "busy", False):
            return False
        self.told.append(text)
        self.told_lines = getattr(self, "told_lines", []) + [line]  # what the chat shows for it
        return True


@pytest.fixture
def host():
    fake = FakeHost()
    batches.use_planner_host(fake)
    return fake


def _stages(batch_id, host):
    return [q["stage"] for q in batches.view(batch_id, host)["questions"]]


def _running_batch(world, host, questions=None, monkeypatch=None):
    batch = batches.create("Bank", 10)
    if questions is not None:
        batches.set_questions(batch.id, questions, category="algebra")
    batches.start(batch.id)
    batches.tick(batch.id, host)
    return batch.id


# --- The batch on disk ------------------------------------------------------------------------------


def test_a_batch_is_made_from_the_requests_open_sub_issues_and_is_kept_on_disk(world, tmp_path):
    batch = batches.create("Bank", 10)
    assert [(q.issue, q.title) for q in batch.questions] == [(11, "Eigenvalues of a 2x2"), (12, "Eigenvectors")]
    assert batch.state == batches.DRAFT and world.made_issues == [] and world.reserved == [], "nothing written yet"
    again = batches.BatchStore(str(tmp_path / "batches")).load(batch.id)  # another process, after a restart
    assert again.title == "Unit 8: eigenvalues" and len(again.questions) == 2
    assert batches.create("Bank", 10).id == batch.id, "one batch going per request"


def test_reading_a_batch_while_another_thread_saves_it_never_fails(world):
    """Found by the full suite (2026-10-22): on Windows a read in the instant of a save's replace was refused."""
    batch = batches.create("Bank", 10)
    store, problems, done = batches.store(), [], threading.Event()

    def read():
        while not done.is_set():
            try:
                store.load(batch.id)
            except Exception as problem:  # noqa: BLE001: any failure is the finding
                problems.append(problem)
                return

    readers = [threading.Thread(target=read, daemon=True) for _ in range(4)]
    for reader in readers:
        reader.start()
    for _ in range(150):
        store.update(batch.id, lambda b: setattr(b, "category", b.category + "x"))
    done.set()
    for reader in readers:
        reader.join(5)
    assert problems == [] and len(store.load(batch.id).category) == 150


def test_the_list_is_checked_whole_before_anything_is_made(world):
    batch = batches.create("Bank", 10)
    with pytest.raises(ValueError) as refused:
        batches.set_questions(batch.id, [{"title": ""}, {"title": "B", "mode": "EDIT", "path": "algebra/none.xml"},
                                         {"title": "C", "follows": [3]}])
    words = str(refused.value)
    assert "needs a title" in words and "no question at 'algebra/none.xml'" in words and "can't follow question 3" in words
    with pytest.raises(ValueError, match="in a circle"):
        batches.set_questions(batch.id, [{"title": "A", "follows": [2]}, {"title": "B", "follows": [1]}])
    made = batches.set_questions(batch.id, [{"title": "A"}, {"title": "B", "mode": "EDIT", "path": "algebra/old.xml",
                                                              "follows": ["Q1"]}], category="la/eigen")
    assert [(q.mode, q.path, q.follows) for q in made.questions] == [("NEW", "", []), ("EDIT", "algebra/old.xml", [1])]
    assert made.category == "la/eigen" and world.made_issues == []


def test_the_list_names_only_the_requests_own_open_sub_issues(world):
    """Fix session 2026-10-22 (R2): a wrong number filed a duplicate; the request's own made a draft closing it all."""
    batch = batches.create("Bank", 10)
    with pytest.raises(ValueError) as refused:
        batches.set_questions(batch.id, [{"title": "A", "issue": 10}, {"title": "B", "issue": 99},
                                         {"title": "C", "issue": 13}, {"title": "D", "issue": 11},
                                         {"title": "E", "issue": 11}])
    words = str(refused.value)
    assert "#10 is the request itself" in words
    assert "#99 isn't an open sub-issue of issue #10" in words and "#11 Eigenvalues of a 2x2" in words
    assert "#13 isn't an open sub-issue" in words, "a closed one"
    assert "Questions 4 and 5 both name #11" in words
    made = batches.set_questions(batch.id, [{"title": "eigenvectors "}, {"title": "A new one"}])
    assert [q.issue for q in made.questions] == [12, 0], "a missing number is found by its title"


def test_start_takes_a_sub_issue_made_since_the_list_instead_of_filing_another(world, host):
    """Fix session 2026-10-22 (R2): start() filed a new sub-issue for a title the request already had."""
    batch = batches.create("Bank", 10)
    batches.set_questions(batch.id, [{"title": "Eigenvalues of a 2x2", "issue": 11}, {"title": "Determinants"}])
    world.requests[10]["sub_requests"].append({"number": 14, "title": "Determinants", "state": "OPEN"})
    started = batches.start(batch.id)
    assert [q.issue for q in started.questions] == [11, 14] and world.made_issues == []


def test_a_category_new_questions_cant_go_in_is_refused_before_anything_starts(world, host):
    """The walk round (2026-10-30): "linear algebra" started the batch, every question then failed
    to make its draft, and the batch ended at once as "Done" with nothing in the bank."""
    batch = batches.create("Bank", 10)
    batches.set_questions(batch.id, [{"title": "Eigenvalues of a 2x2", "issue": 11}, {"title": "A new one"}])
    # Spaces are fine since 2026-12-04 (Michele): a colon is what no file system takes.
    with pytest.raises(ValueError, match="'linear: algebra' isn't a valid category name"):
        batches.start(batch.id, category="linear: algebra")
    assert batches.store().load(batch.id).state == batches.DRAFT and world.made_issues == [], "nothing was made"
    with pytest.raises(ValueError, match="isn't a valid category name"):
        batches.set_questions(batch.id, [{"title": "A new one"}], category="linear: algebra")
    assert batches.store().load(batch.id).category == ""
    started = batches.start(batch.id, category="linear algebra / eigenvalues")
    assert started.state == batches.RUNNING and started.category == "linear algebra / eigenvalues"


def test_starting_makes_the_missing_sub_issues_under_the_request(world, host):
    batch = batches.create("Bank", 10)
    batches.set_questions(batch.id, [{"title": "Eigenvalues of a 2x2", "issue": 11}, {"title": "A new one", "body": "x"}])
    started = batches.start(batch.id)
    assert world.made_issues == [(21, "A new one", 10)]
    assert [q.issue for q in started.questions] == [11, 21]
    assert started.state == batches.RUNNING
    with pytest.raises(ValueError, match="already started"):
        batches.start(batch.id)


# --- The scheduler -----------------------------------------------------------------------------------


def test_at_most_the_limit_run_at_once_and_a_follower_waits_for_the_locked_plan(world, host, monkeypatch):
    monkeypatch.setenv("BATCH_MAX_RUNS", "2")
    batch_id = _running_batch(world, host, [{"title": "Q one", "issue": 11}, {"title": "Q two", "issue": 12},
                                            {"title": "Q three", "follows": [1]}, {"title": "Q four"}])
    assert _stages(batch_id, host) == ["planning", "planning", "waiting", "queued"]
    assert [r[3] for r in world.reserved] == [True, True], "each draft closes its own sub-issue"
    first = host.started[0]
    assert "Issue #11: Q one" in first.first and "one of 4 in the batch for issue #10" in first.first
    assert first.path == "algebra/q_one.xml" and first.run_id

    host.plan_drafted("s1")
    batches.approve(batch_id, [1], host)
    host.plan_locked("s1", plan="GOAL: the 2x2 plan")
    batches.tick(batch_id, host)
    assert _stages(batch_id, host)[2] == "queued" and len(host.started) == 2, "its plan is locked, but two are at work"
    host.ended("s2", added=False, outcome="paused")
    batches.tick(batch_id, host)
    assert _stages(batch_id, host)[1:3] == ["kept", "planning"]
    assert "whose plan is locked:\nGOAL: the 2x2 plan" in host.started[2].first


def test_a_planner_that_asks_before_any_plan_waits_for_the_persons_reply_not_planning(world, host):
    # The batch of 2026-12-03 (crash-test-bank #9): Q3's Planner answered "Does that match what you want?"
    # without saving a plan, and its row said "Planning" for good, as if it worked; the plan never came.
    batch_id = _running_batch(world, host)
    host.first_message_waits("s1")
    assert _stages(batch_id, host)[0] == "planning", "just started, its Planner hasn't spoken yet"
    host.asked("s1")
    host.plan_drafted("s2")
    view = batches.view(batch_id, host)
    assert _stages(batch_id, host) == ["your_reply", "plan_ready"]
    assert view["questions"][0]["stage_words"] == "Waiting for your reply" and not view["questions"][0]["can_approve"]
    assert any(n.startswith("Question 1: its Planner asks you something") for n in view["needs"]), view["needs"]
    assert view["running"] == 2
    batch = batches.store().load(batch_id)
    views = {q.sitting: host.planner(q.sitting) for q in batch.questions}
    assert batches.plans_signature(batch, views) == "", "the Coordinator's check waits for its plan too"
    host.person_replied("s1")
    assert _stages(batch_id, host)[0] == "planning", "the person answered: its Planner works again"
    host.plan_drafted("s1")
    assert _stages(batch_id, host)[0] == "plan_ready"


def test_every_plan_waits_for_the_person_and_the_first_approved_builds_alone(world, host):
    batch_id = _running_batch(world, host)
    assert batches.approve(batch_id, None, host) == {"approved": [], "not_ready": [], "changed": []}, \
        "no plan ready, none approved"
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    assert _stages(batch_id, host) == ["plan_ready", "plan_ready"]
    assert batches.approve(batch_id, None, host)["approved"] == [1, 2]
    assert host.built == ["s1"], "the first approved plan builds alone"
    assert _stages(batch_id, host) == ["building", "approved"]
    host.plan_locked("s1")
    host.reviewed("s1", passed=True)
    batches.tick(batch_id, host)
    assert host.built == ["s1", "s2"], "its build passed: the rest go"


def test_a_planner_that_answers_build_it_without_locking_its_plan_asks_the_person_again(world, host):
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    batches.approve(batch_id, [1], host)
    assert host.built == ["s1"] and _stages(batch_id, host)[0] == "building"
    host.views["s1"].update(state="waiting_for_user", prompt_kind="chat")  # it replied instead of locking
    batches.tick(batch_id, host)
    question = batches.store().load(batch_id).questions[0]
    assert _stages(batch_id, host)[0] == "plan_ready" and not question.approved and not question.build_sent
    assert host.built == ["s1"], "nothing sent again until the person approves again"


def test_an_approval_holds_only_for_the_plan_the_person_approved(world, host):
    """Review of 2026-10-22: a plan changed while it waited for the first build was built unseen."""
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    batches.approve(batch_id, None, host)
    assert _stages(batch_id, host) == ["building", "approved"]
    host.plan_drafted("s2")  # Q2's Planner saves a changed plan while it waits
    assert _stages(batch_id, host)[1] == "plan_ready", "the changed plan waits for the person again"
    host.plan_locked("s1")
    host.reviewed("s1", passed=True)
    batches.tick(batch_id, host)
    assert host.built == ["s1"] and not batches.store().load(batch_id).questions[1].approved
    batches.approve(batch_id, [2], host)
    assert host.built == ["s1", "s2"]


def test_an_approval_from_the_page_holds_only_for_the_plan_version_it_showed(world, host):
    """Fix session 2026-10-22 (A13): a plan saved just before the click was approved unseen."""
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    shown = batches.view(batch_id, host)["questions"][0]
    assert shown["plan_version"] == 1
    host.plan_drafted("s1")  # the Planner saves a new plan while the person reads the old one
    answer = batches.approve(batch_id, [1], host, versions={1: shown["plan_version"]})
    assert answer == {"approved": [], "not_ready": [], "changed": [1]}
    assert host.built == [] and not batches.store().load(batch_id).questions[0].approved
    host.plan_drafted("s2")
    answer = batches.approve(batch_id, None, host, versions={1: 2})  # "Approve all", Q2 never shown
    assert answer["approved"] == [1] and answer["changed"] == [2] and host.built == ["s1"]


def test_a_first_build_that_never_ran_doesnt_hold_the_other_approved_plans(world, host):
    """Fix session 2026-10-22 (A1): the trial's Build it undone left the others waiting with no way on."""
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    batches.approve(batch_id, None, host)
    assert host.built == ["s1"] and batches.store().load(batch_id).trial == 1
    host.views["s1"].update(state="waiting_for_user", prompt_kind="chat")  # Q1's Planner answered instead of locking
    batches.tick(batch_id, host)
    batch = batches.store().load(batch_id)
    assert host.built == ["s1", "s2"], "the next approved plan builds alone instead"
    assert batch.trial == 2 and not batch.questions[0].approved
    assert _stages(batch_id, host) == ["plan_ready", "building"]


def test_resume_after_a_restart_drops_a_first_build_it_lost(world, host):
    """Fix session 2026-10-22 (A1): a restart during the first build left a trial that would never build."""
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    batches.approve(batch_id, [1], host)
    assert batches.store().load(batch_id).trial == 1
    batches.use_planner_host(FakeHost())
    restarted = batches.planner_host()
    batches.tick(batch_id, restarted)
    batches.resume(batch_id)
    assert batches.store().load(batch_id).trial == 0


def test_a_follower_of_a_question_that_ended_unlocked_says_so_and_the_batch_ends(world, host):
    batch_id = _running_batch(world, host, [{"title": "A", "issue": 11}, {"title": "B", "issue": 12, "follows": [1]}])
    assert _stages(batch_id, host) == ["planning", "waiting"]
    host.ended("s1", added=False, outcome="abandoned_during_planning")
    batches.tick(batch_id, host)
    shown = batches.view(batch_id, host)
    assert shown["questions"][1]["stage"] == "problem" and "ended without a locked plan" in shown["questions"][1]["problem"]
    assert shown["state"] == "ended", "never waits forever"


def test_the_person_can_start_a_waiting_question_without_the_plan_it_follows(world, host):
    """Michele, 2026-10-23: a chain the orchestrator set ran the questions one by one, with no way out."""
    batch_id = _running_batch(world, host, [{"title": "A", "issue": 11}, {"title": "B", "issue": 12, "follows": [1]},
                                            {"title": "C", "follows": [2]}])
    assert _stages(batch_id, host) == ["planning", "waiting", "waiting"]
    batches.stop_waiting(batch_id, 2)
    batches.tick(batch_id, host)
    assert _stages(batch_id, host) == ["planning", "planning", "waiting"], "C still waits for B's plan"
    assert "It follows" not in host.started[1].first, "it starts without a plan to follow"
    with pytest.raises(ValueError, match="already started"):
        batches.stop_waiting(batch_id, 2)
    batches.stop_waiting(batch_id, 3)
    with pytest.raises(ValueError, match="doesn't wait"):
        batches.stop_waiting(batch_id, 3)


def test_each_row_says_what_its_planner_is_doing_while_it_works(world, host):
    batch_id = _running_batch(world, host)
    host.views["s1"]["activity"] = "Planner is reading the issue…"
    host.views["s1"]["records"].append(_record("tool_call", tool_name="read_issue"))
    host.plan_drafted("s2")
    host.views["s2"]["activity"] = ""
    rows = batches.view(batch_id, host)["questions"]
    assert rows[0]["doing"] == "Planner is reading the issue" and rows[0]["doing_since"]
    assert rows[1]["doing"] == "" and rows[1]["doing_since"] == "", "waiting for the person: nothing under way"
    assert "now: Planner is reading the issue" in batches.describe(batches.view(batch_id, host))


def test_a_draft_that_failed_is_tried_again_on_resume(world, host, monkeypatch):
    def refused(*args):
        raise RuntimeError("GitHub said no")

    from agents import planned_authoring
    monkeypatch.setattr(planned_authoring, "reserve_branch_for_issue", refused)
    batch_id = _running_batch(world, host)
    shown = batches.view(batch_id, host)
    assert [q["stage"] for q in shown["questions"]] == ["problem", "problem"] and shown["state"] == "ended"
    monkeypatch.setattr(planned_authoring, "reserve_branch_for_issue", world.reserve)
    batches.resume(batch_id)
    batches.tick(batch_id, host)
    assert _stages(batch_id, host) == ["planning", "planning"]


def test_a_planner_that_fails_to_start_keeps_its_draft_and_try_again_makes_no_second(world, host, monkeypatch):
    """Fix session 2026-10-22 (A6): the batch wasn't saved after the draft, so the next step made another."""
    real_start = host.start_planner

    def refused(*args):
        raise RuntimeError("the run host is full")

    monkeypatch.setattr(host, "start_planner", refused)
    batch_id = _running_batch(world, host)
    batch = batches.store().load(batch_id)
    assert [q.branch for q in batch.questions] == ["question-edit/q11", "question-edit/q12"], "kept on disk"
    assert all("Its Planner couldn't start: the run host is full" in q.problem for q in batch.questions)
    assert _stages(batch_id, host) == ["problem", "problem"]
    monkeypatch.setattr(host, "start_planner", real_start)
    batches.resume(batch_id)
    batches.tick(batch_id, host)
    assert _stages(batch_id, host) == ["planning", "planning"]
    assert len(world.reserved) == 2 and [s.branch for s in host.started] == ["question-edit/q11", "question-edit/q12"]


def test_a_failing_scheduler_step_is_kept_on_the_batch_for_its_page(world, host, monkeypatch, real_batch_runner):
    """Fix session 2026-10-22 (A7): a step that kept failing was only logged, where nobody looks."""
    batch_id = _running_batch(world, host)
    failing = {"on": True}
    real_tick = batches.tick

    def tick(batch_id, host=None):
        if failing["on"]:
            raise RuntimeError("GitHub didn't answer")
        real_tick(batch_id, host)

    monkeypatch.setattr(batches, "tick", tick)

    def until(check, seconds=5.0):
        deadline = time.time() + seconds
        while time.time() < deadline:
            if check():
                return True
            time.sleep(0.05)
        return False

    real_batch_runner.ensure_running()
    assert until(lambda: batches.store().load(batch_id).scheduler_problem == "GitHub didn't answer")
    shown = batches.view(batch_id, host)
    assert shown["scheduler_problem"]["text"] == "GitHub didn't answer" and shown["scheduler_problem"]["at"]
    assert "The scheduler's last step failed" in batches.describe(shown)
    failing["on"] = False
    assert until(lambda: batches.store().load(batch_id).scheduler_problem == ""), "cleared once a step goes through"
    batches.store().update(batch_id, lambda b: setattr(b, "state", batches.ENDED))


def test_the_batch_is_done_only_once_the_request_is_closed(world, host, monkeypatch):
    batch_id = _running_batch(world, host)
    host.ended("s1")
    host.ended("s2")
    monkeypatch.setattr(question_bank, "edit_issue", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("503")))
    batches.tick(batch_id, host)
    assert batches.store().load(batch_id).state == batches.RUNNING, "tried again at the next tick"
    monkeypatch.setattr(question_bank, "edit_issue", world.edit_issue)
    batches.tick(batch_id, host)
    assert batches.store().load(batch_id).state == batches.DONE and world.edits


def test_two_starts_at_once_make_the_sub_issues_once(world, host):
    batch = batches.create("Bank", 10)
    batches.set_questions(batch.id, [{"title": "A new one"}, {"title": "Another"}])
    answers = []

    def start():
        try:
            batches.start(batch.id)
            answers.append("started")
        except ValueError as refused:
            answers.append(str(refused))

    threads = [threading.Thread(target=start) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert sorted(answers) == ["The batch has already started.", "started"]
    assert [title for _, title, _ in world.made_issues] == ["A new one", "Another"]
    with pytest.raises(ValueError, match="has started"):
        batches.set_questions(batch.id, [{"title": "x"}])


def test_after_a_restart_the_server_pauses_running_batches_and_starts_nothing(world, host):
    from webapp.server.batch_routes import notice_batches_after_a_restart
    batch = batches.create("Bank", 10)
    batches.start(batch.id)  # the process died before its first tick
    notice_batches_after_a_restart()
    assert batches.store().load(batch.id).paused == "restart" and host.started == []


def test_a_first_build_that_failed_holds_the_rest_until_the_person_releases_them(world, host):
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    batches.approve(batch_id, None, host)
    host.plan_locked("s1")
    host.reviewed("s1", passed=False)
    batches.tick(batch_id, host)
    shown = batches.view(batch_id, host)
    assert host.built == ["s1"] and shown["trial_held"]
    assert "didn't pass STACK's checks" in " ".join(shown["needs"])
    batches.release(batch_id)
    batches.tick(batch_id, host)
    assert host.built == ["s1", "s2"]


def test_the_request_closes_only_when_every_question_is_in_the_bank(world, host):
    batch_id = _running_batch(world, host)
    host.ended("s1", added=True)
    host.ended("s2", added=False, outcome="abandoned_after_review")
    batches.tick(batch_id, host)
    assert batches.store().load(batch_id).state == batches.ENDED and world.edits == [], "a discarded one is not done"
    # The walk round (2026-10-30): the batch's page shows these lines, in its words: issue, not request.
    needs = " ".join(batches.view(batch_id, host)["needs"])
    assert "the issue stays open" in needs and "request" not in needs

    world.edits.clear()
    other = batches.Batch(id="a" * 12, bank_name="Bank", issue=30, title="t", created_at="2026-10-22T09:00:00",
                          state=batches.RUNNING, questions=[batches.BatchQuestion(title="x", issue=31, sitting="s1")])
    batches.store().save(other)
    batches.tick(other.id, host)
    assert world.edits == [(30, {"state": "CLOSED", "close_reason": "completed"})]
    assert batches.store().load(other.id).state == batches.DONE


def _crashed_at_add_to_bank(host, sitting):
    """The person pressed Add to bank, and the conversation crashed before the merge (Q3, 2026-10-22)."""
    host.views[sitting]["records"].append(_record("review_decision", agent="interface", decision="APPROVE"))
    host.ended(sitting, added=False, outcome="", state="crashed")


def test_a_draft_merged_outside_the_batch_is_noticed_and_the_request_closed(world, host):
    """Live batch test, finding 3: Q3 was merged by the Concierge, and #163 stayed open for good."""
    batch_id = _running_batch(world, host)
    host.ended("s1", added=True)
    _crashed_at_add_to_bank(host, "s2")
    batches.tick(batch_id, host)
    assert batches.store().load(batch_id).state == batches.ENDED and world.edits == []

    world.pr_states["question-edit/q12"] = "MERGED"  # merged from elsewhere
    shown = batches.view(batch_id, host)
    assert [q["stage"] for q in shown["questions"]] == ["added", "added"]
    assert world.edits == [(10, {"state": "CLOSED", "close_reason": "completed"})]
    assert batches.store().load(batch_id).state == batches.DONE


def test_github_is_asked_about_merges_at_most_once_a_minute(world, host):
    batch_id = _running_batch(world, host)
    host.ended("s1", added=True)
    _crashed_at_add_to_bank(host, "s2")
    batches.tick(batch_id, host)
    batches.view(batch_id, host)
    batches.view(batch_id, host)
    assert world.pr_asks == 1, "the page reads the batch every few seconds"
    batches.notice_merges(batch_id, now=True)
    assert world.pr_asks == 2


def test_a_crash_after_add_to_bank_offers_add_to_bank_again(world, host):
    """Live batch test, finding 2: the draft was safe, but only a Concierge in another chat could merge it."""
    batch_id = _running_batch(world, host)
    host.ended("s1", added=True)
    _crashed_at_add_to_bank(host, "s2")
    batches.tick(batch_id, host)
    shown = batches.view(batch_id, host)
    assert [q["add_failed"] for q in shown["questions"]] == [False, True]
    assert any("Add to bank stopped on an error" in need for need in shown["needs"])
    with pytest.raises(ValueError, match="didn't fail"):
        batches.add_again(batch_id, 1)

    batches.add_again(batch_id, 2)
    assert world.merged == ["question-edit/q12"]
    assert batches.store().load(batch_id).state == batches.DONE
    assert not batches.view(batch_id, host)["questions"][1]["add_failed"]


def test_a_crash_with_no_add_to_bank_pressed_offers_nothing(world, host):
    batch_id = _running_batch(world, host)
    host.ended("s2", added=False, outcome="", state="crashed")
    batches.tick(batch_id, host)
    assert not batches.view(batch_id, host)["questions"][1]["add_failed"]


def test_a_restart_pauses_the_batch_and_resume_starts_each_planner_again_on_its_draft(world, host):
    batch_id = _running_batch(world, host)
    batches.use_planner_host(FakeHost())  # a new process: the old sittings are gone
    restarted = batches.planner_host()
    batches.tick(batch_id, restarted)
    shown = batches.view(batch_id, restarted)
    assert shown["paused"] == "restart" and _stages(batch_id, restarted) == ["interrupted", "interrupted"]
    batches.resume(batch_id)
    batches.tick(batch_id, restarted)
    assert [s.branch for s in restarted.started] == ["question-edit/q11", "question-edit/q12"], "the same drafts"
    assert len(world.reserved) == 2, "no new draft made"


def test_the_persons_word_wins_over_the_orchestrators(world, host):
    batch_id = _running_batch(world, host)
    assert batches.message_planner(batch_id, 1, "Use A for the matrix.", host) == "note", "it works: a note"
    host.plan_drafted("s1")
    assert batches.message_planner(batch_id, 1, "Keep it short.", host) == "message"
    host.views["s1"]["person_commands"] = 1  # the person wrote to that Planner
    assert batches.view(batch_id, host)["questions"][0]["taken_over"]
    with pytest.raises(ValueError, match="say it to the person"):
        batches.message_planner(batch_id, 1, "Change the notation.", host)
    batches.hand_back(batch_id, 1, host)
    assert batches.message_planner(batch_id, 1, "Change the notation.", host) == "message"


def test_a_question_that_ended_is_no_longer_taken_over(world, host):
    """Tester, 2026-12-04: confirming a mark and Add to bank count as writing to the Planner, so a question
    in the bank still said "You're talking to its Planner" with a Hand back that had nothing left to hand."""
    batch_id = _running_batch(world, host)
    host.views["s1"]["person_commands"] = 2
    assert batches.view(batch_id, host)["questions"][0]["taken_over"]
    host.ended("s1", added=True)
    batches.tick(batch_id, host)
    assert not batches.view(batch_id, host)["questions"][0]["taken_over"]


def test_after_resume_the_persons_first_word_to_a_restarted_planner_wins(world, host):
    """Fix session 2026-10-22 (A2): the old mark outlived the restart, so the person had to outtalk it."""
    batch_id = _running_batch(world, host)
    host.views["s1"]["person_commands"] = 3
    batches.hand_back(batch_id, 1, host)
    assert batches.store().load(batch_id).questions[0].person_mark == 3
    batches.use_planner_host(FakeHost())  # a restart: the old sittings are gone
    restarted = batches.planner_host()
    batches.tick(batch_id, restarted)
    batches.resume(batch_id)
    batches.tick(batch_id, restarted)
    assert batches.store().load(batch_id).questions[0].person_mark == 0
    restarted.views["s1"]["person_commands"] = 1  # the person writes once to the new Planner
    assert batches.view(batch_id, restarted)["questions"][0]["taken_over"]
    with pytest.raises(ValueError, match="say it to the person"):
        batches.message_planner(batch_id, 1, "Change the notation.", restarted)


def test_the_brief_lives_in_the_requests_own_text(world):
    batch = batches.create("Bank", 10)
    batches.save_brief(batch.id, "Matrices in bold capitals.")
    body = world.requests[10]["body"]
    assert body.startswith("By hand.") and batches.brief_of(body) == "Matrices in bold capitals."
    batches.save_brief(batch.id, "Matrices as A, B.")
    assert batches.brief_of(world.requests[10]["body"]) == "Matrices as A, B."
    assert world.requests[10]["body"].count(batches.BRIEF_START) == 1, "replaced, not added again"


def test_the_status_the_orchestrator_reads_comes_from_the_code(world, host):
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    text = batches.describe(batches.view(batch_id, host))
    import re
    assert re.search(r"Q1 #11 Eigenvalues of a 2x2 \[NEW eigenvalues_2x2\.xml\]: Plan ready for you, for \d+ min", text)
    assert "1 plan ready for your approval." in text
    # No money in what the orchestrator reads, so none in what it says (Michele, 2026-10-23).
    assert "$" not in text and "€" not in text and "spent" not in text
    summary = batches.planner_summary(batch_id, 1, host)
    assert "Plan draft:\nGOAL: draft" in summary


# --- A call cut short by Stop -----------------------------------------------------------------------


class _StoppingStream:
    """A stream that starts (its input reported), sends some text, then the person presses Stop."""

    def __init__(self, stop):
        self.stop = stop

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        usage = SimpleNamespace(input_tokens=1200, cache_creation_input_tokens=0, cache_read_input_tokens=800)
        yield SimpleNamespace(type="message_start", message=SimpleNamespace(usage=usage))
        yield SimpleNamespace(type="content_block_start", content_block=SimpleNamespace(type="text"))
        yield SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="text_delta", text="x" * 400))
        self.stop.set()
        yield SimpleNamespace(type="content_block_delta", delta=SimpleNamespace(type="text_delta", text="more"))


def test_a_call_cut_short_by_stop_carries_what_it_was_billed_for(monkeypatch):
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    backend = AnthropicBackend(model="claude-haiku-4-5")
    stop = threading.Event()
    backend.client = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kwargs: _StoppingStream(stop)))
    with stoppable(stop), pytest.raises(RunStopped) as stopped:
        backend.generate(system_prompt="s", user_message="u", agent_label="author")
    assert stopped.value.agent_label == "author (stopped)"
    assert stopped.value.billed_usage["input_tokens"] == 1200 and stopped.value.billed_usage["cache_read_input_tokens"] == 800
    assert stopped.value.billed_usage["output_tokens"] == 100, "400 characters streamed: about 100 tokens"


def test_the_router_journals_a_stopped_call_and_nothing_for_a_stop_before_any_request(monkeypatch):
    from agents import backend_router
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())

    def stopped_with(usage):
        stop = RunStopped("Stopped by the user.")
        if usage:
            stop.agent_label, stop.billed_model, stop.billed_usage, stop.billed_cache_ttl = \
                "planner (stopped)", "claude-sonnet-5-6", usage, "5m"
        return stop

    for usage in ({"input_tokens": 1000, "output_tokens": 50}, None):
        fake = SimpleNamespace(generate=lambda raised=stopped_with(usage), **kwargs: (_ for _ in ()).throw(raised))
        router = backend_router.RoutingBackend(agent_name="planner")
        monkeypatch.setattr(router, "_select_backend", lambda fake=fake: fake)
        with pytest.raises(RunStopped):
            router.generate(system_prompt="s", user_message="u", agent_label="planner")
    with open(pipeline_usage_log.JOURNAL_PATH, encoding="utf-8") as f:
        rows = f.read().splitlines()[1:]
    assert len(rows) == 1 and rows[0].split(",")[1] == "planner (stopped)" and float(rows[0].split(",")[7]) > 0


def test_stopped_usage_adds_the_round_in_flight_to_the_rounds_done():
    usage = stopped_usage({"input_tokens": 10, "output_tokens": 5}, {"input_tokens": 7, "output_chars": 41})
    assert usage["input_tokens"] == 17 and usage["output_tokens"] == 15


# --- A conversation keeps the notes it read ----------------------------------------------------------


def test_a_call_with_no_history_is_given_its_note_again_until_the_review(monkeypatch, tmp_path):
    """The AI author's attempts keep no history: a note it read is repeated at its next call (the backend itself)."""
    from tests.test_backend import _FakeAnthropicClient, _GOOD_REPLY
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    backend = AnthropicBackend(model="claude-haiku-4-5")
    backend.client = _FakeAnthropicClient([_GOOD_REPLY(), _GOOD_REPLY()])
    box = NoteBox()
    box.post("author", "Use b, not c.")
    with use_session(new_session(log_path=str(tmp_path / "s.jsonl"))), listening_for_notes(box):
        backend.generate(system_prompt="s", user_message="attempt 1", agent_label="author")
        again = backend.generate(system_prompt="s", user_message="attempt 2", agent_label="author")
    assert str(backend.client.stream_calls[1]["messages"][-1]["content"]).endswith("Use b, not c.")
    assert "Use b, not c." in again.notes_read


def test_a_conversation_keeps_a_note_where_it_arrived_and_is_not_given_it_again(monkeypatch, tmp_path):
    from tests.test_backend import _FakeAnthropicClient, _GOOD_REPLY
    monkeypatch.setattr(anthropic, "Anthropic", lambda *args, **kwargs: object())
    backend = AnthropicBackend(model="claude-haiku-4-5")
    backend.client = _FakeAnthropicClient([_GOOD_REPLY(), _GOOD_REPLY()])
    box, history = NoteBox(), []
    box.post("planner", "Q1's plan is locked: same notation.", sender="orchestrator")
    with use_session(new_session(log_path=str(tmp_path / "s.jsonl"))), listening_for_notes(box):
        first = backend.generate(system_prompt="s", user_message="hello", agent_label="planner", conversation_history=history)
        assert "Q1's plan is locked" in first.notes_read and "the orchestrator" in first.notes_read
        history += [{"role": "user", "content": as_kept("hello", first.notes_read)}, {"role": "assistant", "content": "hi"}]
        second = backend.generate(system_prompt="s", user_message="next", agent_label="planner", conversation_history=history)
    sent = backend.client.stream_calls[1]["messages"]
    assert second.notes_read == "" and "Q1's plan" not in str(sent[-1]["content"]), "not given it again"
    assert "Q1's plan is locked" in str(sent[0]["content"]), "kept once, in the turn where it arrived"


# --- The run host: the orchestrator's words, the person's commands -------------------------------------


def _waiting_pipeline(heard, go_on):
    def pipeline():
        emit("planner", "message", "What should it do?")
        heard.append(input("You: "))
        emit("planner", "message", "Working on it.")
        go_on.wait(5)
        heard.append(input("You: "))
    return pipeline


def test_the_orchestrators_words_reach_a_planner_marked_and_the_persons_are_counted(tmp_path):
    from tests.test_webapp_server import _client, _command, _new_sitting, _until, _wait_for
    heard, go_on = [], threading.Event()
    client = _client(tmp_path, pipeline=_waiting_pipeline(heard, go_on))
    host = client.app.state.host
    sitting = _new_sitting(client)
    host.start(sitting, first_reply="Issue #11: Eigenvalues", first_sender="orchestrator")
    assert _until(lambda: len(heard) == 1)
    assert heard[0] == MESSAGE_FROM.format(sender="orchestrator", text="Issue #11: Eigenvalues")
    records = host.sitting(sitting).run.records()
    assert [(r["agent"], r["message"]) for r in records if r["event"] == "orchestrator_message"] == \
        [("orchestrator", "Issue #11: Eigenvalues")]
    assert not any(r["event"] == "message" and r["agent"] == "user" for r in records), "never shown as the person's"
    assert host.message_from(sitting, "orchestrator", "Use A.") == "note", "it works: a note"
    go_on.set()
    _wait_for(client, sitting, "waiting_for_user", "chat")
    assert host.state(sitting)["person_commands"] == 0
    assert _command(client, sitting, "reply", "r1", text="Shorter, please").status_code == 200
    assert host.state(sitting)["person_commands"] == 1


def _review_pipeline(heard):
    def pipeline():
        emit("pipeline", "new_question", "Starting", bank_name="Bank", save_path="q.xml")
        emit("planner", "message", "What should it do?")
        heard.append(input("You: "))
        emit("pipeline", "round_start", "=== round 1 ===", round=1)
        emit("pipeline", "review_ready", "passed", round=1, build_passed=True, observations=[])
        emit("planner", "message", "Here is the draft.")
        heard.append(input("You: "))
    return pipeline


def test_the_orchestrators_words_never_answer_a_review(tmp_path):
    """Review of 2026-10-22: a reply at the review can send the draft back for a new, billed build."""
    from tests.test_webapp_server import _client, _command, _new_sitting, _until, _wait_for
    heard = []
    client = _client(tmp_path, pipeline=_review_pipeline(heard))
    host = client.app.state.host
    sitting = _new_sitting(client)
    client.post(f"/api/sittings/{sitting}/start")
    _wait_for(client, sitting, "waiting_for_user", "chat")
    assert host.message_from(sitting, "orchestrator", "Use A.") == "message", "while it plans: a message"
    assert _until(lambda: len(heard) == 1) and heard[0].startswith("Message from the orchestrator (not the person")
    _wait_for(client, sitting, "waiting_for_user", "chat")
    assert host.message_from(sitting, "orchestrator", "Looks fine to me.") == "note", "at the review: a note"
    assert len(heard) == 1, "the review's prompt is still the person's"
    assert _command(client, sitting, "reply", "r1", text="Add it").status_code == 200
    assert _until(lambda: heard[-1] == "Add it")


# --- The orchestrator and the Concierge's hand-over --------------------------------------------------


def test_the_orchestrator_is_registered_switchable_and_presses_build_it_only_through_the_batch():
    info = agent_registry.BY_NAME["orchestrator"]
    assert info.can_switch_off and info.model == "claude-sonnet-5-6"
    assert agent_registry.names().index("orchestrator") == agent_registry.names().index("concierge") + 1
    names = {tool["name"] for tool in orchestrator.build_tools("Bank")}
    assert {"read_batch", "set_questions", "start_batch", "save_batch_plan", "message_planner", "read_planner",
            "save_quiz", "back_to_concierge", "press_build_it"} <= names
    assert not any("approve" in name for name in names), "it presses Build it; adding to the bank stays the person's"


def test_the_orchestrator_presses_build_it_under_the_batchs_rules(world, host):
    """Michele, 2026-10-23: the orchestrator can press Build it, if it wants or if the person asks."""
    batch_id = _running_batch(world, host)
    assert "no plan waiting" in batches.press_build_it(batch_id, 1, host)
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    assert "it is building" in batches.press_build_it(batch_id, 1, host)
    assert host.pressed_by == [("s1", "orchestrator")], "its Planner's conversation says who pressed it"
    assert "once the first build has passed" in batches.press_build_it(batch_id, 2, host), "the first builds alone"
    assert "already pressed" in batches.press_build_it(batch_id, 2, host)


def test_the_concierge_hands_a_request_over_only_when_the_orchestrator_can_take_it(monkeypatch):
    from agents import concierge
    monkeypatch.setattr(concierge, "resolve_bank", lambda name: BANK)
    monkeypatch.setattr(concierge, "view_issue", lambda number, bank_root=None: {"title": "Unit 8"})
    execute, outcome = concierge.build_tool_executor()
    call = {"bank_name": "Bank", "issue_number": 10}
    assert "only in the web app" in execute("hand_to_orchestrator", call) and outcome.batch is None
    batches.use_planner_host(FakeHost())
    current_session().settings.set_enabled("orchestrator", False)
    assert "switched off" in execute("hand_to_orchestrator", call) and outcome.batch is None
    current_session().settings.set_enabled("orchestrator", True)
    assert "Handing issue #10" in execute("hand_to_orchestrator", call)   # "issue", since 2026-10-30
    assert outcome.batch.issue == 10 and outcome.decided()


def test_a_request_for_several_questions_is_filed_without_drafts_when_the_orchestrator_takes_it(monkeypatch):
    """
    Live 2026-10-23: the Concierge declared three drafts for a batch; they took
    67 s on GitHub and the batch never used them (it makes its own). With the
    orchestrator able to take it, the issue is filed alone.
    """
    from agents import concierge
    monkeypatch.setattr(concierge, "resolve_bank", lambda name: BANK)
    asked = []

    def file_it(parsed):
        asked.append(parsed.branches)
        return "Issue #20 created: 'Three questions'."

    execute, _ = concierge.build_tool_executor(execute_issue_action=file_it)
    call = {"bank_name": "Bank", "action": "CREATE_NEW", "issue_title": "Three questions", "issue_body": "x",
            "new_question_paths": ["t/a.xml", "t/b.xml", "t/c.xml"]}
    batches.use_planner_host(FakeHost())
    current_session().settings.set_enabled("orchestrator", True)
    result = execute("create_or_use_issue", call)
    assert asked[-1] == [] and "hand_to_orchestrator" in result
    execute("create_or_use_issue", {**call, "new_question_paths": ["t/a.xml"]})
    assert asked[-1] == [("NEW", "t/a.xml")], "one question: its draft as before"
    current_session().settings.set_enabled("orchestrator", False)
    execute("create_or_use_issue", call)
    assert len(asked[-1]) == 3, "no orchestrator to take it: the drafts are made here"


class _ScriptedOrchestrator:
    """Calls the tools it is given, in order, one per turn, then answers."""

    def __init__(self, calls):
        self.calls, self.messages = list(calls), []

    def generate(self, system_prompt, user_message, tools=None, tool_executor=None, agent_label="", **kwargs):
        self.messages.append(user_message)
        results = [tool_executor(name, args) for name, args in self.calls.pop(0)] if self.calls else []
        return AgentResponse(text=" | ".join(results) or "ok", model="scripted", input_tokens=0, output_tokens=0,
                             agent_label=agent_label)


def test_the_hand_over_runs_the_talk_under_the_batchs_run_and_tells_the_concierge(world, host, monkeypatch):
    seen = {}
    # The orchestrator's own name for it (imported at the top since it has the tool too, 2026-10-28).
    monkeypatch.setattr(orchestrator, "execute_show_page", lambda target, agent: seen.setdefault("page", target))
    monkeypatch.setattr("agents.bank_requests.read_request", lambda bank, number, drafts: world.read(bank, number))
    monkeypatch.setattr("agents.question_banks.resolve_bank", lambda name: BANK)
    script = _ScriptedOrchestrator([[("set_questions", {"questions": [{"title": "A", "issue": 11}, {"title": "B"}]}),
                                     ("start_batch", {}), ("back_to_concierge", {})]])

    def backend():
        seen["run"] = current_run().run_id
        return script

    monkeypatch.setattr(orchestrator, "make_backend", backend)
    note, responses, navigation = orchestrator.hand_over(orchestrator.BatchHandoff("Bank", 10, "Italian"))
    batch = batches.store().for_issue("Bank", 10)
    assert "run as a batch" in note and navigation is None and len(responses) == 1
    assert seen["page"] == {"page": "batch", "bank_name": "Bank", "number": 10}
    assert seen["run"] == batch.orchestrator_run, "its calls count against the batch's cap"
    assert "#10: Unit 8: eigenvalues" in script.messages[0], "it opens with the request as it is now"
    assert "They write in Italian." in script.messages[0]
    assert batch.state == batches.RUNNING and [q.issue for q in batch.questions] == [11, 21]
    # Fix session 2026-10-22 (A5): start_batch makes no draft in the orchestrator's turn; it wakes the scheduler.
    assert host.started == [] and batches.runner().woken >= 1
    batches.tick(batch.id, host)  # the scheduler's first step
    assert len(host.started) == 2


# --- The final reviews, and the orchestrator's cross-check (2026-10-22) -------------------------------


def test_two_changes_in_the_same_instant_are_both_read_back(world):
    # Same length, and the same time on the file: the store took the second for the first and gave back the old one.
    batch = batches.create("Bank", 10)
    store = batches.store()
    path = store._path(batch.id)
    store.load(batch.id)
    then = os.stat(path)

    def change(b):
        b.plan_approval_untold = 1
    real = batches.replace_whole

    def in_the_same_instant(new, whole):
        real(new, whole)
        os.utime(whole, ns=(then.st_atime_ns, then.st_mtime_ns))
    batches.replace_whole = in_the_same_instant
    try:
        store.update(batch.id, change)
    finally:
        batches.replace_whole = real
    assert os.stat(path).st_mtime_ns == then.st_mtime_ns and os.stat(path).st_size == then.st_size
    assert store.load(batch.id).plan_approval_untold == 1


@pytest.fixture
def talk(monkeypatch):
    """The orchestrator's chat about a batch, open (and the scheduler's thread kept out of the test)."""
    monkeypatch.setattr(batches, "_runner", SimpleNamespace(ensure_running=lambda: None))
    opened = []

    def open_for(batch_id):
        session = object()
        batches.talk_opened(batch_id, session)
        opened.append((batch_id, session))

    yield open_for
    for batch_id, session in opened:
        batches.talk_closed(batch_id, session)


_FINDING = {"number": "F1", "student": "student_careless", "student_title": "Careless student",
            "what_happened": "Typed 3/6 and got 0.", "why_wrong": "An unsimplified fraction is right.",
            "planner_verdict": "not_a_defect", "planner_reason": "The question asks for lowest terms.",
            "person_verdict": "", "verdict": "not_a_defect"}


def test_a_questions_final_review_is_kept_in_the_batch_from_its_sitting_and_a_later_round_replaces_it(world, host):
    batch_id = _running_batch(world, host)
    host.plan_locked("s1")
    host.review_said("s1", "Round 1: the distractor for a sign slip works.", findings=[_FINDING], still_writing=True)
    batches.tick(batch_id, host)
    assert batches.store().load(batch_id).questions[0].review == {}, "kept only once its Planner's turn is over"

    host.views["s1"]["state"], host.views["s1"]["prompt_kind"] = "waiting_for_user", "chat"
    batches.tick(batch_id, host)
    review = batches.store().load(batch_id).questions[0].review  # on disk
    assert review["said"] == "Round 1: the distractor for a sign slip works." and review["round"] == 1
    assert review["build_passed"] and review["status"] == "Ready for your review"
    assert review["findings"][0]["verdict"] == "not_a_defect", "the verdicts as the review shows them"

    host.new_round("s1")
    batches.tick(batch_id, host)
    assert batches.store().load(batch_id).questions[0].review["round"] == 1, "kept until the next review is done"
    host.review_said("s1", "Round 2: the fraction is accepted now.", round=2)
    batches.tick(batch_id, host)
    review = batches.store().load(batch_id).questions[0].review
    assert review["round"] == 2 and review["said"] == "Round 2: the fraction is accepted now.", "replaced"
    assert review["findings"] == []

    host.ended("s1", added=True)
    batches.tick(batch_id, host)
    assert batches.store().load(batch_id).questions[0].review["status"] == "In the bank"


def test_the_cross_check_goes_to_the_orchestrator_once_all_reviews_are_final_and_again_after_a_new_round(
        world, host, talk):
    batch_id = _running_batch(world, host)
    batches.save_brief(batch_id, "Matrices as capital letters.")
    talk(batch_id)
    host.plan_locked("s1", plan="GOAL: eigenvalues of a 2x2")
    host.review_said("s1", "Q1 is fine.")
    batches.tick(batch_id, host)
    assert host.told == [], "question 2 has no final review yet"
    assert batches.view(batch_id, host)["cross_check"]["state"] == ""

    host.plan_locked("s2", plan="GOAL: eigenvectors, same matrix")
    host.review_said("s2", "Q2 uses lower-case matrices.")
    batches.tick(batch_id, host)
    batches.tick(batch_id, host)
    assert len(host.told) == 1, "once"
    text = host.told[0]
    assert text.startswith("[REVIEWS]") and "From the system, not the person" in text
    assert "Matrices as capital letters." in text, "the shared brief"
    assert "Q1 #11 Eigenvalues of a 2x2" in text and "GOAL: eigenvalues of a 2x2" in text and "Q1 is fine." in text
    assert "Q2 #12 Eigenvectors" in text and "GOAL: eigenvectors, same matrix" in text
    assert "Q2 uses lower-case matrices." in text
    assert batches.view(batch_id, host)["cross_check"]["state"] == "done"

    host.new_round("s2")
    batches.tick(batch_id, host)
    assert len(host.told) == 1 and batches.view(batch_id, host)["cross_check"]["state"] == "again"
    host.review_said("s2", "Q2 now uses capitals.", round=2)
    batches.tick(batch_id, host)
    batches.tick(batch_id, host)
    assert len(host.told) == 2 and "Q2 now uses capitals." in host.told[1], "again, once all are final again"
    assert "Q2 uses lower-case matrices." not in host.told[1]


def test_the_cross_check_leaves_out_a_discarded_question_and_waits_for_the_orchestrators_chat(world, host, talk):
    batch_id = _running_batch(world, host)
    host.plan_locked("s1")
    host.review_said("s1", "Q1 is fine.")
    host.ended("s2", added=False, outcome="abandoned_after_review")
    batches.tick(batch_id, host)
    assert host.told == [], "no chat open: nothing is given"
    shown = batches.view(batch_id, host)["cross_check"]
    assert shown["state"] == "waiting" and "Talk to the Coordinator" in shown["text"]

    talk(batch_id)
    batches.tick(batch_id, host)
    assert len(host.told) == 1
    assert "Q2 #12 Eigenvectors" in host.told[0] and "discarded, left out." in host.told[0]


def test_read_reviews_gives_the_same_material_and_counts_as_the_check(world, host, talk):
    batch_id = _running_batch(world, host)
    talk(batch_id)
    execute, _ = orchestrator.build_tool_executor(batch_id)
    host.plan_locked("s1")
    host.review_said("s1", "Q1 is fine.")
    batches.tick(batch_id, host)
    early = execute("read_reviews", {})
    assert "Q1 is fine." in early and "Q2 #12 Eigenvectors" in early and "No final review yet: Planning." in early

    host.plan_locked("s2")
    host.review_said("s2", "Q2 is fine.")
    text = execute("read_reviews", {})
    assert "Q1 is fine." in text and "Q2 is fine." in text
    batches.tick(batch_id, host)
    assert host.told == [], "the orchestrator already read them: not given again"
    assert "read_reviews" in {tool["name"] for tool in orchestrator.build_tools("Bank")}


def test_the_cross_check_reaches_the_orchestrators_open_chat_with_a_line_for_the_person(world, tmp_path, monkeypatch):
    """The real run host: the code's words answer the orchestrator's open chat prompt, never anyone else's."""
    from tests.test_webapp_server import _client, _until
    from webapp.server import foundations
    from webapp.server.batch_routes import RunHostPlanners
    monkeypatch.setattr("agents.bank_requests.read_request", lambda bank, number, drafts: world.read(bank, number))
    monkeypatch.setattr("agents.question_banks.resolve_bank", lambda name: BANK)
    batch = batches.create("Bank", 10)
    script = _ScriptedOrchestrator([])
    client = _client(tmp_path)
    host = client.app.state.host
    planners = RunHostPlanners(client.app.state)
    assert not planners.tell_orchestrator(batch.id, "[REVIEWS] early"), "no talk open"
    sitting = host.create(foundations.LOCAL_ACCOUNT_ID, foundations.LOCAL_WORKSPACE_ID,
                          pipeline=orchestrator.orchestrator_pipeline(batch.id, lambda: script))
    host.start(sitting)
    assert _until(lambda: host.state(sitting)["state"] == "waiting_for_user")
    assert planners.tell_orchestrator(batch.id, "[REVIEWS] Q1 ... [END OF REVIEWS]")
    assert _until(lambda: len(script.messages) == 1)
    assert script.messages[0].endswith("[REVIEWS] Q1 ... [END OF REVIEWS]"), "a turn on the material"
    records = host.sitting(sitting).run.records()
    assert [r["message"] for r in records if r["event"] == "batch_cross_check"] == [batches.CROSS_CHECK_LINE]
    assert not any(r["event"] == "message" and r["agent"] == "user" for r in records), "never shown as the person's"
    host.command(sitting, "stop", {}, "stop-1")
    assert _until(lambda: batches.talk_session(batch.id) is None), "the talk closed: nothing more is given"


# --- The whole road, on the stand-in server ----------------------------------------------------------


@pytest.mark.slow
def test_a_batch_on_the_standin_plans_waits_for_approval_and_builds_the_first_alone(tmp_path, monkeypatch,
                                                                                     real_batch_runner):
    from fastapi.testclient import TestClient
    from agents import editor_store
    from webapp.server.standin import create_standin_app
    monkeypatch.setattr(editor_store, "StackApiClient", editor_store.StackApiClient)
    monkeypatch.setattr(question_bank, "_run", question_bank._run)
    folder = tmp_path / "standin"
    folder.mkdir()
    client = TestClient(create_standin_app(str(folder)))
    base = "/api/banks/Stand-in bank/requests/1/batch"
    assert client.get(base).status_code == 404
    made = client.post(base).json()
    assert [q["title"] for q in made["questions"]] == ["Eigenvalues of a 2x2 matrix", "Diagonalise a symmetric 3x3 matrix"]
    assert made["state"] == "draft"

    def stages():
        return [q["stage"] for q in client.get(base).json()["questions"]]

    def until(wanted, seconds=60):
        deadline = time.time() + seconds
        while time.time() < deadline:
            if stages() == wanted:
                return True
            time.sleep(0.3)
        return False

    # A category no question could go in is refused before anything starts (the walk round, 2026-10-30).
    refused = client.post(base + "/start", json={"category": "linear: algebra"})
    assert refused.status_code == 422 and "isn't a valid category name" in refused.json()["detail"]
    assert client.get(base).json()["state"] == "draft"
    assert client.post(base + "/start", json={"category": "eigen"}).status_code == 200
    assert until(["plan_ready", "plan_ready"]), stages()
    first = client.get(base).json()["questions"][0]
    assert first["branch"] and first["sitting"] and first["issue"] == 2
    # The bank's batches name their drafts, so To do leaves them to the batch (the walk round, 2026-10-30).
    listed = client.get("/api/banks/Stand-in bank/batches").json()["batches"]
    assert first["branch"] in next(b for b in listed if b["issue"] == 1)["branches"]
    records = client.app.state.host.sitting(first["sitting"]).run.records()
    assert any(r["event"] == "orchestrator_message" and r["message"].startswith("Issue #2:") for r in records)

    unseen = client.post(base + "/approve", json={"positions": [1]}).json()
    assert unseen["approved"] == [] and unseen["changed"] == [1], "an approval names the plan the page showed (A13)"
    answer = client.post(base + "/approve", json={"positions": [1], "versions": {"1": first["plan_version"]}}).json()
    assert first["plan_version"] >= 1 and answer["approved"] == [1]
    assert until(["review", "plan_ready"]), stages()
    second = client.get(base).json()["questions"][1]
    assert client.post(base + "/approve", json={"all": True, "versions": {"2": second["plan_version"]}}).json()["approved"] == [2]
    assert until(["review", "review"]), stages()
    # Abandoned from the page (2026-10-23): the run host's Stop ends both Planners, nothing asked of GitHub.
    abandoned = client.post(base + "/abandon", json={"delete_drafts": False, "close_issues": False}).json()
    assert abandoned["state"] == "discarded" and abandoned["abandoned_at"]
    assert until(["abandoned", "abandoned"]), stages()
    assert client.get(base).json()["discard_pending"] is False


# --- Abandoning a batch (Michele, 2026-10-23: "abandon this run, delete the branches") ---------------


def test_abandoning_stops_every_planner_then_deletes_each_draft_and_closes_the_issues_once_it_has_stopped(world, host):
    batch_id = _running_batch(world, host)
    host.ended("s1", added=True)
    batches.tick(batch_id, host)
    batches.abandon(batch_id, delete_drafts=True, close_issues=True, host=host)
    assert host.stopped == ["s2"], "only the Planner still running is stopped"

    batches.tick(batch_id, host)
    assert world.discarded == [], "a Planner still finishing its step could push to a branch just deleted"
    shown = batches.view(batch_id, host)
    assert shown["state"] == "discarded" and shown["discard_pending"]
    assert any("Waiting for 1 Planner to finish the step it is in." in n for n in shown["needs"])

    host.ended("s2", added=False, outcome="stopped", state="stopped")
    batches.tick(batch_id, host)
    assert world.discarded == ["question-edit/q12"], "the question in the bank keeps its (merged) draft"
    closed = [n for n, change in world.edits if change == {"state": "CLOSED", "close_reason": "not planned"}]
    assert closed == [12, 10], "its sub-issue, then the request; the one in the bank was closed by its merge"
    shown = batches.view(batch_id, host)
    assert _stages(batch_id, host) == ["added", "abandoned"] and not shown["discard_pending"]
    assert shown["closed_request"]


def test_abandoning_without_asking_for_more_touches_nothing_on_github_and_starts_nothing(world, host, monkeypatch):
    monkeypatch.setenv("BATCH_MAX_RUNS", "1")
    batch_id = _running_batch(world, host)
    assert len(host.started) == 1
    batches.abandon(batch_id, delete_drafts=False, close_issues=False, host=host)
    host.ended("s1", added=False, outcome="stopped", state="stopped")
    batches.tick(batch_id, host)
    batches.tick(batch_id, host)
    assert _stages(batch_id, host) == ["abandoned", "abandoned"]
    assert len(host.started) == 1, "the question that hadn't started never starts"
    assert world.discarded == [] and world.edits == []


def test_what_abandoning_left_on_github_is_said_and_tried_again_by_abandoning_again(world, host):
    batch_id = _running_batch(world, host)
    world.left["question-edit/q11"] = ["its branch on GitHub (refused)"]
    batches.abandon(batch_id, delete_drafts=True, close_issues=False, host=host)
    host.ended("s1", added=False, outcome="stopped", state="stopped")
    host.ended("s2", added=False, outcome="stopped", state="stopped")
    batches.tick(batch_id, host)
    needs = batches.view(batch_id, host)["needs"]
    assert any(n.startswith("Question 1: Left on GitHub: its branch on GitHub (refused).") for n in needs)

    world.left.clear()
    batches.abandon(batch_id, delete_drafts=True, close_issues=False, host=host)
    batches.tick(batch_id, host)
    assert world.discarded.count("question-edit/q11") == 2 and world.discarded.count("question-edit/q12") == 2
    assert not any("Left on GitHub" in n for n in batches.view(batch_id, host)["needs"])


def test_a_batch_with_every_question_in_the_bank_cant_be_abandoned(world, host):
    batch_id = _running_batch(world, host)
    batches.store().update(batch_id, lambda b: setattr(b, "state", batches.DONE))
    with pytest.raises(ValueError, match="nothing to abandon"):
        batches.abandon(batch_id, delete_drafts=True, close_issues=True, host=host)


def test_the_orchestrator_abandons_the_batch_with_what_the_person_asked(world, host):
    """It used to answer "I have no tool to abandon a run, delete branches ..." (Michele, 2026-10-23)."""
    assert {"abandon_batch", "switch_assistant"} <= {tool["name"] for tool in orchestrator.build_tools("Bank")}
    batch_id = _running_batch(world, host)
    execute, _ = orchestrator.build_tool_executor(batch_id)
    answer = execute("abandon_batch", {"delete_drafts": True, "close_issues": False})
    assert answer.startswith("Abandoned: every Planner is stopping") and "You abandoned this batch" in answer
    kept = batches.store().load(batch_id)
    assert (kept.state, kept.delete_drafts, kept.close_issues) == (batches.DISCARDED, True, False)
    assert sorted(host.stopped) == ["s1", "s2"]


# --- The orchestrator reads the materials, the issues and what the person attaches (2026-10-23) ------


PHOTO = '[Image "ex3.png", transcribed by AI]\nExercise 3: the line through A(1, 2) and B(3, 8).\n[End of image]'


@pytest.fixture
def on_github(world, monkeypatch):
    """The orchestrator's own reads of the request go to the world too."""
    monkeypatch.setattr("agents.bank_requests.read_request", lambda bank, number, drafts: world.read(bank, number))
    monkeypatch.setattr("agents.question_banks.resolve_bank", lambda name: BANK)
    return world


def test_the_orchestrator_reads_the_materials_and_other_issues_as_the_planner_does(on_github, tmp_path, monkeypatch):
    """Michele, 2026-10-23: the orchestrator has access to the uploaded materials."""
    (tmp_path / "private-materials").mkdir()
    (tmp_path / "private-materials" / "unit8.md").write_text("Unit 8 notes: write eigenvalues as lambda_1, lambda_2.")
    names = {tool["name"] for tool in orchestrator.build_tools("Bank")}
    assert {"read_material", "search_materials", "read_issue"} <= names
    batch = batches.create("Bank", 10)
    execute, _ = orchestrator.build_tool_executor(batch.id)
    assert "lambda_1" in execute("read_material", {"name": "private/unit8.md"})
    assert "private/unit8.md" in execute("search_materials", {"query": "eigenvalues"})
    from agents import issue_context
    monkeypatch.setattr(issue_context, "view_issue", lambda number, bank_root=None: {
        "number": number, "title": "Old unit", "state": "CLOSED", "body": "Same notation as unit 7.",
        "comments": [{"author": {"login": "ana"}, "createdAt": "2026-10-01", "body": "And integer entries."}]})
    assert "And integer entries." in execute("read_issue", {"number": 7})


def test_the_orchestrators_opening_has_the_requests_comments_and_names_the_materials(on_github, tmp_path):
    (tmp_path / "private-materials").mkdir()
    (tmp_path / "private-materials" / "unit8.md").write_text("notes")
    on_github.requests[10]["comments"] = [{"by": "michele", "at": "2026-10-23T08:00", "body": f"Attached:\n\n{PHOTO}"}]
    batch = batches.create("Bank", 10)
    text = orchestrator.opening(batch.id)
    assert "By hand." in text and "Exercise 3: the line through" in text, "a photo attached to the request is a comment"
    assert "The person's materials (read_material, search_materials): private/unit8.md." in text


def test_what_the_person_attaches_in_the_orchestrators_chat_goes_on_the_request_once(on_github):
    """Before, it stayed in the orchestrator's conversation and no Planner saw it."""
    batch = batches.create("Bank", 10)
    assert orchestrator.post_attachments(batch.id, "How is it going?") == ""
    note = orchestrator.post_attachments(batch.id, f"Use this one too.\n\n{PHOTO}")
    assert note == orchestrator.ATTACHMENTS_POSTED_NOTE.format(issue=10)
    assert on_github.edits == [(10, {"comment": f"Attached by the person in the chat:\n\n{PHOTO}"})]
    on_github.requests[10]["comments"] = [{"by": "michele", "at": "", "body": on_github.edits[0][1]["comment"]}]
    assert orchestrator.post_attachments(batch.id, f"Again:\n\n{PHOTO}") == "", "the request already carries it"
    assert len(on_github.edits) == 1


def test_an_attachment_that_cant_go_on_the_request_is_said_to_the_orchestrator(on_github, monkeypatch):
    def refuses(number, bank_root=None, **change):
        raise RuntimeError("gh: HTTP 403")

    monkeypatch.setattr(question_bank, "edit_issue", refuses)
    batch = batches.create("Bank", 10)
    note = orchestrator.post_attachments(batch.id, PHOTO)
    assert "couldn't be put on issue #10 (gh: HTTP 403)" in note and "only in this conversation" in note


def test_the_orchestrator_hears_that_the_attachment_went_on_the_request(on_github, monkeypatch):
    from agents.navigation_request import NavigationRequest, format_navigation_request
    script = _ScriptedOrchestrator([])
    typed = iter([f"Here is the exercise.\n\n{PHOTO}", format_navigation_request(NavigationRequest("Bank", "", "concierge"))])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
    batch = batches.create("Bank", 10)
    result = orchestrator.run_orchestrator_session(batch.id, script, open_with_a_turn=False)
    assert result.navigation is not None and len(script.messages) == 1
    assert script.messages[0].endswith(orchestrator.ATTACHMENTS_POSTED_NOTE.format(issue=10))
    assert PHOTO in script.messages[0] and "#10: Unit 8: eigenvalues" in script.messages[0], "the opening rides along"


# --- The cross-check's suggested changes reach each Planner (issue #45) ------------------------------


def test_suggested_changes_are_kept_and_sent_only_when_the_person_sends_them(world, host):
    batch_id = _running_batch(world, host)
    s1 = batches.store().load(batch_id).questions[0].sitting
    batches.suggest_changes(batch_id, 1, "Use the same notation as question 2: lambda for each eigenvalue.")
    row = batches.view(batch_id, host)["questions"][0]
    assert row["suggested"].startswith("Use the same notation") and not getattr(host, "said", [])
    assert row["why_not_send"] == "Its Planner is working: send these when it waits for you."

    host.reviewed(s1)
    assert batches.view(batch_id, host)["questions"][0]["why_not_send"] == ""
    assert "builds again" in batches.send_suggestion(batch_id, 1, host)
    [(sitting, text)] = host.said
    assert sitting == s1 and "build it again" in text and "lambda for each eigenvalue" in text  # the person's own request
    with pytest.raises(ValueError, match="Sent already"):
        batches.send_suggestion(batch_id, 1, host)


def test_changes_sent_to_a_question_that_waits_its_turn_reach_its_planner_when_it_starts(world, host):
    """The exacting tester, 2026-12-28: Q4 waited for Q1's plan, and Send said "Its conversation is over"."""
    batch_id = _running_batch(world, host, [{"title": "A", "issue": 11}, {"title": "B", "issue": 12, "follows": [1]}])
    batches.suggest_changes(batch_id, 2, "Ask where the parabola meets the y-axis instead.")
    assert batches.view(batch_id, host)["questions"][1]["why_not_send"] == ""
    assert "starts with these changes" in batches.send_suggestion(batch_id, 2, host)
    row = batches.view(batch_id, host)["questions"][1]
    assert row["starts_with_suggestion"] and not getattr(host, "said", [])
    batches.stop_waiting(batch_id, 2)
    batches.tick(batch_id, host)
    assert "the person asked for this change" in host.started[1].first and "meets the y-axis" in host.started[1].first
    assert not batches.view(batch_id, host)["questions"][1]["starts_with_suggestion"]


def test_a_suggestion_is_no_longer_shown_once_its_question_is_in_the_bank(world, host):
    # Tester D, 2026-12-04, on the installed app: Q2 was added after its rebuild passed, and its row still
    # showed the Coordinator's "Do not approve yet" about the first draft, with a Send that could only refuse.
    batch_id = _running_batch(world, host)
    batches.suggest_changes(batch_id, 1, "Do not approve yet: the feedback is duplicated.")
    host.ended("s1", added=True)
    row = batches.view(batch_id, host)["questions"][0]
    assert row["stage"] == "added"
    assert row["suggested"] == "" and row["why_not_send"] == ""


def test_the_orchestrator_keeps_changes_and_sends_them_only_when_told(world, host):
    batch_id = _running_batch(world, host)
    s1 = batches.store().load(batch_id).questions[0].sitting
    host.reviewed(s1)
    execute, _ = orchestrator.build_tool_executor(batch_id)
    kept = execute("suggest_changes", {"question": 1, "changes": "Say 'eigenvalue', not 'root'."})
    assert kept.startswith("Kept for question 1") and not getattr(host, "said", [])
    sent = execute("suggest_changes", {"question": 1, "changes": "Say 'eigenvalue', not 'root'.", "send": True})
    assert sent.startswith("Sent to question 1") and len(host.said) == 1
    assert execute("suggest_changes", {"question": 1, "changes": " "}).startswith("Error: Say what to change")


def test_a_question_stopped_by_a_colleagues_save_says_why_on_its_row(world, host):
    # Team run 3 (2026-11-01): Q6 sat "stopped on an error" for two rounds; its row now says why, and the page
    # offers Carry on from their version (agents/work.py joins it to this batch again).
    batch_id = _running_batch(world, host)
    s1 = batches.store().load(batch_id).questions[0].sitting
    host.views[s1]["crash"] = "cai saved a newer version of this draft at 16:20 while this one was being written."
    host.ended(s1, added=False, outcome="", state="crashed")
    batches.tick(batch_id, host)
    row = batches.view(batch_id, host)["questions"][0]
    assert row["stage"] == batches.CRASHED and row["ended_why"].startswith("cai saved a newer version")


def test_the_coordinator_puts_people_on_a_question_its_sub_issue_and_its_draft(world, host, monkeypatch):
    # Issue #39 (team run 3): the coordinator split the work in the chat, and every row still said she was on it.
    from agents import bank_requests
    batch_id = _running_batch(world, host)
    done = []
    monkeypatch.setattr(bank_requests, "assign_request", lambda bank, n, add=(), remove=(): done.append(("issue", n, add)))
    monkeypatch.setattr(bank_requests, "assign_draft", lambda bank, b, add=(), remove=(): done.append(("draft", b, add)))
    execute, _ = orchestrator.build_tool_executor(batch_id)
    q1 = batches.store().load(batch_id).questions[0]
    assert execute("assign_question", {"question": 1, "people": ["ben"]}).startswith("Question 1 (#11) is now ben's")
    assert done == [("issue", 11, ["ben"]), ("draft", q1.branch, ["ben"])]
    assert execute("assign_question", {"question": 1, "people": []}).startswith("Error: Name who")


# --- A batch that goes on by itself, and Add all that passed (Michele, 2026-12-28) --------------------


DEFECT = {"number": "F1", "student_title": "Typical student", "why_wrong": "The hint is about something else.", "verdict": "defect"}


def _going_on(world, host):
    batch = batches.create("Bank", 10)
    batches.start(batch.id, go_on=True)
    batches.tick(batch.id, host)
    return batch.id


def test_a_small_batch_that_goes_on_by_itself_builds_every_plan_as_soon_as_it_is_ready(world, host):
    """Blind tester, 2026-12-28: three short questions waited for the first one's whole build."""
    batch_id = _going_on(world, host)
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    batches.tick(batch_id, host)
    assert host.built == ["s1", "s2"] and not batches.store().load(batch_id).trial


def test_a_question_to_change_is_found_by_a_path_without_its_xml(world):
    """Blind tester, 2026-12-28: "the bank has no question at ..." of one that was there."""
    batch = batches.create("Bank", 10)
    batches.set_questions(batch.id, [{"title": "Old", "mode": "EDIT", "path": "algebra/old"}])
    assert batches.store().load(batch.id).questions[0].path == "algebra/old.xml"


def test_the_coordinator_is_told_what_was_pressed_on_the_page_once(on_github, monkeypatch, host):
    """Blind tester, 2026-12-28: it asked whether to start a batch that was already building."""
    from agents.navigation_request import NavigationRequest, format_navigation_request
    batch = batches.create("Bank", 10)
    script = _ScriptedOrchestrator([])

    def typed():
        yield "How many questions?"
        batches.start(batch.id, go_on=True)
        yield "How is it going?"
        yield "And now?"
        yield format_navigation_request(NavigationRequest("Bank", "", "concierge"))
    lines = typed()
    monkeypatch.setattr("builtins.input", lambda prompt="": next(lines))
    orchestrator.run_orchestrator_session(batch.id, script, open_with_a_turn=False)
    first, second, third = script.messages
    assert "has started" not in first and "has started" in second and "ask for none" in second
    assert second.endswith("How is it going?") and third == "And now?"


def test_a_change_the_person_asks_for_is_sent_whatever_was_sent_before(world, host):
    """Blind tester, 2026-12-28: they asked in the chat, and it was "kept for you to send"."""
    batch_id = _going_on(world, host)
    host.plan_drafted("s1")
    batches.store().update(batch_id, lambda b: setattr(b.question(1), "auto_changes", batches.AUTO_CHANGES_PER_QUESTION))
    batches.use_planner_host(host)
    execute, outcome = orchestrator.build_tool_executor(batch_id)
    assert execute("send_changes", {"question": 1, "changes": "Drag one point."}).startswith("Not sent")
    outcome.person_asked = True
    assert execute("send_changes", {"question": 1, "changes": "Drag one point."}).startswith("Sent")
    assert batches.store().load(batch_id).question(1).auto_changes == batches.AUTO_CHANGES_PER_QUESTION, "not one of its own"


def test_a_plan_saved_in_a_batch_that_goes_on_by_itself_asks_nobody(world, host):
    batch_id = _going_on(world, host)
    execute, _ = orchestrator.build_tool_executor(batch_id)
    said = execute("save_batch_plan", {"text": "Shared: x is the variable."})
    assert "nobody approves it" in said and "send_changes" in said
    assert "needs no approval" in execute("read_batch_plan", {})


def test_a_larger_batch_that_goes_on_by_itself_builds_the_first_alone(world, host, monkeypatch):
    monkeypatch.setattr(batches, "SMALL_BATCH", 1)
    batch_id = _going_on(world, host)
    host.plan_drafted("s1")
    host.plan_drafted("s2")
    batches.tick(batch_id, host)
    assert host.built == ["s1"] and host.pressed_by == [("s1", "batch")], "the first build still goes alone"
    assert _stages(batch_id, host)[1] == "approved", "a plan nobody is asked about is never shown as waiting for the person"
    host.plan_locked("s1")
    host.reviewed("s1")
    batches.tick(batch_id, host)
    assert host.built == ["s1", "s2"]


def test_a_question_that_follows_another_starts_once_that_plan_is_settled_when_the_batch_goes_on(world, host):
    batch = batches.create("Bank", 10)
    batches.set_questions(batch.id, [{"title": "Eigenvalues of a 2x2", "issue": 11},
                                     {"title": "Eigenvectors", "issue": 12, "follows": [1]}], category="algebra")
    batches.start(batch.id, go_on=True)
    batches.tick(batch.id, host)
    assert len(host.started) == 1
    host.plan_drafted("s1")
    batches.tick(batch.id, host)
    assert len(host.started) == 2 and "GOAL: draft" in host.started[1].first


def test_without_it_every_plan_waits_for_the_person_and_the_switch_can_be_turned_on_later(world, host):
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    batches.tick(batch_id, host)
    assert host.built == [] and _stages(batch_id, host)[0] == "plan_ready"
    batches.set_go_on(batch_id, True)
    batches.tick(batch_id, host)
    assert host.built == ["s1"]


def test_what_the_students_found_is_sent_to_be_fixed_twice_then_waits_for_the_person(world, host):
    batch_id = _going_on(world, host)
    host.plan_locked("s1")
    for round_number in (1, 2, 3):
        host.review_said("s1", "One real problem.", round=round_number, findings=[DEFECT])
        batches.tick(batch_id, host)
        batches.tick(batch_id, host)
    assert len(host.fixed) == batches.AUTO_FIXES_PER_QUESTION == 2
    assert "F1 (Typical student): The hint is about something else." in host.fixed[0][1]
    shown = batches.view(batch_id, host)["questions"][0]
    assert (shown["stage_words"], shown["can_add"], shown["why_not_add"]) == ("Something to fix", False, "It has something to fix.")


def test_a_question_that_cost_far_more_than_any_other_waits_for_the_person_instead_of_going_round_again(world, host, monkeypatch):
    """Michele, 2026-12-29: costs mustn't run away when something is wrong, and no real run may be stopped."""
    spent = {"usd": batches.ASK_ABOVE_USD}
    monkeypatch.setattr(batches, "journal_totals_since", lambda *_, **__: (9, spent["usd"]))
    batch_id = _going_on(world, host)
    host.plan_locked("s1")
    host.review_said("s1", "One real problem.", round=1, findings=[DEFECT])
    batches.tick(batch_id, host)
    assert not getattr(host, "fixed", []) and batches.view(batch_id, host)["questions"][0]["stage_words"] == "Something to fix"
    spent["usd"] = 1.23  # the dearest real one so far goes on as before
    batches.tick(batch_id, host)
    assert len(host.fixed) == 1


def test_a_passed_draft_its_planner_would_change_first_is_never_added_with_the_rest(world, host):
    """Found walking the app (2026-12-28): full marks for an area of 0, "Suggested decision: REJECT", and Add offered."""
    batch_id = _running_batch(world, host)
    host.plan_locked("s1")
    host.review_said("s1", "The follow-through gives full marks for 0. Suggested decision: REJECT and keep the draft.")
    batches.tick(batch_id, host)
    shown = batches.view(batch_id, host)["questions"][0]
    assert (shown["can_add"], shown["stage_words"]) == (False, "Something to fix")
    with pytest.raises(ValueError, match="No question is ready"):
        batches.add_passed(batch_id, host)
    batches.set_go_on(batch_id, True)
    batches.tick(batch_id, host)
    assert host.fixed == [("s1", batches.SEND_IT_BACK)]


def test_nothing_is_sent_to_be_fixed_unasked_or_in_a_question_the_person_is_talking_about(world, host):
    batch_id = _running_batch(world, host)
    host.plan_locked("s1")
    host.review_said("s1", "One real problem.", findings=[DEFECT])
    batches.tick(batch_id, host)
    batches.set_go_on(batch_id, True)
    host.views["s1"]["person_commands"] = 1
    batches.tick(batch_id, host)
    assert not hasattr(host, "fixed")


def test_an_answer_from_the_batchs_page_reaches_the_planner_and_is_not_taking_it_over(world, host):
    batch_id = _running_batch(world, host)
    host.asked("s1")
    assert batches.view(batch_id, host)["questions"][0]["asks"] == "Does that match what you want?"
    said = host.tell_as_person
    host.tell_as_person = lambda sitting, text: said(sitting, text) and not host.views[sitting].update(person_commands=1)
    batches.answer(batch_id, 1, " Yes, whole numbers. ", host)
    assert host.said == [("s1", "Yes, whole numbers.")]
    assert batches.view(batch_id, host)["questions"][0]["taken_over"] is False
    with pytest.raises(ValueError, match="isn't waiting"):
        batches.answer(batch_id, 1, "Again", host)


def test_add_all_that_passed_adds_one_after_the_other_and_leaves_what_has_something_to_decide(world, host):
    world.requests[10]["sub_requests"].append({"number": 14, "title": "Diagonalise", "state": "OPEN"})
    world.requests[14] = {"title": "Diagonalise", "body": ""}
    batch_id = _running_batch(world, host)
    for sitting, findings in (("s1", []), ("s2", [DEFECT]), ("s3", [])):
        host.plan_locked(sitting)
        host.review_said(sitting, "I would merge this.", findings=findings)
    batches.tick(batch_id, host)
    assert [q["can_add"] for q in batches.view(batch_id, host)["questions"]] == [True, False, True]
    batches.add_passed(batch_id, host)
    batches.tick(batch_id, host)
    assert host.adding == ["s1"], "one merge at a time"
    assert batches.view(batch_id, host)["questions"][0]["stage_words"] == "Going into the bank"
    host.ended("s1")
    batches.tick(batch_id, host)
    batches.tick(batch_id, host)
    assert host.adding == ["s1", "s3"]
    host.ended("s3")
    batches.tick(batch_id, host)
    assert _stages(batch_id, host) == ["added", "review", "added"]


def test_a_refused_add_is_said_on_its_question_and_the_next_one_goes(world, host):
    batch_id = _running_batch(world, host)
    for sitting in ("s1", "s2"):
        host.plan_locked(sitting)
        host.review_said(sitting, "I would merge this.")
    batches.tick(batch_id, host)
    host.refusals = {"s1": "STACK isn't answering."}
    batches.add_passed(batch_id, host)
    batches.tick(batch_id, host)
    assert host.adding == ["s2"]
    assert batches.view(batch_id, host)["questions"][0]["add_refused"] == "STACK isn't answering."


def test_a_restart_keeps_a_question_whose_build_had_passed_instead_of_starting_it_again(world, host):
    """The walk of 2026-12-28: five finished questions came back asking the person to confirm what they were."""
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    batches.approve(batch_id, [1], host)
    host.plan_locked("s1")
    host.reviewed("s1")
    batches.tick(batch_id, host)
    batches.use_planner_host(FakeHost())
    after = batches.planner_host()
    batches.resume(batch_id)
    batches.tick(batch_id, after)
    first, second = batches.view(batch_id, after)["questions"][:2]
    assert first["stage"] == "kept" and "passed STACK's tests" in first["ended_why"] and first["branch"]
    assert second["stage"] == "planning" and len(after.started) == 1, "only the unfinished one starts again"


def test_a_batchs_question_is_named_by_its_title_not_its_file(world, host):
    """"Vertex of y = x^2 + bx + c" was called "Vertex y x 2 bx c" in the bank (the walk of 2026-12-28)."""
    from types import SimpleNamespace

    from agents.planned_authoring import _question_name
    batch_id = _running_batch(world, host)

    def rename(b):
        b.question(1).title = "Zeros of  y < x^2 & more"
    batches.store().update(batch_id, rename)
    branch = batches.store().load(batch_id).question(1).branch
    path = "algebra/zeros_y_x_2/zeros_y_x_2.xml"
    assert _question_name(SimpleNamespace(branch_name=branch), path) == "Zeros of y &lt; x^2 &amp; more"
    assert _question_name(SimpleNamespace(branch_name="question-edit/another"), path) == "Zeros y x 2"
    batches.store().update(batch_id, lambda b: setattr(b, "single", True))
    assert batches.title_of_draft(branch) == "", "on its own, its title is the person's request, not a name"


def test_in_progress_reads_where_each_draft_with_a_conversation_here_stands(world, host):
    batch_id = _running_batch(world, host)
    host.plan_drafted("s1")
    batch = batches.store().load(batch_id)
    here = batches.at_work_here("Bank", host)
    assert here[batch.question(1).branch]["stage"] == "plan_ready" and here[batch.question(1).branch]["sitting"] == "s1"
    assert here[batch.question(2).branch]["stage_words"] == batches.STAGE_WORDS["planning"]
    host.ended("s1", added=False, outcome="kept")
    batches.tick(batch_id, host)
    assert batch.question(1).branch not in batches.at_work_here("Bank", host), "no conversation left on it"
    assert batches.at_work_here("Another bank", host) == {}


def test_the_coordinator_opens_with_the_list_only_when_the_batch_has_no_questions_yet(world, monkeypatch):
    """New question's Several together (2026-12-28): it greeted, and waited to be told what it had been given."""
    opened = []
    monkeypatch.setattr(orchestrator, "run_orchestrator_session",
                        lambda batch_id, backend, open_with_a_turn: opened.append(open_with_a_turn))
    batch = batches.create("Bank", 10)
    orchestrator.orchestrator_pipeline(batch.id, lambda: None)()
    batches.store().update(batch.id, lambda b: b.questions.clear())
    orchestrator.orchestrator_pipeline(batch.id, lambda: None)()
    assert opened == [False, True]


def test_after_enough_builds_by_itself_a_question_waits_for_the_person(world, host):
    batch_id = _running_batch(world, host)
    host.plan_locked("s1")
    host.review_said("s1", "One real problem.", findings=[DEFECT])
    host.views["s1"]["conversation"]["review"]["round"] = batches.MAX_BUILDS_ALONE
    batches.set_go_on(batch_id, True)
    batches.tick(batch_id, host)
    assert not hasattr(host, "fixed")
