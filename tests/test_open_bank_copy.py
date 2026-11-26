"""
STACKER copies the open bank and keeps it up to date by itself (agents/open_bank.py's refresh, 2026-11-26):
its address a setting with a default, the folder it goes in, git run so it can never ask or hang, a failure
said in words, an update at most once a day, never over a change of the copy's own, and a changed address
copied anew. git is a fake runner here: nothing reaches the network (tests/conftest.py's no_real_open_bank).
"""

import os
import subprocess
import time

import pytest

from agents import open_bank
from agents.open_bank import DEFAULT_URL, folder_name, open_bank_dir, open_bank_url, refresh, status

T0 = 1_800_000_000.0   # a fixed "now", so "a day later" is exact
DAY, HOUR = open_bank.UPDATE_EVERY, open_bank.RETRY_AFTER


class FakeGit:
    """
    Stands in for open_bank.run_git: records each command, its folder and environment, and answers as told.
    A clone that works makes the folder it was given, with the index and the catalog, as the real repo has.
    """

    def __init__(self):
        self.calls = []
        self.clone_answer = (0, "")
        self.status_answer = (0, "")
        self.pull_answer = (0, "")

    def __call__(self, command, cwd, env, timeout):
        self.calls.append({"command": command, "cwd": cwd, "env": env, "timeout": timeout})
        verb = command[3]
        code, stderr = {"clone": self.clone_answer, "status": (self.status_answer[0], ""),
                        "pull": self.pull_answer}[verb]
        if verb == "clone" and code == 0:
            target = command[-1]
            os.makedirs(os.path.join(target, ".git"))
            os.makedirs(os.path.join(target, "index"))
            for name in ("plan_library.json", "examples_catalog.json"):
                with open(os.path.join(target, "index", name), "w", encoding="utf-8") as f:
                    f.write("[]")
        stdout = self.status_answer[1] if verb == "status" else ""
        return subprocess.CompletedProcess(command, code, stdout, stderr)

    def verbs(self):
        return [call["command"][3] for call in self.calls]


@pytest.fixture
def env(tmp_path):
    """The settings of a computer with no open bank yet: the copies kept in this test's folder."""
    return {"OPEN_BANK_HOME": str(tmp_path / "copies")}


@pytest.fixture
def git():
    return FakeGit()


def _copied(env, git):
    """The open bank copied once, at T0."""
    assert refresh(env, runner=git, now=T0) == "copying"
    return open_bank_dir(env)


# --- Where it comes from and where it goes ---------------------------------------------------------

def test_the_address_is_idems_repo_unless_another_is_set():
    assert DEFAULT_URL == "https://git.idems.international/IDEMSInternational/STACKER-open-bank.git"
    assert open_bank_url({}) == DEFAULT_URL
    assert open_bank_url({"OPEN_BANK_URL": "  "}) == DEFAULT_URL, "blank is the default, as Settings saves it"
    assert open_bank_url({"OPEN_BANK_URL": "https://example.org/me/fork.git"}) == "https://example.org/me/fork.git"
    # OPEN_BANK_URL=off: no copy at all, as in every test's own settings (tests/conftest.py).
    assert open_bank_url() == "" and open_bank_dir() == "" and refresh(runner=FakeGit()) == "off"
    assert "OPEN_BANK_DIR" in status()["problem"] and "off" in status()["problem"]


def test_without_open_bank_dir_the_copy_lives_in_stacker_s_own_folder(env, tmp_path):
    assert open_bank_dir(env) == os.path.join(str(tmp_path / "copies"), folder_name(DEFAULT_URL))
    assert folder_name(DEFAULT_URL).startswith("STACKER-open-bank-")
    # No OPEN_BANK_HOME (the developer's server): the home folder, shared by every copy of the project.
    assert open_bank_dir({}) == os.path.join(os.path.expanduser("~"), ".stacker", "open-bank", folder_name(DEFAULT_URL))
    # OPEN_BANK_DIR, a copy of the person's own, wins and is never touched.
    own = {**env, "OPEN_BANK_DIR": str(tmp_path / "mine")}
    assert open_bank_dir(own) == str(tmp_path / "mine")
    assert refresh(own, runner=FakeGit(), now=T0) == "own"


