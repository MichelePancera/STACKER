"""
Installs the import-safe pre-commit hook into a question bank's local clone.

WHAT THE HOOK DOES: before any commit in a bank clone, it runs
bank_tools/check_import_safe.py over every staged .xml and refuses the
commit if one is a COMPACT STACK question (one that leaves out elements at
STACK's stock defaults). Moodle's importer fills those gaps with its own
defaults (STACK 4.11.1 turns a missing <falsescore> into 1, so wrong answers
score full marks); it happened twice on 2026-08-26, and since then the bank
holds import-safe XML only (see CLAUDE.md). The hook is the third of three
guards, and the only one that covers a question someone edits by HAND and
commits outside the pipeline.

WHY THIS FILE EXISTS (2026-09-25): git never shares hooks through a clone,
and the checker used to live only in a folder on Michele's machine
(question-banks/_tools/), outside any repo. So a colleague who cloned both
this project and a bank got neither the checker nor the hook: a colleague's
Claude noticed the hook was missing when adding the MOOC bank. The
checker now lives in this repo (bank_tools/), and this module writes the
hook for whoever runs the pipeline, pointing at THEIR copy of the checker.

WHEN IT RUNS:
  - automatically, from agents/question_bank.py's _ensure_worktree(), the
    first step of every editing session, so any bank the pipeline touches
    gets the hook without anyone remembering to install it (same spirit as
    core.longpaths, set in the same place);
  - by hand, for every bank in question_banks.json:
        python -m agents.bank_hooks
    which is how a newly added bank gets it before its first session.

NEVER TOUCHES A CLONE WITH core.hooksPath SET: that setting means someone
chose where this clone's hooks live, often a folder VERSIONED in the bank
repo itself and shared with every collaborator. Writing there would edit a
tracked file in someone's repo. Found on the first real run (2026-09-25):
the Ghana bank keeps its own hook in tools/hooks/, and the installer
overwrote it in the working tree (restored with git checkout, nothing
committed). Such a clone is reported, never written to.

NEVER OVERWRITES SOMEONE ELSE'S HOOK: a pre-commit hook that isn't ours
(no HOOK_MARKER, and not the older hand-installed version of this same hook,
recognised by LEGACY_HOOK_MARKER) is left untouched and reported, rather
than silently replaced. Our own hook is rewritten whenever its text differs,
so it follows this checkout if the project folder or Python moves.

IN THE DESKTOP APP (packaged with PyInstaller, docs/desktop_plan.md step
4): there is no Python and no checker script on the person's computer, and
sys.executable is the app's own server program. So a hook installed from
the app runs that program with `check-import-safe` (packaging/entry.py),
which runs the same checker bundled inside it. Without this, every commit
in a bank would have started a second server instead of checking the XML
(found 2026-10-08, before the first build).

Options considered: a versioned hook directory in each bank repo with
core.hooksPath (still needs a per-clone setup step AND the checker next to
it, so every bank would carry its own copy of the checker); the
`pre-commit` framework (a new dependency for one check). Installing from
the pipeline needs neither.
"""

import os
import stat
import subprocess
import sys
from agents.app_name import APP_NAME

# First line of every hook this module writes; how a later run recognises the hook as its own.
HOOK_MARKER = "# stack-agents-michele: import-safe guard (installed by agents/bank_hooks.py)"
# First comment line of the hand-installed hook from 2026-08-26 that ran ../_tools/check_import_safe.py.
# Recognised so those clones are upgraded to the in-repo checker instead of being reported as "someone else's hook".
LEGACY_HOOK_MARKER = "# Refuse to commit a compact (non import-safe) STACK question XML."

# Result codes of install_hook(), for the caller's logs and messages.
INSTALLED = "installed"
UPDATED = "updated"
ALREADY_CURRENT = "already current"
SKIPPED_FOREIGN = "skipped: a different pre-commit hook is already there"
SKIPPED_HOOKS_PATH = "skipped: this clone sets core.hooksPath, so its hooks are managed elsewhere (maybe versioned in the repo)"


def checker_path() -> str:
    """Absolute path of this checkout's bank_tools/check_import_safe.py, the script the hook runs."""
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(project_root, "bank_tools", "check_import_safe.py")


def _sh_path(path: str) -> str:
    """A path the hook's shell can use: forward slashes (Git for Windows' sh reads C:/Users/... fine; backslashes it would eat)."""
    return path.replace("\\", "/")


def _running_in_the_desktop_app() -> bool:
    """True inside the packaged desktop app (PyInstaller sets sys.frozen), where sys.executable is the app's server, not a Python."""
    return bool(getattr(sys, "frozen", False))


def _app_hook_text() -> str:
    """The hook the desktop app installs: its own server program, given `check-import-safe`, runs the bundled checker."""
    app = _sh_path(sys.executable)
    return f"""#!/bin/sh
{HOOK_MARKER}
# Refuses to commit a COMPACT STACK question XML: Moodle's importer fills the missing elements with its
# own defaults (STACK 4.11.1 turns a missing <falsescore> into 1, so wrong answers score full marks).
# Installed by the {APP_NAME} desktop app. Fix a flagged file by opening it in the app and saving it:
# the app writes import-safe XML. This file is rewritten automatically; edit agents/bank_hooks.py instead.
app="{app}"
if [ ! -f "$app" ]; then
  echo "pre-commit: $app not found ({APP_NAME} moved or uninstalled?) - cannot check import safety; refusing to commit." >&2
  echo "pre-commit: open a bank in {APP_NAME} again to reinstall this check, or delete this hook file." >&2
  exit 1
fi
# One checker call over every staged .xml (NUL-separated, so paths with spaces survive); no .xml -> nothing runs.
if ! git diff --cached --name-only --diff-filter=ACM -z | grep -z '\\.xml$' | xargs -0 -r "$app" check-import-safe; then
  echo "pre-commit: compact STACK XML staged - expand it first (see above)." >&2
  exit 1
fi
exit 0
"""


