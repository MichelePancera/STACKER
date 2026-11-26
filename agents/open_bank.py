"""
The open bank: one shared repo of questions with their plans, which every STACKER clones, so the Planner and
the Author can start from a question or a plan that already exists (Michele, 2026-11-26; PROJECT_LOG.md of
that day).

WHAT IT HOLDS. A native bank (agents/question_bank.py's layout): a folder per question under questions/, with
the question's XML (import-safe), its plan (`<name>_description.md`, the plan as the Planner writes one) and
its log (`<name>_logs.md`, where the question came from, its licence and what was done to it). Seeded from
STACK's question library without HELM (CC BY-NC, issue #52) by tools/build_open_bank.py; people add to it
as they work, once that is built.

ITS INDEX. index/plan_library.json, committed in the repo: one plan library entry per question
(agents/plan_library.py's PlanEntry, with `path`), so a STACKER that clones the repo has the library at once,
with nothing to build. The person's own banks are indexed on their machine, never here.

WHERE IT IS. OPEN_BANK_DIR in .env: the local clone. Not set, or not cloned: the app says so and plans as it
did before.
"""

import os
import re
from typing import Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPEN_BANK_ENV = "OPEN_BANK_DIR"
INDEX_RELATIVE = os.path.join("index", "plan_library.json")
QUESTIONS_FOLDER = "questions"


def open_bank_dir(environ: Optional[dict] = None) -> str:
    """The open bank's local clone from .env, or "" when it isn't set."""
    if environ is None:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
        environ = os.environ
    return (environ.get(OPEN_BANK_ENV) or "").strip()


def index_path(bank_dir: str) -> str:
    return os.path.join(bank_dir, INDEX_RELATIVE)


def _slug(text: str) -> str:
    """A folder name: letters, digits, '-' and '_' only (Windows and git both read it)."""
    return re.sub(r"_+", "_", re.sub(r"[^A-Za-z0-9_-]+", "_", text)).strip("_") or "question"


def folder_for(key: str, taken: set) -> str:
    """
    The question's folder in the open bank, from its key in STACK's library: the library's folders kept (they
    are its topics), the file's name as the question's own folder, "_2" for a file's second question. `taken`
    holds the folders given so far, compared without case (Windows): a clash gets "_b", "_c", ...
    """
    file_part, _, number = key.partition("#")
    folders, _, name = file_part.rpartition("/")
    leaf = _slug(name) + (f"_{number}" if number else "")
    path = "/".join([_slug(f) for f in folders.split("/") if f] + [leaf])
    candidate, suffix = path, ord("b")
    while candidate.lower() in taken:
        candidate, suffix = f"{path}_{chr(suffix)}", suffix + 1
    taken.add(candidate.lower())
    return candidate


def leaf_name(path: str) -> str:
    """The question's file names start with its folder's own name (the native layout)."""
    return path.rsplit("/", 1)[-1]
