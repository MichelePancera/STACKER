"""
agents/app_service.py — what a front end does with the agents, apart from
drawing (cleanup review D4, 2026-10-02). Until then this lived inside
ui/app.py, where it could only be checked by reading the page's source;
here it runs, on real threads, with a stand-in for the pipeline.
"""

import contextlib
import os
import threading
import time

import pytest

from agents import app_service
from agents.app_service import (
    AgentRun,
    BankBrowser,
    SaveError,
    build_running,
    commit_hand_edit,
    current_agent,
    new_user_session,
    save_blocked,
    save_needs_a_choice,
    save_targets,
    selection_note,
    version_note_label,
)
from agents.event_stream import ERROR, FINISHED, WAITING
from agents.human_edit import SaveTarget
from agents.live_thinking import update_live_thinking
from agents.navigation_request import NavigationRequest, parse_navigation_request
from agents.progress_log import emit
from agents.question_bank import QuestionVersion
from agents.question_banks import BankInfo
from agents.run_control import check_stop
from agents.session import SESSION_LOGS_DIR, current_session, new_session


@pytest.fixture
def session(tmp_path):
    return new_session(log_path=str(tmp_path / "tab.jsonl"))


def _wait_until(condition, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.01)
    return False


def _echo_pipeline(heard: list, replies: int):
    """A stand-in for the pipeline: asks input() `replies` times, records what it heard, answers each as the Concierge."""

    def pipeline():
        for _ in range(replies):
            text = input("You: ")
            heard.append(text)
            emit("concierge", "message", f"heard: {text}", console=False)
        return "the result"

    return pipeline


# --- who the user is talking to, and whether a build is running --------------


def test_the_user_talks_to_whichever_of_concierge_and_planner_spoke_last():
    assert current_agent([]) == "concierge", "every sitting starts with the Concierge"
    planner = {"event": "message", "agent": "planner"}
    author = {"event": "message", "agent": "author"}
    concierge = {"event": "message", "agent": "concierge"}
    assert current_agent([concierge, planner]) == "planner"
    assert current_agent([planner, author]) == "planner", "the Author works inside a Planner session"
    assert current_agent([planner, {"event": "tool_call", "agent": "concierge"}]) == "planner"
    assert current_agent([planner, concierge]) == "concierge"


def test_a_build_is_running_between_its_round_start_and_the_planners_next_message():
    planner_said = {"event": "message", "agent": "planner"}
    round_start = {"event": "round_start", "agent": "pipeline"}
    author_works = {"event": "proposing", "agent": "author"}
    assert build_running([planner_said, round_start, author_works], awaiting=False, finished=False)
    # The review message ends it; a Planner turn on its own is not a build.
    assert not build_running([round_start, author_works, planner_said], awaiting=False, finished=False)
    assert not build_running([planner_said], awaiting=False, finished=False)
    # Waiting for the user (e.g. the settings-change pause) or a finished sitting never is.
    assert not build_running([planner_said, round_start], awaiting=True, finished=False)
    assert not build_running([planner_said, round_start], awaiting=False, finished=True)


# --- a sitting before and after start ---------------------------------------------


def test_a_front_end_session_has_its_own_settings_stream_and_log_record():
    first, second = new_user_session(), new_user_session()
    assert first.events is not second.events and first.settings is not second.settings
    assert first.log_path != second.log_path
    assert os.path.dirname(first.log_path) == SESSION_LOGS_DIR


def test_nothing_runs_or_is_billed_until_start(session):
    """Michele, 2026-09-30: picking, previewing and editing must not need a (billed) conversation."""
    called = []
    run = AgentRun(session, pipeline=lambda: called.append("ran"))
    assert not run.started and not run.awaiting and not run.working and not run.finished
    assert run.live_thinking() is None
    time.sleep(0.05)
    assert called == []


def test_a_sittings_records_begin_when_it_is_created_not_when_it_starts(session):
    """A question picked before any agent starts is part of the sitting; an earlier sitting's lines are not."""
    old = AgentRun(session)
    old.log("concierge", "message", "an earlier sitting")
    run = AgentRun(session)
    run.log("interface", "question_preview", "picked before starting", xml="<q/>")
    assert [r["message"] for r in run.records()] == ["picked before starting"]
    assert len(old.records()) == 2


def test_a_run_cannot_be_started_twice(session):
    run = AgentRun(session, pipeline=_echo_pipeline([], replies=1))
    run.start()
    with pytest.raises(RuntimeError):
        run.start()
    run.stop()
    assert _wait_until(lambda: run.finished)


# --- talking to the run -----------------------------------------------------------


def test_the_pipeline_runs_as_this_session_and_the_users_reply_reaches_it(session):
    heard = []
    run = AgentRun(session, pipeline=_echo_pipeline(heard, replies=1))
    run.start()
    assert _wait_until(lambda: run.awaiting), "the pipeline never reached its prompt"
    assert not run.working
    run.reply("hello")
    assert _wait_until(lambda: run.finished)
    assert heard == ["hello"]
    assert run.result == "the result" and run.error is None and not run.stopped
    # Both sides of the conversation are on THIS session's transcript, in order.
    assert [(r["agent"], r["message"]) for r in run.records()] == [("user", "hello"), ("concierge", "heard: hello")]
    kinds = [event.kind for event in session.events.events_after(0)]
    assert kinds.count(WAITING) == 2 and kinds[-1] == FINISHED
    assert session.events.events_after(0)[-1].data == {"outcome": "finished"}


