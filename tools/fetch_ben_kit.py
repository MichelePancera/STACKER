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
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from agents.ben_kit import KIT_COMMIT, fetch_kit, kit_dir, kit_problem  # noqa: E402


def main(argv) -> int:
    folder = kit_dir()
    if "--check" in argv:
        problem = kit_problem()
        print(problem or f"Ben's kit is at {folder}, commit {KIT_COMMIT}.")
        return 1 if problem else 0
    problem = fetch_kit()
    print(problem or f"Ben's kit is at {folder}, commit {KIT_COMMIT}.")
    return 1 if problem else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
