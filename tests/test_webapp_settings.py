"""
webapp/server/settings.py: the desktop app's Settings and first run
(docs/desktop_plan.md, step 3, 2026-10-08). Driven through the desktop
server, with a stand-in gh, a stand-in key check and keys kept in this
process: nothing reaches GitHub, an AI provider or Windows Credential
Manager. The bank folders are real git repositories in a temporary folder.
"""

import io
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from agents import assistant_switch, open_bank, question_banks
from agents.session import new_session
from webapp.server import desktop, settings as settings_module
from tests.test_webapp_server import all_api_routes
from webapp.server.settings import KeyStore, WindowsKeyStore, apply_assistants

KEY = "launch-key"
PORT = 8123


class FakeProcess:
    """What gh auth login --web prints without a terminal, then exits with `code`."""

    def __init__(self, code=0):
        self.stdout = io.StringIO("\n! First copy your one-time code: ABCD-1234\n"
                                  "Open this URL to continue in your web browser: https://github.com/login/device\n")
        self.code = code

    def wait(self):
        return self.code


class FakeGh:
    def __init__(self):
        self.login = "someone"
        self.logged_out = False
        self.created = []
        self.clone_fails = False
        self.taken = False

    def login_name(self):
        return (None if self.logged_out else self.login), None

    def start_login(self):
        self.logged_out = False
        return FakeProcess()

    def logout(self, login):
        self.logged_out = True
        return subprocess.CompletedProcess([], 0, "", "")

    def repos(self):
        return [{"repo": "school/algebra", "private": True, "can_save": True}]

    def orgs(self):
        return ["school"]

    def can_save(self, repo):
        return repo != "idems/read-only"

    def clone(self, repo, folder):
        if self.clone_fails:
            return subprocess.CompletedProcess([], 128, "", "fatal: unable to access")
        _git_repo(folder, f"https://github.com/{repo}.git", questions=2)
        return subprocess.CompletedProcess([], 0, "", "")

    def create(self, repo, private):
        if self.taken:
            return subprocess.CompletedProcess([], 1, "", "GraphQL: Name already exists on this account (createRepository)")
        self.created.append((repo, private))
        return subprocess.CompletedProcess([], 0, "", "")


def _git_repo(folder, remote=None, questions=0, gitsync=False):
    os.makedirs(folder, exist_ok=True)
    subprocess.run(["git", "init", "-q", folder], check=True)
    if remote:
        subprocess.run(["git", "remote", "add", "origin", remote], cwd=folder, check=True)
    root = os.path.join(folder, "top" if gitsync else "questions")
    for n in range(questions):
        os.makedirs(os.path.join(root, f"q{n}"), exist_ok=True)
        with open(os.path.join(root, f"q{n}", f"q{n}.xml"), "w", encoding="utf-8") as f:
            f.write("<quiz/>")
    if gitsync:
        os.makedirs(root, exist_ok=True)
        with open(os.path.join(root, "gitsync_category.xml"), "w", encoding="utf-8") as f:
            f.write("<quiz/>")
    return folder


