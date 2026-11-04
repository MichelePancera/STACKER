"""
Tests for tools/full_suite_guard.py, the Claude Code hook that stops an
accidental full test-suite run (cleanup review B3, 2026-10-01).

Two ways it can go wrong, both checked here: letting a whole-suite run
through (the habit it exists to break), and blocking a scoped run or a
command that isn't a test run at all (which would teach everyone to
switch it off).
"""

import io
import json

import pytest

from tools import full_suite_guard
from tools.full_suite_guard import blocks


@pytest.mark.parametrize("command", [
    "pytest",
    "python -m pytest",
    "python -m pytest tests/ -q",
    "python -m pytest -q tests",
    "py -m pytest -x",
    "python3 -m pytest ./tests/",
    "C:/Python313/python.exe -m pytest",
    "cd /c/Users/ACER/stack-agents-michele && python -m pytest -q",
    "python -m pytest tests/test_author.py tests/",
    "python -m pytest --ignore tests/test_question_bank.py",
    "python -m pytest C:\\Users\\ACER\\stack-agents-michele\\tests",
    "true || python -m pytest",
    "& python -m pytest -q",
])
def test_a_whole_suite_run_is_blocked(command):
    assert blocks(command)


@pytest.mark.parametrize("command", [
    "python tools/affected_tests.py --run",
    "python -m pytest tests/test_author.py -q",
    "python -m pytest tests/test_author.py::test_one",
    "pytest -m \"not slow\"",
    "python -m pytest -k planner -q",
    "python -m pytest --lf",
    "python -m pytest --collect-only -q",
    "python -m pytest --version",
    "python -m pytest tests\\test_author.py",
    "python -m pytest \\\n    tests/test_author.py",
    "FULL_SUITE=1 python -m pytest -q",
    "$env:FULL_SUITE=1; python -m pytest -q",
    "git status && echo pytest",
    "grep -rn pytest tests",
    "pip install pytest-xdist",
])
def test_a_scoped_or_deliberate_run_is_allowed(command):
    assert not blocks(command)


def _run_hook(monkeypatch, capsys, stdin_text):
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin_text))
    exit_code = full_suite_guard.main()
    return exit_code, capsys.readouterr().out


def test_the_hook_denies_with_a_reason_and_still_exits_0(monkeypatch, capsys):
    payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "python -m pytest"}})
    exit_code, out = _run_hook(monkeypatch, capsys, payload)
    decision = json.loads(out)["hookSpecificOutput"]
    assert exit_code == 0
    assert decision["permissionDecision"] == "deny"
    assert "tools/affected_tests.py" in decision["permissionDecisionReason"]


def test_the_hook_says_nothing_about_an_ordinary_command(monkeypatch, capsys):
    payload = json.dumps({"tool_name": "PowerShell", "tool_input": {"command": "git status"}})
    assert _run_hook(monkeypatch, capsys, payload) == (0, "")


def test_the_hook_fails_open_on_input_it_cannot_read(monkeypatch, capsys):
    # Exit code 2 would mean "block": a broken guard must never stop work.
    assert _run_hook(monkeypatch, capsys, "not json") == (0, "")
