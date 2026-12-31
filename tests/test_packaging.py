"""
packaging/: what the desktop app's server carries (docs/desktop_plan.md, step 4,
2026-10-08), checked without building it. Every file the code reads from the
project folder is bundled or excluded on purpose; the one program does both
its jobs (the server, and the bank hook's check); a hook installed from the
app runs that program, not a Python that isn't there; and the app's own git
and gh come first, with git signing in through gh. The build itself is
checked by running it (log of that day).
"""

import os
import re
import sys

import pytest

from agents import bank_hooks
from tests.test_moodle_import_defaults import COMPACT
from agents.moodle_import_defaults import make_import_safe
from webapp.server import desktop

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "packaging"))
import entry  # noqa: E402  (packaging/ is a folder of scripts, not a package)
from runtime_files import EXCLUDED_MODULES, NOT_BUNDLED, RUNTIME_DATA  # noqa: E402

# os.path.join(<the project folder>, "a", "b", ...) in any of its spellings in the code.
_PROJECT_FOLDER = r'(?:_?PROJECT_ROOT|project_root|_project_root\(\)|os\.path\.dirname\(os\.path\.dirname\(os\.path\.abspath\(__file__\)\)\))'
_JOIN = re.compile(r'os\.path\.join\(\s*' + _PROJECT_FOLDER + r'((?:\s*,\s*"[^"]+")+)')


def _paths_the_code_names():
    """(file, 'a/b/c') for every literal path under the project folder in agents/ and webapp/server/."""
    found = []
    for folder in ("agents", os.path.join("webapp", "server")):
        for name in sorted(os.listdir(os.path.join(ROOT, folder))):
            if not name.endswith(".py"):
                continue
            with open(os.path.join(ROOT, folder, name), encoding="utf-8") as f:
                source = f.read()
            for match in _JOIN.finditer(source):
                parts = re.findall(r'"([^"]+)"', match.group(1))
                found.append((f"{folder}/{name}", "/".join(parts)))
    return found


def test_every_file_the_code_reads_from_the_project_is_bundled_or_left_out_on_purpose():
    paths = _paths_the_code_names()
    assert len(paths) >= 15   # the search still finds the code's paths
    loose = [(where, path) for where, path in paths
             if not any(path == item or path.startswith(item + "/") for item in RUNTIME_DATA)
             and path.split("/")[0] not in NOT_BUNDLED]
    assert loose == [], "Add each to packaging/runtime_files.py (RUNTIME_DATA, or NOT_BUNDLED with the reason)"


# Made by the build, not kept in git: absent from a fresh checkout like the CI's (its run of 2026-11-04).
BUILT_BY_THE_BUILD = {"webapp/web/dist", "documentation/site"}


def test_what_the_app_carries_exists():
    for item in RUNTIME_DATA:
        assert os.path.exists(os.path.join(ROOT, item)) or item in BUILT_BY_THE_BUILD, item


def test_the_server_never_loads_a_library_the_build_leaves_out():
    """
    The build leaves out libraries the server doesn't use (EXCLUDED_MODULES,
    600 MB of them). If the server or an agent starts importing one, the app
    would fail where it is used: this fails first. A fresh Python, so what
    other tests loaded doesn't count.
    """
    import subprocess

    script = "\n".join([
        "import sys, anthropic, openai",
        "import webapp.server.desktop, agents.app_service, agents.backend_router, agents.new_question",
        "import agents.reference_loader, agents.retriever, agents.planner, agents.concierge, agents.author",
        "anthropic.Anthropic(api_key='x'); openai.OpenAI(api_key='x', base_url='http://127.0.0.1:1')",
        f"print([m for m in {EXCLUDED_MODULES!r} if m in sys.modules])",
    ])
    result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"


_IMPORTS_TOOLS = re.compile(r"^\s*(?:from\s+tools(?:\.|\s+import)|import\s+tools\b)", re.M)


def test_the_app_never_imports_the_developers_tools():
    """
    tools/ is the developer's scripts, not a package the build carries (and the app's own tools/ folder holds
    git and gh). Sending a Community question imported tools.build_open_bank, so in an installed copy it would
    have stopped on an error; its indexing moved to agents/open_bank_index.py (2026-11-30).
    """
    found = []
    for folder in ("agents", os.path.join("webapp", "server")):
        for dirpath, _dirs, files in os.walk(os.path.join(ROOT, folder)):
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(dirpath, name), encoding="utf-8") as f:
                        if _IMPORTS_TOOLS.search(f.read()):
                            found.append(os.path.relpath(os.path.join(dirpath, name), ROOT))
    assert found == []


def test_a_build_refuses_files_that_arent_committed(tmp_path):
    """reference/ is carried whole, and reference/plans/ (gitignored) holds the descriptions of a developer's own
    banks: a build from a working folder would ship them, and anyone's unfinished work (2026-11-30)."""
    import subprocess
    from build_server import not_committed

    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    def write(path, text="x"):
        os.makedirs(os.path.dirname(tmp_path / path), exist_ok=True)
        (tmp_path / path).write_text(text, encoding="utf-8")

    git("init", "-q")
    write(".gitignore", "reference/plans/\n__pycache__/\npackaging/build/\n")
    write("agents/a.py")
    write("reference/sheet one.md")
    git("add", "-A")
    git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "c")
    assert not_committed(str(tmp_path)) == []

    write("reference/plans/private_written.json", "{}")
    write("reference/sheet one.md", "changed")
    write("agents/new.py")
    write("agents/__pycache__/a.cpython-314.pyc")
    write("packaging/build/dist/x.txt")
    assert sorted(not_committed(str(tmp_path))) == ["agents/new.py", "reference/plans/private_written.json",
                                                    "reference/sheet one.md"]


