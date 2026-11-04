"""
Claude Code hook: stop an accidental full test-suite run.

WHY THIS EXISTS (cleanup review, item B3, 2026-10-01):
CLAUDE.md says to run only the tests a change affects, and the full suite
(~3 min) only on purpose: when shared infrastructure changed, before a
push, or when it hasn't run in several commits. A rule written in prose
kept losing to habit, so this makes it mechanical. It runs before every
shell command a Claude Code session in this repo runs (.claude/settings.json
wires it in as a PreToolUse hook) and refuses a whole-suite pytest run,
pointing to tools/affected_tests.py instead.

WHAT COUNTS AS THE WHOLE SUITE:
pytest with no test file named (`pytest`, `python -m pytest tests/ -q`).
Not blocked: a run naming test files or test ids, a run narrowed with -m or
-k (`pytest -m "not slow"` is the quick check, ~10 s), --lf, collection
only, help/version, and anything that isn't pytest.

ON PURPOSE IS ONE WORD AWAY:
Put FULL_SUITE=1 in the command: `FULL_SUITE=1 python -m pytest` in bash,
`$env:FULL_SUITE=1; python -m pytest` in PowerShell.

FAILING OPEN:
The answer goes out as JSON on stdout and the exit code is always 0.
Claude Code treats exit code 2 as "block", and Python itself exits with 2
when it can't find a script, so an exit-code-based guard that went missing
would block every shell command. If anything here goes wrong, the command
is allowed.
"""

import json
import os
import re
import shlex
import sys

# A run someone asked for on purpose.
_FULL_SUITE_FLAG = re.compile(r"FULL_SUITE\s*=\s*['\"]?1")

# Where one command ends and the next begins: && || ; | & and new lines.
_SEPARATORS = re.compile(r"\|\||&&|[;&|\n]")

# Options that narrow a run to part of the suite, or don't run tests at all.
_NARROWING_OPTIONS = {
    "-m", "-k", "--lf", "--last-failed", "--co", "--collect-only",
    "-h", "--help", "--version", "--markers", "--fixtures",
}

# Options whose next word is their value, not a test path
# (`--ignore tests/test_x.py` still runs everything else).
_OPTIONS_WITH_VALUE = {
    "--ignore", "--ignore-glob", "--deselect", "-c", "--rootdir", "--basetemp",
    "-o", "-p", "--junitxml", "--confcutdir", "-n", "--tb", "--maxfail",
    "--durations", "-W", "-r",
}

# Targets that mean the whole suite.
_WHOLE_SUITE_TARGETS = {"", ".", "tests"}

REASON = (
    "Blocked: this runs the whole test suite (~3 min). Run only the tests your "
    "change affects: `python tools/affected_tests.py --run`. If the full suite "
    "is really needed (tests/conftest.py, agents/backend*.py, "
    "agents/question_bank.py or agents/question_model.py changed, before a push, "
    "or it hasn't run in several commits), say so explicitly: "
    "`FULL_SUITE=1 python -m pytest -n auto -q` (bash) or "
    "`$env:FULL_SUITE=1; python -m pytest -n auto -q` (PowerShell), in the "
    "background (-n auto runs it in parallel, ~75 s). See CLAUDE.md, "
    "'Keeping the test suite honest'."
)


def _words(segment: str) -> list:
    try:
        return shlex.split(segment)
    except ValueError:  # an unbalanced quote: fall back to plain splitting
        return segment.split()


def _pytest_arguments(words: list):
    """The arguments after pytest if these words run pytest, else None."""
    # Leading environment settings (`X=1 pytest`) and PowerShell's call operator.
    while words and ("=" in words[0] and not words[0].startswith("-") or words[0] == "&"):
        words = words[1:]
    if not words:
        return None
    program = os.path.basename(words[0]).lower()
    if program.endswith(".exe"):
        program = program[: -len(".exe")]
    if program in ("pytest", "py.test"):
        return words[1:]
    if (program.startswith("python") or program == "py") and words[1:3] == ["-m", "pytest"]:
        return words[3:]
    return None


def _looks_like_test_path(word: str) -> bool:
    return "/" in word or "::" in word or word.endswith(".py") or word in _WHOLE_SUITE_TARGETS


def _is_whole_suite(arguments: list) -> bool:
    targets, skip_next = [], False
    for word in arguments:
        if skip_next:
            skip_next = False
            continue
        option = word.split("=", 1)[0]
        if option in _NARROWING_OPTIONS:
            return False
        if word in _OPTIONS_WITH_VALUE:
            skip_next = True
            continue
        if not word.startswith("-") and _looks_like_test_path(word):
            targets.append(word)
    if not targets:
        return True
    for target in targets:
        normal = target.rstrip("/")
        if normal.startswith("./"):
            normal = normal[2:]
        if normal in _WHOLE_SUITE_TARGETS or normal.endswith("/tests"):
            return True
    return False


def blocks(command: str) -> bool:
    """True if `command` would run the whole test suite without saying it means to."""
    if _FULL_SUITE_FLAG.search(command):
        return False
    # Join lines continued with \ (bash) or ` (PowerShell), so one command
    # split over lines isn't read as two. Then turn Windows path separators
    # into / : shlex would treat each \ as an escape and drop it.
    command = re.sub(r"[\\`]\r?\n", " ", command).replace("\\", "/")
    for segment in _SEPARATORS.split(command):
        arguments = _pytest_arguments(_words(segment.strip()))
        if arguments is not None and _is_whole_suite(arguments):
            return True
    return False


def main() -> int:
    try:
        payload = json.load(sys.stdin)
        command = (payload.get("tool_input") or {}).get("command") or ""
        if blocks(command):
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": REASON,
            }}))
    except Exception:
        pass  # failing open, on purpose: see FAILING OPEN above
    return 0


if __name__ == "__main__":
    sys.exit(main())
