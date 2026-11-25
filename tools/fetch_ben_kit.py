"""
Fetches Ben Davies's STACK Authoring Toolkit at a fixed commit, for the "Ben system (demonstration)"
pipeline (docs/ben_demo_pipeline.md; Michele, 2026-11-25).

    python tools/fetch_ben_kit.py            # clone it, or move an existing clone to the commit
    python tools/fetch_ben_kit.py --check    # say whether it is there, at the commit

His text is never copied into this repo: the clone lives in external/ben-toolkit/ (BEN_KIT_DIR to put it
elsewhere), which git ignores, and the pipeline reads his agents and reference files from there. His kit
is GPL v3; deleting that folder and definitions/pipelines/ben_demo/ removes the demonstration.
"""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from agents.ben_kit import KIT_COMMIT, KIT_URL, kit_dir, kit_problem  # noqa: E402


def _git(*args, cwd=None) -> str:
    return subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def main(argv) -> int:
    folder = kit_dir()
    if "--check" in argv:
        problem = kit_problem()
        print(problem or f"Ben's kit is at {folder}, commit {KIT_COMMIT}.")
        return 1 if problem else 0
    if not os.path.isdir(os.path.join(folder, ".git")):
        os.makedirs(os.path.dirname(folder), exist_ok=True)
        _git("clone", KIT_URL, folder)
    else:
        _git("fetch", "origin", cwd=folder)
    _git("checkout", "--detach", KIT_COMMIT, cwd=folder)
    problem = kit_problem()
    print(problem or f"Ben's kit is at {folder}, commit {KIT_COMMIT}.")
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