# --- The one program, two jobs ---------------------------------------------------------


def test_the_program_runs_the_bank_check(tmp_path, capsys):
    compact = tmp_path / "compact.xml"
    compact.write_text(COMPACT, encoding="utf-8")
    safe = tmp_path / "safe.xml"
    safe.write_text(make_import_safe(COMPACT), encoding="utf-8")

    assert entry.main([entry.CHECK_IMPORT_SAFE, str(compact)]) != 0
    assert "NOT IMPORT-SAFE" in capsys.readouterr().out
    assert entry.main([entry.CHECK_IMPORT_SAFE, str(safe)]) == 0


def test_without_that_word_the_program_is_the_desktop_server(monkeypatch):
    seen = []
    monkeypatch.setattr(desktop, "main", lambda argv: seen.append(argv))
    assert entry.main(["--watch-stdin"]) == 0
    assert seen == [["--watch-stdin"]]


def test_a_hook_installed_from_the_app_runs_the_app_not_python(monkeypatch):
    """Found before the first build: sys.executable is the app's server there, so the developer's hook would have started a server at every commit."""
    exe = r"C:\Program Files\STACK Authoring\server\stack-authoring-server.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", exe)

    text = bank_hooks.hook_text()

    assert text.startswith("#!/bin/sh\n" + bank_hooks.HOOK_MARKER)
    assert 'app="C:/Program Files/STACK Authoring/server/stack-authoring-server.exe"' in text
    assert '"$app" check-import-safe' in text
    assert '"$python"' not in text and "checker=" not in text


def test_outside_the_app_the_hook_still_runs_python_and_the_checker(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    text = bank_hooks.hook_text()
    assert '"$python" "$checker"' in text
    assert "check-import-safe" not in text


# --- The app's own git and gh -------------------------------------------------------------


def _app_with_tools(tmp_path, monkeypatch=None):
    if monkeypatch:
        monkeypatch.setattr(desktop, "_has_git", lambda: False)   # a new Mac
    (tmp_path / desktop.BUNDLED_GIT).mkdir(parents=True)
    (tmp_path / "tools" / "gh" / "bin").mkdir(parents=True)
    (tmp_path / "tools" / "gh" / "bin" / desktop.GH_PROGRAM).write_bytes(b"")
    return str(tmp_path)


def test_the_apps_git_and_gh_come_first_and_git_signs_in_through_gh(tmp_path, monkeypatch):
    app = _app_with_tools(tmp_path, monkeypatch)
    environ = {"PATH": "system32"}

    added = desktop.use_bundled_tools(app, environ)

    assert added == [os.path.join(app, desktop.BUNDLED_GIT), os.path.join(app, "tools", "gh", "bin")]
    assert environ["PATH"].split(os.pathsep) == added + ["system32"]
    gh = os.path.join(app, "tools", "gh", "bin", desktop.GH_PROGRAM).replace(os.sep, "/")
    assert environ["GIT_CONFIG_COUNT"] == "1"
    assert environ["GIT_CONFIG_KEY_0"] == "credential.https://github.com.helper"
    assert environ["GIT_CONFIG_VALUE_0"] == f"!'{gh}' auth git-credential"
    # Regression: Windows deletes a variable set to "", and git then fails with
    # "missing config value GIT_CONFIG_VALUE_0" (exit 128): every value must be non-empty.
    for i in range(int(environ["GIT_CONFIG_COUNT"])):
        assert environ[f"GIT_CONFIG_KEY_{i}"] and environ[f"GIT_CONFIG_VALUE_{i}"]


def test_settings_already_given_through_the_environment_are_kept(tmp_path, monkeypatch):
    app = _app_with_tools(tmp_path, monkeypatch)
    environ = {"PATH": "", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.longpaths", "GIT_CONFIG_VALUE_0": "true"}

    desktop.use_bundled_tools(app, environ)

    assert environ["GIT_CONFIG_COUNT"] == "2"
    assert environ["GIT_CONFIG_KEY_0"] == "core.longpaths"
    assert environ["GIT_CONFIG_KEY_1"] == "credential.https://github.com.helper"


def test_a_mac_uses_its_own_git_and_the_apps_when_it_has_none(tmp_path, monkeypatch):
    """A new Mac asked for Apple's tools, a gigabyte and more, before its first bank (2026-12-31)."""
    app = _app_with_tools(tmp_path)
    monkeypatch.setattr(desktop.sys, "platform", "darwin")
    monkeypatch.setattr(desktop, "_has_git", lambda: True)
    environ = {"PATH": "x"}
    assert desktop.use_bundled_tools(app, environ) == [os.path.join(app, desktop.BUNDLED_GH)] and "GIT_EXEC_PATH" not in environ
    monkeypatch.setattr(desktop, "_has_git", lambda: False)
    environ = {"PATH": "x"}
    assert desktop.use_bundled_tools(app, environ)[0] == os.path.join(app, desktop.BUNDLED_GIT)
    assert environ["GIT_EXEC_PATH"].startswith(os.path.join(app, "tools", "git"))


def test_outside_the_packaged_app_nothing_changes(tmp_path):
    environ = {"PATH": "x"}
    assert desktop.use_bundled_tools(str(tmp_path), environ) == []
    assert environ == {"PATH": "x"}