def test_a_login_in_the_address_is_never_shown_nor_names_the_folder():
    with_login = "https://someone:secret@git.idems.international/IDEMSInternational/STACKER-open-bank.git"
    assert open_bank.shown_url(with_login) == DEFAULT_URL
    assert folder_name(with_login) == folder_name(DEFAULT_URL)
    assert "secret" not in status({"OPEN_BANK_URL": with_login, "OPEN_BANK_HOME": "x"})["url"]


# --- The first copy --------------------------------------------------------------------------------

def test_the_first_need_copies_it_once_with_git_that_can_never_ask(env, git):
    folder = _copied(env, git)
    assert git.verbs() == ["clone"]
    call = git.calls[0]
    partial = call["command"][-1]
    assert call["command"] == ["git", "-c", "core.longpaths=true", "clone", "--quiet", "--", DEFAULT_URL, partial]
    assert partial.startswith(folder + ".copying"), "copied beside, then renamed: half a copy is never the bank"
    assert call["cwd"] == os.path.dirname(folder) and call["timeout"] == open_bank.COPY_SECONDS
    assert call["env"]["GIT_TERMINAL_PROMPT"] == "0" and call["env"]["GCM_INTERACTIVE"] == "never"
    assert call["env"]["LC_ALL"] == "C", "git's messages in English, as describe() reads them"
    assert open_bank.is_copy(folder) and not os.path.exists(partial)
    seen = status(env)
    assert seen["problem"] == "" and seen["cloned"] and seen["busy"] == "" and seen["updated"]
    # Asked again the same day: nothing to do, and no git at all.
    assert refresh(env, runner=git, now=T0 + 60) == "not due"
    assert git.verbs() == ["clone"]


def test_git_runs_with_its_input_closed_and_a_time_limit(monkeypatch):
    seen = {}

    def fake_run(command, **options):
        seen.update(options)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(open_bank.subprocess, "run", fake_run)
    open_bank.run_git(["git", "status"], ".", {"A": "1"}, 42)
    assert seen["stdin"] is subprocess.DEVNULL and seen["timeout"] == 42 and seen["env"] == {"A": "1"}

    def missing(command, **options):
        raise FileNotFoundError("git")

    def slow(command, **options):
        raise subprocess.TimeoutExpired(command, 42)

    monkeypatch.setattr(open_bank.subprocess, "run", missing)
    assert open_bank.run_git(["git"], ".", {}, 1).returncode == open_bank.GIT_MISSING
    monkeypatch.setattr(open_bank.subprocess, "run", slow)
    assert open_bank.run_git(["git"], ".", {}, 1).returncode == open_bank.GIT_STOPPED


def test_a_missing_login_is_told_in_words_and_tried_again_an_hour_later(env, git):
    git.clone_answer = (128, "fatal: could not read Username for 'https://git.idems.international': "
                             "terminal prompts disabled")
    assert refresh(env, runner=git, now=T0) == "copying"
    seen = status(env)
    assert not seen["cloned"] and not os.path.exists(seen["dir"])
    assert not [n for n in os.listdir(os.path.dirname(seen["dir"])) if ".copying" in n], "the half copy is removed"
    problem = seen["problem"]
    assert "private" in problem and "git.idems.international" in problem
    assert f"git ls-remote {DEFAULT_URL}" in problem, "what to run to sign in once"
    assert "IDEMSInternational/STACKER-open-bank" in problem, "whom to ask for access"
    assert refresh(env, runner=git, now=T0 + HOUR - 1) == "not due"
    assert refresh(env, runner=git, now=T0 + HOUR + 1) == "copying"
    assert git.verbs() == ["clone", "clone"]
    # Try again (force): at once, whatever the time.
    assert refresh(env, runner=git, now=T0 + HOUR + 2, force=True) == "copying"
    assert len(git.calls) == 3


