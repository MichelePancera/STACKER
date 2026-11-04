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
from runtime_files import EXCLUDED_MODULES, RUNTIME_DATA  # noqa: E402


def _folder_size_mb(path: str) -> float:
    total = 0
    for folder, _, files in os.walk(path):
        total += sum(os.path.getsize(os.path.join(folder, f)) for f in files)
    return total / 1_000_000


def main() -> int:
    if not os.path.isfile(os.path.join(ROOT, "webapp", "web", "dist", "index.html")):
        raise SystemExit("No built pages: run `npm run build` in webapp/web first.")
    tools = os.path.join(BUILD, "tools")
    if not (os.path.isdir(os.path.join(tools, "git")) and os.path.isdir(os.path.join(tools, "gh"))):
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
    shutil.copytree(tools, os.path.join(app, "tools"), dirs_exist_ok=True)
    print(f"\n{app}: {_folder_size_mb(app):.0f} MB "
          f"(git {_folder_size_mb(os.path.join(app, 'tools', 'git')):.0f}, gh {_folder_size_mb(os.path.join(app, 'tools', 'gh')):.0f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