def _checker(results):
    """A stand-in key check: answers from `results` by key, and records each key it saw."""
    seen = []

    def check(provider, key):
        seen.append((provider, key))
        return results.get(key, ("refused", "401"))

    check.seen = seen
    return check


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    for module, name in ((question_banks, "_config_path"),):
        monkeypatch.setattr(module, name, getattr(module, name))
    # setenv first: delenv alone records nothing for an unset name, and the
    # routes then set these straight into os.environ, past the test (review).
    # Every AI key Settings holds (OpenAI's and OpenRouter's were missing here after 2026-12-03:
    # a test saving one left it in os.environ for every test after it).
    keys = [spec["env"] for spec in settings_module.PROVIDERS.values()]
    for name in (*keys, "STACK_API_URL", "MOODLE_IMPORT_URL"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")
    # The desktop app registers where an agent's switch_assistant saves: undone after each test.
    monkeypatch.setattr(assistant_switch, "_saver", None)


@pytest.fixture
def gh():
    return FakeGh()


@pytest.fixture
def checker():
    return _checker({"good-key": ("works", "")})


@pytest.fixture
def client(tmp_path, gh, checker):
    pages = tmp_path / "pages"
    pages.mkdir()
    (pages / "index.html").write_text("<title>STACK authoring</title>", encoding="utf-8")
    app = desktop.create_desktop_app(str(tmp_path / "data"), KEY, PORT, pages_dir=str(pages),
                                     key_store=KeyStore(), gh=gh, key_checker=checker)
    client = TestClient(app, base_url=f"http://127.0.0.1:{PORT}")
    client.get(f"/desktop/open?key={KEY}")
    return client


def _wait_job(client, job_id):
    for _ in range(100):
        job = client.get(f"/api/settings/jobs/{job_id}").json()
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("the job never finished")


def test_every_settings_route_asks_the_one_permission_check(client):
    routes = [r for r in all_api_routes(client.app) if r.path.startswith("/api/settings")]
    assert len(routes) >= 20
    assert [r.path for r in routes if not any(hasattr(d.call, "permission_check") for d in r.dependant.dependencies)] == []


def test_a_new_person_sees_no_keys_no_banks_and_idems_stack(client, tmp_path, monkeypatch):
    monkeypatch.delenv("OPEN_BANK_URL")   # the default address, as on a person's computer (tests switch it off)
    view = client.get("/api/settings").json()
    assert view["setup_done"] is False
    assert [p["saved"] for p in view["ai"]["providers"]] == [False, False, False, False]
    assert view["banks"] == []
    assert view["github"]["login"] == "someone"
    assert view["stack"]["is_idems"] is True
    # No open bank on a new computer yet: the app keeps its copy in its own folder, from IDEMS's address, and
    # Setup says it isn't there yet (the tests never copy it: tests/conftest.py's no_real_open_bank).
    bank = view["open_bank"]
    assert bank["dir"].startswith(os.path.join(str(tmp_path / "data"), "open_bank")) and bank["cloned"] is False
    assert bank["url"] == bank["default_url"] == open_bank.DEFAULT_URL and bank["own"] is False
    assert "OPEN_BANK_DIR" in bank["problem"] and "STACKER-open-bank" in bank["problem"]


def test_setup_shows_the_open_bank_once_it_is_cloned(client, tmp_path, monkeypatch):
    monkeypatch.delenv("OPEN_BANK_URL")   # the default address (tests switch copying off)
    clone = tmp_path / "open-bank"
    (clone / "index").mkdir(parents=True)
    monkeypatch.setenv("OPEN_BANK_DIR", str(clone / "elsewhere"))
    missing = client.get("/api/settings").json()["open_bank"]
    assert missing["cloned"] is False and str(clone / "elsewhere") in missing["problem"]
    monkeypatch.setenv("OPEN_BANK_DIR", str(clone))
    no_index = client.get("/api/settings").json()["open_bank"]
    assert no_index["cloned"] is True and "index/plan_library.json" in no_index["problem"]
    (clone / "index" / "plan_library.json").write_text("[]", encoding="utf-8")
    # The index alone isn't "found": without the catalog the Author's examples shelf would be empty (2026-11-26).
    no_catalog = client.get("/api/settings").json()["open_bank"]
    assert no_catalog["has_index"] is True and "index/examples_catalog.json" in no_catalog["problem"]
    (clone / "index" / "examples_catalog.json").write_text("[]", encoding="utf-8")
    found = client.get("/api/settings").json()["open_bank"]
    assert found == {"dir": str(clone), "url": open_bank.DEFAULT_URL, "default_url": open_bank.DEFAULT_URL,
                     "own": True, "cloned": True, "has_index": True, "has_catalog": True, "busy": "",
                     "updated": "", "update_problem": "", "problem": ""}


class FakeOpenBankGit:
    """Stands in for git when the app copies or updates the open bank: records each command, answers as told."""

    def __init__(self, code=0, stderr=""):
        self.commands, self.code, self.stderr = [], code, stderr

    def __call__(self, command, cwd, env, timeout):
        self.commands.append(command)
        if command[3] == "clone" and self.code == 0:
            for name in ("plan_library.json", "examples_catalog.json"):
                os.makedirs(os.path.join(command[-1], ".git"), exist_ok=True)
                os.makedirs(os.path.join(command[-1], "index"), exist_ok=True)
                Path(command[-1], "index", name).write_text("[]", encoding="utf-8")
        return subprocess.CompletedProcess(command, self.code, "", self.stderr)


def test_setup_shows_the_copy_under_way_a_failed_login_and_try_again(client, monkeypatch):
    monkeypatch.delenv("OPEN_BANK_URL")
    folder = client.get("/api/settings").json()["open_bank"]["dir"]
    monkeypatch.setitem(open_bank._busy, folder, "copying")
    copying = client.get("/api/settings").json()["open_bank"]
    assert copying["busy"] == "copying" and "being copied" in copying["problem"]
    monkeypatch.delitem(open_bank._busy, folder)
    # The copy fails for want of a login: said in words, with what to do.
    refused = FakeOpenBankGit(128, "fatal: could not read Username for 'https://github.com': "
                                   "terminal prompts disabled")
    monkeypatch.setattr(open_bank, "_runner", refused)
    failed = client.post("/api/settings/open-bank/update").json()
    assert failed["cloned"] is False and "private there" in failed["problem"] and "Try again" in failed["problem"]
    # Try again, once signed in: copied at once, though the last try was moments ago.
    works = FakeOpenBankGit()
    monkeypatch.setattr(open_bank, "_runner", works)
    found = client.post("/api/settings/open-bank/update").json()
    assert [c[3] for c in works.commands] == ["clone"]
    assert found["problem"] == "" and found["cloned"] is True and found["dir"] == folder and found["updated"]
    # Update now, the same day: an update (fast-forward only), not a second copy.
    client.post("/api/settings/open-bank/update")
    assert [c[3] for c in works.commands] == ["clone", "status", "pull"]


def test_the_open_bank_s_address_is_edited_in_settings_and_copied_at_once(client, tmp_path, monkeypatch):
    monkeypatch.delenv("OPEN_BANK_URL")
    git = FakeOpenBankGit()
    monkeypatch.setattr(open_bank, "_runner", git)
    settings_env = tmp_path / "data" / "settings.env"
    fork = "https://example.org/someone/STACKER-open-bank.git"
    first = client.get("/api/settings").json()["open_bank"]["dir"]
    view = client.put("/api/settings/open-bank", json={"url": fork}).json()
    assert view["url"] == fork and view["dir"] != first and view["cloned"] is True
    assert git.commands[-1][-2] == fork, "the new address is copied at once, into its own folder"
    assert f"OPEN_BANK_URL={fork}" in settings_env.read_text(encoding="utf-8")
    # Blank (or IDEMS's own address) is the default: the line goes.
    back = client.put("/api/settings/open-bank", json={"url": ""}).json()
    assert back["url"] == open_bank.DEFAULT_URL and back["dir"] == first
    assert "OPEN_BANK_URL" not in settings_env.read_text(encoding="utf-8")
    # Refused, with nothing saved: not an address, or one with a login in it (settings.env is plain text).
    for bad in ("not an address", "https://someone:secret@example.org/x/y.git", "https://example.org/x\ny"):
        refused = client.put("/api/settings/open-bank", json={"url": bad})
        assert refused.status_code == 422, bad
    assert "OPEN_BANK_URL" not in settings_env.read_text(encoding="utf-8")


def test_the_community_banks_are_shown_and_their_list_edited_in_settings(client, tmp_path, monkeypatch):
    from agents import community_banks
    monkeypatch.delenv("COMMUNITY_BANKS")
    git = FakeOpenBankGit()
    monkeypatch.setattr(open_bank, "_runner", git)
    settings_env = tmp_path / "data" / "settings.env"
    view = client.get("/api/settings").json()["community_banks"]
    assert view["ours"] and len(view["banks"]) == len(community_banks.default_banks()) == 8
    mine = ["https://example.org/me/STACKER-bank-geometry.git"]
    saved = client.put("/api/settings/community-banks", json={"urls": mine}).json()
    assert [b["name"] for b in saved["banks"]] == ["geometry"] and saved["banks"][0]["found"] is True
    assert git.commands[-1][-2] == mine[0], "a new address is copied at once"
    assert f"COMMUNITY_BANKS={mine[0]}" in settings_env.read_text(encoding="utf-8")
    # None: none read ("off"); back to ours: the line goes.
    assert client.put("/api/settings/community-banks", json={"urls": []}).json()["banks"] == []
    assert "COMMUNITY_BANKS=off" in settings_env.read_text(encoding="utf-8")
    assert client.put("/api/settings/community-banks", json={"urls": None}).json()["ours"] is True
    assert "COMMUNITY_BANKS" not in settings_env.read_text(encoding="utf-8")
    for bad in ("not an address", "https://someone:secret@example.org/x/y.git"):
        assert client.put("/api/settings/community-banks", json={"urls": [bad]}).status_code == 422, bad


# --- AI keys ------------------------------------------------------------------------------


def test_a_key_that_works_is_kept_and_puts_every_assistant_on_its_provider(client, checker):
    saved = client.post("/api/settings/keys", json={"provider": "anthropic", "key": " good-key "})
    assert saved.json()["state"] == "works"
    assert os.environ["ANTHROPIC_API_KEY"] == "good-key"
    view = client.get("/api/settings").json()
    assert view["ai"]["providers"][0]["saved"] is True
    assert view["ai"]["setup"]["planner"]["model"] == "claude-sonnet-5-6"   # one provider is enough
    assert checker.seen == [("anthropic", "good-key")]


def test_a_refused_key_is_not_kept(client):
    refused = client.post("/api/settings/keys", json={"provider": "xai", "key": "typo"})
    assert refused.json()["state"] == "refused"
    assert "XAI_API_KEY" not in os.environ
    assert client.post("/api/settings/keys", json={"provider": "nobody", "key": "x"}).status_code == 422
    assert client.post("/api/settings/keys", json={"provider": "xai", "key": "  "}).status_code == 422


def test_a_key_can_be_tested_again_and_deleted(client):
    client.post("/api/settings/keys", json={"provider": "anthropic", "key": "good-key"})
    assert client.post("/api/settings/keys/anthropic/test").json()["state"] == "works"
    assert client.delete("/api/settings/keys/anthropic").status_code == 200
    assert "ANTHROPIC_API_KEY" not in os.environ
    assert client.post("/api/settings/keys/anthropic/test").status_code == 404


class _MemoryKeyring:
    """keyring's interface, in memory: stands in for Windows Credential Manager."""

    def __init__(self):
        self.store = {}

    def get_password(self, service, user):
        return self.store.get((service, user))

    def set_password(self, service, user, value):
        self.store[(service, user)] = value

    def delete_password(self, service, user):
        from keyring.errors import PasswordDeleteError
        if (service, user) not in self.store:
            raise PasswordDeleteError(user)
        del self.store[(service, user)]


def test_windows_keeps_the_keys_and_a_key_left_in_settings_env_moves_there(tmp_path, monkeypatch):
    import keyring

    memory = _MemoryKeyring()
    for name in ("get_password", "set_password", "delete_password"):
        monkeypatch.setattr(keyring, name, getattr(memory, name))
    settings_env = tmp_path / "settings.env"
    settings_env.write_text("XAI_API_KEY=old-file-key\nSTACK_API_URL=http://localhost:3080\n", encoding="utf-8")
    environ = {"ANTHROPIC_API_KEY": "from-the-shell"}

    store = WindowsKeyStore(environ)
    store.load(str(settings_env))

    assert memory.store == {("STACK Authoring", "XAI_API_KEY"): "old-file-key"}
    assert environ == {"XAI_API_KEY": "old-file-key"}   # only Credential Manager's keys count
    assert "XAI_API_KEY" not in settings_env.read_text(encoding="utf-8")
    assert "STACK_API_URL" in settings_env.read_text(encoding="utf-8")
    store.save("ANTHROPIC_API_KEY", "new")
    store.delete("XAI_API_KEY")
    store.delete("XAI_API_KEY")   # deleting twice is fine
    assert memory.store == {("STACK Authoring", "ANTHROPIC_API_KEY"): "new"}
    assert environ == {"ANTHROPIC_API_KEY": "new"}


def test_a_key_on_the_first_line_of_a_settings_env_powershell_wrote_leaves_the_file(tmp_path, monkeypatch):
    """(review) With PowerShell's BOM in front, the key was read but never removed, so it came back at every launch."""
    import keyring

    memory = _MemoryKeyring()
    for name in ("get_password", "set_password", "delete_password"):
        monkeypatch.setattr(keyring, name, getattr(memory, name))
    settings_env = tmp_path / "settings.env"
    settings_env.write_bytes(b"\xef\xbb\xbfXAI_API_KEY=old-file-key\nSTACK_API_URL=http://localhost:3080\n")

    WindowsKeyStore({}).load(str(settings_env))

    assert memory.store == {("STACK Authoring", "XAI_API_KEY"): "old-file-key"}
    assert settings_env.read_text(encoding="utf-8").splitlines() == ["STACK_API_URL=http://localhost:3080"]


def test_a_computer_with_no_key_store_still_starts_and_keeps_a_key_for_the_session(tmp_path, monkeypatch, capsys):
    """(2026-12-04) On a Linux with no GNOME Keyring or KWallet, keyring's NoKeyringError stopped the server at start."""
    import keyring
    from keyring.errors import NoKeyringError

    def no_store(*args):
        raise NoKeyringError("No recommended backend was available.")

    for name in ("get_password", "set_password", "delete_password"):
        monkeypatch.setattr(keyring, name, no_store)
    settings_env = tmp_path / "settings.env"
    settings_env.write_text("XAI_API_KEY=file-key\n", encoding="utf-8")
    environ = {"ANTHROPIC_API_KEY": "stale"}
    store = WindowsKeyStore(environ)

    store.load(str(settings_env))
    assert environ == {"XAI_API_KEY": "file-key"}   # the file's key is used, and stays in the file: nowhere else to keep it
    assert "XAI_API_KEY" in settings_env.read_text(encoding="utf-8")
    store.save("ANTHROPIC_API_KEY", "new")
    store.delete("XAI_API_KEY")
    assert environ == {"ANTHROPIC_API_KEY": "new"}
    assert capsys.readouterr().out.count("no key store") == 1   # said once in the server log


def test_back_to_idems_sticks_when_settings_env_has_a_bom(client, tmp_path):
    """(review) write_setting(name, None) removed nothing from a file starting with a BOM."""
    settings_env = tmp_path / "data" / "settings.env"
    settings_env.parent.mkdir(parents=True, exist_ok=True)
    settings_env.write_bytes(b"\xef\xbb\xbfSTACK_API_URL=http://localhost:3080\n")
    client.put("/api/settings/stack", json={"url": None})
    assert "STACK_API_URL" not in settings_env.read_text(encoding="utf-8")


def test_a_key_with_a_space_or_line_break_inside_is_refused_before_any_check(client, checker):
    """(review) requests' error for such a header holds the key, and the page showed it."""
    for key in ("sk-ant\nrest", "sk-ant rest", "sk\x00ant"):
        refused = client.post("/api/settings/keys", json={"provider": "anthropic", "key": key})
        assert refused.status_code == 422 and "rest" not in refused.text
    assert checker.seen == []


def test_the_key_check_never_sends_the_key_back_in_its_message(monkeypatch):
    def invalid_header(*args, **kwargs):
        raise settings_module.requests.exceptions.InvalidHeader("Invalid header value b'secret-key\\n'")

    monkeypatch.setattr(settings_module.requests, "get", invalid_header)
    state, detail = settings_module.check_key("anthropic", "secret-key\n")
    assert state == "refused" and "secret" not in detail


# --- GitHub ---------------------------------------------------------------------------------


def test_signing_in_shows_ghs_code_then_finishes(client, gh):
    gh.logged_out = True
    started = client.post("/api/settings/github/login").json()
    assert started["code"] == "ABCD-1234"
    assert started["url"] == "https://github.com/login/device"
    for _ in range(50):
        if client.get("/api/settings/github/login").json()["state"] == "done":
            break
        time.sleep(0.02)
    assert client.get("/api/settings/github/login").json()["state"] == "done"


def test_signing_out(client, gh):
    assert client.post("/api/settings/github/logout").json() == {"login": None}
    assert gh.logged_out
    assert client.get("/api/settings/github").json()["login"] is None


def test_the_repositories_and_organizations_for_a_new_or_copied_bank(client):
    listed = client.get("/api/settings/github/repos").json()
    assert listed == {"repos": [{"repo": "school/algebra", "private": True, "can_save": True}], "orgs": ["school"]}


# --- Banks ------------------------------------------------------------------------------------


def test_a_folder_already_on_the_computer_becomes_a_bank(client, tmp_path):
    folder = _git_repo(str(tmp_path / "linear-algebra"), "https://github.com/school/linear-algebra.git", questions=3)
    found = client.post("/api/settings/banks/inspect", json={"path": folder}).json()
    assert found == {"state": "found", "path": folder, "repo": "school/linear-algebra", "layout": "native",
                     "count": 3, "can_save": True, "name": "linear-algebra"}

    added = client.post("/api/settings/banks", json={"path": folder, "name": "Linear algebra"})

    assert added.status_code == 201
    assert added.json()["name"] == "Linear algebra"   # the name chosen, not the folder's (2026-10-08)
    banks = client.get("/api/settings").json()["banks"]
    assert banks == [{"name": "Linear algebra", "path": folder, "layout": "native", "default": True, "here": False}]
    with open(question_banks._config_path(), encoding="utf-8") as f:
        assert json.load(f) == [{"name": "Linear algebra", "path": folder}]
    assert client.get("/api/banks").json()["banks"][0]["name"] == "Linear algebra"   # the browser sees it


def test_a_banks_count_is_the_questions_on_its_main_branch_not_every_xml_on_disk(client, tmp_path):
    """Tester, 2026-12-04: Setup said 103 questions where the bank's page showed 96 (a draft's files on disk)."""
    folder = _git_repo(str(tmp_path / "counted"), "https://github.com/school/counted.git", questions=2)
    git = lambda *args: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=folder,
                                       check=True, capture_output=True)
    git("add", "-A")
    git("commit", "-q", "-m", "two questions")
    git("update-ref", "refs/remotes/origin/main", "HEAD")   # as if downloaded from GitHub
    os.makedirs(os.path.join(folder, "questions", "draft"))
    with open(os.path.join(folder, "questions", "draft", "draft.xml"), "w", encoding="utf-8") as f:
        f.write("<quiz/>")                                   # on disk only: not a question in the bank
    found = client.post("/api/settings/banks/inspect", json={"path": folder}).json()
    assert found["count"] == 2


