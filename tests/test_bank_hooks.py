"""
agents/bank_hooks.py and bank_tools/check_import_safe.py — the import-safe
pre-commit hook a bank clone needs, and the checker it runs.

Why these exist (2026-09-25): git never shares hooks through a clone, and
the checker used to live only in a folder on Michele's machine, outside any
repo. The colleague's clone of the MOOC bank had no hook, and couldn't get
one without the checker. The checker is now versioned in
bank_tools/, and the pipeline installs the hook itself. These tests hold
both halves to that: the hook gets installed, it really refuses a compact
commit, and it never clobbers a hook it didn't write.
"""
import os
import re
import subprocess
import sys

import pytest

from agents import bank_hooks
from agents.bank_hooks import (
    ALREADY_CURRENT,
    INSTALLED,
    LEGACY_HOOK_MARKER,
    SKIPPED_FOREIGN,
    SKIPPED_HOOKS_PATH,
    UPDATED,
    install_hook,
)
from agents.moodle_import_defaults import make_import_safe
from agents.question_bank import start_editing_session
from tests.conftest import _git
from tests.test_moodle_import_defaults import COMPACT

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bank_tools"))
from check_import_safe import problems  # noqa: E402  (bank_tools/ is a folder of scripts, not a package)


def _hook_path(bank):
    return os.path.join(bank, ".git", "hooks", "pre-commit")


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _stage_question(bank, name, content):
    path = os.path.join(bank, "questions", name, f"{name}.xml")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)
    _git(["add", "."], cwd=bank)


def _commit(bank):
    """A plain `git commit`, the way a person hand-editing the bank would make one; hooks run."""
    return subprocess.run(
        ["git", "commit", "-m", "hand edit"], cwd=bank, capture_output=True, text=True, encoding="utf-8",
    )


# --- the checker ---------------------------------------------------------

def test_checker_flags_a_compact_question():
    assert problems(COMPACT)


def test_checker_accepts_what_the_pipeline_writes():
    """The hand checker and the pipeline's make_import_safe() are two separate implementations of one rule;
    if they drift, the hook would refuse the pipeline's own commits. Pin them together."""
    assert problems(make_import_safe(COMPACT)) == []


# --- installing the hook -------------------------------------------------

def test_checker_reads_a_value_wrapped_in_cdata():
    """STACK's Free-text sample has <syntaxhint><![CDATA[...]]></syntaxhint>: present, not missing (2026-11-26)."""
    safe = make_import_safe(COMPACT)
    wrapped = re.sub(r"<syntaxhint>[^<]*</syntaxhint>", '<syntaxhint><![CDATA["Try a new proof"]]></syntaxhint>', safe)
    assert "CDATA" in wrapped
    assert problems(wrapped) == []


def test_installs_into_a_clone_without_a_hook(bank):
    assert install_hook(bank) == INSTALLED
    text = _read(_hook_path(bank))
    assert text.startswith("#!/bin/sh\n" + bank_hooks.HOOK_MARKER)
    # Points at THIS checkout's checker, not the old machine-local ../_tools copy.
    assert bank_hooks.checker_path().replace("\\", "/") in text
    assert "../_tools" not in text


def test_installing_twice_changes_nothing(bank):
    install_hook(bank)
    assert install_hook(bank) == ALREADY_CURRENT


def test_upgrades_the_old_hand_installed_hook(bank):
    """Michele's own bank clones carry the 2026-08-26 hook that ran ../_tools/check_import_safe.py; it is ours, so it gets replaced."""
    os.makedirs(os.path.dirname(_hook_path(bank)), exist_ok=True)
    with open(_hook_path(bank), "w", encoding="utf-8") as f:
        f.write("#!/bin/sh\n" + LEGACY_HOOK_MARKER + "\ntool=../_tools/check_import_safe.py\n")
    assert install_hook(bank) == UPDATED
    assert bank_hooks.HOOK_MARKER in _read(_hook_path(bank))


def test_never_overwrites_someone_elses_hook(bank):
    foreign = "#!/bin/sh\necho 'a colleague's own hook'\n"
    os.makedirs(os.path.dirname(_hook_path(bank)), exist_ok=True)
    with open(_hook_path(bank), "w", encoding="utf-8") as f:
        f.write(foreign)
    assert install_hook(bank) == SKIPPED_FOREIGN
    assert _read(_hook_path(bank)) == foreign


def test_never_writes_into_a_clone_that_sets_core_hooks_path(bank):
    """
    First real run, 2026-09-25: the Ghana bank sets core.hooksPath to a
    VERSIONED tools/hooks/ folder shared with its collaborators, and the
    installer overwrote that tracked file (restored with git checkout). A
    clone with core.hooksPath has chosen where its hooks live; leave it alone.
    """
    versioned = os.path.join(bank, "tools", "hooks")
    os.makedirs(versioned)
    theirs = "#!/bin/sh\n" + LEGACY_HOOK_MARKER + "\n# the repo's own versioned copy\n"
    with open(os.path.join(versioned, "pre-commit"), "w", encoding="utf-8") as f:
        f.write(theirs)
    _git(["config", "core.hooksPath", "tools/hooks"], cwd=bank)

    assert install_hook(bank) == SKIPPED_HOOKS_PATH
    assert _read(os.path.join(versioned, "pre-commit")) == theirs
    assert not os.path.exists(_hook_path(bank))


def test_starting_an_editing_session_installs_the_hook(bank):
    """The automatic path: nobody has to remember to install it on a newly added bank."""
    start_editing_session(None, bank_root=bank)
    assert bank_hooks.HOOK_MARKER in _read(_hook_path(bank))


# --- the installed hook, for real ---------------------------------------

@pytest.mark.skipif(sys.platform != "win32" and not os.path.exists("/bin/sh"), reason="needs a POSIX sh for git hooks")
def test_hook_refuses_a_compact_question_and_lets_an_import_safe_one_through(bank):
    install_hook(bank)

    _stage_question(bank, "Q1", COMPACT)
    refused = _commit(bank)
    assert refused.returncode != 0
    assert "NOT IMPORT-SAFE" in refused.stdout + refused.stderr

    _stage_question(bank, "Q1", make_import_safe(COMPACT))
    accepted = _commit(bank)
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
