"""
Banks kept on this computer only (agents/computer_banks.py, agents/local_github.py; 2026-12-29): a bank with no
GitHub account, the example a new person opens first, and the day it goes to GitHub. Real git, in temporary folders;
"GitHub" there is a bare repository and a stand-in gh.
"""

import json
import os
import re
import subprocess

import pytest
from fastapi.testclient import TestClient

from agents import assistant_switch, bank_requests, bank_settings, computer_banks, local_github, question_bank, question_banks
from agents.question_banks import BankInfo
from webapp.server import desktop
from webapp.server.settings import Gh, KeyStore


class _NoGitHub(Gh):
    def login_name(self):
        return None, None


def _no_stack(*_args, **_kwargs):
    raise RuntimeError("the example's renders are kept: STACK isn't asked")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv(local_github.HOME_ENV, str(tmp_path / "computer_banks"))
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "Test")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "test@localhost")
    return tmp_path


def _change(root, path, text):
    """A draft of `path` with `text` in it, saved as an assistant's or a person's save does."""
    session, xml = question_bank.start_editing_session(path, bank_root=root)
    question_bank.commit_progress(session, path, xml.replace("<penalty>", f"<!-- {text} --><penalty>", 1), text)
    return session


def test_a_new_bank_is_an_ordinary_one_with_its_versions(home):
    folder = computer_banks.make("My questions", str(home / "banks" / "My questions"))
    assert computer_banks.is_on_this_computer(folder)
    assert question_bank._run(["git", "log", "--oneline", "origin/main"], cwd=folder).strip().endswith("Start My questions")
    question_bank.write_question_files({"Algebra/q/q.xml": "<quiz/>"}, "One question", bank_root=folder)
    assert question_bank.list_question_files(folder) == ["Algebra/q/q.xml"]


def test_a_folder_that_is_taken_is_never_written_over(home):
    taken = home / "My questions"
    taken.mkdir()
    (taken / "mine.txt").write_text("mine")
    folder = computer_banks.make("My questions", str(taken))
    assert folder == str(taken) + " 2" and os.listdir(taken) == ["mine.txt"]


def test_a_bank_that_couldnt_be_made_leaves_nothing(home, monkeypatch):
    def broken(args, cwd=None):
        if args[:2] == ["git", "commit"]:
            raise RuntimeError("no space left")
        return real(args, cwd)
    real = question_bank._run
    monkeypatch.setattr(question_bank, "_run", broken)
    with pytest.raises(RuntimeError):
        computer_banks.make("Mine", str(home / "Mine"))
    assert not (home / "Mine").exists() and not (home / "computer_banks" / "mine").exists()


def test_a_draft_is_made_and_added_to_the_bank_with_no_github(home):
    folder = computer_banks.make_example(str(home / "Example bank"))
    path = question_bank.list_question_files(folder)[0]
    session = _change(folder, path, "a clearer hint")
    drafts = question_bank.list_unfinished_sessions(folder)
    assert session.branch_name in json.dumps(drafts, default=str)
    question_bank.merge_pr(session, bank_root=folder)
    assert "a clearer hint" in question_bank.read_question_file(path, bank_root=folder)
    assert not question_bank.list_unfinished_sessions(folder)


def test_its_issues_are_kept_and_a_merged_draft_closes_its_own(home):
    folder = computer_banks.make_example(str(home / "Example bank"))
    number = question_bank.create_issue("Say more in the hint", "The second part.", bank_root=folder)
    bank = BankInfo(name="Example bank", path=folder)
    assert [i["title"] for i in bank_requests.list_requests(bank, [])] == ["Say more in the hint"]
    path = question_bank.list_question_files(folder)[0]
    session = _change(folder, path, "more")
    question_bank._run(["gh", "pr", "edit", session.branch_name, "--title", "More", "--body", f"More.\n\nCloses #{number}."], cwd=folder)
    question_bank.merge_pr(session, bank_root=folder)
    assert question_bank.view_issue(number, bank_root=folder)["state"].upper() == "CLOSED"


# --- The example ------------------------------------------------------------------------------------------


def test_the_example_is_whole_and_starts_private():
    paths = [p for p in computer_banks._files_under(computer_banks.EXAMPLE_FOLDER) if p.endswith(".xml")]
    assert len(paths) >= 12 and all(p.startswith("questions/") for p in paths)
    assert "Attribution-ShareAlike" in computer_banks._files_under(computer_banks.EXAMPLE_FOLDER)["README.md"].decode()
    assert "SOURCES.md" in os.listdir(computer_banks.EXAMPLE_FOLDER)


def test_the_example_s_bank_settings_are_read(home):
    folder = computer_banks.make_example(str(home / "Example bank"))
    settings = bank_settings.read_settings(folder)
    assert "private" in json.dumps(settings if isinstance(settings, dict) else vars(settings), default=str)


