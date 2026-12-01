"""
Regression tests for running several questions at once (log 2026-10-22, end of day):
a new question's path is reserved against the drafts in progress, a sweep never
deletes a draft that has no PR yet, and every journal row names its question run.
"""

import csv
import os
import subprocess
import sys
import threading
import time

import pytest

from agents import pipeline_usage_log, question_bank
from agents.question_bank import (
    _numbered_path, _worktrees_to_prune, create_new_question_stub, free_question_path, question_file_exists,
    reserved_new_question_path,
)
from agents.run_context import current_run, set_run_question, use_run
from tests.conftest import write_question

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _new_draft(bank, path):
    """What the two callers in agents/planned_authoring.py do: reserve, then make the draft inside the lock."""
    with reserved_new_question_path(path, bank_root=bank) as free_path:
        create_new_question_stub(free_path, issue_ref="#1", bank_root=bank)
    return free_path


# --- the path ---

def test_numbered_path_keeps_the_folder_per_question_shape():
    assert _numbered_path("algebra/roots/roots.xml", 2) == "algebra/roots_2/roots_2.xml"
    assert _numbered_path("algebra/roots.xml", 3) == "algebra/roots_3.xml"


def test_free_question_path_skips_every_taken_number():
    taken = {"a/q/q.xml", "a/q_2/q_2.xml"}
    assert free_question_path("a/q/q.xml", taken) == "a/q_3/q_3.xml"
    assert free_question_path("a/r/r.xml", taken) == "a/r/r.xml"


def test_a_path_held_by_a_draft_in_progress_gets_2(bank, standin_github):
    """The 2026-10-20 collision (Test bank PRs #142/#143): the second run's check read only main."""
    first = _new_draft(bank, "physics/ball/ball.xml")
    assert first == "physics/ball/ball.xml"
    # What the old check saw: nothing on main, so the second run would have taken the same path.
    assert not question_file_exists("physics/ball/ball.xml", bank_root=bank)

    assert _new_draft(bank, "physics/ball/ball.xml") == "physics/ball_2/ball_2.xml"


def test_a_name_on_main_is_skipped_when_numbering(bank, standin_github):
    write_question(bank, "physics/ball_2/ball_2.xml", "<quiz/>")
    _new_draft(bank, "physics/ball/ball.xml")
    assert _new_draft(bank, "physics/ball/ball.xml") == "physics/ball_3/ball_3.xml"


def test_a_closed_drafts_name_is_free_again(bank, standin_github, monkeypatch):
    """PRs #143/#144 were closed: their branches must not hold the name forever (and none is deleted)."""
    _new_draft(bank, "algebra/parabola/parabola.xml")
    branch = next(head for (_, head), pr in standin_github.prs.items() if pr["state"] == "OPEN")
    standin_github.prs[next(k for k in standin_github.prs if k[1] == branch)]["state"] = "CLOSED"
    monkeypatch.setattr(question_bank, "_YOUNG_DRAFT_SECONDS", 0)  # the branch is no longer "just made"

    assert _new_draft(bank, "algebra/parabola/parabola.xml") == "algebra/parabola/parabola.xml"


def test_a_draft_with_no_pr_yet_still_holds_its_name(bank, standin_github):
    """A run between its push and its PR: young branches count even without a PR."""
    _new_draft(bank, "algebra/cubic/cubic.xml")
    standin_github.prs.clear()  # as if the PR didn't exist yet
    assert _new_draft(bank, "algebra/cubic/cubic.xml") == "algebra/cubic_2/cubic_2.xml"


