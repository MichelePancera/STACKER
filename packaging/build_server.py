"""
Build the desktop app's server: one folder that runs on a Windows computer
with no Python, git or gh installed (docs/desktop_plan.md, step 4).

    python packaging/fetch_tools.py      # once: MinGit and gh, checked against pinned digests
    cd webapp/web && npm run build       # the pages
    python packaging/build_server.py     # -> packaging/build/dist/stack-authoring-server/

The folder holds stack-authoring-server.exe (packaging/entry.py), PyInstaller's
_internal/ with Python, the code and RUNTIME_DATA (packaging/runtime_files.py),
and tools/ with git and gh. The Electron shell (step 5) carries this folder
and starts the exe. Needs PyInstaller (packaging/requirements.txt).

A console program on purpose: the shell reads its ready line from standard
output and hides the window itself.
"""

import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(HERE, "build")
NAME = "stack-authoring-server"

sys.path.insert(0, HERE)
from fetch_tools import tools_here  # noqa: E402
from runtime_files import EXCLUDED_MODULES, RUNTIME_DATA  # noqa: E402


def _folder_size_mb(path: str) -> float:
    total = 0
    for folder, _, files in os.walk(path):
        total += sum(os.path.getsize(os.path.join(folder, f)) for f in files)
    return total / 1_000_000


# The app carries these as they are on disk: the code, and RUNTIME_DATA but what the build makes itself.
SOURCES = ["agents", "webapp/server", "bank_tools", "packaging"] + [
    item for item in RUNTIME_DATA if item not in ("webapp/web/dist", "documentation/site")]


def not_committed(root: str = ROOT) -> list:
    """
    What the app would carry that isn't committed: changed, new or ignored files under SOURCES (compiled
    Python aside). A build from such a folder ships a developer's private files (reference/plans/ holds the
    descriptions of their own banks) or someone's unfinished work (Michele, 2026-11-30): build from a clean
    checkout instead.
    """
    listed = subprocess.run(["git", "status", "--porcelain", "-z", "--ignored", "--untracked-files=all", "--", *SOURCES],
                            cwd=root, capture_output=True, text=True, encoding="utf-8", check=True).stdout
    # -z: one entry a NUL, paths unquoted; a rename's entry is followed by its old path, which isn't carried.
    entries, paths = listed.split("\0"), []
    while entries:
        entry = entries.pop(0)
        if len(entry) > 3:
            paths.append(entry[3:])
            if entry[0] in "RC" and entries:
                entries.pop(0)
    return [path for path in paths if "__pycache__" not in path and not path.endswith(".pyc")
            and not path.startswith("packaging/build/")]   # the build's own output


def main() -> int:
    unclean = not_committed()
    if unclean and "--allow-uncommitted" not in sys.argv:
        raise SystemExit(f"{len(unclean)} files the app would carry aren't committed (first: {', '.join(unclean[:5])}). "
                         "Build from a clean checkout, or pass --allow-uncommitted for a build that stays here.")
    if not os.path.isfile(os.path.join(ROOT, "webapp", "web", "dist", "index.html")):
        raise SystemExit("No built pages: run `npm run build` in webapp/web first.")
    tools = os.path.join(BUILD, "tools")
    if not all(os.path.isdir(os.path.join(tools, name)) for name in tools_here()):
        raise SystemExit("No git or gh to bundle: run `python packaging/fetch_tools.py` first.")

    args = [
        sys.executable, "-m", "PyInstaller", os.path.join(HERE, "entry.py"),
        "--name", NAME, "--onedir", "--console", "--noconfirm", "--clean",
        "--distpath", os.path.join(BUILD, "dist"), "--workpath", os.path.join(BUILD, "work"),
        "--specpath", BUILD,
        # The checker the bank hook runs (packaging/entry.py imports it by name).
        "--paths", os.path.join(ROOT, "bank_tools"), "--hidden-import", "check_import_safe",
        # uvicorn picks its event loop and protocols by name at start-up.
        "--collect-submodules", "uvicorn",
    ]
    for module in EXCLUDED_MODULES:
        args += ["--exclude-module", module]
    for item in RUNTIME_DATA:
        args += ["--add-data", f"{os.path.join(ROOT, item)}{os.pathsep}{item}"]
    subprocess.run(args, cwd=ROOT, check=True)

    app = os.path.join(BUILD, "dist", NAME)
    for name in tools_here():
        shutil.copytree(os.path.join(tools, name), os.path.join(app, "tools", name), symlinks=True, dirs_exist_ok=True)
    carried = ", ".join(f"{name} {_folder_size_mb(os.path.join(app, 'tools', name)):.0f}" for name in tools_here())
    print(f"\n{app}: {_folder_size_mb(app):.0f} MB ({carried})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