@pytest.mark.parametrize("stderr, words", [
    ("fatal: repository 'https://git.idems.international/x/y.git/' not found", "private for now"),
    ("git@host: Permission denied (publickey).", "private for now"),
    ("error: could not lock config file: Permission denied", "git said:"),
    ("fatal: unable to access 'https://x/': Could not resolve host: x", "couldn't be reached"),
    ("fatal: Not possible to fast-forward, aborting.", "commits of its own"),
    ("fatal: something new", "git said: fatal: something new"),
])
def test_other_failures_are_told_in_words(stderr, words):
    result = subprocess.CompletedProcess([], 1, "", stderr)
    assert words in open_bank.describe(result, DEFAULT_URL, "folder")


def test_no_git_on_the_computer_is_told_in_words():
    result = subprocess.CompletedProcess([], open_bank.GIT_MISSING, "", "git: not found")
    assert "install Git" in open_bank.describe(result, DEFAULT_URL, "folder")


def test_while_it_is_copied_setup_says_so(env):
    open_bank._busy[open_bank_dir(env)] = "copying"
    seen = status(env)
    assert seen["busy"] == "copying" and "being copied" in seen["problem"]
    assert refresh(env, runner=FakeGit(), now=T0) == "busy", "never two at once"


# --- Updates ---------------------------------------------------------------------------------------

def test_it_is_updated_at_most_once_a_day_fast_forward_only(env, git):
    folder = _copied(env, git)
    assert refresh(env, runner=git, now=T0 + DAY - 60) == "not due"
    assert refresh(env, runner=git, now=T0 + DAY + 60) == "updating"
    assert git.verbs() == ["clone", "status", "pull"]
    assert git.calls[2]["command"] == ["git", "-c", "core.longpaths=true", "pull", "--ff-only", "--quiet"]
    assert git.calls[2]["cwd"] == folder and git.calls[2]["env"]["GIT_TERMINAL_PROMPT"] == "0"
    assert status(env)["update_problem"] == ""


def test_an_update_is_refused_over_a_change_of_the_copy_s_own(env, git):
    folder = _copied(env, git)
    git.status_answer = (0, " M questions/q/q.xml\n")
    assert refresh(env, runner=git, now=T0 + DAY + 1) == "updating"
    assert git.verbs() == ["clone", "status"], "no pull over a change"
    assert git.calls[1]["command"][3:] == ["status", "--porcelain", "--untracked-files=no"]
    seen = status(env)
    assert seen["problem"] == "", "the copy is still read"
    assert "changes of its own" in seen["update_problem"] and folder in seen["update_problem"]


def test_a_failed_update_keeps_the_old_copy_and_says_so(env, git):
    folder = _copied(env, git)
    before = status(env)["updated"]
    git.pull_answer = (1, "fatal: unable to access 'https://git.idems.international/': Could not resolve host")
    assert refresh(env, runner=git, now=T0 + DAY + 1) == "updating"
    seen = status(env)
    assert open_bank.is_copy(folder) and os.path.isfile(os.path.join(folder, "index", "plan_library.json"))
    assert seen["problem"] == "" and seen["cloned"] and seen["updated"] == before
    assert "couldn't be updated" in seen["update_problem"] and "couldn't be reached" in seen["update_problem"]
    # A failed update is tried again an hour later, not a day.
    assert refresh(env, runner=git, now=T0 + DAY + HOUR + 2) == "updating"


def test_a_changed_address_is_copied_into_its_own_folder(env, git):
    first = _copied(env, git)
    other = {**env, "OPEN_BANK_URL": "https://example.org/someone/STACKER-open-bank.git"}
    second = open_bank_dir(other)
    assert second != first and os.path.basename(second).startswith("STACKER-open-bank-")
    assert refresh(other, runner=git, now=T0 + 10) == "copying", "a new address: copied, not updated"
    assert git.calls[-1]["command"][-2] == "https://example.org/someone/STACKER-open-bank.git"
    assert open_bank.is_copy(first) and open_bank.is_copy(second), "the old copy is left as it was"


