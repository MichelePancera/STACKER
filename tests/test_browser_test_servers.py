"""
The browser test's own servers (webapp/web/e2e/browser_test.py, 2026-10-30): they start with
no console window of their own on Windows (started from an agent's shell, each one flashed a
window on Michele's desktop), and their ports can be given by environment variables, so two
runs can go side by side. Read from the file, not imported: it needs Playwright, which the
test suite doesn't install.
"""

import ast
import os
import subprocess
from pathlib import Path

BROWSER_TEST = Path(__file__).resolve().parent.parent / "webapp" / "web" / "e2e" / "browser_test.py"


def _tree():
    source = BROWSER_TEST.read_text(encoding="utf-8")
    return source, ast.parse(source)


def _subprocess_calls(tree) -> list:
    """Every subprocess.<something>(...) call in the file."""
    return [node for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess"]


def test_every_program_the_browser_test_starts_has_no_window_of_its_own():
    _source, tree = _tree()
    calls = _subprocess_calls(tree)
    assert len(calls) >= 3, "the stand-in, Vite and taskkill"
    for call in calls:
        flags = [k for k in call.keywords if k.arg == "creationflags"]
        assert flags and isinstance(flags[0].value, ast.Name) and flags[0].value.id == "NO_WINDOW", ast.unparse(call)


def _settings(environ: dict) -> dict:
    """The file's port and window settings, worked out under `environ` (its own lines, run as they are)."""
    source, tree = _tree()
    wanted = {"STANDIN_PORT", "VITE_PORT", "NO_WINDOW"}
    lines = [ast.get_source_segment(source, node) for node in tree.body
             if isinstance(node, ast.Assign) and {getattr(t, "id", "") for t in node.targets} & wanted]
    fake_os = type("FakeOs", (), {"environ": environ, "name": os.name})
    found = {}
    exec("\n".join(lines), {"os": fake_os, "subprocess": subprocess}, found)
    return found


def test_the_ports_default_and_can_be_given():
    assert (_settings({})["STANDIN_PORT"], _settings({})["VITE_PORT"]) == (8766, 5174)
    given = _settings({"BROWSER_TEST_STANDIN_PORT": "8960", "BROWSER_TEST_VITE_PORT": "5460"})
    assert (given["STANDIN_PORT"], given["VITE_PORT"]) == (8960, 5460)
    assert _settings({})["NO_WINDOW"] == (subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