def test_what_isnt_a_usable_bank_is_named(client, tmp_path):
    assert client.post("/api/settings/banks/inspect", json={"path": str(tmp_path / "nowhere")}).json()["state"] == "notfound"
    plain = tmp_path / "plain"
    plain.mkdir()
    assert client.post("/api/settings/banks/inspect", json={"path": str(plain)}).json()["state"] == "notbank"
    local = _git_repo(str(tmp_path / "local"))
    assert client.post("/api/settings/banks/inspect", json={"path": local}).json()["state"] == "nogithub"
    assert client.post("/api/settings/banks", json={"path": local}).status_code == 422
    readonly = _git_repo(str(tmp_path / "ro"), "git@github.com:idems/read-only.git")
    assert client.post("/api/settings/banks/inspect", json={"path": readonly}).json()["can_save"] is False
    gitsync = _git_repo(str(tmp_path / "gs"), "https://github.com/school/gs", questions=2, gitsync=True)
    found = client.post("/api/settings/banks/inspect", json={"path": gitsync}).json()
    assert (found["layout"], found["count"]) == ("gitsync", 2)   # its category file isn't a question


def test_the_same_bank_twice_is_refused_and_one_can_be_removed_or_made_the_default(client, tmp_path):
    one = _git_repo(str(tmp_path / "one"), "https://github.com/a/one.git")
    two = _git_repo(str(tmp_path / "two"), "https://github.com/a/two.git")
    client.post("/api/settings/banks", json={"path": one, "name": "One"})
    client.post("/api/settings/banks", json={"path": two, "name": "Two"})
    assert client.post("/api/settings/banks", json={"path": two, "name": "one"}).status_code == 409   # name
    assert client.post("/api/settings/banks", json={"path": two, "name": "Three"}).status_code == 409   # folder

    client.post("/api/settings/banks/Two/default")
    assert [b["name"] for b in client.get("/api/settings").json()["banks"]] == ["Two", "One"]
    client.delete("/api/settings/banks/Two")
    assert [b["name"] for b in client.get("/api/settings").json()["banks"]] == ["One"]
    assert os.path.isdir(two)   # removing never touches the folder
    assert client.delete("/api/settings/banks/Two").status_code == 404