def test_a_reply_with_an_interface_note_is_logged_apart_and_sent_together(session):
    heard = []
    run = AgentRun(session, pipeline=_echo_pipeline(heard, replies=1))
    run.start()
    assert _wait_until(lambda: run.awaiting)
    run.reply("is it right?", note="[Interface note: the user is looking at q.xml]")
    assert _wait_until(lambda: run.finished)
    assert heard == ["[Interface note: the user is looking at q.xml]\n\nis it right?"]
    logged = [(r["agent"], r["event"], r["message"]) for r in run.records()][:2]
    assert logged == [
        ("interface", "selection_note", "[Interface note: the user is looking at q.xml]"),
        ("user", "message", "is it right?"),
    ]


def test_continue_at_a_build_pause_is_an_empty_reply(session):
    heard = []
    run = AgentRun(session, pipeline=_echo_pipeline(heard, replies=1))
    run.start()
    assert _wait_until(lambda: run.awaiting)
    run.continue_build()
    assert _wait_until(lambda: run.finished)
    assert heard == [""]
    assert run.records()[0]["message"] == "Continue"


def test_a_reply_or_continue_is_refused_not_queued_while_no_prompt_is_open(session):
    """Regression (found by reading 2026-10-03, fixed 2026-10-07): a reply sent while the run was busy
    sat on the queue and answered whatever prompt came next — a build-round pause, say."""
    gate = threading.Event()
    heard = []

    def pipeline():
        gate.wait(5)  # busy: no prompt open
        heard.append(input("You: "))

    run = AgentRun(session, pipeline=pipeline)
    run.start()
    assert run.reply("too early") is False
    assert run.continue_build() is False
    assert run.records() == [], "a refused reply must leave no trace"
    gate.set()
    assert _wait_until(lambda: run.awaiting)
    assert run.reply("on time") is True
    assert _wait_until(lambda: run.finished)
    assert heard == ["on time"]


def test_a_double_submit_answers_the_open_prompt_once_and_never_the_next_one(session):
    """Regression (2026-10-07): two sends both seeing the prompt open queued the second for the next prompt."""
    heard = []
    run = AgentRun(session, pipeline=_echo_pipeline(heard, replies=2))
    run.start()
    assert _wait_until(lambda: run.awaiting)
    assert run.reply("first") is True
    assert run.reply("first, again") is False
    assert _wait_until(lambda: run.awaiting and len(heard) == 1)
    assert run.reply("second") is True
    assert _wait_until(lambda: run.finished)
    assert heard == ["first", "second"]
    assert [r["message"] for r in run.records() if r["agent"] == "user"] == ["first", "second"]


def test_a_navigation_request_is_refused_not_queued_while_no_prompt_is_open(session):
    """A request queued blind is consumed by whatever prompt comes next — which might be the build-round pause."""
    gate = threading.Event()
    heard = []

    def pipeline():
        gate.wait(5)  # busy: no prompt open
        heard.append(input("You: "))

    run = AgentRun(session, pipeline=pipeline)
    run.start()
    request = NavigationRequest(bank_name="Bank", relative_path="q.xml", agent="planner")
    assert run.send_navigation(request) is False
    assert run.records() == [], "a refused request must leave no trace"
    gate.set()
    assert _wait_until(lambda: run.awaiting)
    assert run.send_navigation(request) is True
    assert _wait_until(lambda: run.finished)
    assert parse_navigation_request(heard[0]) == request
    assert run.records()[0]["event"] == "navigation"


def test_start_then_planner_hands_the_request_over_once_the_first_prompt_is_open(session):
    gate = threading.Event()

    def pipeline():
        gate.wait(5)
        input("You: ")

    request = NavigationRequest(bank_name="Bank", relative_path="q.xml", agent="planner")
    run = AgentRun(session, pipeline=pipeline)
    run.start(then=request)
    assert run.take_queued_navigation() is None, "not before a prompt is open"
    gate.set()
    assert _wait_until(lambda: run.awaiting)
    assert run.take_queued_navigation() == request
    assert run.take_queued_navigation() is None, "handed over once"
    run.stop()
    assert _wait_until(lambda: run.finished)


# --- Stop, crash, thinking in flight --------------------------------------------------


def test_stop_ends_a_run_waiting_for_a_reply_at_once(session):
    run = AgentRun(session, pipeline=_echo_pipeline([], replies=3))
    run.start()
    assert _wait_until(lambda: run.awaiting)
    run.stop()
    assert run.stopping
    assert _wait_until(lambda: run.finished, timeout=2), "a waiting run must notice the Stop at once"
    assert run.stopped and run.error is None
    assert session.events.events_after(0)[-1].data == {"outcome": "stopped"}


def test_stop_ends_a_working_run_and_clears_its_thinking_in_flight(session):
    working = threading.Event()

    def pipeline():
        update_live_thinking("author", "thinking hard")
        working.set()
        while True:
            check_stop()
            time.sleep(0.01)

    run = AgentRun(session, pipeline=pipeline)
    run.start()
    assert working.wait(5)
    assert run.working
    assert run.live_thinking() == ("author", "thinking hard")
    run.stop()
    assert _wait_until(lambda: run.finished)
    assert run.stopped
    assert session.events.live_thinking() is None, "a reply cut off mid-stream must not leave its thinking on screen"