def test_two_threads_reserving_the_same_path_get_different_names(bank, standin_github):
    """Six runs at once (the batch default) start in the same second, as on 2026-10-20."""
    start = threading.Barrier(2)
    results, errors = [], []

    def run():
        try:
            start.wait()
            results.append(_new_draft(bank, "geometry/circle/circle.xml"))
        except Exception as error:  # surfaced below; a thread's exception is otherwise lost
            errors.append(error)

    threads = [threading.Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
    assert not errors
    assert sorted(results) == ["geometry/circle/circle.xml", "geometry/circle_2/circle_2.xml"]


def test_a_lock_left_by_a_crash_is_ignored(bank, standin_github):
    lock_path = question_bank._lock_file_path(bank)
    open(lock_path, "w").close()
    old = time.time() - question_bank._STALE_LOCK_SECONDS - 60
    os.utime(lock_path, (old, old))

    assert _new_draft(bank, "algebra/line/line.xml") == "algebra/line/line.xml"
    assert not os.path.exists(lock_path)


def _a_dead_process_id() -> int:
    """The id of a process that has just ended."""
    ended = subprocess.run([sys.executable, "-c", "import os; print(os.getpid())"], capture_output=True, text=True)
    return int(ended.stdout.strip())


def test_a_lock_whose_process_is_gone_is_broken_at_once(bank, standin_github):
    """C6 (review of 2026-10-22): a killed run's lock file made every other run wait 3 minutes, then fail, for 10."""
    lock_path = question_bank._lock_file_path(bank)
    with open(lock_path, "w", encoding="utf-8") as f:
        f.write(f"{_a_dead_process_id()} its-token")  # fresh: the old 10-minute rule wouldn't break it
    started = time.monotonic()
    assert _new_draft(bank, "algebra/line/line.xml") == "algebra/line/line.xml"
    assert time.monotonic() - started < 60 and not os.path.exists(lock_path)


def test_a_lock_held_by_a_live_process_is_waited_for(bank, monkeypatch):
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        with open(question_bank._lock_file_path(bank), "w", encoding="utf-8") as f:
            f.write(f"{holder.pid} its-token")
        monkeypatch.setattr(question_bank, "_LOCK_WAIT_SECONDS", 0.5)
        with pytest.raises(RuntimeError, match="Another run has been using this bank"):
            with question_bank._new_question_lock(bank):
                pass
        assert os.path.exists(question_bank._lock_file_path(bank)), "someone else's lock is never removed"
    finally:
        holder.kill()
        holder.wait()


def test_a_holder_whose_lock_was_broken_never_removes_the_next_owners(bank):
    """C6: after a stale lock was broken, the old holder's way out deleted the new owner's file."""
    lock_path = question_bank._lock_file_path(bank)
    with question_bank._new_question_lock(bank):
        mine = open(lock_path, encoding="utf-8").read()
        assert mine.split(" ")[0] == str(os.getpid()) and len(mine.split(" ")[1]) == 32
        with open(lock_path, "w", encoding="utf-8") as f:
            f.write("424242 the-next-owners-token")  # broken and taken by another run meanwhile
    assert open(lock_path, encoding="utf-8").read() == "424242 the-next-owners-token"
    os.remove(lock_path)


def test_two_processes_take_the_lock_in_turn(bank):
    """T7: the threads test exercised only the in-process lock; this one is the lock file between processes."""
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import sys, time\n"
         "from agents.question_bank import _new_question_lock\n"
         "with _new_question_lock(sys.argv[1]):\n"
         "    print('held', flush=True)\n"
         "    time.sleep(2)\n", bank],
        cwd=PROJECT_ROOT, stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        started = time.monotonic()
        with question_bank._new_question_lock(bank):
            waited = time.monotonic() - started
        assert waited > 0.5, "the other process held the lock: this one had to wait"
        assert holder.wait(timeout=60) == 0
        assert not os.path.exists(question_bank._lock_file_path(bank))
    finally:
        holder.kill()
        holder.wait()


def test_every_git_and_gh_call_under_the_lock_has_a_timeout(bank, monkeypatch):
    """C6: a hung gh call held the lock, and every run reserving a name, forever."""
    monkeypatch.setattr(question_bank, "_LOCKED_CALL_TIMEOUT_SECONDS", 0.5)
    hang = [sys.executable, "-c", "import time; time.sleep(30)"]
    started = time.monotonic()
    with question_bank._new_question_lock(bank):
        with pytest.raises(RuntimeError, match="timed out after 0.5 seconds"):
            question_bank._run(hang, cwd=bank)
    assert time.monotonic() - started < 20
    assert question_bank._run([sys.executable, "-c", "print('no lock, no timeout')"], cwd=bank) == "no lock, no timeout"