def test_a_blank_folder_is_no_folder(client):
    """(review) abspath("") is the server's own folder, which inspect then called a bank."""
    assert client.post("/api/settings/banks/inspect", json={"path": "  "}).json() == {"state": "notfound", "path": ""}
    assert client.post("/api/settings/banks", json={"path": ""}).status_code == 422
    assert client.post("/api/settings/banks/clone", json={"repo": "school/algebra", "folder": ""}).status_code == 422


def test_a_broken_list_of_banks_is_shown_as_a_problem_and_never_written_over(client, tmp_path):
    """(review) A list that couldn't be read counted as no banks, and adding one replaced the whole file."""
    broken = '[{"name": "Mine", "path": "C:/banks/mine"},]'
    with open(question_banks._config_path(), "w", encoding="utf-8") as f:
        f.write(broken)
    view = client.get("/api/settings").json()
    assert view["banks"] == [] and "can't be read" in view["banks_problem"]

    folder = _git_repo(str(tmp_path / "new"), "https://github.com/a/new.git")
    assert client.post("/api/settings/banks", json={"path": folder, "name": "New"}).status_code == 409
    assert client.post("/api/settings/banks/clone", json={"repo": "a/b", "folder": str(tmp_path / "b")}).status_code == 409
    with open(question_banks._config_path(), encoding="utf-8") as f:
        assert f.read() == broken


def test_a_bank_name_already_taken_is_refused_before_github_is_asked(client, gh, tmp_path):
    """(review) The repository was made (or copied) first, and only then the name refused."""
    one = _git_repo(str(tmp_path / "one"), "https://github.com/a/algebra.git")
    client.post("/api/settings/banks", json={"path": one, "name": "algebra"})

    create = client.post("/api/settings/banks/create", json={"owner": "someone", "name": "Algebra", "folder": str(tmp_path / "c")})
    assert create.status_code == 409 and gh.created == []
    copy = client.post("/api/settings/banks/clone", json={"repo": "school/algebra", "folder": str(tmp_path / "d")})
    assert copy.status_code == 409 and not os.path.exists(tmp_path / "d")


def test_changes_to_the_list_of_banks_made_at_once_are_all_kept(client, tmp_path, monkeypatch):
    """(review) Each change read, changed and wrote back the list with no lock, so one could undo another."""
    from concurrent.futures import ThreadPoolExecutor

    folders = [_git_repo(str(tmp_path / f"b{n}"), f"https://github.com/a/b{n}.git") for n in range(8)]
    real_save = question_banks.save_known_banks

    def slow_save(banks):   # widens the gap between reading the list and writing it back
        time.sleep(0.02)
        real_save(banks)

    monkeypatch.setattr(question_banks, "save_known_banks", slow_save)
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda n: client.post("/api/settings/banks", json={"path": folders[n], "name": f"B{n}"}).status_code, range(8)))
    assert codes == [201] * 8
    assert sorted(b["name"] for b in client.get("/api/settings").json()["banks"]) == [f"B{n}" for n in range(8)]


def test_without_gh_github_just_cant_say(monkeypatch):
    """(review) A missing gh made /banks/inspect a server error."""
    def missing(*args, **kwargs):
        raise FileNotFoundError("gh")

    monkeypatch.setattr(settings_module.subprocess, "run", missing)
    assert settings_module.Gh().can_save("a/b") is None


def _cant_start(*args, **kwargs):
    raise OSError(6, "The handle is invalid")


def test_gh_that_cant_start_is_named_not_taken_for_no_internet(monkeypatch):
    """2026-10-12: a colleague read "check your internet connection"; the cause was gh not starting (WinError 6)."""
    monkeypatch.setattr(settings_module.subprocess, "run", _cant_start)
    login, problem = settings_module.Gh().login_name()
    assert login is None
    assert problem.startswith("The app couldn't start gh:") and "handle is invalid" in problem


def test_signing_in_when_gh_cant_start_says_so(client, gh, monkeypatch):
    monkeypatch.setattr(gh, "start_login", _cant_start)
    answer = client.post("/api/settings/github/login")
    assert answer.status_code == 502
    assert "couldn't start gh" in answer.json()["detail"]


def test_looking_inside_a_folder_when_git_cant_start_says_so(client, tmp_path, monkeypatch):
    """Same day, the same colleague: choosing the first bank's folder failed as a bare server error."""
    monkeypatch.setattr(settings_module, "_git", _cant_start)
    answer = client.post("/api/settings/banks/inspect", json={"path": str(tmp_path)})
    assert answer.status_code == 502
    assert "couldn't start git" in answer.json()["detail"]


def test_copying_a_bank_from_github(client, gh, tmp_path):
    folder = str(tmp_path / "banks" / "algebra")
    job = client.post("/api/settings/banks/clone", json={"repo": "school/algebra", "folder": folder}).json()["job"]
    done = _wait_job(client, job)
    assert done["state"] == "done"
    assert done["bank"]["name"] == "algebra" and done["bank"]["count"] == 2
    assert [b["name"] for b in client.get("/api/settings").json()["banks"]] == ["algebra"]

    assert client.post("/api/settings/banks/clone", json={"repo": "school/algebra", "folder": folder}).status_code == 409
    gh.clone_fails = True
    job = client.post("/api/settings/banks/clone", json={"repo": "school/x", "folder": str(tmp_path / "x")}).json()["job"]
    failed = _wait_job(client, job)
    assert failed["state"] == "failed" and "unable to access" in failed["message"]


def test_starting_a_new_bank(client, gh, tmp_path):
    folder = str(tmp_path / "banks" / "stack-questions")
    job = client.post("/api/settings/banks/create", json={"owner": "someone", "name": "stack-questions", "folder": folder}).json()["job"]
    done = _wait_job(client, job)
    assert done["state"] == "done"
    assert gh.created == [("someone/stack-questions", True)]   # private unless asked
    assert done["bank"]["layout"] == "native"

    gh.taken = True
    job = client.post("/api/settings/banks/create", json={"owner": "someone", "name": "taken", "folder": str(tmp_path / "t")}).json()["job"]
    assert _wait_job(client, job) == {"state": "done", "taken": True}
    assert client.post("/api/settings/banks/create", json={"owner": "someone", "name": "a b", "folder": str(tmp_path / "u")}).status_code == 422


# --- STACK, Moodle, assistants, the first run, this computer -----------------------------------