def test_every_example_question_has_its_kept_render(home, monkeypatch):
    """
    Built by tools/build_example_bank.py: a changed question or STACK address without running it again would leave
    a new person's first question waiting on the network.
    """
    monkeypatch.setattr(question_banks, "_config_path", question_banks._config_path)   # the app moves it: put back after
    monkeypatch.setattr(assistant_switch, "_saver", None)
    # The address an installed app asks. With none set, this test and the tool agreed on localhost:3080 and passed,
    # while no installed app found a single render (the packaged app offline, 2026-12-29).
    monkeypatch.setenv("STACK_API_URL", desktop.IDEMS_STACK_API_URL)
    pages = home / "pages"   # not the built ones: a machine that never built them runs this test too (GitHub's)
    pages.mkdir()
    (pages / "index.html").write_text("<p>the app</p>", encoding="utf-8")
    app = desktop.create_desktop_app(str(home / "data"), "k", 49871, pages_dir=str(pages), key_store=KeyStore(environ={}), gh=_NoGitHub())
    assert app.state.stack_api.base_url == desktop.IDEMS_STACK_API_URL
    monkeypatch.setattr(app.state.stack_api, "post", _no_stack)
    client = TestClient(app, base_url="http://127.0.0.1:49871", client=("127.0.0.1", 50000))
    client.get("/desktop/open?key=k")
    bank = client.post("/api/settings/banks/example").json()
    again = client.post("/api/settings/banks/example").json()
    assert bank == again and bank["name"] == "Example bank", "two clicks, one bank"
    paths = question_bank.list_question_files(bank["path"])
    assert bank["first"] in paths
    answers = {}
    for at in range(0, len(paths), 5):
        answers.update(client.post(f"/api/banks/{bank['name']}/ready", json={"paths": paths[at:at + 5]}).json()["questions"])
    late = [path for path in paths if "reply" not in ((answers.get(path) or {}).get("render") or {})]
    assert not late, "run tools/build_example_bank.py"


# --- On to GitHub --------------------------------------------------------------------------------------------


class _GitHub:
    """`gh`, on a folder: repo create makes a bare repository; the rest is answered by a LocalGitHub of its own."""

    def __init__(self, folder):
        self.folder, self.taken, self.asked = str(folder), False, []
        os.makedirs(self.folder)
        self.address = os.path.join(self.folder, "bank.git")
        self.forge = local_github.LocalGitHub(self.folder, me="anna")

    def run(self, args, cwd=None, timeout=60):
        self.asked.append(args)
        if self.taken:
            return subprocess.CompletedProcess(args, 1, "", "GraphQL: Name already exists on this account")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.address], check=True)
        return subprocess.CompletedProcess(args, 0, "", "")

    def door(self, args, cwd=None):
        """question_bank._run, with this GitHub behind gh once the bank's origin is here."""
        if args[0] == "gh" and not local_github.for_bank(cwd, question_bank._run):
            return self.forge.answer(args[1:], cwd, question_bank._run)
        return question_bank._run(args, cwd)


def test_a_bank_goes_to_github_with_its_drafts_and_issues(home):
    folder = computer_banks.make_example(str(home / "Example bank"))
    question_bank.create_issue("An old wish", "", bank_root=folder)
    question_bank._run(["gh", "issue", "close", "1"], cwd=folder)
    number = question_bank.create_issue("Say more", "In the hint.", bank_root=folder)
    path = question_bank.list_question_files(folder)[0]
    session = _change(folder, path, "more")
    question_bank._run(["gh", "pr", "edit", session.branch_name, "--title", "More", "--body", f"Closes #{number}."], cwd=folder)
    github = _GitHub(home / "github")
    done = computer_banks.publish(folder, "anna/bank", True, github, url=github.address, run=github.door)
    assert done == {"drafts": 1, "issues": 1, "left": []}
    assert github.asked[0][:3] == ["repo", "create", "anna/bank"] and "--private" in github.asked[0]
    assert not computer_banks.is_on_this_computer(folder)
    prs = json.loads(github.door(["gh", "pr", "list", "--json", "headRefName,title,body"], folder))
    assert prs == [{"headRefName": session.branch_name, "title": "More", "body": "Closes #1."}], "the issue has a new number there"
    assert question_bank._run(["git", "rev-parse", "origin/main"], cwd=folder) == question_bank._run(["git", "rev-parse", "main"], cwd=github.address)


def test_a_name_in_use_on_github_changes_nothing(home):
    folder = computer_banks.make("Mine", str(home / "Mine"))
    github = _GitHub(home / "github")
    github.taken = True
    with pytest.raises(computer_banks.NameTaken):
        computer_banks.publish(folder, "anna/bank", True, github, url=github.address, run=github.door)
    assert computer_banks.is_on_this_computer(folder)


# --- git on a computer where nobody set it up ----------------------------------------------------------------


def test_git_can_save_where_it_was_never_told_a_name(tmp_path):
    """git's "Please tell me who you are" stopped every save on a computer without a ~/.gitconfig (2026-12-29)."""
    environ = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    environ.update(HOME=str(tmp_path), USERPROFILE=str(tmp_path), XDG_CONFIG_HOME=str(tmp_path / "none"), GIT_CONFIG_NOSYSTEM="1")
    assert computer_banks.give_git_a_name(str(tmp_path / "data"), environ) is True
    repo = tmp_path / "r"
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=environ)
    subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "x"], cwd=repo, check=True, env=environ)
    who = subprocess.run(["git", "log", "-1", "--format=%an"], cwd=repo, capture_output=True, text=True, env=environ).stdout.strip()
    assert who and not re.search(r"[<>@]", who)


def test_a_name_git_has_is_left_alone(tmp_path):
    config = tmp_path / "mine.config"
    config.write_text("[user]\n\tname = Anna\n\temail = anna@example.org\n")
    environ = {**os.environ, "GIT_CONFIG_GLOBAL": str(config)}
    assert computer_banks.give_git_a_name(str(tmp_path / "data"), environ) is False
    assert environ["GIT_CONFIG_GLOBAL"] == str(config)