# --- When it wakes by itself ----------------------------------------------------------------------

def test_reading_the_folder_or_the_status_and_a_server_starting_wake_the_copy(monkeypatch, tmp_path):
    woken = []
    monkeypatch.setattr(open_bank, "refresh_in_background", lambda: woken.append(1))
    monkeypatch.delenv("OPEN_BANK_URL")          # the default address, as on a person's computer
    open_bank_dir()
    status()
    assert len(woken) == 2, "the plan library's and the catalog's reads, Setup's and the Planner's status"
    from webapp.server.app import create_app
    create_app()
    assert len(woken) == 3, "a server starting"
    # Never for a copy of the person's own, nor for settings a caller passes (a check, not a need).
    open_bank_dir({"OPEN_BANK_HOME": str(tmp_path)})
    status({"OPEN_BANK_HOME": str(tmp_path)})
    monkeypatch.setenv("OPEN_BANK_DIR", str(tmp_path / "mine"))
    open_bank_dir()
    status()
    assert len(woken) == 3


# --- Real git, on a repo in this test's folder (no network) ----------------------------------------

def _git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args], cwd=cwd, check=True,
                   capture_output=True, stdin=subprocess.DEVNULL)


def _commit(origin, name, text):
    path = os.path.join(origin, *name.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    _git("add", "-A", cwd=origin)
    _git("commit", "-q", "-m", name, cwd=origin)


def test_real_git_copies_updates_and_refuses_over_a_change(tmp_path):
    origin = str(tmp_path / "origin")
    os.makedirs(origin)
    _git("init", "-q", "-b", "main", cwd=origin)
    _commit(origin, "index/plan_library.json", "[]")
    _commit(origin, "index/examples_catalog.json", "[]")
    env = {"OPEN_BANK_HOME": str(tmp_path / "copies"), "OPEN_BANK_URL": origin}
    run = open_bank.run_git   # the real one, on a folder: nothing leaves this computer
    assert refresh(env, runner=run, now=T0) == "copying"
    copy = open_bank_dir(env)
    assert status(env)["problem"] == "" and open_bank.is_copy(copy)
    # A commit upstream arrives with the day's update, fast-forward.
    _commit(origin, "questions/q1/q1.xml", "<quiz/>")
    assert refresh(env, runner=run, now=T0 + DAY + 1) == "updating"
    assert os.path.isfile(os.path.join(copy, "questions", "q1", "q1.xml")) and status(env)["update_problem"] == ""
    # A change of the copy's own: the next update is refused, and the change is kept.
    with open(os.path.join(copy, "index", "plan_library.json"), "w", encoding="utf-8") as f:
        f.write("[1]")
    _commit(origin, "questions/q2/q2.xml", "<quiz/>")
    assert refresh(env, runner=run, now=T0 + 2 * DAY + 2) == "updating"
    assert "changes of its own" in status(env)["update_problem"]
    assert not os.path.exists(os.path.join(copy, "questions", "q2"))
    with open(os.path.join(copy, "index", "plan_library.json"), encoding="utf-8") as f:
        assert f.read() == "[1]"
    # A copy's own git files are read-only on Windows: removing a half copy still works.
    open_bank._remove(copy)
    assert not os.path.exists(copy)


def test_a_half_copy_left_by_a_stopped_stacker_is_swept_away(env, git):
    folder = open_bank_dir(env)
    left = f"{folder}.copying-99999"
    os.makedirs(os.path.join(left, ".git"))
    old = time.time() - open_bank.COPY_SECONDS - 60   # the sweep reads the clock: a real time, not T0
    os.utime(left, (old, old))
    _copied(env, git)
    assert not os.path.exists(left)


# --- The rails -------------------------------------------------------------------------------------

def test_no_test_can_run_git_for_the_open_bank(env):
    with pytest.raises(AssertionError, match="run git for the open bank"):
        refresh(env, now=T0)
    # And the automatic wake-up does nothing in a test: reading the folder never starts a copy.
    open_bank_dir()
    status()
    assert open_bank._busy == {}