def test_the_stack_server_can_be_your_own_and_back_to_idems(client, tmp_path):
    own = client.put("/api/settings/stack", json={"url": "http://localhost:3080/"}).json()
    assert own.items() >= {"url": "http://localhost:3080", "idems_url": desktop.IDEMS_STACK_API_URL, "is_idems": False,
                           "edinburgh_url": settings_module.EDINBURGH_STACK_API_URL, "is_edinburgh": False, "is_here": False}.items()
    assert client.app.state.stack_api.base_url == "http://localhost:3080"   # the preview uses it at once
    assert "STACK_API_URL=http://localhost:3080" in (tmp_path / "data" / "settings.env").read_text(encoding="utf-8")

    edinburgh = client.put("/api/settings/stack", json={"url": settings_module.EDINBURGH_STACK_API_URL + "/"}).json()
    assert edinburgh["is_edinburgh"] is True and edinburgh["is_idems"] is False
    assert client.app.state.stack_api.base_url == settings_module.EDINBURGH_STACK_API_URL

    back = client.put("/api/settings/stack", json={"url": None}).json()
    assert back["is_idems"] is True and back["is_edinburgh"] is False
    assert "STACK_API_URL" not in (tmp_path / "data" / "settings.env").read_text(encoding="utf-8")
    assert client.put("/api/settings/stack", json={"url": "localhost:3080"}).status_code == 422
    # (review) only the start was checked: a line break added a line of its own to settings.env
    assert client.put("/api/settings/stack", json={"url": "http://x\nXAI_BASE_URL=http://elsewhere"}).status_code == 422
    assert client.put("/api/settings/moodle", json={"import_url": "https://m.example/import.php\nX=1"}).status_code == 422


def test_stack_on_this_computer_is_used_once_it_is_there_and_leaves_to_idems(client, monkeypatch):
    from agents import local_stack
    done = []
    monkeypatch.setattr(local_stack, "install", lambda home, say: done.append("in") or say("Setting STACK up", 0.9))
    monkeypatch.setattr(local_stack, "remove", lambda: done.append("out"))
    assert _wait_job(client, client.post("/api/settings/stack/here").json()["job"])["state"] == "done"
    assert client.get("/api/settings").json()["stack"]["is_here"] and client.app.state.stack_api.base_url == local_stack.ADDRESS
    assert client.delete("/api/settings/stack/here").json()["is_idems"] and done == ["in", "out"]

    def fails(home, say):
        raise local_stack.LocalStackError("The download stopped.")
    monkeypatch.setattr(local_stack, "install", fails)
    failed = _wait_job(client, client.post("/api/settings/stack/here").json()["job"])
    assert (failed["state"], failed["message"]) == ("failed", "The download stopped.")
    assert client.get("/api/settings").json()["stack"]["is_idems"]   # the server it had stays


def test_the_checks_while_nobody_is_there_have_a_switch_and_a_shared_server_is_never_asked(client):
    client.put("/api/settings/stack", json={"url": None})
    checks = client.app.state.idle_checks
    assert checks._client() is None
    client.put("/api/settings/stack", json={"url": "http://localhost:3080"})
    assert checks._client() is not None
    assert client.put("/api/settings/stack/idle-checks", json={"on": False}).json()["idle_checks"] is False
    assert client.put("/api/settings/stack/idle-checks", json={"on": True}).json()["idle_checks"] is True
    checks._seen = -10_000
    assert client.post("/api/here").status_code == 204 and checks._back()


def test_the_moodle_import_page(client):
    assert client.put("/api/settings/moodle", json={"import_url": "https://moodle.example/question/import.php?courseid=4"}).status_code == 200
    assert client.get("/api/settings").json()["moodle"]["import_url"].endswith("courseid=4")
    assert client.put("/api/settings/moodle", json={"import_url": "moodle.example"}).status_code == 422


def test_several_moodles_are_saved_in_order_and_a_bad_list_saves_nothing(client):
    """Settings › Moodle keeps several (Michele, 2026-11-09); the first is used first, everywhere one link is enough."""
    good = [{"name": "Trieste", "import_url": "https://moodle.units.it/question/bank/importquestions/index.php?courseid=4"},
            {"name": "", "import_url": "https://test.moodle.example/import?courseid=1"}]
    saved = client.put("/api/settings/moodles", json={"moodles": good})
    assert saved.status_code == 200
    assert [m["name"] for m in saved.json()["moodles"]] == ["Trieste", "test.moodle.example"]   # named after its site
    seen = client.get("/api/settings").json()["moodle"]
    assert seen["import_url"].endswith("courseid=4") and len(seen["moodles"]) == 2
    assert client.get("/api/moodle").json()["moodles"] == seen["moodles"]
    for bad in ([{"name": "A", "import_url": "moodle.example"}],                       # not an address
                [{"name": "A", "import_url": ""}],                                    # no import page
                [{"name": "A", "import_url": "https://a.example/i"}, {"name": "a", "import_url": "https://b.example/i"}]):
        refused = client.put("/api/settings/moodles", json={"moodles": bad})
        assert refused.status_code == 422 and refused.json()["detail"]
    assert client.get("/api/settings").json()["moodle"]["moodles"] == seen["moodles"]     # nothing changed


def test_a_batchs_limit_is_a_setting_with_its_default_and_there_is_no_spending_cap(client, monkeypatch):
    """Session 5: how many questions at once (6), in settings.env. No spending cap (Michele, 2026-11-01)."""
    monkeypatch.setenv("BATCH_MAX_RUNS", "")
    assert client.get("/api/settings").json()["batches"]["max_runs"] == 6
    assert client.put("/api/settings/batches", json={"max_runs": 3}).json() == {"max_runs": 3}
    assert client.get("/api/settings").json()["batches"] == {"max_runs": 3, "default_max_runs": 6}
    assert client.put("/api/settings/batches", json={"max_runs": 0}).status_code == 422


def test_the_pipeline_chosen_on_the_pipeline_page_is_kept_in_settings_env(client, tmp_path, monkeypatch):
    """The Pipeline page's Use this one (2026-11-09): PIPELINE in settings.env and at once in this process,
    ours as the line's absence; a pipeline that can't be read refused, with nothing written."""
    from agents import pipelines
    settings_env = tmp_path / "data" / "settings.env"
    assert client.put("/api/settings/pipeline", json={"name": "small_steps"}).json() == {"name": "small_steps"}
    assert "PIPELINE=small_steps" in settings_env.read_text(encoding="utf-8")
    assert pipelines.chosen().name == "small_steps"
    refused = client.put("/api/settings/pipeline", json={"name": "nonesuch"})
    assert refused.status_code == 422 and "no pipeline called 'nonesuch'" in refused.json()["detail"]
    assert pipelines.chosen().name == "small_steps", "nothing written"
    assert client.put("/api/settings/pipeline", json={"name": "analysis"}).json() == {"name": "analysis"}, \
        "the Analysis pipeline is chosen like any other (2026-12-01)"
    assert client.put("/api/settings/pipeline", json={"name": "standard"}).json() == {"name": "standard"}
    assert "PIPELINE" not in settings_env.read_text(encoding="utf-8")
    monkeypatch.delenv("PIPELINE", raising=False)