def test_a_question_made_by_hand_in_the_blank_form_reserves_its_path_too(bank, standin_github, tmp_path):
    """C5: only the AI road reserved the path; the blank form's save started a draft on a taken name."""
    import json
    import agents.question_banks as question_banks
    from agents.app_service import AgentRun, commit_hand_edit
    from agents.human_edit import SaveTarget
    from agents.session import new_session
    from tests.test_session_draft import QUESTION_XML
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        json.dump([{"name": "Test bank", "path": bank}], f)
    _new_draft(bank, "physics/ball/ball.xml")  # an AI run's draft in progress on that name

    run = AgentRun(new_session(log_path=str(tmp_path / "hand.jsonl")))
    session = commit_hand_edit(run, {"bank_name": "Test bank", "new_question": True}, SaveTarget(None, ""), False,
                               "physics/ball/ball.xml", QUESTION_XML, "", "QUESTIONTEXT:\nnew\n", log=False)
    assert session.relative_path == "physics/ball_2/ball_2.xml"
    (renamed,) = [r for r in run.records() if r["event"] == "path_renamed"]
    (edit,) = [r for r in run.records() if r["event"] == "human_edit"]
    assert renamed["path"] == "physics/ball_2/ball_2.xml" and renamed["requested"] == "physics/ball/ball.xml"
    assert edit["relative_path"] == "physics/ball_2/ball_2.xml"
    assert not os.path.exists(question_bank._lock_file_path(bank))
    assert _new_draft(bank, "physics/ball/ball.xml") == "physics/ball_3/ball_3.xml", "and the hand-made draft holds its name"


# --- the sweep ---

def test_prune_leaves_a_worktree_made_in_the_last_minutes_alone():
    """Another sitting's sweep deleted a new draft's worktree in the seconds before its PR existed."""
    worktree_branches = [("/wt/new", "question-edit/new"), ("/wt/old", "question-edit/old")]
    assert _worktrees_to_prune(worktree_branches, live_branches=set(), young_paths=frozenset({"/wt/new"})) == ["/wt/old"]


def test_the_sweep_leaves_a_real_new_worktree_alone_until_it_is_old(bank, standin_github, monkeypatch):
    """T7: the test above hands the young paths in, so it would pass with the age check itself broken."""
    session, _ = question_bank.start_editing_session(None, bank_root=bank)
    assert os.path.isdir(session.worktree_path)
    standin_github.prs.clear()  # no PR yet: only its age keeps it

    assert question_bank.prune_stale_worktrees(bank_root=bank) == []
    assert os.path.isdir(session.worktree_path)

    monkeypatch.setattr(question_bank, "_YOUNG_DRAFT_SECONDS", 0)
    assert question_bank.prune_stale_worktrees(bank_root=bank) == [session.branch_name]
    assert not os.path.isdir(session.worktree_path)


def test_every_open_pr_list_asks_for_more_than_30(bank, monkeypatch):
    """gh pr list stops at 30 without --limit: a bank with more open drafts lost the rest silently."""
    calls = []
    real = question_bank._run

    def record(args, cwd):
        if args[:3] == ["gh", "pr", "list"]:
            calls.append(args)
            return "[]"
        return real(args, cwd)

    monkeypatch.setattr(question_bank, "_run", record)
    question_bank.prune_stale_worktrees(bank_root=bank)
    question_bank.list_unfinished_sessions(bank_root=bank)
    question_bank._paths_held_by_drafts(bank)
    assert calls and all("--limit" in call for call in calls)


# --- the cost journal ---