def hook_text() -> str:
    """
    The hook script itself. The checker and the Python that runs it are
    written in as absolute paths: the hook runs inside the bank clone, which
    has no idea where this project lives. If that Python is later gone (a
    deleted virtualenv), it falls back to whatever `python` is on PATH, as the
    checker only needs the standard library.
    """
    if _running_in_the_desktop_app():
        return _app_hook_text()
    checker = _sh_path(checker_path())
    python = _sh_path(sys.executable)
    return f"""#!/bin/sh
{HOOK_MARKER}
# Refuses to commit a COMPACT STACK question XML: Moodle's importer fills the missing elements with its
# own defaults (STACK 4.11.1 turns a missing <falsescore> into 1, so wrong answers score full marks).
# Rule since 2026-08-26: the bank holds import-safe XML only. See CLAUDE.md in stack-agents-michele.
# Fix a flagged file with:  python "{_sh_path(os.path.join(os.path.dirname(checker_path()), "expand_for_moodle.py"))}" "path/to/file.xml"
# This file is rewritten automatically by the pipeline; edit agents/bank_hooks.py instead.
checker="{checker}"
python="{python}"
if [ ! -f "$python" ]; then python=python; fi
if [ ! -f "$checker" ]; then
  echo "pre-commit: $checker not found (stack-agents-michele moved?) - cannot check import safety; refusing to commit." >&2
  echo "pre-commit: reinstall with:  python -m agents.bank_hooks  (from the stack-agents-michele folder)" >&2
  exit 1
fi
# One checker call over every staged .xml (NUL-separated, so paths with spaces survive); no .xml -> nothing runs.
if ! git diff --cached --name-only --diff-filter=ACM -z | grep -z '\\.xml$' | xargs -0 -r "$python" "$checker"; then
  echo "pre-commit: compact STACK XML staged - expand it first (see above)." >&2
  exit 1
fi
exit 0
"""


def _has_custom_hooks_path(bank_root: str) -> bool:
    """True if the clone sets core.hooksPath (git config exits 1 when the key is unset)."""
    out = subprocess.run(
        ["git", "config", "--get", "core.hooksPath"],
        cwd=bank_root, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
    )
    return out.returncode == 0 and bool(out.stdout.strip())


def _hooks_dir(bank_root: str) -> str:
    """
    Where git looks for this clone's hooks. Asked of git rather than assumed
    to be .git/hooks: from a worktree it still answers the MAIN clone's hooks
    folder, which is the one every worktree of that clone uses.
    """
    out = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-path", "hooks"],
        cwd=bank_root, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return os.path.normpath(out.stdout.strip())


def install_hook(bank_root: str) -> str:
    """
    Make sure `bank_root`'s clone has the current import-safe pre-commit hook.
    Returns one of INSTALLED / UPDATED / ALREADY_CURRENT / SKIPPED_FOREIGN /
    SKIPPED_HOOKS_PATH. Idempotent and cheap (two git calls plus reading one
    small file), so callers can run it every time they touch a bank.
    """
    if _has_custom_hooks_path(bank_root):
        return SKIPPED_HOOKS_PATH
    hooks_dir = _hooks_dir(bank_root)
    hook_path = os.path.join(hooks_dir, "pre-commit")
    wanted = hook_text()

    outcome = INSTALLED
    if os.path.exists(hook_path):
        with open(hook_path, "r", encoding="utf-8", errors="replace") as f:
            current = f.read()
        if current == wanted:
            return ALREADY_CURRENT
        if HOOK_MARKER not in current and LEGACY_HOOK_MARKER not in current:
            return SKIPPED_FOREIGN
        outcome = UPDATED

    os.makedirs(hooks_dir, exist_ok=True)
    # newline="\n": sh on Git for Windows chokes on a CRLF shebang line.
    with open(hook_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(wanted)
    # Executable bit: needed on Linux/macOS (git silently skips a non-executable hook); harmless on Windows.
    mode = os.stat(hook_path).st_mode
    os.chmod(hook_path, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return outcome


def main() -> int:
    """`python -m agents.bank_hooks`: install or refresh the hook in every bank listed in question_banks.json."""
    from agents.question_banks import list_known_banks

    problems = 0
    for bank in list_known_banks():
        if not os.path.isdir(bank.path):
            print(f"{bank.name}: clone not found at {bank.path} - skipped")
            problems += 1
            continue
        try:
            outcome = install_hook(bank.path)
        except subprocess.CalledProcessError as e:
            print(f"{bank.name}: not a git clone? ({(e.stderr or '').strip()}) - skipped")
            problems += 1
            continue
        print(f"{bank.name}: {outcome}")
        if outcome in (SKIPPED_FOREIGN, SKIPPED_HOOKS_PATH):
            problems += 1
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