def test_choosing_models_per_assistant_reaches_every_new_sitting(client, tmp_path):
    view = client.get("/api/settings/assistants").json()
    assert [a["agent"] for a in view["agents"]] == ["concierge", "orchestrator", "planner", "retriever", "author", "breaker", "student",
                                                   "variant_mode", "variant_writer", "variants", "form_filler", "maxima", "writer", "solver", "diagnostician", "docs_finder", "docs_reader",
                                                   "plan_router", "plan_listener", "plan_drafter", "plan_voice", "plan_reader",
                                           "ben_planner", "ben_author", "ben_reviewer", "ben_enricher", "description_keeper",
                                           "analysis_reviewer", "gaps_reader", "bank_organizer", "group_reviewer",
                                           "marking_judge", "teaching_reader", "document_reader", "set_editor", "examiner", "own_reader"]
    saved = client.put("/api/settings/assistants", json={
        "agents": {"planner": {"model": "claude-opus-4-8", "effort": "high"}}, "author_enabled": False, "cache_ttl": "5m"})
    assert saved.status_code == 200
    planner = next(a for a in saved.json()["agents"] if a["agent"] == "planner")
    assert (planner["model"], planner["effort"]) == ("claude-opus-4-8", "high")

    session = new_session(write_log_file=False)
    apply_assistants(session, client.app.state.desktop_settings)
    assert session.settings.get("planner").model == "claude-opus-4-8"
    assert session.settings.get("author").enabled is False
    # The newer form: an on/off per switchable assistant (session 3); a non-switchable one is refused.
    assert client.put("/api/settings/assistants", json={"enabled": {"breaker": False}}).status_code == 200
    breaker = next(a for a in client.get("/api/settings/assistants").json()["agents"] if a["agent"] == "breaker")
    assert (breaker["can_switch_off"], breaker["enabled"]) == (True, False)
    assert client.put("/api/settings/assistants", json={"enabled": {"planner": False}}).status_code == 422

    assert client.put("/api/settings/assistants", json={"agents": {"planner": {"model": "gpt-9"}}}).status_code == 422
    assert client.put("/api/settings/assistants", json={"agents": {"nobody": {"model": "claude-opus-4-8"}}}).status_code == 422
    reset = client.post("/api/settings/assistants/reset").json()
    assert next(a for a in reset["agents"] if a["agent"] == "planner")["model"] == reset["agents"][1]["recommended"]["model"]


def _a_batch_on_a_configured_bank(tmp_path, questions=()):
    """Request #10 of a bank called "Bank", run as a batch, in the desktop app's own batches folder."""
    from agents import batch as batches
    folder = tmp_path / "a-bank"
    folder.mkdir()
    (tmp_path / "data" / "question_banks.json").write_text(json.dumps([{"name": "Bank", "path": str(folder)}]),
                                                           encoding="utf-8")
    made = batches.Batch(id="b" * 12, bank_name="Bank", issue=10, title="Unit 8", created_at="2026-10-22T09:00:00",
                         questions=list(questions))
    batches.store().save(made)
    return "/api/banks/Bank/requests/10/batch"


def test_the_batch_page_sees_the_orchestrator_switched_off_in_settings(client, tmp_path):
    """Fix session 2026-10-22 (A3): the choice reached only new sittings, so the page still offered the orchestrator."""
    base = _a_batch_on_a_configured_bank(tmp_path)
    assert client.get(base).json()["orchestrator_on"] is True
    assert client.put("/api/settings/assistants", json={"enabled": {"orchestrator": False}}).status_code == 200
    assert client.get(base).json()["orchestrator_on"] is False
    talk = client.post(base + "/talk", json={})
    assert talk.status_code == 409 and "switched off" in talk.json()["detail"]


def test_start_on_the_batch_page_returns_before_any_draft_is_made(client, tmp_path, monkeypatch):
    """Fix session 2026-10-22 (A5): the first step (a draft on GitHub per question) ran inside the Start request."""
    from agents import batch as batches

    def no_github_in_the_request(*args):
        raise AssertionError("the Start request read GitHub")

    monkeypatch.setattr(batches, "_read_request", no_github_in_the_request)
    base = _a_batch_on_a_configured_bank(tmp_path, [batches.BatchQuestion(title="A", issue=11),
                                                    batches.BatchQuestion(title="B", issue=12)])
    started = client.post(base + "/start", json={"category": "eigen"})
    assert started.status_code == 200 and started.json()["state"] == "running"
    assert [(q["stage"], q["problem"]) for q in started.json()["questions"]] == [("queued", ""), ("queued", "")]
    assert batches.runner().woken == 1, "the scheduler's thread takes the first step"


def test_the_first_run_is_remembered(client):
    assert client.post("/api/settings/setup/done").json() == {"setup_done": True}
    assert client.get("/api/settings").json()["setup_done"] is True


def test_the_version_the_app_reports_is_the_installers():
    """2026-10-12: 0.1.1 fixed WinError 6; a bug report must say which build it came from."""
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "desktop", "package.json"),
              encoding="utf-8") as f:
        assert settings_module.APP_VERSION == json.load(f)["version"]


def test_the_settings_route_answers_from_the_check(client):
    """#57: a newer version is told, never installed (webapp/server/update_check.py, tests/test_update_check.py).
    conftest sets STACKER_RELEASES_URL to "": the route answers without asking anyone."""
    answer = client.get("/api/settings/update").json()
    assert answer["newest"] is None and answer["known"] is False and answer["version"]

def test_the_bug_report_never_holds_a_key(client, tmp_path):
    client.post("/api/settings/keys", json={"provider": "anthropic", "key": "good-key"})
    logs = tmp_path / "data" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "server.log").write_text("started\nsomething said good-key\n", encoding="utf-8")
    text = client.get("/api/settings/computer/report").json()["text"]
    assert f"STACKER {settings_module.APP_VERSION}" in text and "AI keys: anthropic" in text
    assert "good-key" not in text and "[key]" in text


def test_reports_are_automatic_by_default_and_each_choice_is_one_setting(client):
    from agents.reporting import MAIN_REPO
    assert client.get("/api/settings").json()["reporting"] == {
        "issues": "auto", "upstream": "draft", "fixes": "auto", "repo": MAIN_REPO, "default_repo": MAIN_REPO}
    saved = client.put("/api/settings/reporting", json={"issues": "ask", "upstream": "auto", "fixes": "off",
                                                         "repo": "IDEMSInternational/stack-authoring"})
    assert saved.json() == {"issues": "ask", "upstream": "auto", "fixes": "off", "repo": "IDEMSInternational/stack-authoring"}
    assert client.get("/api/settings").json()["reporting"]["issues"] == "ask"
    assert client.put("/api/settings/reporting", json={"issues": "always"}).status_code == 422
    assert client.put("/api/settings/reporting", json={"repo": "not a repo"}).status_code == 422
    # Back to the defaults: nothing left in settings.env.
    client.put("/api/settings/reporting", json={"issues": "auto", "upstream": "draft", "repo": ""})
    assert client.get("/api/settings").json()["reporting"]["repo"] == MAIN_REPO


# --- The pages' own code (docs/ui_restructure.md 8.10): read as text, there is no runner for the front end. ---

WEB_SRC = Path(__file__).resolve().parent.parent / "webapp" / "web" / "src"


def _code(path: str) -> str:
    """A front-end file without its comments."""
    text = (WEB_SRC / path).read_text(encoding="utf-8")
    return re.sub(r"^\s*//.*$", "", re.sub(r"/\*.*?\*/", "", text, flags=re.S), flags=re.M)


def test_settings_shows_its_sections_in_three_groups_basics_first():
    """
    Section 2.4 P19: a newcomer sees the four basics first. Each section names its group as the
    third element of SECTIONS, which stays one array in its old order (show_page reads its ids).
    """
    from agents.show_page_tool import SETTINGS_SECTIONS
    page = _code("pages/SettingsPage.tsx")
    block = page[page.index("const SECTIONS"):page.index("] as const")]
    sections = re.findall(r'\["([a-z]+)", "[^"]+", "([a-z]+)"\]', block)
    assert tuple(section for section, _ in sections) == SETTINGS_SECTIONS
    groups = {}
    for section, group in sections:
        groups.setdefault(group, []).append(section)
    assert groups["basics"] == ["keys", "banks", "github", "moodle"]
    assert groups["yours"] == ["display", "language", "internet"]
    assert set(groups) == {"basics", "yours", "experts"}
    order = page[page.index("const GROUPS"):page.index(";", page.index("const GROUPS"))]
    assert re.findall(r'"(basics|yours|experts)"', order) == ["basics", "yours", "experts"]
    # The menu's own order holds every section once; For experts reads as the design lists it
    # (design question 12, 2026-10-30), led by Assistants since it left the top bar (2026-11-11).
    menu = page[page.index("const MENU_ORDER"):page.index(";", page.index("const MENU_ORDER"))]
    menu_order = re.findall(r'"([a-z]+)"', menu.split("=", 1)[1])
    assert sorted(menu_order) == sorted(section for section, _ in sections)
    experts = [s for s in menu_order if s in groups["experts"]]
    assert experts == ["assistants", "stack", "reports", "defaults", "computer"]
    assert [s for s in menu_order if s in groups["basics"]] == ["keys", "banks", "github", "moodle"]