def _journal_rows():
    with open(pipeline_usage_log.JOURNAL_PATH, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def test_each_journal_row_names_its_question_run():
    with use_run("algebra/q/q.xml") as run:
        pipeline_usage_log._append_journal_row("author", "m", 1, 1, 0, 0, 0.25, 1.0)
        set_run_question("algebra/q_2/q_2.xml")  # a new question's path settled after the run began
        pipeline_usage_log._append_journal_row("author", "m", 1, 1, 0, 0, 0.5, 1.0)
    pipeline_usage_log._append_journal_row("concierge", "m", 1, 1, 0, 0, 1.0, 1.0)  # outside any run

    rows = _journal_rows()
    assert [r["run_id"] for r in rows] == [run.run_id, run.run_id, ""]
    assert [r["question"] for r in rows] == ["algebra/q/q.xml", "algebra/q_2/q_2.xml", ""]
    assert current_run() is None


def test_two_runs_on_threads_of_one_sitting_each_count_only_their_own_calls():
    """A batch's parallel runs share a sitting: the cap and per-question cost need the run id."""
    run_ids = {}

    def run(name, cost):
        with use_run(name) as question_run:
            run_ids[name] = question_run.run_id
            for _ in range(3):
                pipeline_usage_log._append_journal_row("author", "m", 1, 1, 0, 0, cost, 1.0)

    threads = [threading.Thread(target=run, args=(name, cost)) for name, cost in (("a", 0.1), ("b", 1.0))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    calls, cost = pipeline_usage_log.journal_totals_since("1970", run_id=run_ids["b"])
    assert calls == 3 and cost == pytest.approx(3.0)
    assert len(_journal_rows()) == 6


def test_a_journal_with_older_columns_is_set_aside_and_a_new_one_begins():
    """Michele's call (2026-10-22): a new journal file when the columns change, not mixed headers."""
    with open(pipeline_usage_log.JOURNAL_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(pipeline_usage_log.JOURNAL_COLUMN_NAMES[:10])  # up to "sitting"
        writer.writerow(["2026-10-01T00:00:00", "planner", "m", 1, 1, 0, 0, "0.500000", "1.0", "1-x"])

    pipeline_usage_log._append_journal_row("author", "m", 1, 1, 0, 0, 0.25, 1.0)

    rows = _journal_rows()
    assert len(rows) == 1 and rows[0]["agent"] == "author"
    folder = os.path.dirname(pipeline_usage_log.JOURNAL_PATH)
    old = [name for name in os.listdir(folder) if name.startswith("pipeline_usage_journal_until_")]
    assert len(old) == 1
    with open(os.path.join(folder, old[0]), encoding="utf-8") as f:
        assert "planner" in f.read()


# --- pushes and merges take turns; a merge never waits on the tidy-up (live batch test, 2026-10-22) ---

def _draft_with_pr(bank, path):
    with reserved_new_question_path(path, bank_root=bank) as free_path:
        return create_new_question_stub(free_path, issue_ref="#1", bank_root=bank)


def test_a_push_from_a_drafts_folder_waits_while_the_bank_is_held(bank, standin_github):
    """Q2's merge and Q3's push ran in the same second on one clone, and Q3's push failed."""
    session, _ = question_bank.start_editing_session(None, bank_root=bank)
    entered = threading.Event()

    def push_turn():
        with question_bank._bank_writes_take_turns(session.worktree_path):
            entered.set()

    with question_bank._new_question_lock(bank):
        thread = threading.Thread(target=push_turn)
        thread.start()
        # A worktree shares the clone's lock: keyed by its own folder, it took this process's file for a stale one.
        assert not entered.wait(1.5), "it waits while a merge or a new question's name holds the bank"
    thread.join(timeout=60)
    assert entered.is_set()


def test_a_clean_merge_leaves_nothing_behind(bank, standin_github):
    session = _draft_with_pr(bank, "algebra/clean/clean.xml")
    assert question_bank.merge_pr(session) == []
    standin_github.notice_pushed_merges(bank)  # GitHub marks a pushed merge's PR merged on its own
    assert standin_github.prs[next(k for k in standin_github.prs if k[1] == session.branch_name)]["state"] == "MERGED"
    assert not os.path.isdir(session.worktree_path)
    assert question_bank._run(["git", "branch", "--list", session.branch_name], cwd=bank) == ""


def test_a_merge_goes_through_when_the_drafts_folder_cant_be_removed(bank, standin_github, monkeypatch):
    """The tidy-up ran first and could fail the whole Add to bank; now the merge comes first."""
    session = _draft_with_pr(bank, "algebra/held/held.xml")
    real_remove = question_bank._remove_worktree

    def held_open(root, path):
        raise RuntimeError("Command failed: git worktree remove --force x\nerror: Permission denied")

    monkeypatch.setattr(question_bank, "_remove_worktree", held_open)
    monkeypatch.setattr(question_bank, "_TIDY_UP_DELAY_SECONDS", 0)
    left = question_bank.merge_pr(session)
    standin_github.notice_pushed_merges(bank)  # GitHub marks a pushed merge's PR merged on its own
    assert standin_github.prs[next(k for k in standin_github.prs if k[1] == session.branch_name)]["state"] == "MERGED"
    assert len(left) == 1 and "working folder (error: Permission denied)" in left[0]
    assert os.path.isdir(session.worktree_path)

    monkeypatch.setattr(question_bank, "_remove_worktree", real_remove)
    monkeypatch.setattr(question_bank, "_YOUNG_DRAFT_SECONDS", 0)  # the sweep spares a folder made minutes ago
    assert question_bank.prune_stale_worktrees(bank_root=bank) == [session.branch_name], "the sweep removes it later"
