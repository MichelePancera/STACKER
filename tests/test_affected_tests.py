"""
Tests for tools/affected_tests.py, the command that works out which tests a
change can affect (cleanup review B2, 2026-10-01).

Each test builds a tiny repo in tmp with a known import web and checks the
selection. What matters most is never MISSING an affected test: a missed
one is a regression nobody runs. The import chain is followed all the way
up, which is exactly what CLAUDE.md's old grep recipe didn't do.
"""

import pathlib
import subprocess

import pytest

from tools import affected_tests
from tools.affected_tests import select_tests

MINI_REPO = {
    "agents/__init__.py": "",
    "agents/base.py": "VALUE = 1\n",
    "agents/middle.py": "from agents.base import VALUE\n",
    # Imported inside a function: still a dependency.
    "agents/top.py": "def build():\n    import agents.middle\n    return agents.middle\n",
    "agents/unrelated.py": "OTHER = 2\n",
    # Reaches a data folder by naming it in code; mentions notes.md only in prose.
    "agents/loader.py": (
        '"""Loads the sheets. See notes.md for why."""\n'
        "import os\n"
        'SHEETS = os.path.join("reference", "cheat-sheets")\n'
        'PROMPT = "Read notes.md before answering."\n'
    ),
    # Uses a module's name as a label, the way agent_label="planner" does.
    "agents/labels.py": 'LABEL = "middle"\n',
    "tests/test_labels.py": "import agents.labels\n",
    "reference/middle/notes.md": "# a folder named like a module\n",
    "tests/conftest.py": "",
    "tests/test_top.py": "from agents.top import build\n",
    # Depends on agents.middle only through a module path written as text.
    "tests/test_by_string.py": (
        "def test_x(monkeypatch):\n"
        '    monkeypatch.setattr("agents.middle.VALUE", 2)\n'
    ),
    "tests/test_unrelated.py": "import agents.unrelated\n",
    "tests/test_loader.py": "import agents.loader\n",
    # Still imports a module the change deleted.
    "tests/test_gone.py": "from agents.gone import thing\n",
    "reference/cheat-sheets/Matrix.md": "# sheet\n",
    "reference/cheat-sheets/README.md": "# about the sheets\n",
    "notes.md": "notes\n",
    # Frozen folder: its imports must never pull a test in.
    "archive/old.py": "import agents.base\n",
}


@pytest.fixture
def repo(tmp_path):
    for path, text in MINI_REPO.items():
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return str(tmp_path)


def test_follows_the_import_chain_all_the_way_up(repo):
    tests, reasons, whole = select_tests(repo, ["agents/base.py"])
    assert whole is None
    # base <- middle <- top <- test_top: two hops the old grep recipe missed.
    assert "tests/test_top.py" in tests
    assert reasons["tests/test_top.py"] == "agents/base.py"


def test_a_module_path_written_as_text_counts_as_an_import(repo):
    tests, _, _ = select_tests(repo, ["agents/middle.py"])
    assert "tests/test_by_string.py" in tests


def test_unrelated_tests_are_left_out(repo):
    tests, _, _ = select_tests(repo, ["agents/base.py"])
    assert "tests/test_unrelated.py" not in tests
    assert "tests/test_loader.py" not in tests


def test_a_data_file_selects_the_code_that_names_its_folder(repo):
    tests, reasons, _ = select_tests(repo, ["reference/cheat-sheets/Matrix.md"])
    assert tests == ["tests/test_loader.py"]
    assert reasons["tests/test_loader.py"] == "reference/cheat-sheets/Matrix.md"


def test_a_file_mentioned_only_in_prose_selects_nothing(repo):
    # agents/loader.py names notes.md in a docstring and inside a sentence:
    # neither is code reading the file.
    assert select_tests(repo, ["notes.md"])[0] == []


def test_a_folder_named_like_a_module_is_not_a_folder_mention(repo):
    # Found 2026-10-01: an edit to reference/planner/ selected 32 test files,
    # because "planner" is in code everywhere as an agent's label. Here
    # agents/labels.py says "middle" the same way, and nothing reads the folder.
    assert select_tests(repo, ["reference/middle/notes.md"])[0] == []


def test_a_folder_counts_only_as_a_whole_part_of_a_path(repo):
    # Found 2026-10-08: a file in desktop/test/ selected 57 test files,
    # because "test" is inside nearly every string of the suite. Here
    # agents/modes.py says "test_mode", which doesn't read shell/test/.
    assert select_tests(repo, ["shell/test/checks.test.js"])[0] == []


def test_a_readme_selects_nothing(repo):
    # The cheat-sheets README sits in a folder code does read, by name.
    assert select_tests(repo, ["reference/cheat-sheets/README.md"])[0] == []


def test_a_changed_test_file_is_selected_itself(repo):
    assert select_tests(repo, ["tests/test_unrelated.py"])[0] == ["tests/test_unrelated.py"]


def test_whoever_imports_a_deleted_module_is_selected(repo):
    # agents/gone.py isn't on disk: the change deleted it.
    assert "tests/test_gone.py" in select_tests(repo, ["agents/gone.py"])[0]


def test_frozen_and_doc_folders_select_nothing(repo):
    assert select_tests(repo, ["archive/old.py", "docs/plan.md"])[0] == []


@pytest.mark.parametrize("path", ["tests/conftest.py", "pytest.ini", "requirements.txt"])
def test_shared_test_setup_means_the_full_suite(repo, path):
    tests, _, whole = select_tests(repo, ["agents/unrelated.py", path])
    assert whole == path


def _git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                   cwd=repo, check=True, capture_output=True)


def test_changed_files_sees_edits_new_files_and_deletions(repo, monkeypatch):
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "start")
    root = pathlib.Path(repo)
    (root / "agents/base.py").write_text("VALUE = 3\n", encoding="utf-8")
    (root / "agents/brand_new.py").write_text("", encoding="utf-8")
    (root / "agents/unrelated.py").unlink()
    monkeypatch.setattr(affected_tests, "PROJECT_ROOT", repo)

    changed = affected_tests.changed_files("HEAD")

    assert {"agents/base.py", "agents/brand_new.py", "agents/unrelated.py"} <= set(changed)


def test_the_list_is_flushed_before_pytest_takes_over(repo, monkeypatch):
    """
    2026-10-02: piped to a file, the list of selected tests sat in Python's
    buffer and came out AFTER pytest's own output, so `| tail` showed the list
    and hid the pass/fail line.
    """
    events = []

    class RecordingStdout:
        def write(self, text):
            events.append("write")
            return len(text)

        def flush(self):
            events.append("flush")

    monkeypatch.setattr(affected_tests, "PROJECT_ROOT", repo)
    monkeypatch.setattr(affected_tests, "changed_files", lambda base: ["agents/base.py"])
    monkeypatch.setattr(affected_tests.subprocess, "call", lambda *a, **k: events.append("pytest") or 0)
    monkeypatch.setattr(affected_tests.sys, "stdout", RecordingStdout())

    affected_tests.main(["--run"])

    assert "pytest" in events
    assert events[events.index("pytest") - 1] == "flush"