def test_settings_says_where_the_moodle_link_is_used_and_a_server_without_settings_has_a_way_out():
    page = _code("pages/SettingsPage.tsx")
    moodle = page[page.index("function Moodle("):page.index("function Display(")]
    assert "Where these links are used" in moodle and "Download for Moodle" in moodle and 'hrefFor("questions"' in moodle
    # The developer's server and the stand-in: "These settings live in the desktop app.", then a way on.
    out = page[page.index('"These settings live in the desktop app."'):page.index("else if (!view)")]
    assert '<Button kind="primary" to="/">Go to your questions</Button>' in out


def test_this_computer_no_longer_says_new_versions_are_installed_by_hand():
    """
    Tester D, 2026-12-04, on the installed 0.4.0: Settings › This computer still said "New versions
    are downloaded and installed by hand for now." under the version line, whose Update button
    (since 0.3.1) downloads and installs them. The version line alone says what to do.
    """
    page = _code("pages/SettingsPage.tsx")
    computer = page[page.index("function Computer("):]
    computer = computer[:computer.index("\n}\n")]
    assert "<VersionLine />" in computer
    assert "by hand" not in computer


def test_the_first_screen_needs_no_account_and_no_key():
    """
    Until 2026-12-29 every way past Setup's second step needed a GitHub account. Now each choice of its one screen
    ends in the app, and the first of them is the example bank.
    """
    start = json.loads((WEB_SRC / "next" / "setup.json").read_text(encoding="utf-8"))["start"]
    assert start["primary"] == "try_the_example"
    page = _code("pages/SetupPage.tsx")
    for verb in [start["primary"], *start["actions"]]:
        assert re.search(rf"\b{verb}: \(\) =>", page), f"{verb} does nothing"
        assert re.search(rf'\b{verb}: "', page), f"{verb} has no line under it"
    before_github = page[page.index("const acts"):page.index("open_a_bank: () =>")]
    assert "github" not in before_github.lower()
    # And nothing covers the page the person chose after it: "What do you want to do?" opened over the Questions list (2026-12-31).
    assert "FirstOpen" not in _code("shell/Overview.tsx") and "useEffect" not in _code("shell/Overview.tsx")


def test_setup_s_alpha_tag_sits_in_the_brand_row():
    """It was a child of the page's column, so it stretched across the whole page (2.4 P2)."""
    page = _code("pages/SetupPage.tsx")
    assert re.search(r'<div className="row-s setup-brand">.*?<AlphaTag />\s*</div>', page)


def test_setup_names_the_models_each_assistant_really_starts_on(client):
    """
    Setup's AI step named "Claude Sonnet 5" and "Claude Haiku 4.5" after the
    defaults had moved to 5.5 (found writing the documentation, 2026-11-04).
    Since 2026-12-03 the names come from the server, worked out from the set
    one key gives: the Planner, the AI author and the Guide on the main model,
    the Reference picker on the small one. No page types a model's name.
    """
    from agents import agent_settings, model_registry
    from webapp.server.settings import PROVIDERS

    for provider in client.get("/api/settings").json()["ai"]["providers"]:
        chosen = agent_settings.recommended_for_keys({PROVIDERS[provider["id"]]["env"]: "set"})
        for name in ("planner", "author", "concierge"):
            assert provider["main"] == model_registry.spec(chosen[name].model).display_name, (provider["id"], name)
        assert provider["small"] == model_registry.spec(chosen["retriever"].model).display_name, provider["id"]
    for page in ("settings/parts.tsx", "pages/SetupPage.tsx", "pages/SettingsPage.tsx"):
        assert "Sonnet" not in _code(page) and "Grok 4" not in _code(page), page


def test_every_ai_key_settings_holds_is_checked_by_a_request_only_a_working_key_passes():
    """
    OpenAI and OpenRouter joined Anthropic and xAI (2026-12-03). OpenRouter's list of models
    answers anyone, so its check asks for the key's own details instead; and each key is one
    some model needs, so the Assistants page can tell which models a saved key opens.
    """
    from agents import model_registry
    from webapp.server.settings import _KEY_CHECKS, PROVIDERS

    assert set(_KEY_CHECKS) == set(PROVIDERS) == {"anthropic", "xai", "openai", "openrouter"}
    assert _KEY_CHECKS["openrouter"][0] == "https://openrouter.ai/api/v1/key"
    needed = {model_registry.spec(m).api_key_env or "ANTHROPIC_API_KEY" for m in model_registry.selectable_ids()}
    for provider, spec in PROVIDERS.items():
        assert spec["env"] in needed, provider
    assert not PROVIDERS["openai"]["first_run"]   # until a real call with an OpenAI key has worked


def test_the_key_buttons_say_an_xai_key():
    """Settings › AI keys said "Add a xAI key" (tester, 2026-12-04): the article goes by the sound, "ex-A-I"."""
    pattern = re.search(r"export function aKey.*?/(\^.*?)/i\.test", _code("settings/parts.tsx"), re.S).group(1)
    for short, article in (("Anthropic", "an"), ("xAI", "an"), ("OpenAI", "an"), ("OpenRouter", "an"), ("GPT", "a")):
        assert ("an" if re.match(pattern, short, re.I) else "a") == article, short


# The keys some offered models need that Settings can't hold yet: DeepSeek's own API, the
# self-hosted Qwen's server, a model on the person's own computer. The Pipeline's boxes show
# those models as "coming later", never selectable (assistants.tsx, `unusable`).
COMING_LATER_KEYS = {"DEEPSEEK_API_KEY", "QWEN_API_KEY", "LOCAL_MODEL_API_KEY"}


def test_every_model_an_assistant_can_be_set_to_is_one_the_app_can_run(client, monkeypatch):
    """
    Michele, before 0.4.0: the models offered to an assistant must be what the app can run.
    Each one has a backend, a price and the efforts the registry gives it; its key is one
    Settings holds (and then it needs no address of the person's own), or it is "coming later".
    With each key alone, every assistant starts on a model that key opens, at an effort the
    model has. And an OpenRouter key opens the open models.
    """
    from agents import model_registry
    from agents.pricing import estimate_cost_usd
    from webapp.server.settings import PROVIDERS

    held = {spec["env"] for spec in PROVIDERS.values()}
    models = client.get("/api/settings/assistants").json()["models"]
    for m in models:
        spec = model_registry.spec(m["id"])
        assert m["efforts"] == list(spec.effort_levels), m["id"]
        estimate_cost_usd(m["id"], input_tokens=1000, output_tokens=100)   # raises on an unpriced model
        assert spec.provider in (model_registry.ANTHROPIC, model_registry.OPENAI_COMPATIBLE), m["id"]
        if m["key"] in held:
            assert spec.provider == model_registry.ANTHROPIC or spec.default_base_url, m["id"]
        else:
            assert m["key"] in COMING_LATER_KEYS, m["id"]

    opened = {}
    for provider, spec in PROVIDERS.items():
        for other in held:
            monkeypatch.delenv(other, raising=False)
        monkeypatch.setenv(spec["env"], "k")
        for row in client.get("/api/settings/assistants").json()["agents"]:
            model = next(m for m in models if m["id"] == row["model"])
            assert model["key"] == spec["env"], (provider, row["agent"], row["model"])
            assert not model["efforts"] or row["effort"] in model["efforts"], (provider, row["agent"], row["effort"])
        opened[provider] = {m["id"] for m in models if m["key"] == spec["env"]}
    # The open models, through OpenRouter (registry, "Open-weight models through OpenRouter").
    assert {"glm-5.3", "glm-5.3-flash", "qwen3.8-27b", "qwen3.5-27b", "deepseek-v4.1-flash",
            "gpt-oss-120b"} <= opened["openrouter"]


