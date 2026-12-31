"""agents/local_stack.py: STACK put on the person's computer by the app. agents/stack_turn.py: waiting one's turn at a full server."""
import hashlib
import os
import subprocess
import tarfile
from types import SimpleNamespace

import pytest
import requests

from agents import local_stack, stack_turn
from agents.stack_api_client import StackApiClient


@pytest.fixture
def windows(monkeypatch, tmp_path):
    """A Windows with WSL on and no Linux of ours; every command asked of it is written down, none is run."""
    said, has = [], []

    def wsl(*args, timeout=60):
        said.append(args)
        if args[0] == "--import":
            has.append(args[1])
        if args[0] == "--unregister":
            has.remove(args[1])
        return SimpleNamespace(returncode=0, stdout="\n".join(["Ubuntu", *has]), stderr="")
    monkeypatch.setattr(local_stack.sys, "platform", "win32")
    monkeypatch.setattr(local_stack, "_wsl", wsl)
    monkeypatch.setattr(local_stack, "_there", None)
    monkeypatch.setattr(local_stack, "_process", None)
    monkeypatch.setattr(local_stack, "answers", lambda: True)
    monkeypatch.delenv(local_stack.FILE_ENV, raising=False)
    return said


def test_not_offered_until_there_is_a_file_to_take(windows, monkeypatch):
    monkeypatch.setitem(local_stack.PUBLISHED["win32"], "url", "")
    assert local_stack.view()["offered"] is False
    with pytest.raises(local_stack.LocalStackError):
        local_stack.install("home")
    assert not [args for args in windows if args[0] == "--import"]


def test_put_there_once_and_taken_away_touching_no_other_linux(windows, monkeypatch, tmp_path):
    monkeypatch.setenv(local_stack.FILE_ENV, str(tmp_path / "stack.tar.gz"))
    local_stack.install(str(tmp_path))
    local_stack.install(str(tmp_path))
    assert [args[1] for args in windows if args[0] == "--import"] == [local_stack.NAME] and local_stack.view()["installed"]
    local_stack.remove()
    assert {args[1] for args in windows if args[0] in ("--unregister", "--terminate")} == {local_stack.NAME}
    assert not local_stack.view()["installed"]


def test_a_file_that_isnt_the_one_published_is_never_used(windows, monkeypatch, tmp_path):
    class Reply:
        headers = {"Content-Length": "4"}
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def raise_for_status(self): pass
        def iter_content(self, size): return [b"evil"]
    monkeypatch.setitem(local_stack.PUBLISHED["win32"], "url", "https://example.org/stack.tar.gz")
    monkeypatch.setitem(local_stack.PUBLISHED["win32"], "sha256", hashlib.sha256(b"good").hexdigest())
    monkeypatch.setattr(requests, "get", lambda *a, **k: Reply())
    with pytest.raises(local_stack.LocalStackError, match="isn't the one"):
        local_stack.install(str(tmp_path))
    assert not [args for args in windows if args[0] == "--import"]


def test_a_windows_with_its_linux_off_says_to_restart(windows, monkeypatch, tmp_path):
    monkeypatch.setenv(local_stack.FILE_ENV, str(tmp_path / "stack.tar.gz"))
    monkeypatch.setattr(local_stack, "windows_ready", lambda: False)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: None)
    with pytest.raises(local_stack.LocalStackError, match="restart"):
        local_stack.install(str(tmp_path))


@pytest.fixture
def mac(monkeypatch, tmp_path):
    """A Mac with Apple's chip, its shared folder in tmp_path; the program it would start is a stand-in."""
    started = []

    class Program:
        def __init__(self, command, **how): started.append(command); self.over = None
        def poll(self): return self.over
        def terminate(self): self.over = 0
        def wait(self, seconds): return 0
    monkeypatch.setattr(local_stack.sys, "platform", "darwin")
    monkeypatch.setattr(local_stack.platform, "mac_ver", lambda: ("15.2", ("", "", ""), "arm64"))
    monkeypatch.setattr(local_stack, "_apple_chip", lambda: True)
    monkeypatch.setattr(local_stack, "HOME", str(tmp_path / "Shared" / "stack"))
    monkeypatch.setattr(local_stack, "_there", None)
    monkeypatch.setattr(local_stack, "_process", None)
    monkeypatch.setattr(local_stack, "answers", lambda: bool(started))
    monkeypatch.setattr(local_stack.subprocess, "Popen", Program)
    monkeypatch.setattr(local_stack, "_wsl", lambda *a, **k: pytest.fail("a Mac was asked for Windows' Linux"))
    (tmp_path / "made" / "stack" / "bin").mkdir(parents=True)
    (tmp_path / "made" / "stack" / "bin" / "stack-start").write_text("#!/bin/sh\n")
    with tarfile.open(tmp_path / "stack-mac.tar.gz", "w:gz") as packed:
        packed.add(tmp_path / "made" / "stack", "stack")
    monkeypatch.setenv(local_stack.FILE_ENV, str(tmp_path / "stack-mac.tar.gz"))
    return started


