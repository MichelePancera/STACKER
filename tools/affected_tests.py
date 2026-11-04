"""
Which tests does my change affect? Find them, and run only those.

WHY THIS EXISTS (cleanup review, item B2, 2026-10-01):
CLAUDE.md asks for "only the tests the change can affect" and used to give
a grep recipe to find them. The recipe finds the modules that import a
changed module directly, but not the ones that import THOSE: a change to
agents/backend.py reaches most tests through modules like
agents/planner.py, which imports it. Following that chain by hand is the
step that gets skipped, and then the easy fallback is the whole suite
(~3 min). This script follows the whole chain, every time, with nothing
to remember.

HOW IT DECIDES:
1. What changed: every file git reports as different from HEAD (staged or
   not), plus new untracked files. With --base REF, everything that
   differs from REF instead (e.g. --base origin/master before a push).
2. Who depends on it: it reads every Python file in the repo, notes what
   each one imports (including imports inside functions, and module paths
   written as text, like monkeypatch.setattr("agents.backend.x", ...)), and
   walks those links backwards from the changed modules, all the way up.
3. A changed file that isn't Python (a cheat-sheet, a preview .js) counts
   as a change to every module whose code names that file or its folder
   in a string, since that is how code reaches a data file. Only strings
   with no spaces count ("cheat-sheets", "reference/.../MANIFEST.md"):
   a sentence that mentions a file, in a prompt, a docstring or a comment,
   is not code reading it. A folder named like a module ("planner",
   "agents") doesn't count either: in code that word is almost always the
   module or an agent's label ("planner" is everywhere), not a path.
   Found 2026-10-01: an edit to reference/planner/ selected 32 test files,
   and no code reads that folder.
4. A change to tests/conftest.py, pytest.ini or requirements.txt reaches
   every test, so the answer is the full suite, and it says why.

USAGE (from the project root):
    python tools/affected_tests.py               # list the tests, run nothing
    python tools/affected_tests.py --run         # run them
    python tools/affected_tests.py --base origin/master --run
    python tools/affected_tests.py --run -- -x   # anything after -- goes to pytest
"""

import argparse
import ast
import importlib.util
import os
import posixpath
import re
import subprocess
import sys
from collections import deque

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Folders with no code the tests can reach: never read for imports, and a
# change inside one selects no tests. (textbook-stack/ is a separate
# project; archive/ is frozen material; the rest are data or output.)
SKIPPED_DIRS = {
    ".git", ".claude", ".venv", "venv", "__pycache__", ".pytest_cache",
    "archive", "docs", "experiments", "moodle_exports", "stack-api", "textbook-stack",
}

# A change to one of these reaches every test, not just the ones that
# import something: pytest loads conftest.py and pytest.ini for every
# test, and requirements.txt decides which libraries they all run against.
WHOLE_SUITE_FILES = {"tests/conftest.py", "pytest.ini", "requirements.txt"}

# Documentation for people, in any folder: no code here reads one (checked
# 2026-10-01: the only code naming README.md is agents/retriever.py,
# which skips it when listing cheat-sheets). Without this, the name match
# in step 3 would pick up that skip-list and select a dozen test files for
# a README edit.
DOCUMENTATION_NAMES = {"README.md"}

# From this many test files up, run them in parallel (pytest-xdist, see
# requirements.txt): starting the workers costs a few seconds, which a big
# selection repays many times over and a small one doesn't.
PARALLEL_FROM = 10

# Text that looks like a dotted module path ("agents.backend.generate").
_DOTTED_NAME = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+$")


def module_name(path: str) -> str:
    """'agents/author.py' -> 'agents.author'; 'agents/__init__.py' -> 'agents'."""
    parts = path[: -len(".py")].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def is_test_file(path: str) -> bool:
    return path.startswith("tests/") and posixpath.basename(path).startswith("test_")


def _is_skipped(path: str) -> bool:
    return any(part in SKIPPED_DIRS for part in path.split("/")[:-1])