def test_the_one_time_code_is_read_in_both_of_ghs_wordings():
    """gh 2.102, the one the app carries, says it differently from older ones: the button showed no code (2026-12-01)."""
    from webapp.server.settings import _DEVICE_CODE

    for line in ("! First copy your one-time code: ABCD-1234", "! One-time code (447E-F748) copied to clipboard"):
        assert _DEVICE_CODE.search(line), line
    assert _DEVICE_CODE.search("! One-time code (447E-F748) copied to clipboard").group(1) == "447E-F748"


# --- The first run with no account (2026-12-29) ------------------------------------------------------------


def test_the_settings_dont_wait_for_github(client, gh, monkeypatch):
    """The first screen of all waited for `gh api user`: two seconds online, twenty offline."""
    answer = threading.Event()

    def slow():
        answer.wait(10)
        return "someone", None

    monkeypatch.setattr(gh, "login_name", slow)
    monkeypatch.setattr(settings_module, "GITHUB_PATIENCE_SECONDS", 0.05)
    client.app.state.desktop_settings.ask_github()
    started = time.monotonic()
    view = client.get("/api/settings").json()
    assert time.monotonic() - started < 5
    assert view["github"] == {"login": None, "problem": None, "asking": True}, "not known yet, which isn't 'not signed in'"
    answer.set()
    client.app.state.desktop_settings.github(wait=5)
    assert client.get("/api/settings").json()["github"] == {"login": "someone", "problem": None, "asking": False}


def test_a_bank_on_this_computer_needs_no_account(client, gh, tmp_path, monkeypatch):
    gh.logged_out = True
    monkeypatch.setattr(settings_module, "bank_folder", lambda: str(tmp_path / "banks"))
    made = client.post("/api/settings/banks/here", json={"name": " My  questions "})
    assert made.status_code == 201 and made.json()["name"] == "My questions"
    again = client.post("/api/settings/banks/here", json={"name": "My questions"}).json()
    assert again["name"] == "My questions 2", "a name in use is numbered, not refused: the person asked for a bank"
    banks = client.get("/api/settings").json()["banks"]
    assert [(b["name"], b["here"]) for b in banks] == [("My questions", True), ("My questions 2", True)]
    found = client.post("/api/settings/banks/inspect", json={"path": made.json()["path"]}).json()
    assert (found["state"], found["repo"], found["can_save"]) == ("found", "", True), "removed from the list, it can be added again"
    assert client.post("/api/settings/banks/here", json={"name": "a/b"}).status_code == 422
    assert client.post("/api/settings/banks/here", json={"name": "  "}).status_code == 422


def test_no_git_is_said_in_words(client, monkeypatch):
    def no_git(*_args, **_kwargs):
        raise FileNotFoundError("git")
    monkeypatch.setattr(settings_module.computer_banks, "make", no_git)
    said = client.post("/api/settings/banks/here", json={"name": "Mine"})
    assert said.status_code == 502 and "xcode-select --install" in said.json()["detail"]


def test_publish_says_when_the_name_is_in_use_and_refuses_a_bank_on_github(client, gh, tmp_path, monkeypatch):
    monkeypatch.setattr(settings_module, "bank_folder", lambda: str(tmp_path / "banks"))
    client.post("/api/settings/banks/here", json={"name": "Mine"})
    gh.run = lambda args, **_: subprocess.CompletedProcess(args, 1, "", "Name already exists on this account")
    job = client.post("/api/settings/banks/Mine/publish", json={"owner": "someone", "repo": "mine"}).json()["job"]
    assert _wait_job(client, job) == {"state": "done", "taken": True}
    folder = _git_repo(str(tmp_path / "online"), "https://github.com/school/algebra.git")
    client.post("/api/settings/banks", json={"path": folder, "name": "Online"})
    assert client.post("/api/settings/banks/Online/publish", json={"owner": "someone", "repo": "x"}).status_code == 409
    assert client.post("/api/settings/banks/Mine/publish", json={"owner": "some one", "repo": "x"}).status_code == 422


def test_one_model_for_every_assistant_reaches_the_conversations_open_now(client, monkeypatch):
    """The model chip in the top bar (Michele, 2026-12-30): kept as Settings keeps it, and used from the next answer."""
    from types import SimpleNamespace
    from agents import agent_settings
    from agents.agent_settings import AGENT_NAMES, LiveSettings
    open_now = SimpleNamespace(settings=LiveSettings(agent_settings.RECOMMENDED))
    monkeypatch.setattr(client.app.state.host, "open_sessions", lambda: [open_now])
    assert client.put("/api/settings/model", json={"model": "claude-haiku-5-5"}).status_code == 200
    kept = client.get("/api/settings/assistants").json()
    assert {open_now.settings.get(name).model for name in AGENT_NAMES} == {"claude-haiku-5-5"}
    assert "claude-haiku-5-5" in json.dumps(kept)
    assert client.put("/api/settings/model", json={"model": "no-such-model"}).status_code == 422
    # Back to the recommended ones, each assistant on its own (the dialog's first choice, 2026-12-31).
    back = client.put("/api/settings/model", json={"model": "recommended"}).json()
    assert all(row["model"] == row["recommended"]["model"] for row in back["agents"])
    for row in back["agents"]:
        assert open_now.settings.get(row["agent"]).model == row["model"]
    assert back["suggested"][0]["id"] == "recommended" and "typical" in back and "prices_checked" in back


def test_the_top_bar_s_spending_reads_only_what_is_new(client, tmp_path, monkeypatch):
    import datetime
    from agents import pipeline_usage_log as log
    today, journal = datetime.date.today().isoformat(), tmp_path / "usage.csv"
    monkeypatch.setattr(log, "JOURNAL_PATH", str(journal))
    assert client.get("/api/settings/spending").json() == {"today": 0, "month": 0}
    journal.write_text(f"timestamp,cost_usd\n2020-01-01T10:00:00,5\n{today}T10:00:00,0.25\n", encoding="utf-8")
    assert client.get("/api/settings/spending").json()["today"] == 0.25
    with open(journal, "a", encoding="utf-8") as f:
        f.write(f"{today}T10:01:00,0.5\n{today}T10:02:00,9")          # the last line is still being written
    assert client.get("/api/settings/spending").json() == {"today": 0.75, "month": 0.75}


def test_the_list_of_models_shows_whose_key_the_price_and_the_earlier_ones_apart(client):
    """Michele, 2026-12-30: many makers to choose from, and still a list one can read."""
    from agents import agent_settings
    from webapp.server import model_list
    models = {m["id"]: m for m in client.get("/api/settings/assistants").json()["models"]}
    assert models["claude-fable-5-2"]["group"] == "Anthropic" and models["claude-fable-5-2"]["price"] == [8.0, 40.0]
    assert models["gpt-6.3-astra"]["group"] == "OpenAI" and models["grok-4.7"]["group"] == "xAI"
    assert models["gemini-helium"]["group"].startswith("OpenRouter")
    assert models["claude-opus-4-8"]["group"] == model_list.EARLIER
    for keys in (agent_settings.RECOMMENDED, agent_settings.XAI_ONLY, agent_settings.OPENAI_ONLY, agent_settings.OPENROUTER_ONLY):
        for setting in keys.values():
            assert models[setting.model]["group"] != model_list.EARLIER, f"{setting.model} is recommended, and shown as an earlier one"