def test_a_crash_is_kept_with_its_traceback_and_reported_as_events(session):
    def pipeline():
        input("You: ")
        raise RuntimeError("boom")

    run = AgentRun(session, pipeline=pipeline)
    run.start()
    assert _wait_until(lambda: run.awaiting)
    run.reply("go")
    assert _wait_until(lambda: run.finished)
    assert isinstance(run.error, RuntimeError) and "boom" in run.traceback
    assert not run.working and run.live_thinking() is None
    events = session.events.events_after(0)
    error = [event.data for event in events if event.kind == ERROR]
    assert error and error[0]["error"] == "RuntimeError: boom" and "Traceback" in error[0]["traceback"]
    assert events[-1].data == {"outcome": "crashed"}


def test_thinking_left_behind_by_a_crash_never_shows_as_live(session):
    session.events.set_live_thinking("author", "stale")
    run = AgentRun(session, pipeline=lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    run.start()
    assert _wait_until(lambda: run.finished)
    assert run.live_thinking() is None


# --- two tabs -------------------------------------------------------------------------


def test_two_tabs_runs_never_reach_each_other(tmp_path):
    """Cleanup review D1, now at the service: each run's session, input channel and Stop are its own."""
    alice_heard, bob_heard = [], []
    alice = AgentRun(new_session(log_path=str(tmp_path / "a.jsonl")), pipeline=_echo_pipeline(alice_heard, replies=1))
    bob = AgentRun(new_session(log_path=str(tmp_path / "b.jsonl")), pipeline=_echo_pipeline(bob_heard, replies=1))
    alice.start()
    bob.start()
    assert _wait_until(lambda: alice.awaiting and bob.awaiting)
    bob.reply("from bob")
    assert _wait_until(lambda: bob.finished)
    assert not alice.finished and alice.awaiting, "bob's reply must not reach alice's run"
    alice.reply("from alice")
    assert _wait_until(lambda: alice.finished)
    assert alice_heard == ["from alice"] and bob_heard == ["from bob"]
    assert [r["message"] for r in alice.records()] == ["from alice", "heard: from alice"]
    assert [r["message"] for r in bob.records()] == ["from bob", "heard: from bob"]


def test_the_front_ends_own_thread_is_untouched(session):
    """Starting a run must not leave the front end's thread working as the run's session."""
    before = current_session()
    run = AgentRun(session, pipeline=_echo_pipeline([], replies=1))
    run.start()
    run.log("interface", "question_preview", "from the page's thread")
    assert current_session() is before
    run.stop()
    assert _wait_until(lambda: run.finished)


# --- browsing the banks -------------------------------------------------------------

_XML = "<quiz><question type='stack'><idnumber>U4.10</idnumber><tags><tag>unit4</tag></tags></question></quiz>"


@pytest.fixture
def bank(monkeypatch, tmp_path):
    """One configured bank, with every git/host read replaced by a recording fake."""
    info = BankInfo(name="Bank", path=str(tmp_path / "bank"), layout="gitsync")
    calls = []
    versions = [
        QuestionVersion(commit="c2", date="2026-10-01T10:00", subject="second", ref_label="main"),
        QuestionVersion(commit="c1", date="2026-09-01T10:00", subject="first", ref_label="main"),
    ]
    monkeypatch.setattr(app_service, "list_known_banks", lambda: [info])
    monkeypatch.setattr(app_service, "resolve_bank", lambda name: info if name == "Bank" else (_ for _ in ()).throw(ValueError(name)))
    monkeypatch.setattr(app_service, "fetch_bank", lambda bank_root: calls.append(("fetch", bank_root)))

    def listing(name, result):
        def fake(*args, **kwargs):
            calls.append((name, args, kwargs))
            return result
        return fake

    monkeypatch.setattr(app_service, "list_question_files", listing("questions", ["top/q.xml", "top/r.xml"]))
    monkeypatch.setattr(app_service, "read_all_question_files", listing("read_all", {"top/q.xml": _XML, "top/r.xml": "<broken"}))
    # The open drafts: GitHub's list of open pull requests ("sessions"), each branch's commit as the copy saw it
    # last ("commits", changeable by a test), and the questions each branch changes ("changed").
    commits = {"main": "m1", "edit/q": "b1"}
    monkeypatch.setattr(app_service, "open_pull_request_branches", listing("sessions", ["edit/q"]))
    monkeypatch.setattr(app_service, "remote_branch_commits", lambda bank_root: calls.append(("commits",)) or dict(commits))
    monkeypatch.setattr(app_service, "questions_changed_on_branch", listing("changed", ["top/q.xml"]))
    monkeypatch.setattr(app_service, "list_question_versions", listing("versions", versions))
    monkeypatch.setattr(app_service, "read_version_xml",
                        lambda version, path, bank_root, layout: _XML if version.commit == "c2" else (_ for _ in ()).throw(ValueError("not in c1")))
    return {"info": info, "calls": calls, "versions": versions, "commits": commits}


def test_a_bank_is_downloaded_once_and_then_read_locally(bank):
    """2026-09-29, measured on a real bank: each git fetch ~1.7s, and every pick paid at least one."""
    waits = []
    browser = BankBrowser(show_wait=lambda message: waits.append(message) or contextlib.nullcontext())
    assert browser.bank_names() == ["Bank"]
    browser.questions("Bank")
    browser.questions("Bank")
    browser.identities("Bank")
    browser.open_session_branches("Bank")
    browser.versions("Bank", "top/q.xml")
    fetches = [call for call in bank["calls"] if call[0] == "fetch"]
    assert fetches == [("fetch", bank["info"].path)], "one download for everything"
    assert waits == ["Downloading 'Bank'…"], "the front end shows the one wait"
    for call in bank["calls"]:
        # (The open pull requests' list asks GitHub itself, one call, and reads no file: no layout to pass.)
        if call[0] in ("questions", "changed", "versions"):
            assert call[2].get("fetch") is False, f"{call[0]} must read the local copy"
            assert call[2].get("layout") == "gitsync", "the bank's own layout, from resolve_bank"
    assert sum(1 for call in bank["calls"] if call[0] == "questions") == 1, "the question list is kept"


def test_a_copy_older_than_a_minute_is_downloaded_again_and_relisted_only_when_something_changed(bank, monkeypatch):
    """
    Issue #42 (the blind team's second day, 2026-11-01): downloaded once and never again, the reviewer saw an
    unchanged bank and empty drafts for four rounds while colleagues added three questions.
    """
    clock = {"now": 1000.0}
    monkeypatch.setattr(app_service.time, "monotonic", lambda: clock["now"])
    moved = {"changed": False}
    monkeypatch.setattr(app_service, "fetch_bank", lambda bank_root: bank["calls"].append(("fetch", bank_root)) or moved["changed"])
    browser = BankBrowser()
    count = lambda name: sum(1 for call in bank["calls"] if call[0] == name)  # noqa: E731

    browser.questions("Bank")
    clock["now"] += BankBrowser.FRESH_FOR - 1
    browser.questions("Bank")
    assert (count("fetch"), count("questions")) == (1, 1), "within the minute: the copy answers"

    clock["now"] += 2
    browser.questions("Bank")
    assert (count("fetch"), count("questions")) == (2, 1), "downloaded again; nothing changed, so the list stands"

    moved["changed"] = True  # a colleague pushed
    clock["now"] += BankBrowser.FRESH_FOR + 1
    browser.questions("Bank")
    browser.open_session_branches("Bank")
    assert (count("fetch"), count("questions"), count("sessions")) == (3, 2, 1), "something changed: listed afresh"


def test_a_change_another_download_brought_in_first_is_still_relisted(bank, monkeypatch):
    """
    Regression (Michele's batch, 2026-12-03): an Add to bank's merge fetched the clone itself, so the
    browser's own download then saw nothing new and kept the old list: the bank looked empty, and
    Download all for Moodle refused a question just added.
    """
    clock = {"now": 1000.0}
    monkeypatch.setattr(app_service.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(app_service, "fetch_bank", lambda bank_root: bank["calls"].append(("fetch", bank_root)) or False)
    heads = {"now": "main abc"}
    monkeypatch.setattr(app_service, "remote_heads", lambda bank_root: heads["now"])
    browser = BankBrowser()
    count = lambda name: sum(1 for call in bank["calls"] if call[0] == name)  # noqa: E731

    browser.questions("Bank")
    heads["now"] = "main def"  # someone else's download brought the merge in
    clock["now"] += BankBrowser.FRESH_FOR + 1
    browser.questions("Bank")
    assert count("questions") == 2, "the copy moved since it was listed: listed afresh"
    clock["now"] += BankBrowser.FRESH_FOR + 1
    browser.questions("Bank")
    assert count("questions") == 2, "nothing moved since: the list stands"


def test_what_this_computer_just_merged_is_listed_again_with_nothing_downloaded(bank, monkeypatch):
    """T58, 2026-12-31: after Add to bank the page waited on GitHub twice more, showing the question as it was before."""
    heads = {"now": "main abc"}
    monkeypatch.setattr(app_service, "remote_heads", lambda bank_root: heads["now"])
    browser = BankBrowser()
    count = lambda name: sum(1 for call in bank["calls"] if call[0] == name)  # noqa: E731
    browser.questions("Bank")
    drafts = browser.open_session_branches("Bank")
    branch = next(b for branches in drafts.values() for b in branches)
    before = (count("fetch"), count("sessions"), count("questions"))
    heads["now"] = "main def"
    browser.merged("Bank", branch)
    browser.questions("Bank")
    assert (count("fetch"), count("sessions"), count("questions")) == (before[0], before[1], before[2] + 1)
    assert all(branch not in branches for branches in browser.open_session_branches("Bank").values()), "it is no draft any more"
    browser.merged("Bank", "another")   # main doesn't show it here: everything is read again, as before
    browser.questions("Bank")
    assert count("fetch") == before[0] + 1


def test_a_later_download_that_fails_keeps_the_copy_and_the_first_one_still_says_so(bank, monkeypatch):
    clock = {"now": 1000.0}
    monkeypatch.setattr(app_service.time, "monotonic", lambda: clock["now"])
    online = {"up": False}

    def fetch(bank_root):
        if not online["up"]:
            raise RuntimeError("Command failed: git fetch origin --prune")
        return False

    monkeypatch.setattr(app_service, "fetch_bank", fetch)
    browser = BankBrowser()
    with pytest.raises(RuntimeError):
        browser.questions("Bank")   # never downloaded: the page says it couldn't read the bank, as before
    online["up"] = True
    assert browser.questions("Bank") == ["top/q.xml", "top/r.xml"]
    online["up"] = False
    clock["now"] += BankBrowser.FRESH_FOR + 1
    assert browser.questions("Bank") == ["top/q.xml", "top/r.xml"], "offline for now: the copy there is still answers"


def test_refresh_downloads_again_and_a_new_branch_relists_open_sessions(bank):
    browser = BankBrowser()
    browser.questions("Bank")
    browser.open_session_branches("Bank")
    browser.forget_open_sessions("Bank")
    browser.open_session_branches("Bank")
    assert sum(1 for call in bank["calls"] if call[0] == "sessions") == 2
    assert sum(1 for call in bank["calls"] if call[0] == "fetch") == 1, "a relisting is local"
    browser.forget()
    browser.questions("Bank")
    assert sum(1 for call in bank["calls"] if call[0] == "fetch") == 2


def test_relisting_the_open_drafts_redoes_only_the_drafts_that_moved(bank, monkeypatch):
    """
    2026-11-10 (Michele: a question's preview took 70 s): on a bank with 30 open drafts each listing ran
    89 git calls, 13 s, and every download that changed anything listed them all again. Each branch's
    answer is now kept under its own commit and main's, so only a draft (or main) that moved is redone.
    """
    monkeypatch.setattr(app_service, "open_pull_request_branches",
                        lambda bank_root: bank["calls"].append(("sessions",)) or ["edit/q", "edit/r"])
    bank["commits"]["edit/r"] = "r1"
    browser = BankBrowser()
    compared = lambda: [call[1][0] for call in bank["calls"] if call[0] == "changed"]  # noqa: E731

    assert browser.open_session_branches("Bank") == {"top/q.xml": ["edit/q", "edit/r"]}
    assert sorted(compared()) == ["edit/q", "edit/r"]

    browser.forget_open_sessions("Bank")
    assert browser.open_session_branches("Bank") == {"top/q.xml": ["edit/q", "edit/r"]}
    assert len(compared()) == 2, "nothing moved: listed again from what was kept, no git call per draft"

    bank["commits"]["edit/r"] = "r2"   # a colleague pushed to one draft
    browser.forget_open_sessions("Bank")
    browser.open_session_branches("Bank")
    assert compared()[2:] == ["edit/r"], "only the draft that moved is compared again"

    bank["commits"]["main"] = "m2"     # main moved: every draft's comparison with it may differ
    browser.forget_open_sessions("Bank")
    browser.open_session_branches("Bank")
    assert sorted(compared()[3:]) == ["edit/q", "edit/r"]


def test_a_draft_branch_not_downloaded_yet_is_compared_every_time_and_never_kept(bank, monkeypatch):
    monkeypatch.setattr(app_service, "open_pull_request_branches", lambda bank_root: ["edit/new"])
    browser = BankBrowser()
    for _ in range(2):
        browser.forget_open_sessions("Bank")
        browser.open_session_branches("Bank")
    assert [call[1][0] for call in bank["calls"] if call[0] == "changed"] == ["edit/new", "edit/new"]


def test_pages_asking_for_the_open_drafts_at_once_share_one_listing(bank, monkeypatch):
    """2026-11-10: the Questions list, the drafts list and a question's page each ran the 13 s listing beside the others."""
    def slow_compare(branch, **kwargs):
        bank["calls"].append(("changed", (branch,), kwargs))
        time.sleep(0.3)
        return ["top/q.xml"]

    monkeypatch.setattr(app_service, "questions_changed_on_branch", slow_compare)
    browser = BankBrowser()
    browser.questions("Bank")   # downloaded: the three below only list
    answers = []
    readers = [threading.Thread(target=lambda: answers.append(browser.open_session_branches("Bank"))) for _ in range(3)]
    for reader in readers:
        reader.start()
    for reader in readers:
        reader.join(5)
    assert answers == [{"top/q.xml": ["edit/q"]}] * 3
    assert sum(1 for call in bank["calls"] if call[0] == "sessions") == 1, "one listing; the other pages waited and read it"


def test_identities_are_read_once_and_a_question_that_wont_parse_has_none(bank):
    browser = BankBrowser()
    assert browser.identities("Bank") == {"top/q.xml": ("U4.10", ["unit4"]), "top/r.xml": ("", [])}
    browser.identities("Bank")
    assert sum(1 for call in bank["calls"] if call[0] == "read_all") == 1


def test_versions_are_never_cached_and_follow_the_one_open_session(bank):
    """A cached list could keep showing a version older than the one just pushed from this machine."""
    browser = BankBrowser()
    assert browser.versions("Bank", "top/q.xml") == bank["versions"]
    browser.versions("Bank", "top/q.xml")
    version_calls = [call for call in bank["calls"] if call[0] == "versions"]
    assert len(version_calls) == 2
    assert version_calls[0][2]["branch_name"] == "edit/q", "the question's one open session comes first"
    browser.versions("Bank", "top/r.xml")
    assert [call for call in bank["calls"] if call[0] == "versions"][-1][2]["branch_name"] is None


def test_previewing_a_version_puts_it_on_the_sittings_transcript(bank, session):
    browser = BankBrowser()
    run = AgentRun(session)
    browser.preview_version(run, "Bank", "top/q.xml", bank["versions"], 0)
    record = run.records()[-1]
    assert record["event"] == "question_preview" and record["xml"] == _XML
    assert record["bank_name"] == "Bank" and record["relative_path"] == "top/q.xml"
    assert (record["version_number"], record["version_count"]) == (2, 2)
    assert "branch_name" not in record, "a look, not a version to commit against as it stands"
    with pytest.raises(ValueError):
        browser.preview_version(run, "Bank", "top/q.xml", bank["versions"], 1)
    assert len(run.records()) == 1, "a version that can't be read leaves nothing behind"


def test_the_agent_is_told_which_version_and_that_a_look_is_not_a_request(bank):
    assert version_note_label(bank["versions"], 0).startswith("v2 (the latest) · 2026-10-01 · main · second")
    assert version_note_label(bank["versions"], 1).startswith("v1 (not the latest, which is v2)")
    note = selection_note("Bank", "top/q.xml", "v1")
    assert "'top/q.xml'" in note and "'Bank'" in note and "(version: v1)" in note
    assert "not a request to start any work on it" in note


# --- saving a hand edit ---------------------------------------------------------------


def _branch_record(tmp_path):
    return {
        "event": "draft_ready", "xml": "<base/>", "relative_path": "top/q.xml", "bank_name": "Bank",
        "branch_name": "edit/q", "bank_root": str(tmp_path / "bank"), "worktree_path": str(tmp_path / "wt"),
        "pr_url": "https://example.invalid/pr/1", "layout": "gitsync",
    }


def test_a_save_may_happen_before_the_agents_start_or_while_they_wait(session):
    """The one moment nothing on the pipeline thread can be touching the branch."""
    run = AgentRun(session, pipeline=_echo_pipeline([], replies=1))
    assert save_blocked(run) == "", "no agent running yet"
    gate = threading.Event()
    busy = AgentRun(session, pipeline=lambda: gate.wait(5))
    busy.start()
    assert "busy" in save_blocked(busy)
    gate.set()
    assert _wait_until(lambda: busy.finished)
    assert "over" in save_blocked(busy)
    run.start()
    assert _wait_until(lambda: run.awaiting)
    assert save_blocked(run) == ""
    run.stop()
    assert _wait_until(lambda: run.finished)


def _configure_record_bank(monkeypatch, tmp_path, worktree=None):
    """_branch_record's bank configured, and git saying its branch is checked out at `worktree` (the record's own by default)."""
    monkeypatch.setattr(app_service, "list_known_banks", lambda: [
        BankInfo(name="Other", path=str(tmp_path / "other")),
        BankInfo(name="Bank", path=str(tmp_path / "bank"), layout="gitsync"),
    ])
    where = str(tmp_path / "wt") if worktree is None else worktree
    monkeypatch.setattr(app_service, "worktree_of_branch",
                        lambda bank_root, branch: where if (bank_root, branch) == (str(tmp_path / "bank"), "edit/q") else None)


def test_a_record_with_a_branch_saves_on_that_branch(monkeypatch, tmp_path):
    _configure_record_bank(monkeypatch, tmp_path)
    monkeypatch.setattr(app_service, "read_session_files", lambda session, path: ("<current/>", ""))
    options, from_record = save_targets(_branch_record(tmp_path), "top/q.xml", "<base/>")
    assert from_record is True
    assert [(o.branch_name, o.current_xml) for o in options] == [("edit/q", "<current/>")]
    monkeypatch.setattr(app_service, "read_session_files", lambda session, path: (_ for _ in ()).throw(RuntimeError("gone")))
    options, _ = save_targets(_branch_record(tmp_path), "top/q.xml", "<base/>")
    assert options[0].current_xml == "<base/>", "can't tell: don't invent a conflict"


def test_a_branchless_pick_finds_or_makes_its_branch_in_the_records_bank(monkeypatch, bank):
    """Michele, live (2026-09-29): a question picked from the dropdowns could be edited but never saved."""
    asked, waits = [], []
    targets = [SaveTarget(branch_name=None, current_xml="<base/>")]
    monkeypatch.setattr(app_service, "save_targets_for_question",
                        lambda path, bank_root, layout: asked.append((path, bank_root, layout)) or targets)
    options, from_record = save_targets(
        {"xml": "<base/>", "relative_path": "top/q.xml", "bank_name": "Bank"}, "top/q.xml", "<base/>",
        show_wait=lambda message: waits.append(message) or contextlib.nullcontext(),
    )
    assert from_record is False and options == targets
    assert asked == [("top/q.xml", bank["info"].path, "gitsync")], "resolved by name, with the bank's own layout"
    assert waits == ["Looking for this question's open session…"]
    with pytest.raises(SaveError, match="which bank"):
        save_targets({"xml": "<base/>", "relative_path": "top/q.xml"}, "top/q.xml", "<base/>")


def test_a_save_asks_first_when_there_is_a_choice_or_a_different_version():
    one_same = [SaveTarget(branch_name="b", current_xml="<base/>")]
    assert not save_needs_a_choice(one_same, "<base/>")
    assert save_needs_a_choice([SaveTarget(branch_name="b", current_xml="<newer/>")], "<base/>")
    assert save_needs_a_choice(one_same + [SaveTarget(branch_name="c", current_xml="<base/>")], "<base/>")


def test_committing_a_branchless_edit_opens_the_branch_commits_and_logs_it(monkeypatch, bank, session, tmp_path):
    from agents.question_bank import EditingSession

    opened, committed = [], []
    new_branch = EditingSession(branch_name="human-edit/q", relative_path="top/q.xml", bank_root=bank["info"].path,
                                worktree_path=str(tmp_path / "wt"), pr_url="https://example.invalid/pr/9", layout="gitsync")
    monkeypatch.setattr(app_service, "open_session_for_save",
                        lambda target, path, bank_root, layout: opened.append((path, bank_root, layout)) or new_branch)
    monkeypatch.setattr(app_service, "commit_human_edit", lambda s, path, xml, change, log=True, push=True: committed.append((s.branch_name, path, xml, change)))
    run = AgentRun(session)
    result = commit_hand_edit(
        run, {"xml": "<base/>", "relative_path": "top/q.xml", "bank_name": "Bank"},
        SaveTarget(branch_name=None, current_xml="<base/>"), False, "top/q.xml", "<new/>",
        "QUESTIONTEXT:\nold\n", "QUESTIONTEXT:\nnew\n",
    )
    assert result is new_branch
    assert opened == [("top/q.xml", bank["info"].path, "gitsync")]
    assert committed[0][:3] == ("human-edit/q", "top/q.xml", "<new/>") and committed[0][3]
    record = run.records()[-1]
    assert record["event"] == "human_edit" and record["xml"] == "<new/>\n"   # as the bank stores it
    assert record["branch_name"] == "human-edit/q" and record["pr_url"] == "https://example.invalid/pr/9"
    assert record["layout"] == "gitsync", "the next save must go straight to this branch, in the right folder"


def _tampered(tmp_path, **changes):
    return {**_branch_record(tmp_path), **changes}


@pytest.mark.parametrize("change, refusal", [
    ({"bank_root": "C:/somewhere/else"}, "isn't one of the configured banks"),
    ({"bank_name": "Other"}, "isn't one of the configured banks"),  # a real bank's name, but not this folder's
    ({"worktree_path": "C:/somewhere/else"}, "isn't open where the page says"),
    ({"branch_name": "edit/not-this-one"}, "isn't open where the page says"),
])
def test_a_save_never_trusts_the_folders_a_record_names(monkeypatch, session, tmp_path, change, refusal):
    """Regression (found by reading 2026-10-03, fixed 2026-10-07; a blocker before hosting): the record
    comes back from the page, and its bank_root/worktree_path are where the save commits and pushes from."""
    _configure_record_bank(monkeypatch, tmp_path)
    committed = []
    monkeypatch.setattr(app_service, "read_session_files", lambda session, path: ("<current/>", ""))
    monkeypatch.setattr(app_service, "commit_human_edit", lambda *args, **kwargs: committed.append(args))
    run = AgentRun(session)
    with pytest.raises(SaveError, match=refusal):
        save_targets(_tampered(tmp_path, **change), "top/q.xml", "<base/>")
    with pytest.raises(SaveError, match=refusal):
        commit_hand_edit(run, _tampered(tmp_path, **change), SaveTarget(branch_name="edit/q", current_xml="<base/>"),
                         True, "top/q.xml", "<new/>", "A", "B")
    assert committed == [] and run.records() == []


def test_a_checked_record_commits_in_the_banks_own_folders_and_layout(monkeypatch, session, tmp_path):
    """The folders and layout a save uses come from the configuration and git, not the record."""
    _configure_record_bank(monkeypatch, tmp_path, worktree=str(tmp_path / "wt" / "."))  # git's spelling of the same folder
    committed = []
    monkeypatch.setattr(app_service, "commit_human_edit", lambda s, path, xml, change, log=True, push=True: committed.append(s))
    run = AgentRun(session)
    commit_hand_edit(run, _tampered(tmp_path, layout="native"), SaveTarget(branch_name="edit/q", current_xml="<base/>"),
                     True, "top/q.xml", "<new/>", "A", "B")
    used = committed[0]
    assert (used.bank_root, used.worktree_path, used.layout) == (str(tmp_path / "bank"), str(tmp_path / "wt" / "."), "gitsync")


def test_a_failed_commit_is_a_save_error_and_leaves_no_record(monkeypatch, session, tmp_path):
    _configure_record_bank(monkeypatch, tmp_path)
    monkeypatch.setattr(app_service, "commit_human_edit", lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("push rejected")))
    run = AgentRun(session)
    with pytest.raises(SaveError, match="Couldn't commit the edit: push rejected"):
        commit_hand_edit(run, _branch_record(tmp_path), SaveTarget(branch_name="edit/q", current_xml="<base/>"), True,
                         "top/q.xml", "<new/>", "A", "B")
    assert run.records() == []


# --- typed replies and the open prompt (web app phase 0 part 2) ---------------


def test_a_typed_reply_starting_with_the_navigation_marker_is_refused(session):
    """Regression (tech plan section 2.2 item 1, fixed 2026-10-07): a typed reply that started with the
    marker and JSON was read by the pipeline as the interface's own Switch request."""
    heard = []
    run = AgentRun(session, pipeline=_echo_pipeline(heard, replies=1))
    run.start()
    assert _wait_until(lambda: run.awaiting)
    forged = '[[interface-navigation]] {"bank_name": "Bank", "relative_path": "q.xml", "agent": "planner"}'
    with pytest.raises(app_service.ReplyRefused, match="navigation"):
        run.reply("  " + forged)
    assert run.records() == [] and run.awaiting, "refused: nothing logged, the prompt still open"
    assert run.reply("a question about " + forged) is True, "the marker mid-sentence is ordinary text"
    assert _wait_until(lambda: run.finished)
    assert parse_navigation_request(heard[0]) is None


def test_the_run_says_which_kind_of_prompt_is_open(session):
    def pipeline():
        input("Press Enter to continue (or change a setting above first): ")
        input("You: ")

    run = AgentRun(session, pipeline=pipeline)
    assert run.prompt_kind is None
    run.start()
    assert _wait_until(lambda: run.awaiting)
    assert run.prompt_kind == "build_pause"
    run.continue_build()
    assert _wait_until(lambda: run.awaiting and run.prompt_kind == "chat")
    run.reply("done")
    assert _wait_until(lambda: run.finished)
    assert run.prompt_kind is None


def test_a_committed_edits_record_holds_the_question_as_the_branch_stores_it(monkeypatch, bank, session, tmp_path):
    """Regression (found 2026-10-07, the web app's save-then-Add-to-bank on the stand-in): the commit stores the
    import-safe form, so a record holding the compact one made the next save from it see "a different version"."""
    from agents.moodle_import_defaults import make_import_safe
    from agents.question_bank import EditingSession
    from tests.test_session_draft import QUESTION_XML

    branch = EditingSession(branch_name="human-edit/q", relative_path="q.xml", bank_root=bank["info"].path,
                            worktree_path=str(tmp_path / "wt"), pr_url="https://example.invalid/pr/1")
    monkeypatch.setattr(app_service, "open_session_for_save", lambda *args, **kwargs: branch)
    monkeypatch.setattr(app_service, "commit_human_edit", lambda *args, **kwargs: None)
    run = AgentRun(session)
    commit_hand_edit(run, {"xml": QUESTION_XML, "relative_path": "q.xml", "bank_name": "Bank"},
                     SaveTarget(branch_name=None, current_xml=QUESTION_XML), False, "q.xml", QUESTION_XML, "", "")
    stored = make_import_safe(QUESTION_XML)
    assert stored != QUESTION_XML, "the sample must be compact for this test to mean anything"
    assert run.records()[-1]["xml"] == stored


# --- The bar's words in the "Sees:" line and the agent's note (the UI restructure, 2026-10-30) ---------


def test_a_place_or_its_tab_is_named_by_the_bars_words_for_the_person_and_the_agent():
    from agents.app_service import screen_note, screen_seen
    drafts = {"page": "drafts", "bank_name": "Algebra", "place": "In progress", "label": "In progress"}
    assert screen_seen(drafts) == "In progress, Algebra"
    # The agent also hears what In progress and the Pipeline hold (design question 2, 2026-10-30); the person's line stays short.
    assert ("the user is on the In progress page of bank 'Algebra': its drafts, work not in the bank yet;"
            in screen_note(drafts))
    pipeline = {"page": "pipeline", "place": "Assistants", "label": "Assistants"}
    assert screen_seen(pipeline) == "Assistants"
    assert "the user is on the Assistants page: the assistants, who passes work to whom;" in screen_note(pipeline)
    # A place's own front page: named once, not "Questions › Questions".
    bank = {"page": "bank", "bank_name": "Algebra", "place": "Questions", "label": "Questions"}
    assert screen_seen(bank) == "Questions, Algebra"
    assert "the Questions page of bank 'Algebra'" in screen_note(bank)
    # Outside a bank: no bank to name.
    docs = {"page": "agents", "place": "Assistants", "label": "Reference pages"}
    assert screen_seen(docs) == "Assistants › Reference pages"
    assert "the Assistants › Reference pages page;" in screen_note(docs)
    rules = {"page": "rules", "bank_name": "Algebra", "place": "Assistants", "label": "Rules", "unsaved": True}
    assert screen_seen(rules) == "Assistants › Rules, Algebra, not saved"
    assert "the Assistants › Rules page of bank 'Algebra' (unsaved changes)" in screen_note(rules)


def test_a_page_that_shows_one_thing_keeps_its_own_line_with_the_bars_words():
    from agents.app_service import screen_note, screen_seen
    question = {"page": "question", "bank_name": "B", "relative_path": "a/q.xml", "title": "Q", "place": "Questions",
                "label": "Question"}
    assert screen_seen(question) == "Q" and "question 'a/q.xml' in bank 'B'" in screen_note(question)
    issue = {"page": "request", "bank_name": "B", "request_number": 12, "place": "Issues", "label": "Issue"}
    assert screen_seen(issue) == "Issue #12"
    part = {"page": "agents", "title": "Planner: Talk", "place": "Assistants", "label": "Instructions"}
    assert screen_seen(part) == "Assistants › Instructions: Planner: Talk"
    assert "the Assistants › Instructions page, the part 'Planner: Talk'" in screen_note(part)


def test_without_the_bars_words_the_lines_are_as_before():
    """A page from before the restructure (or one that sends no place) keeps today's words."""
    from agents.app_service import screen_note, screen_seen
    assert screen_seen({"page": "drafts", "bank_name": "B"}) == "Drafts in B"
    assert "In progress in bank 'B'" in screen_note({"page": "drafts", "bank_name": "B"})
    assert screen_seen({"page": "drafts", "place": "In progress", "label": "In progress"}) == "", \
        "a bank's page that names no bank: no vague line"
    assert screen_note({"page": "ai", "bank_name": "B", "place": "Questions", "label": "Writing with the AI"}) == ""


def test_the_screen_route_keeps_the_bars_words_for_the_sees_line(tmp_path):
    from tests.test_webapp_conversations import _client, _conversation, _screen
    client = _client(tmp_path, lambda: None)
    conversation = _conversation(client)
    answer = _screen(client, conversation, {"page": "requests", "bank_name": "Bank", "place": "Issues", "label": "Issues"})
    assert answer.status_code == 200 and answer.json() == {"sees": "Issues, Bank"}
    assert client.get(f"/api/conversations/{conversation}").json()["sees"] == "Issues, Bank"