def python_files(root: str) -> list:
    """Every .py file under `root` outside SKIPPED_DIRS, as repo-relative paths with '/'."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIPPED_DIRS]
        for name in filenames:
            if name.endswith(".py"):
                found.append(os.path.relpath(os.path.join(dirpath, name), root).replace(os.sep, "/"))
    return sorted(found)


def _docstring_nodes(tree: ast.AST) -> set:
    """The string nodes that are docstrings, so mentions inside them can be ignored."""
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = node.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                    and isinstance(body[0].value.value, str):
                ids.add(id(body[0].value))
    return ids


def read_python_file(source: str, own_module: str, is_package: bool):
    """
    What one Python file points at. Returns (names, strings):
    - names: every dotted name it imports or writes as a module path in text
      (resolved later against the real modules; "os.path" simply matches nothing);
    - strings: its string literals that could be a file or folder name (not
      docstrings, nothing with a space in it), for the non-Python-file check
      in step 3 of the module docstring.
    """
    tree = ast.parse(source)
    docstrings = _docstring_nodes(tree)
    names, strings = set(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                # Relative import ("from . import x"): count up from this file's package.
                anchor = own_module.split(".") if is_package else own_module.split(".")[:-1]
                anchor = anchor[: len(anchor) - (node.level - 1)]
                base = ".".join(anchor + ([node.module] if node.module else []))
            if base:
                names.add(base)
            names.update(f"{base}.{alias.name}" if base else alias.name for alias in node.names)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            if node.value and not any(ch.isspace() for ch in node.value):
                strings.append(node.value)
            if _DOTTED_NAME.match(node.value):
                names.add(node.value)
    return names, strings


def _prefixes(dotted: str) -> list:
    """'agents.backend.x' -> ['agents', 'agents.backend', 'agents.backend.x']."""
    parts = dotted.split(".")
    return [".".join(parts[: i + 1]) for i in range(len(parts))]


def build_graph(root: str, deleted_modules=()):
    """
    Read every Python file once. Returns (paths, dependents, strings):
    - paths: module name -> repo-relative path
    - dependents: module name -> the modules that import it directly
    - strings: module name -> its non-docstring string literals

    `deleted_modules` are modules the change removed: they are no longer on
    disk, but whoever still imports them is exactly who the change breaks.
    """
    paths = {module_name(p): p for p in python_files(root)}
    known = set(paths) | set(deleted_modules)
    dependents = {m: set() for m in known}
    strings = {}
    for mod, path in paths.items():
        with open(os.path.join(root, path), encoding="utf-8", errors="replace") as f:
            source = f.read()
        try:
            names, strings[mod] = read_python_file(source, mod, path.endswith("/__init__.py"))
        except SyntaxError:
            # Can't be traced. pytest will report the broken file itself.
            strings[mod] = []
            continue
        for name in names:
            for target in _prefixes(name):
                if target in known and target != mod:
                    dependents[target].add(mod)
    return paths, dependents, strings


def modules_naming_file(changed_path: str, strings: dict) -> set:
    """
    The modules that reach a non-Python file: those whose code names the
    file itself or its folder in a string ("Matrix_input.md", or
    "cheat-sheets" for code that loads every sheet in that folder).
    """
    name = posixpath.basename(changed_path)
    folder = posixpath.basename(posixpath.dirname(changed_path))
    # Every name a module or package goes by: "agents.planner" -> agents, planner.
    module_words = {part for mod in strings for part in mod.split(".")}
    if folder in module_words:
        folder = ""
    # The folder counts only as a whole part of a path ("cheat-sheets" in
    # "reference/cheat-sheets"), never inside another word: found 2026-10-08,
    # a file in desktop/test/ selected 57 test files, as "test" is in nearly
    # every string of the test suite.
    return {mod for mod, literals in strings.items()
            if any(name in literal or (folder and folder in re.split(r"[\\/]", literal)) for literal in literals)}


def select_tests(root: str, changed: list):
    """
    The decision itself, given the changed paths. Returns (tests, reasons, whole_suite_reason):
    - tests: the test files to run, sorted
    - reasons: test file -> the changed file it traces back to
    - whole_suite_reason: the changed file that forces the full suite, else None
    """
    for path in changed:
        if path in WHOLE_SUITE_FILES:
            return [], {}, path

    relevant = [p for p in changed
                if not _is_skipped(p) and posixpath.basename(p) not in DOCUMENTATION_NAMES]
    deleted = [module_name(p) for p in relevant
               if p.endswith(".py") and not os.path.exists(os.path.join(root, p))]
    paths, dependents, strings = build_graph(root, deleted)

    # The modules the change touches directly, each remembering which file did it.
    origin = {}
    for path in relevant:
        if path.endswith(".py"):
            origin.setdefault(module_name(path), path)
        else:
            for mod in modules_naming_file(path, strings):
                origin.setdefault(mod, path)

    # Walk the links backwards: whoever imports a reached module is reached too.
    queue = deque(origin)
    while queue:
        mod = queue.popleft()
        for dependent in dependents.get(mod, ()):
            if dependent not in origin:
                origin[dependent] = origin[mod]
                queue.append(dependent)

    reasons = {}
    for mod, source_file in origin.items():
        path = paths.get(mod)
        if path and is_test_file(path):
            reasons[path] = source_file
    return sorted(reasons), reasons, None


def _git(*args) -> list:
    result = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", check=True,
    )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def changed_files(base: str) -> list:
    """Files that differ from `base` (staged or not, deleted ones included) plus new untracked files."""
    changed = _git("diff", "--name-only", "--no-renames", base)
    changed += _git("ls-files", "--others", "--exclude-standard")
    return sorted(set(changed))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Find, and optionally run, the tests a change affects.")
    parser.add_argument("--run", action="store_true", help="run the selected tests with pytest")
    parser.add_argument("--base", default="HEAD",
                        help="compare against this git ref instead of HEAD (e.g. origin/master)")
    parser.add_argument("pytest_args", nargs="*",
                        help="extra pytest arguments, after a -- (e.g. -- -x)")
    args = parser.parse_args(argv)

    try:
        changed = changed_files(args.base)
    except (subprocess.CalledProcessError, FileNotFoundError) as error:
        print(f"Couldn't ask git what changed: {error}", file=sys.stderr)
        return 1
    if not changed:
        print("Nothing has changed since " + args.base + ", so no test is affected.")
        return 0

    tests, reasons, whole_suite_reason = select_tests(PROJECT_ROOT, changed)
    print(f"Changed since {args.base}: {len(changed)} file(s).")
    pytest_command = [sys.executable, "-m", "pytest", "-q", *args.pytest_args]

    if whole_suite_reason:
        print(f"{whole_suite_reason} changed, and every test depends on it: this needs the full suite.")
    elif not tests:
        print("No test reaches the changed files, so there is nothing to run.")
        return 0
    else:
        total = sum(1 for p in python_files(PROJECT_ROOT) if is_test_file(p))
        print(f"Affected tests: {len(tests)} of {total} test files.")
        width = max(len(t) for t in tests)
        for test in tests:
            print(f"  {test.ljust(width)}  <- {reasons[test]}")
        pytest_command[4:4] = tests  # after "-q", before any extra arguments

    if (whole_suite_reason or len(tests) >= PARALLEL_FROM) and importlib.util.find_spec("xdist"):
        pytest_command[4:4] = ["-n", "auto"]
        print("That many run in parallel (-n auto).")

    if not args.run:
        print("Add --run to run them.")
        return 0
    print()
    # Flush first: piped to a file, the list would otherwise come out after
    # pytest's own output and push its pass/fail line out of a `| tail`.
    sys.stdout.flush()
    return subprocess.call(pytest_command, cwd=PROJECT_ROOT)


if __name__ == "__main__":
    sys.exit(main())