def test_on_a_mac_it_is_a_folder_put_there_started_and_taken_away(mac, tmp_path):
    local_stack.install(str(tmp_path / "data"))
    assert mac == [[os.path.join(local_stack.HOME, "bin", "stack-start")]] and local_stack.view()["installed"]
    assert os.listdir(tmp_path / "Shared") == ["stack"]   # nothing half unpacked left beside it
    local_stack.remove()
    assert not os.path.exists(local_stack.HOME) and not local_stack.view()["installed"]


def test_a_mac_it_cant_run_on_isnt_offered_it(mac, monkeypatch):
    assert local_stack.view()["offered"]
    monkeypatch.setattr(local_stack.platform, "mac_ver", lambda: ("12.7", ("", "", ""), "arm64"))
    assert not local_stack.view()["offered"]
    monkeypatch.setattr(local_stack.platform, "mac_ver", lambda: ("15.2", ("", "", ""), "x86_64"))
    monkeypatch.setattr(local_stack, "_apple_chip", lambda: False)
    assert not local_stack.view()["offered"]


def test_a_broken_file_leaves_the_mac_as_it_was(mac, tmp_path):
    (tmp_path / "stack-mac.tar.gz").write_bytes(b"not an archive")
    with pytest.raises(local_stack.LocalStackError, match="couldn't be written"):
        local_stack.install(str(tmp_path / "data"))
    assert os.listdir(tmp_path / "Shared") == [] and not mac


def test_the_mac_folder_is_the_one_it_is_built_for():
    with open(os.path.join(os.path.dirname(__file__), "..", "stack-local", "mac", "build.sh"), encoding="utf-8") as f:
        build = f.read()
    assert f"root={local_stack.HOME} " in build and f"MACOSX_DEPLOYMENT_TARGET={local_stack.OLDEST_MACOS}.0" in build
    # What STACK asks at every question which language it is in: a PHP without it answered none (2026-12-31).
    assert ",intl," in build.split('extensions: "')[1].split('"')[0]


# --- a full server -----------------------------------------------------------------------------------------------

def _server(monkeypatch, *answers):
    left = list(answers)

    def post(url, **request):
        status = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(status, Exception):
            raise status
        return SimpleNamespace(status_code=status, headers={"Retry-After": "0.01"}, json=lambda: {"ok": True} if status == 200 else {"message": "Rate exceeded."})
    monkeypatch.setattr(requests, "post", post)
    return left


def test_a_full_server_is_waited_for(monkeypatch):
    _server(monkeypatch, 429, 503, 200)
    assert StackApiClient(base_url="https://one.example.org")._post("render", {}) == ({"ok": True}, None)
    assert stack_turn.waiting() == 0


def test_full_for_too_long_is_a_server_not_answering_never_a_fault_of_the_question(monkeypatch):
    monkeypatch.setattr(stack_turn, "PATIENCE", 0)
    monkeypatch.setattr(stack_turn.post, "__defaults__", (0,))
    _server(monkeypatch, 429)
    _, error = StackApiClient(base_url="https://one.example.org")._post("render", {})
    assert error.startswith("Could not reach") and "too many people" in error


def test_the_one_on_this_computer_is_woken_and_another_server_isnt(monkeypatch):
    woken = []
    monkeypatch.setattr(local_stack, "again", lambda: woken.append(1) or True)
    _server(monkeypatch, requests.exceptions.ConnectionError("off"), 200)
    assert stack_turn.post(f"{local_stack.ADDRESS}/render").status_code == 200 and woken
    _server(monkeypatch, requests.exceptions.ConnectionError("off"), 200)
    with pytest.raises(requests.exceptions.ConnectionError):
        stack_turn.post("https://one.example.org/render")


def test_from_the_repo_it_is_one_command(monkeypatch, capsys):
    """Analyze from Claude Code, on a computer with no Docker (Michele, 2026-12-31)."""
    did = []
    monkeypatch.setattr(local_stack, "install", lambda home, say: [say("Downloading STACK: 1 of 42 MB", 0.1), say("Downloading STACK: 2 of 42 MB", 0.2), did.append(home)])
    monkeypatch.setattr(local_stack, "stop", lambda: did.append("stopped"))
    monkeypatch.setattr(local_stack.sys, "argv", ["local_stack"])
    assert local_stack.main() == 0 and did[-1] == "stopped"
    said = capsys.readouterr().out
    assert said.count("Downloading") == 1 and f"STACK_API_URL={local_stack.ADDRESS}" in said

    def refused(*_):
        raise local_stack.LocalStackError("Not here yet.")
    monkeypatch.setattr(local_stack, "install", refused)
    assert local_stack.main() == 1 and "Not here yet." in capsys.readouterr().out
