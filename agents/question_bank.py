"""
Reading/editing questions in the question bank, via a real git clone and
GitHub branches/PRs.

WHAT THIS DOES:
All the git/GitHub interaction for the question-bank editing feature: read
an existing question, start an editing session (a new branch), commit
progress to it as the Plan<->Build<->Review loop advances, push it and
open/update a PR, and — at the very end — either merge that PR (the user
approved the result) or close it without merging (abandoned).

WHY A BRANCH AND A PR, NOT A BESPOKE WORKING FILE:
See PROJECT_LOG.md, "Question-bank diff-based editing feature" for the
full design discussion. In short: a branch already IS "a working copy that
isn't the real thing yet," and a PR already IS a diff view against
main — both native GitHub concepts, well-tested, requiring nothing new to
be built for either. Merging the PR on approval, or closing it without
merging on abandonment, map directly onto the two ways
agents/planned_authoring.py's loop can end.

WHY subprocess CALLS TO git/gh, NOT A PYTHON LIBRARY:
No new dependency needed — `git` and `gh` are already installed and (for
gh) already authenticated as Michele on this machine. This also means
every operation here is something Michele could run by hand too, in the
exact same local clone, which keeps this inspectable rather than a black
box.

WHY read_question_file USES `git show`, NOT A PLAIN FILE READ:
`git show origin/main:<path>` reads a file's content as of the remote
main branch directly from git's own history, without touching the working
tree at all — so reading a file never interferes with whatever branch
might currently be checked out (e.g. an editing session already in
progress), and never risks reading a stale local copy that hasn't been
fetched yet.

THE ONE DELIBERATE, SCOPED EXCEPTION TO "AGENTS NEVER TOUCH GITHUB":
Every write operation here (commit, push, merge, close) only ever touches
a dedicated editing branch — never `main` directly. merge_pr() is the one
place a merge into `main` happens, and it is only ever called by the
orchestration layer at the exact moment the user has just given explicit,
final approval in that same session (see agents/planned_authoring.py) —
Michele's own explicit design decision, reasoning that GitHub's own history
makes this safely reversible even if he changes his mind later.

A SECOND, BROADER EXCEPTION (2026-07-23) — CONCIERGE ADMIN TOOLS:
`list_repo_files`/`read_repo_file`/`write_repo_file`/`delete_repo_file`/
`create_repo_branch`/`delete_repo_branch`/`merge_branch_to_main` below ARE
called directly by the Concierge agent itself (agents/concierge.py), not
by an orchestration layer parsing a decision block — Michele's own
explicit ask: give Concierge full admin power over a bank's repo (see,
modify, or delete anything in it, branch/merge/push straight to `main`,
no PR), because this project's agents already ask for confirmation more
than he wants (see the Concierge's prompt, definitions/agents/concierge/1_job.md,
"Full repo admin power" section). The gate is the same kind of
prompt-level trust this project already relies on elsewhere (e.g.
Planner's own APPROVE decision before merge_pr() above gets called) —
Concierge is instructed to only use one of these when the user's current
message explicitly asks for that exact action, never proactively; there
is no second, code-level check here the way build_result.succeeded backs
up Planner's APPROVE (see agents/planned_authoring.py). What IS preserved
from merge_pr()'s own reasoning: every mutation still lands as a real,
normal commit reachable from `main`'s history (via a disposable scratch
clone — see _scratch_clone() below — never the shared registered clone or
any session's worktree, both of which stay reserved for what they already
do), so it stays revertible through GitHub's own history regardless of
there being no PR to review first.
"""

import contextlib
import contextvars
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv

from agents import local_github
from agents.bank_hooks import install_hook
from agents.moodle_import_defaults import make_import_safe
from agents.question_metadata import (
    MetadataEntry, append_entry, new_metadata_file, next_sequence, parse_closes_on_merge, parse_issue_ref,
)
from agents.question_plan import is_placeholder_plan, new_plan_file
from agents.question_review import REVIEWS_FOLDER, mark_path, mark_text, new_mark
from agents.app_name import APP_NAME


def _resolve_bank_root(bank_root: Optional[str] = None) -> str:
    """
    Resolve the question-bank clone's local path: the explicit `bank_root`
    argument if given, otherwise QUESTION_BANK_ROOT from .env — never a
    hardcoded path, since it's machine-specific and outside this repo.
    """
    if bank_root:
        return bank_root
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    load_dotenv(os.path.join(project_root, ".env"))
    resolved = os.environ.get("QUESTION_BANK_ROOT")
    if not resolved:
        raise ValueError(
            "No bank_root given and QUESTION_BANK_ROOT is not set in .env — set it to "
            "the local path of your question-bank clone (see README.md, step 3)."
        )
    return resolved


def _validate_relative_path(relative_path: str, layout: str = "native") -> str:
    """
    A first, simple sanity check for a git-tree-relative path (used by
    read_question_file/list_question_files, which pass this straight to
    `git show`/`git ls-tree` — not a real filesystem path, so there's
    nothing on disk for this string to actually escape to). Rejects an
    empty path or one containing a literal ".." component.

    This is deliberately NOT the safety boundary for anything that touches
    a real filesystem path — see _safe_questions_filesystem_path() below
    for that, used by commit_progress(). A plain string check like this
    one is easy to get wrong for filesystem paths specifically (e.g. a
    Windows drive-letter path like "C:/Windows/..." contains no ".." and
    doesn't start with "/", so it would sail through a check like this
    one, then override the intended root entirely once handed to
    os.path.join) — confirmed directly while testing this function.

    Also strips a redundant leading root-folder segment (see BankLayout —
    "questions/" for a native bank, "top/" for a gitsync one): callers
    (read_session_files, _safe_questions_filesystem_path) already resolve
    relative_path underneath that root themselves, so a caller that
    includes the prefix would otherwise get a doubled
    "questions/questions/..." path. Concierge's own prompt never pins down
    whether RELATIVE_PATH should include that prefix, so it has emitted it
    both ways across live runs — confirmed live 2026-07-23, where the
    prefixed form crashed read_session_files with a "not found at
    revision" error. Normalizing here, once, means every caller is safe
    regardless of which convention produced the string.
    """
    root_folder = _layout_for(layout).root_folder
    normalized = relative_path.replace("\\", "/").strip("/")
    if not normalized or ".." in normalized.split("/"):
        raise ValueError(f"'{relative_path}' is not a valid question-bank path.")
    if normalized == root_folder or normalized.startswith(root_folder + "/"):
        normalized = normalized[len(root_folder) + 1:] if normalized != root_folder else ""
        if not normalized:
            raise ValueError(f"'{relative_path}' is not a valid question-bank path.")
    return normalized


def _safe_questions_filesystem_path(relative_path: str, bank_root: str, layout: str = "native") -> str:
    """
    Resolve relative_path to a real filesystem path under
    <bank_root>/<root folder> (see BankLayout — "questions" for a native
    bank, "top" for a gitsync one), refusing anything that would escape
    that folder — same proven pattern as agents/reference_loader.py's
    read_on_demand_file(): resolve the full path, then verify via
    os.path.commonpath that it's still actually contained within the
    intended root, rather than trusting string-pattern checks alone
    (which, as the docstring above explains, can miss a drive-letter path).
    """
    questions_root = os.path.abspath(os.path.join(bank_root, _layout_for(layout).root_folder))
    # Windows' own ways out, refused everywhere: on a Mac they are odd but legal
    # file names, and the same bank is then cloned on a Windows computer.
    if "\\" in relative_path or re.match(r"[A-Za-z]:", relative_path):
        if os.name != "nt":
            raise ValueError(f"'{relative_path}' is not a valid question-bank path.")
    candidate = os.path.abspath(os.path.join(questions_root, relative_path))
    if os.path.commonpath([questions_root, candidate]) != questions_root:
        raise ValueError(f"'{relative_path}' is not a valid question-bank path.")
    return candidate


def _long_path(path: str) -> str:
    """
    Opt a single filesystem call out of Windows' legacy 260-character
    MAX_PATH limit via the `\\\\?\\` extended-length prefix — a no-op on
    any other OS, and a no-op on a path that's already prefixed.

    CONFIRMED LIVE 2026-07-24: _migrate_flat_question_to_folder() nests an
    old/imported flat question into `stem/stem.xml` — this project's own
    filenames are already long and descriptive (e.g.
    `questions-STACK TEST -- ALGEBRA LINEARE-Determine a cartesian
    equation of a line-20260720-0948-U07.01.xml`), so doubling one as both
    folder and filename, combined with a worktree's own path prefix,
    comfortably exceeds 260 characters. `git mv`/`git commit` tolerated
    the resulting path; plain `open()` did not — it failed with a bare
    FileNotFoundError that read exactly like "the directory doesn't
    exist," when the directory (and file) were fine and the path was
    simply too long for Windows' non-extended path handling. Apply this
    at every `open()`/`os.makedirs()` call on a path that can be this
    long, rather than only reacting to it after it recurs at the next
    long filename.
    """
    if os.name != "nt":
        return path
    absolute = os.path.abspath(path)
    return absolute if absolute.startswith("\\\\?\\") else "\\\\?\\" + absolute


def derive_question_title(relative_path: str) -> str:
    """
    A human-readable title for a question's own `<name>` element (see
    agents/question_assembler.py's assemble_xml()) — derived
    deterministically from the question's own file path rather than
    decided by Author: it's page metadata (what shows in Moodle's question
    bank list), not question content.
    'linear-algebra/intersecting_lines/intersecting_lines.xml' ->
    'Intersecting lines'.
    """
    normalized = relative_path.replace("\\", "/").strip("/")
    stem, _ext = os.path.splitext(normalized.rsplit("/", 1)[-1])
    words = re.sub(r"[_-]+", " ", stem).strip()
    return (words[:1].upper() + words[1:]) if words else stem


_SLUG_MAX_LENGTH = 40


def _slugify(text: str) -> str:
    """
    Turn arbitrary text into a short, branch-name-safe slug.

    Truncated to _SLUG_MAX_LENGTH: confirmed live, 2026-07-20 — an old,
    raw Moodle-export filename (these can run 100+ characters, e.g.
    'questions-STACK TEST -- ALGEBRA LINEARE-Determine parametric and
    cartesian equations of the line in standard three-dimensional affine
    space-...xml') produced a branch name too long for the filesystem
    (start_editing_session()'s `git checkout -b question-edit/{slug}-
    {timestamp}` failed outright), permanently blocking that question
    from ever getting a branch. The docstring already promised "short"
    before this fix — the code just didn't keep that promise for a long
    enough `text`. The trailing timestamp already makes the branch name
    unique on its own, so truncating the descriptive part costs nothing.
    """
    base = os.path.splitext(os.path.basename(text))[0]
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", base).strip("-").lower()
    slug = slug[:_SLUG_MAX_LENGTH].strip("-")
    return slug or "question"


@dataclass(frozen=True)
class BankLayout:
    """
    The rulebook for where question files live in a bank and how they're
    named — what a bank's `layout` tag (see agents/question_banks.py's
    BankInfo.layout) resolves to. Read throughout this module (every
    read/write function takes a `layout` argument) and by
    agents/planned_authoring.py's save-path nesting decision.

    root_folder: the single top-level folder every question path lives
    under — "questions" for this project's own convention, "top" for a
    bank gitsync already manages (matching Moodle's own category tree).

    supports_folder_per_question: whether an existing flat question may be
    auto-reorganized into its own folder on first edit (see
    _migrate_flat_question_to_folder()), and whether a brand-new question's
    save path gets nested the same way (see _nest_new_question_path(),
    called from agents/planned_authoring.py). False for gitsync: nesting a
    gitsync-tracked file into a new folder would move it to a path
    gitsync's own manifest no longer recognizes, so a gitsync bank must
    never be auto-reorganized.

    excluded_filenames: bare filenames (not paths) that end in .xml but
    aren't actually a question — gitsync's own category-marker file
    (`gitsync_category.xml`) is the only one today. Ignored during
    directory listings so it's never mistaken for a question.

    managed_externally: whether this layout's questions are also tracked
    by bookkeeping this project never touches — gitsync's own manifest,
    keyed by file path, mapping each question to a real Moodle question id.
    True for gitsync, False for native. Checked by delete_repo_file()
    (Concierge's admin "delete anything" tool) to refuse deleting — or,
    by the same mechanism, renaming, since a rename is only ever a delete
    of the old path plus a write of the new one — an existing question in
    a bank tagged this way: this project has no way to update that
    external bookkeeping, so doing so would silently leave it pointing at
    a file that no longer exists.
    """
    root_folder: str
    supports_folder_per_question: bool
    excluded_filenames: frozenset
    managed_externally: bool = False


_BANK_LAYOUTS = {
    "native": BankLayout(
        root_folder="questions", supports_folder_per_question=True, excluded_filenames=frozenset(),
    ),
    "gitsync": BankLayout(
        root_folder="top", supports_folder_per_question=False,
        excluded_filenames=frozenset({"gitsync_category.xml"}), managed_externally=True,
    ),
}


def _layout_for(layout: str) -> BankLayout:
    """
    The BankLayout a bank's `layout` tag resolves to. Raises ValueError
    naming every real option for an unrecognized tag — same "a malformed
    value must never reach a real git operation" reasoning as
    agents/question_banks.py's resolve_bank_path(), which is also where
    this same set of tags is already validated once, at config-read time;
    this is the second, cheap line of defense for any caller that ends up
    with a layout string from somewhere else.
    """
    try:
        return _BANK_LAYOUTS[layout]
    except KeyError:
        known = ", ".join(sorted(_BANK_LAYOUTS))
        raise ValueError(f"Unknown bank layout {layout!r}. Known layouts: {known}.")


def verify_bank_layout(bank_root: str, layout: str = "native") -> None:
    """
    Confirm `bank_root` actually has the folder its `layout` tag claims
    (e.g. a "gitsync" bank should have a `top/` folder) — a cheap sanity
    check meant to be called once, the first time a bank is opened in a
    session, so a typo'd layout tag or a mislabeled bank fails with a clear
    message immediately rather than silently looking in the wrong folder
    (or the right folder for the wrong reason) later on. Called by
    agents/question_banks.py's resolve_bank, once per bank, which refuses
    only a clear mislabel (another layout's folder is there instead).
    """
    root_folder = _layout_for(layout).root_folder
    if not os.path.isdir(os.path.join(bank_root, root_folder)):
        raise ValueError(
            f"'{bank_root}' is tagged as a '{layout}' bank, but has no '{root_folder}/' folder — "
            f"check the path and layout in question_banks.json."
        )


def _is_folder_per_question_convention(relative_path: str) -> bool:
    """
    Whether `relative_path` already follows the newer "each question gets
    its own folder" layout — `category/question_name/question_name.xml` —
    rather than the older flat layout, `category/question_name.xml`.
    Detected structurally (the immediate parent folder's name equals the
    file's own base name) rather than via any stored flag, so this needs
    no separate bookkeeping and works correctly for both conventions at
    once with no migration required.

    WHY THIS EXISTS AT ALL — Michele's own call (2026-07-09): the newer
    convention (this function, plus the `_logs.md`/`_description.md`
    suffixes below) applies to NEW questions going forward — brand-new
    questions get it from the start (see _nest_new_question_path() below),
    nothing pre-emptively bulk-migrates the rest. That means both
    conventions have to keep working at once, which is exactly what
    deriving this structurally — instead of, say, a date cutoff or a
    stored setting — buys for free: every path this function ever sees for
    a new question already looks like the new convention, and an
    old/imported one still looks like the old one, with nothing here
    needing to know which is which in advance.

    REVISED 2026-07-24 — Michele's own call: an old/imported flat question
    is no longer stuck flat forever. reserve_editing_session_for_edit()
    below now calls _migrate_flat_question_to_folder() on every EDIT,
    which uses exactly this function to decide whether there's anything to
    do — so the first time anyone ever starts an editing session against a
    still-flat question, it's moved into this convention automatically, as
    part of that session's own branch, with no separate migration step or
    human action required. This function's structural detection is what
    makes that safe to do unconditionally on every edit: a question this
    function already reports as nested is left alone (idempotent).
    """
    normalized = relative_path.replace("\\", "/").strip("/")
    segments = normalized.split("/")
    if len(segments) < 2:
        return False
    parent_folder = segments[-2]
    stem, _ext = os.path.splitext(segments[-1])
    return parent_folder == stem


def with_existing_folder_case(relative_path: str, bank_root: Optional[str] = None, layout: str = "native") -> str:
    """
    `relative_path` with each of its folders spelled as the bank already spells a folder of that name, case aside.
    Windows doesn't tell `tests` from `Tests`: a new question asked for in `tests`, in a bank that has `Tests`, was
    written into `Tests/` and committed so, and the Planner's read of `questions/tests/...` from the branch (git's
    paths are case-sensitive) found nothing: the run stopped (2026-11-29). A folder the bank doesn't have, or has
    twice in different cases, and the file name, are kept as given.
    """
    parts = relative_path.replace("\\", "/").split("/")
    here = os.path.join(_resolve_bank_root(bank_root), _layout_for(layout).root_folder)
    for i, part in enumerate(parts[:-1]):
        try:
            names = [n for n in os.listdir(here) if os.path.isdir(os.path.join(here, n))]
        except OSError:
            break
        if part not in names:
            same = [n for n in names if n.lower() == part.lower()]
            if len(same) != 1:
                break
            parts[i] = same[0]
        here = os.path.join(here, parts[i])
    return "/".join(parts)


def _nest_new_question_path(path: str) -> str:
    """
    Turn a flat path (e.g. `linear-algebra/intersection_of_planes_in_r3.xml`)
    into the folder-per-question layout — `linear-algebra/
    intersection_of_planes_in_r3/intersection_of_planes_in_r3.xml` — so its
    `.xml`, metadata-log, and description files (see
    _logs_path_for()/_description_path_for() above) all live together in
    their own folder instead of sitting flat in the category folder
    alongside every other question.

    MOVED HERE FROM agents/planned_authoring.py 2026-07-24: originally used
    only for a brand-new question's SAVE_PATH, now also the core of
    _migrate_flat_question_to_folder() below (an existing question's edit
    path, not just a new one's) — this module, not planned_authoring.py, is
    where every other folder-per-question convention rule already lives
    (_is_folder_per_question_convention(), _logs_path_for(), etc.), so this
    joins them rather than being reached for via a cross-module import.

    WHY THIS STAYS IN CODE EVEN THOUGH CONCIERGE'S PROMPT NOW ALSO DESCRIBES
    THE NESTED FORM:
    Concierge's system prompt (see agents/concierge.py) now tells it to
    state the full nested path back to the user for confirmation, so what
    the user sees in chat matches what's actually created — but this
    function stays the authoritative, deterministic source of truth
    regardless, rather than trusting the LLM's own path string to always
    come out exactly right.

    IDEMPOTENT: if `path` already looks like the nested form (its own
    immediate parent folder already matches its stem), it's returned
    unchanged rather than nested a second time — covers both Concierge
    itself proposing an already-nested SAVE_PATH directly, and
    _migrate_flat_question_to_folder() calling this on a path that turns
    out to already be nested, so this is safe to call regardless of which
    form it's actually handed.

    Only ever applied to an already-validated path (agents/
    planned_authoring.py's _validate_save_path() for a new question; an
    existing question's real, already-safe path for a migration), so every
    segment is already known to be a safe path-segment string — the new
    per-question folder is just a copy of the filename's own stem, which is
    therefore safe by the same check, with nothing further to validate here.
    """
    normalized = path.replace("\\", "/").strip("/")
    category, _sep, filename = normalized.rpartition("/")
    stem = filename[: -len(".xml")]
    if category.rsplit("/", 1)[-1] == stem:
        return normalized
    nested = f"{stem}/{filename}"
    return f"{category}/{nested}" if category else nested


def _migrate_flat_question_to_folder(
    session: "EditingSession", relative_path: str, bank_root: Optional[str] = None,
) -> str:
    """
    Move a still-flat question (one predating, or otherwise never brought
    into, the folder-per-question convention — see
    _is_folder_per_question_convention()) into that convention, as a
    dedicated commit on `session`'s own branch: `category/name.xml` plus
    whichever of its `.md`/`.plan.md`/`.fields.md` siblings actually exist
    become `category/name/name.xml` + `name_logs.md`/`name_description.md`/
    `name_fields.md` alongside it. Uses `git mv` rather than a
    delete-and-recreate, so the rename shows up as a rename in git history
    instead of looking like the old content vanished and new content
    appeared from nowhere.

    Michele's own call (2026-07-24): a still-flat/imported question no
    longer stays flat forever (the original 2026-07-09 decision) — instead
    it's migrated automatically, with no separate step or human action
    needed, the first time anyone ever starts an editing session against
    it. reserve_editing_session_for_edit() below calls this unconditionally
    on every EDIT for exactly that reason.

    A no-op, returning `relative_path` unchanged and nothing committed, if
    it already follows the new convention — safe to call unconditionally.

    A missing sibling (most commonly `.fields.md`: a flat question, by
    definition, predates the 2026-07-17 Author/Reviewer role reshape and
    simply won't have one) is skipped rather than treated as an error —
    same "tolerant of missing" stance as read_question_plan()/
    read_question_metadata() elsewhere in this module.
    """
    if _is_folder_per_question_convention(relative_path):
        return relative_path

    new_relative_path = _nest_new_question_path(relative_path)
    root = bank_root or session.worktree_path
    _run(["git", "checkout", session.branch_name], cwd=root)

    file_pairs = [
        (relative_path, new_relative_path),
        (_logs_path_for(relative_path), _logs_path_for(new_relative_path)),
        (_description_path_for(relative_path), _description_path_for(new_relative_path)),
        (_fields_path_for(relative_path), _fields_path_for(new_relative_path)),
    ]
    moved_any = False
    for old_relative, new_relative in file_pairs:
        old_full = _safe_questions_filesystem_path(old_relative, root)
        if not os.path.isfile(old_full):
            continue
        new_full = _safe_questions_filesystem_path(new_relative, root)
        os.makedirs(os.path.dirname(_long_path(new_full)), exist_ok=True)
        _run(["git", "mv", os.path.relpath(old_full, root), os.path.relpath(new_full, root)], cwd=root)
        moved_any = True

    # Its review mark follows it (reviews/<path>.json at the bank's root, #28): the question is the same,
    # and whether it is still the reviewed version is for its fingerprint to say, not its path.
    old_mark = os.path.join(root, *mark_path(relative_path).split("/"))
    if moved_any and os.path.isfile(_long_path(old_mark)):
        new_mark_full = os.path.join(root, *mark_path(new_relative_path).split("/"))
        os.makedirs(os.path.dirname(_long_path(new_mark_full)), exist_ok=True)
        _run(["git", "mv", mark_path(relative_path), mark_path(new_relative_path)], cwd=root)
    # So does its Community mark (sharing/<path>.json, agents/question_sharing.py): left behind, the question
    # would read as private and a later question at the old path would read as shared.
    from agents.question_sharing import mark_path as sharing_mark_path
    old_shared = os.path.join(root, *sharing_mark_path(relative_path).split("/"))
    if moved_any and os.path.isfile(_long_path(old_shared)):
        new_shared = os.path.join(root, *sharing_mark_path(new_relative_path).split("/"))
        os.makedirs(os.path.dirname(_long_path(new_shared)), exist_ok=True)
        _run(["git", "mv", sharing_mark_path(relative_path), sharing_mark_path(new_relative_path)], cwd=root)

    if moved_any:
        _run(["git", "commit", "-m", f"Migrate '{relative_path}' to folder-per-question layout"], cwd=root)
    return new_relative_path


def _logs_path_for(relative_path: str) -> str:
    """
    The metadata-log path that travels alongside a question's `.xml` path
    (see agents/question_metadata.py). Every question is a PAIR of files in
    the same folder: the question itself, and its running record of
    agent/user actions. For a question following the new folder-per-question
    convention (see _is_folder_per_question_convention()), that's
    `question_name_logs.md`; for an older, flat-layout question, it's the
    original `question_name.md` — never migrated, see that function's
    docstring for why both have to keep working. Either way, deriving one
    path from the other keeps them guaranteed side-by-side, with no
    separate bookkeeping needed to know where a question's metadata lives.
    """
    base, _ext = os.path.splitext(relative_path)
    if _is_folder_per_question_convention(relative_path):
        return base + "_logs.md"
    return base + ".md"


def _description_path_for(relative_path: str) -> str:
    """
    The current-state description path that travels alongside a question's
    `.xml` and metadata-log paths — the third per-question file (see
    agents/question_plan.py), a living CURRENT-state description rather
    than a history. Same convention-aware "swap the extension" derivation
    as _logs_path_for(), for the same reason: `question_name_description.md`
    for a new, folder-per-question question, `question_name.plan.md` for an
    older, flat-layout one.
    """
    base, _ext = os.path.splitext(relative_path)
    if _is_folder_per_question_convention(relative_path):
        return base + "_description.md"
    return base + ".plan.md"


def _fields_path_for(relative_path: str) -> str:
    """
    The structured-fields path that travels alongside a question's `.xml`
    path — the fourth per-question file, added with the 2026-07-17
    Author/Reviewer role reshape (see agents/author_fields.py). This file,
    not the `.xml`, is the real versioned source of truth: the agents
    only ever read and diff against this text, and the `.xml` is a
    deterministically REGENERATED build artifact (agents/
    question_assembler.py), committed alongside it for previewing,
    Moodle export, and a readable PR diff — never hand-edited on its own.
    Same convention-aware "swap the extension" derivation as
    _logs_path_for()/_description_path_for(): `question_name_fields.md` for
    a new, folder-per-question question, `question_name.fields.md` for an
    older, flat-layout one — though a flat-layout question, by definition,
    predates this feature and won't actually have one (see
    agents/retrieved_authoring.py's legacy-question handling).
    """
    base, _ext = os.path.splitext(relative_path)
    if _is_folder_per_question_convention(relative_path):
        return base + "_fields.md"
    return base + ".fields.md"


# Markers that mean "try the same command again in a moment", not
# "something is actually wrong". Two families:
#
# LOCAL LOCK CONTENTION — two git processes touched the shared clone's
# .git directory at the same instant (see EditingSession's docstring:
# reads/fetches/worktree-admin operations all still hit the ONE shared
# `bank_root` clone). Clears in well under a second almost always.
#
# TRANSIENT NETWORK FAILURE (added 2026-08-10) — a GitHub 5xx, a dropped
# connection, a DNS hiccup. Added because one real 503 on `git push` took
# down an ENTIRE live sitting on 2026-08-01 (crash 2 — see PROJECT_LOG.md):
# model calls already retry exactly this class of blip via
# agents/backend.py's retry_with_backoff, while every git/gh network call
# raised on the first try. "rate limit" is deliberately NOT here: gh's
# rate-limit waits are minutes, not seconds, so retrying hides the message
# without helping — that one should surface and be read.
#
# Deliberately narrow either way: a real failure (bad path, no such branch,
# a genuine merge conflict, an auth failure) still raises immediately
# instead of being retried away. The retry re-runs the SAME command, which
# for everything here is safe: push/fetch are idempotent, and a `gh pr
# create` whose first attempt secretly succeeded fails its retry with
# "already exists" — a loud error, not silent duplication.
_TRANSIENT_GIT_ERROR_MARKERS = (
    # local lock contention
    "index.lock",
    "cannot lock ref",
    # a lock file, quoted: "Unable to create '.../index.lock'". Not "unable to create file <path>: Filename
    # too long", which no retry fixes (2026-11-25: a bank's settings save retried that clone into the
    # half-filled folder, and the real error was lost behind "already exists").
    "unable to create '",
    "another git process seems to be running",
    # Windows: one process rewriting .git/config (a new branch/worktree) while
    # another reads it (live 2026-10-09, six parallel runs on one clone). Git
    # names the file relative or absolute depending on where it runs: from a
    # worktree it printed 'C:/Users/.../.git/config' and the relative marker
    # alone missed it (live 2026-10-20, afternoon: a crash instead of a retry).
    "unable to access '.git/config'",
    ".git/config': permission denied",
    "unknown error occurred while reading the configuration files",
    "could not lock config file",
    # transient network
    "http 50",            # HTTP 500/502/503/504, as git and gh both print them
    "rpc failed",         # git's own wrapper for a network-layer push/fetch failure
    "internal server error",
    "service unavailable",
    "bad gateway",
    "gateway timeout",
    "timed out",
    "could not resolve host",
    "failed to connect",
    "connection reset",
    "connection refused",
    "the remote end hung up unexpectedly",
    "early eof",
)

# Five attempts, capped at 30s per wait (1+2+4+8 = up to ~15s of total
# waiting): a lock clears in under a second, and a GitHub blip usually
# clears in seconds — anything still failing after four waits is a real
# outage, and the honest move is to raise so the boundary in
# agents/concierge_session.py can pause the sitting resumably instead.
# (Before 2026-08-10 this was 4 attempts/10s cap, tuned for locks alone.)
_GIT_RETRY_MAX_ATTEMPTS = 5
_GIT_RETRY_BASE_DELAY_SECONDS = 1.0
_GIT_RETRY_MAX_DELAY_SECONDS = 30.0


def _is_transient_git_error(stderr: str) -> bool:
    """
    Whether a failed git/gh command's stderr looks like transient lock
    contention on the shared registered clone, per _TRANSIENT_GIT_ERROR_MARKERS
    above — pulled out as its own pure function so the matching itself is
    directly unit-testable without a real subprocess call.
    """
    lowered = stderr.lower()
    return any(marker in lowered for marker in _TRANSIENT_GIT_ERROR_MARKERS)


# Windows couldn't start the program at all (STATUS_DLL_INIT_FAILED, no room left on a busy desktop): it did nothing.
_NEVER_STARTED = 0xC0000142
# Reads that always say why they fail; one that fails without a word was cut short, and can be asked again.
_PLAIN_READS = {"cat-file", "ls-tree"}


def _was_cut_short(args: list, returncode: int, stderr: str) -> bool:
    """
    Whether a command failed without doing its job for a reason of the computer's, not git's, so trying again is
    right. On a loaded computer `git cat-file` failed with no message at all, and two questions of a batch that had
    just passed stopped on an error (the walk of 2026-12-28). Never a write that may have done part of its work.
    """
    if returncode in (_NEVER_STARTED, _NEVER_STARTED - (1 << 32)):
        return True
    return not stderr and any(arg in _PLAIN_READS for arg in args)


def _run(args: list, cwd: str) -> str:
    """
    Run a git/gh command, raising a clear RuntimeError (with the command's
    actual stderr) if it fails, rather than silently continuing on a
    command that didn't do what was asked.

    encoding="utf-8" is deliberate, not a default: git/gh always write
    UTF-8 to stdout regardless of platform, but Python's subprocess falls
    back to the OS locale codepage (cp1252 on Windows) to decode it when no
    encoding is given — which doesn't raise an error, it just silently
    mangles any non-ASCII byte (confirmed directly: an em dash written by
    agents/question_metadata.py's format_entry() came back corrupted, with
    no exception, until this was added). Since question/metadata content
    can contain arbitrary Unicode (math symbols, accented characters, the
    em dashes this project's own house style uses constantly), decoding
    with the wrong codec is a real, silent correctness bug, not a
    cosmetic one — a corrupted "## Entry N — agent" header would make
    next_sequence()/entries_since() misparse the file with no warning
    ever surfacing to a user or agent that anything was wrong.

    RETRIES A FEW TIMES, BRIEFLY, ON _is_transient_git_error() ALONE: added
    2026-07-23 for running several editing sessions against the same shared
    clone at once (see EditingSession's docstring) — without this, two
    sessions' git calls landing on the shared clone at the same instant
    could raise on a transient lock rather than a real problem. Any other
    failure (or a transient-looking one on the last attempt) still raises
    immediately, exactly as before.

    TIMED UNDER THE RESERVATION LOCK (C6 of the review of 2026-10-22): while
    this thread holds _new_question_lock, every call gets a timeout
    (_LOCKED_CALL_TIMEOUT_SECONDS), so a hung `gh` can't hold the lock, and
    every other run reserving a name in the bank, forever. Outside it, no
    timeout, as before (a long clone or push is not a hang).

    EVERY GIT CALL GETS core.quotepath=off (2026-11-18): without it git
    prints a path with an accented letter quoted and escaped
    ("questions/Proporzionalit\\303\\240/..."), so a listing filtered on
    `.endswith(".xml")` silently dropped it. Found importing the Trieste
    Moodle bank: 26 of its 392 questions were missing from the app.

    AND core.longpaths=true (2026-12-04): Windows refuses a path over 260
    characters unless git is told to use its long-path calls, so a question
    moved into a deep category failed with "Filename too long" and was left
    half-done on a branch. Git ignores the setting on a Mac or Linux.
    """
    if args[:1] == ["gh"] and (forge := local_github.for_bank(cwd, _run)) is not None:
        return forge.answer(list(args[1:]), cwd, _run).strip()   # a bank on this computer only: no GitHub to ask
    if args[:1] == ["git"] and "core.quotepath=off" not in args:
        args = ["git", "-c", "core.quotepath=off", "-c", "core.longpaths=true", *args[1:]]
    timeout = _LOCKED_CALL_TIMEOUT_SECONDS if _holding_reservation_lock.get() else None
    timed = {"timeout": timeout} if timeout else {}  # outside the lock, the call exactly as before
    for attempt in range(1, _GIT_RETRY_MAX_ATTEMPTS + 1):
        try:
            result = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                    encoding="utf-8", **timed)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"Command timed out after {timeout:g} seconds: {' '.join(args)}")
        if result.returncode == 0:
            return result.stdout.strip()
        stderr = result.stderr.strip()
        if attempt == _GIT_RETRY_MAX_ATTEMPTS or not (_is_transient_git_error(stderr)
                                                      or _was_cut_short(args, result.returncode, stderr)):
            raise RuntimeError(f"Command failed: {' '.join(args)}\n{stderr or f'{result.stdout.strip()[-600:]} (no message, exit code {result.returncode})'.strip()}")
        delay = min(_GIT_RETRY_MAX_DELAY_SECONDS, _GIT_RETRY_BASE_DELAY_SECONDS * (2 ** (attempt - 1)))
        time.sleep(delay)


def _read_blob_at_rev(rev: str, path: str, cwd: str) -> str:
    """
    Read a file's content at a given revision — the same job as
    `git show {rev}:{path}`, but via `git ls-tree` + `git cat-file`
    instead, which take the revision and path as fully separate
    arguments rather than one combined "rev:path" string.

    WHY: confirmed live, 2026-07-13, editing an old question with a long,
    auto-generated Moodle-export filename (exactly the case this "edit
    pre-existing questions" feature exists for) — `git show` on Windows
    has a known quirk where a long combined "rev:path" argument falls
    back to a literal filesystem stat() while resolving the ambiguity
    between "a revision:path expression" and "a real filename that
    happens to contain a colon," and that stat() fails with "Filename
    too long" once the combined string gets long enough. A short branch
    name alone wouldn't fully fix this — the vulnerable part is often the
    PATH (an old question's original filename), not the revision.
    `ls-tree`/`cat-file` sidestep the ambiguity check entirely, so this
    holds regardless of how long either the revision or the path is.

    Raises RuntimeError if `path` doesn't exist at `rev` — same failure
    signal every existing caller already handles for a missing file.
    """
    listing = _run(["git", "ls-tree", rev, "--", path], cwd=cwd)
    if not listing:
        raise RuntimeError(f"Path '{path}' not found at revision '{rev}'.")
    # ls-tree line format: "<mode> <type> <sha>\t<path>"
    _mode, obj_type, blob_sha = listing.split()[:3]
    if obj_type != "blob":
        raise RuntimeError(f"Path '{path}' at revision '{rev}' is a {obj_type}, not a file.")
    return _run(["git", "cat-file", "blob", blob_sha], cwd=cwd)


@dataclass
class EditingSession:
    """
    One in-progress editing session: a dedicated branch, optionally tied
    to an existing question (relative_path), with a PR opened once
    push_and_open_pr() has run at least once.

    TWO DIFFERENT ROOTS, ON PURPOSE (added 2026-07-20 for concurrent
    sessions — see PROJECT_LOG.md): `bank_root` is the one shared clone
    registered for this bank (in question_banks.json/.env) — every
    read-only helper in this module (git show/ls-tree/fetch, every `gh`
    call) uses it, and always could, since none of those depend on what's
    currently checked out. `worktree_path` is a directory of its own,
    `git worktree add`-ed off that same shared clone, checked out to
    THIS session's branch and nothing else — the one thing that's
    genuinely unsafe to share is commit_progress()'s checkout+write+
    commit sequence, so only that gets its own directory. See
    _ensure_worktree()'s docstring for how it's created/recovered.

    `layout` (added for gitsync-bank support) is the bank's own layout tag
    (see agents/question_banks.py's BankInfo.layout / this module's
    BankLayout) — carried on the session itself, rather than passed
    separately to every function that takes one, so a session started
    against a gitsync bank can't drift and have some of its own reads or
    writes accidentally default back to the native "questions/" layout.
    """
    branch_name: str
    relative_path: Optional[str]
    bank_root: str
    worktree_path: str
    pr_url: Optional[str] = None
    layout: str = "native"


@dataclass
class UnfinishedSession:
    """
    One open PR against the question bank — a session that was started but
    never merged or closed. `relative_paths` lists every question .xml
    file that exists on the branch (almost always exactly one; empty for a
    brand-new-question branch where no round has committed anything yet).
    Used by the Concierge to answer "which questions are unfinished" and,
    if the user wants to continue one, to resume it via
    resume_editing_session() rather than starting a fresh branch.
    """
    branch_name: str
    title: str
    pr_url: str
    relative_paths: list


def read_question_file(relative_path: str, bank_root: Optional[str] = None, layout: str = "native") -> str:
    """
    Read a question file's current content as of the remote main branch
    (see module docstring for why `git show` rather than a plain file
    read). Raises ValueError if the path is unsafe or doesn't exist.

    `layout` picks which root folder to read under (see BankLayout) —
    "questions" for this project's own convention, "top" for a bank
    gitsync already manages. Defaults to "native" (unchanged behavior) so
    every existing caller keeps working without passing it.
    """
    root = _resolve_bank_root(bank_root)
    root_folder = _layout_for(layout).root_folder
    safe_relative = _validate_relative_path(relative_path, layout=layout)
    _run(["git", "fetch", "origin", "main"], cwd=root)
    try:
        return _read_blob_at_rev("origin/main", f"{root_folder}/{safe_relative}", root)
    except RuntimeError:
        raise ValueError(f"No file found at '{relative_path}' in the question bank's main branch.")


def list_question_files(bank_root: Optional[str] = None, layout: str = "native", fetch: bool = True) -> list:
    """
    List every question's .xml path (relative to the bank's root folder —
    see BankLayout) on the remote main branch. Filtered to .xml
    specifically — since every question now also has a companion .md
    metadata file (see agents/question_metadata.py) living right next to
    it, an unfiltered directory listing would return both and make it
    look like there are twice as many "questions" as there really are.
    For a gitsync bank, also excludes gitsync's own housekeeping filenames
    (see BankLayout.excluded_filenames) so its category markers never look
    like a question. Reuses _list_xml_files_on_ref() (built for Stage 5's
    session-branch listing) rather than duplicating the same filter logic.
    `fetch=False` skips the download and reads the local copy of the remote
    (see fetch_bank()).
    """
    root = _resolve_bank_root(bank_root)
    if fetch:
        _run(["git", "fetch", "origin", "main"], cwd=root)
    return _list_xml_files_on_ref("origin/main", root, layout=layout)


def path_as_the_bank_has_it(given: str, bank_root: Optional[str] = None, layout: str = "native") -> str:
    """
    The bank's own path of the question an agent named loosely: without
    ".xml", by its folder alone, or with "questions/" in front. A small model
    wrote "calculus/derivatives/derivative_of_a_polynomial" for a question that
    was there, was told there was none, and the person was asked to find it
    (blind tester, 2026-12-28). One question that fits is taken; none or
    several leave the path as given, for the caller's own refusal.
    """
    def loose(path: str) -> str:
        path = path.strip().replace("\\", "/").strip("/")
        path = path.removeprefix(_layout_for(layout).root_folder + "/")
        return path[:-4] if path.lower().endswith(".xml") else path

    given = str(given or "").strip()
    try:
        files = list_question_files(bank_root=bank_root, layout=layout, fetch=False) if given else []
    except (RuntimeError, ValueError, OSError):
        return given
    if given in files:
        return given
    wanted = loose(given)
    fits = [f for f in files if loose(f) == wanted] or [f for f in files if loose(f).rpartition("/")[0] == wanted]
    return fits[0] if wanted and len(fits) == 1 else given


def read_all_question_files(bank_root: Optional[str] = None, layout: str = "native") -> dict:
    """
    {relative path: XML} for every question on the local copy of the remote
    main branch — the same set list_question_files() lists, read in TWO git
    calls in total rather than two per question (_read_blob_at_rev). Built
    for the dev UI's Question dropdown, which labels each option with its
    idnumber and tags (Michele, 2026-09-30): a bank of 40 questions read one
    by one would be ~80 git calls on every bank pick. No download — call
    fetch_bank() first if the local copy must be current.
    """
    root = _resolve_bank_root(bank_root)
    wanted = set(_list_xml_files_on_ref("origin/main", root, layout=layout))
    prefix = _layout_for(layout).root_folder + "/"
    # ls-tree line format: "<mode> <type> <sha>\t<path>"
    listing = _run(["git", "ls-tree", "-r", "origin/main", "--", prefix.rstrip("/")], cwd=root)
    sha_by_path = {}
    for line in listing.splitlines():
        info, _, path = line.partition("\t")
        relative = path[len(prefix):] if path.startswith(prefix) else None
        if relative in wanted:
            sha_by_path[relative] = info.split()[2]
    return _read_blobs(sha_by_path, root)


def read_all_review_marks(bank_root: Optional[str] = None) -> dict:
    """
    {question path: its review mark's text} for every mark on the local copy
    of the remote main (agents/question_review.py: reviews/<path>.json at
    the bank's root, issue #28), in two git calls, like
    read_all_question_files(). {} when the bank has none yet.
    """
    root = _resolve_bank_root(bank_root)
    folder = REVIEWS_FOLDER + "/"
    listing = _run(["git", "ls-tree", "-r", "origin/main", "--", REVIEWS_FOLDER], cwd=root)
    sha_by_path = {}
    for line in listing.splitlines():
        info, _, path = line.partition("\t")
        if path.startswith(folder) and path.endswith(".json"):
            sha_by_path[path[len(folder):-len(".json")]] = info.split()[2]
    return _read_blobs(sha_by_path, root)


def commit_review_mark(session: "EditingSession", relative_path: str, by: list, push: bool = True) -> bool:
    """
    Record that this exact question was approved (issue #28): its mark,
    written at reviews/<relative_path>.json and committed (and pushed,
    unless `push=False`) on the session's branch, so it goes into main with the question's PR. Called
    just before merge_pr() by the two roads that approve (Add to bank after
    a review, and from the editor). False, and nothing written, when the
    branch's XML can't be read as a question. Runs in the session's own
    worktree, like commit_progress().

    `push=False`: committed only, for the caller's one push before the
    merge (see commit_progress's `push`).
    """
    xml, _, _ = read_session_files(session, relative_path)
    mark = new_mark(xml, by)
    if mark is None:
        return False
    root = session.worktree_path
    _run(["git", "checkout", session.branch_name], cwd=root)
    mark_relative = mark_path(_validate_relative_path(relative_path, layout=session.layout))
    full_path = os.path.join(root, *mark_relative.split("/"))
    os.makedirs(os.path.dirname(_long_path(full_path)), exist_ok=True)
    with open(_long_path(full_path), "w", encoding="utf-8") as f:
        f.write(mark_text(mark))
    _run(["git", "add", mark_relative], cwd=root)
    _run(["git", "commit", "-m", _mark_said([relative_path], mark["by"])], cwd=root)
    if push:
        _push_branch(session.branch_name, root)
    return True


def push_if_ahead(session: "EditingSession") -> bool:
    """
    Push the session's branch when it holds commits origin doesn't have
    (left local with `push=False`), and only then: the check is local, the
    push a round trip to GitHub. True when it pushed. A branch origin
    doesn't have yet is pushed.
    """
    if not is_ahead(session):
        return False
    _push_branch(session.branch_name, session.worktree_path or session.bank_root)
    return True


def is_ahead(session: "EditingSession") -> bool:
    """True when the session's branch holds commits origin hasn't got, or origin hasn't got the branch (a local check)."""
    root = session.worktree_path or session.bank_root
    try:
        ahead = _run(["git", "rev-list", "--count", f"origin/{session.branch_name}..{session.branch_name}"], cwd=root)
    except RuntimeError:
        return True
    return ahead.strip() != "0"


def commit_review_marks_on_branch(branch_name: str, xml_by_path: dict, by: list,
                                  bank_root: Optional[str] = None) -> int:
    """
    The same as commit_review_mark(), for a draft with no session open that
    may hold several questions: one commit on `branch_name`, pushed, with a
    mark for each question in `xml_by_path` ({path: its XML}). Returns how
    many marks were written (0: nothing committed). In progress's Add to bank
    doesn't push them apart: they go up with the merge (merge_branch_to_main's
    `reviewed`).
    """
    root = _resolve_bank_root(bank_root)
    _run(["git", "fetch", "origin", branch_name], cwd=root)
    commit, written = _with_review_marks(f"origin/{branch_name}", xml_by_path, by, root)
    if written:
        _run(["git", "push", "origin", f"{commit}:refs/heads/{branch_name}"], cwd=root)
    return written


def _mark_said(paths: list, by: list) -> str:
    """The mark's line in the bank's history. A person who pressed Add to bank reviewed nothing: "Reviewed", said of a lecturer who hadn't, cost trust (T28, 2026-12-30)."""
    return f"{'Reviewed' if 'planner' in by else 'Added to the bank'}: {', '.join(paths)} ({' and '.join(by)})"


def _with_review_marks(rev: str, xml_by_path: dict, by: list, root: str) -> tuple:
    """
    (commit, how many marks): `rev` with a review mark for each question, one commit on top of it made on git's
    objects alone, in an index of its own: no copy of the bank, no working folder touched (2026-12-30: a copy of the
    whole bank was made for it, the longest part of adding a draft). `rev`'s own commit when there is none to write.
    """
    head = _run(["git", "rev-parse", f"{rev}^{{commit}}"], cwd=root)
    marks = {path: mark for path, mark in ((p, new_mark(x, by)) for p, x in xml_by_path.items()) if mark}
    if not marks:
        return head, 0
    with tempfile.TemporaryDirectory(prefix="stack-marks-") as folder:
        env = {**os.environ, "GIT_INDEX_FILE": os.path.join(folder, "index")}

        def git(*args: str, text: str = "") -> str:
            done = subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=root, input=text.encode(),
                                  capture_output=True, env=env)
            if done.returncode != 0:
                raise RuntimeError(f"Command failed: git {' '.join(args)}\n{done.stderr.decode('utf-8', 'replace').strip()}")
            return done.stdout.decode().strip()
        git("read-tree", head)
        for path, mark in marks.items():
            blob = git("hash-object", "-w", "--stdin", text=mark_text(mark))
            git("update-index", "--add", "--cacheinfo", f"100644,{blob},{mark_path(path)}")
        tree = git("write-tree")
    said = _mark_said(sorted(marks), next(iter(marks.values()))["by"])
    return _run(["git", "commit-tree", tree, "-p", head, "-m", said], cwd=root), len(marks)


def _read_blobs(sha_by_path: dict, root: str) -> dict:
    """{key: text} for each git blob sha in `sha_by_path`, in one `git cat-file --batch` call."""
    if not sha_by_path:
        return {}
    # `cat-file --batch` answers each sha on stdin with "<sha> blob <size>\n",
    # then exactly <size> bytes, then "\n". Bytes, not text: the size counts
    # bytes, so the content is cut before it is decoded (as UTF-8, see _run).
    request = "".join(sha + "\n" for sha in sha_by_path.values()).encode()
    result = subprocess.run(["git", "cat-file", "--batch"], cwd=root, input=request, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"Command failed: git cat-file --batch\n{result.stderr.decode('utf-8', 'replace').strip()}")
    output, position, contents = result.stdout, 0, {}
    for relative in sha_by_path:
        header_end = output.index(b"\n", position)
        size = int(output[position:header_end].split()[2])
        # .strip(): the same text read_question_file() returns (_run strips).
        contents[relative] = output[header_end + 1:header_end + 1 + size].decode("utf-8").strip()
        position = header_end + 1 + size + 1
    return contents


def question_file_exists(relative_path: str, bank_root: Optional[str] = None, layout: str = "native") -> bool:
    """
    Whether a question file already exists at relative_path on the remote
    main branch — used when saving a brand-new question, to catch a
    user-chosen path that would silently collide with something real.
    """
    try:
        read_question_file(relative_path, bank_root=bank_root, layout=layout)
        return True
    except ValueError:
        return False


# --- Reserving a brand-new question's path (log 2026-10-22, end of day) ---
#
# WHY: on 2026-10-20 six parallel runs with the same replies made two pairs of
# drafts on the same paths (Test bank PRs #142/#143 and #145/#144); the second of
# each pair conflicted at merge. question_file_exists() reads only main, so a draft
# still in progress never counted, and the uuid in the branch name let both push.
# Now the name is checked against main AND the drafts in progress, under a lock
# held until the new draft's stub is pushed and its PR open (commit_progress does
# both on the first commit), and a taken name gets "_2" (Michele's call, so a batch
# can run unattended). The lock covers threads of one server and separate processes
# on one machine; two machines picking the same name within the same few seconds
# are not covered (the PR then shows the conflict, as before).

_PR_LIST_LIMIT = "1000"  # gh pr list stops at 30 without --limit
_YOUNG_DRAFT_SECONDS = 30 * 60  # a draft with no PR yet still holds its name this long (Michele, 2026-10-22)
_STALE_LOCK_SECONDS = 10 * 60   # a lock file older than this was left by a crash, whoever it names
_LOCK_WAIT_SECONDS = 180
_LOCK_FILE_NAME = "stack-agents-new-question.lock"
_LOCKED_CALL_TIMEOUT_SECONDS = 120  # each git/gh call made while the lock is held (see _run)
_thread_locks: dict = {}
_thread_locks_guard = threading.Lock()
# True on the thread (context) holding a bank's reservation lock: _run then times its calls.
_holding_reservation_lock = contextvars.ContextVar("holding_reservation_lock", default=False)


def _paths_held_by_drafts(root: str, layout: str = "native") -> set:
    """
    Question paths on draft branches still in progress: a `question-edit/` branch
    with an open PR, or with no PR yet but a newest commit under 30 minutes old.
    A draft whose PR was closed stops holding its name (the closed #143/#144 must
    not block it forever), and no branch is deleted for this. If the host can't be
    asked about PRs, every draft branch counts: refusing a name wrongly costs a
    "_2", missing a clash costs a conflicted PR.
    """
    _run(["git", "fetch", "origin", "--prune"], cwd=root)
    refs = _run(["git", "for-each-ref", "--format=%(refname:short) %(committerdate:unix)",
                 "refs/remotes/origin/question-edit/"], cwd=root)
    try:
        raw = _run(["gh", "pr", "list", "--state", "open", "--limit", _PR_LIST_LIMIT, "--json", "headRefName"],
                   cwd=root)
        open_branches = {pr["headRefName"] for pr in (json.loads(raw) if raw else [])}
    except RuntimeError:
        open_branches = None
    now = time.time()
    held = set()
    for line in refs.splitlines():
        ref, _, stamp = line.strip().rpartition(" ")
        if not ref:
            continue
        branch = ref[len("origin/"):] if ref.startswith("origin/") else ref
        young = stamp.isdigit() and now - int(stamp) < _YOUNG_DRAFT_SECONDS
        if open_branches is None or branch in open_branches or young:
            held.update(_list_xml_files_on_ref(ref, root, layout=layout))
    return held


def _numbered_path(path: str, number: int) -> str:
    """`cat/name/name.xml` -> `cat/name_2/name_2.xml` (folder per question); `cat/name.xml` -> `cat/name_2.xml`."""
    folder, file_name = posixpath.split(path)
    stem = file_name[:-len(".xml")] if file_name.endswith(".xml") else file_name
    new_stem = f"{stem}_{number}"
    parent, last = posixpath.split(folder)
    if last == stem:
        return posixpath.join(parent, new_stem, f"{new_stem}.xml")
    return posixpath.join(folder, f"{new_stem}.xml")


def free_question_path(relative_path: str, taken: set) -> str:
    """`relative_path`, or its first `_2`, `_3`, ... variant not in `taken`."""
    path, number = relative_path, 2
    while path in taken:
        path, number = _numbered_path(relative_path, number), number + 1
    return path


def _lock_file_path(root: str) -> str:
    common = _run(["git", "rev-parse", "--git-common-dir"], cwd=root).strip()
    return os.path.join(common if os.path.isabs(common) else os.path.join(root, common), _LOCK_FILE_NAME)


def _process_alive(pid: int) -> bool:
    """
    Whether process `pid` still runs on this machine. On Windows by asking
    for its exit code: os.kill(pid, 0) there would END the process, not test it.
    """
    if pid <= 0:
        return False
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5  # access denied: it exists, it's someone else's
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259  # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _read_lock_file(lock_path: str) -> Optional[str]:
    """The lock file's content ("<pid> <token>"), None when it is gone or unreadable."""
    try:
        with open(lock_path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def _lock_is_stale(lock_path: str, content: str) -> bool:
    """
    Whether a lock file another holder left can be broken: the process it
    names is gone (a killed run, a restarted server), or this process, which
    holds the bank's thread lock, so no thread of it owns the file; or it is
    older than _STALE_LOCK_SECONDS whoever it names (a reused process id, an
    old-style empty file).
    """
    pid_text = content.split(" ", 1)[0] if content else ""
    if pid_text.isdigit():
        pid = int(pid_text)
        if pid == os.getpid() or not _process_alive(pid):
            return True
    try:
        return time.time() - os.path.getmtime(lock_path) > _STALE_LOCK_SECONDS
    except OSError:
        return False


@contextlib.contextmanager
def _new_question_lock(root: str):
    """
    One reservation at a time per bank: a thread lock for this process, a
    lock file in the clone's .git for the others. The file holds this
    process's id and a token of this hold (C6 of the review of 2026-10-22):
    a file whose process is gone is broken at once, not after 10 minutes, and
    on the way out only a file still holding our own token is removed, so a
    holder whose stale file was broken never deletes the next owner's.
    """
    # Keyed by the lock file, so the shared clone and its worktrees (one .git) share one thread lock:
    # keyed by `root`, a worktree's thread would take this process's own file for a stale one.
    lock_path = _lock_file_path(root)
    key = os.path.normcase(os.path.abspath(lock_path))
    with _thread_locks_guard:
        thread_lock = _thread_locks.setdefault(key, threading.Lock())
    with thread_lock:
        mine = f"{os.getpid()} {uuid.uuid4().hex}"
        deadline = time.monotonic() + _LOCK_WAIT_SECONDS
        while True:
            try:
                descriptor = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                content = _read_lock_file(lock_path)
                if content is None:
                    continue  # removed by its owner in the meantime
                if _lock_is_stale(lock_path, content):
                    # Removed only if it still holds what was judged stale: another waiter
                    # may have broken it and taken the lock in the meantime.
                    if _read_lock_file(lock_path) == content:
                        try:
                            os.remove(lock_path)
                        except OSError:
                            pass
                    continue
                if time.monotonic() > deadline:
                    raise RuntimeError(
                        "Another run has been using this bank (a new question's name, a push or a merge) "
                        "for over 3 minutes; try again.")
                time.sleep(0.2)
                continue
            with os.fdopen(descriptor, "w", encoding="utf-8") as f:
                f.write(mine)
            break
        held = _holding_reservation_lock.set(True)
        try:
            yield
        finally:
            _holding_reservation_lock.reset(held)
            if _read_lock_file(lock_path) == mine:
                try:
                    os.remove(lock_path)
                except OSError:
                    pass


@contextlib.contextmanager
def _bank_writes_take_turns(root: str):
    """
    One push or merge at a time per bank, under the same lock as a new
    question's name (finding 2 of the live batch test, 2026-10-22: Q2's merge
    and Q3's push ran in the same second on one clone, and Q3's push failed).
    A thread already holding the lock (a new question's first push, inside
    reserved_new_question_path) just goes on: the lock isn't reentrant.
    `root` may be the shared clone or one of its worktrees.
    """
    if _holding_reservation_lock.get():
        yield
        return
    with _new_question_lock(root):
        yield


class DraftChangedElsewhere(RuntimeError):
    """A colleague saved this draft while this copy was writing it, and both changed the same lines (issue #43)."""


def _push_branch(branch_name: str, cwd: str) -> None:
    """
    Push a draft's branch to origin, taking turns with the bank's other pushes and merges.

    A COLLEAGUE PUSHED FIRST (issue #43, the blind team's second day, 2026-11-01): two people's
    assistants built the same draft, and the second push was refused ("fetch first") on every try,
    since nothing took the colleague's commits in. Now a refused push downloads the draft, catches up
    with it (_catch_up_with_origin, in the folder the branch is checked out in: `cwd` may be the
    shared clone) and pushes again. A real clash raises DraftChangedElsewhere, in plain words.
    """
    with _bank_writes_take_turns(cwd):
        try:
            _run(["git", "push", "-u", "origin", branch_name], cwd=cwd)
            return
        except RuntimeError as exc:
            if "[rejected]" not in str(exc):
                raise
        _run(["git", "fetch", "origin", branch_name], cwd=cwd)
        clash = _catch_up_with_origin(branch_name, worktree_of_branch(cwd, branch_name) or cwd)
        if clash:
            raise DraftChangedElsewhere(clash)
        _run(["git", "push", "-u", "origin", branch_name], cwd=cwd)


def _git_succeeds(args: list, cwd: str) -> bool:
    """True when the git command exits 0: for git's yes/no questions (is-ancestor), which answer by exit code."""
    return subprocess.run(["git", *args], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True).returncode == 0


def _catch_up_with_origin(branch_name: str, worktree: str) -> str:
    """
    Bring the draft checked out in `worktree` up to the remote's copy, already downloaded (issue #43):
    level or ahead, nothing to do; behind, it moves up to the colleague's commits; both moved, this
    copy's commits are replayed on top of theirs. "" in all these. When both changed the same lines,
    this copy's commits are kept on this computer (a local ref, refs/kept/..., never pushed), the
    draft takes the colleague's version, so carrying on starts from it, and the plain words saying so
    are returned.
    """
    remote = f"origin/{branch_name}"
    if _git_succeeds(["merge-base", "--is-ancestor", remote, "HEAD"], worktree):
        return ""
    if _git_succeeds(["merge-base", "--is-ancestor", "HEAD", remote], worktree):
        _run(["git", "merge", "--ff-only", remote], cwd=worktree)
        return ""
    try:
        _run(["git", "rebase", remote], cwd=worktree)
        return ""
    except RuntimeError:
        _git_succeeds(["rebase", "--abort"], worktree)
    kept = f"refs/kept/{branch_name}/{time.strftime('%Y%m%d-%H%M%S')}"
    _run(["git", "update-ref", kept, "HEAD"], cwd=worktree)
    who, _, when = _run(["git", "log", "-1", "--format=%an%x09%cI", remote], cwd=worktree).strip().partition("\t")
    _run(["git", "reset", "--hard", remote], cwd=worktree)
    return (f"{who} saved a newer version of this draft at {when[11:16]} while this one was being written, and "
            f"both changed the same question. The draft now has {who}'s version, and nothing of theirs was "
            f"overwritten; this run's work is kept on this computer ({kept}). Carry on from their version, or "
            f"ask for your changes again.")


@contextlib.contextmanager
def reserved_new_question_path(relative_path: str, bank_root: Optional[str] = None, layout: str = "native"):
    """
    Yield the path a brand-new question will really be created at: `relative_path`,
    or `_2`, `_3`, ... when main or a draft in progress already has it. Create the
    draft (start_editing_session + its first commit_progress, or
    create_new_question_stub) INSIDE the block: the lock is held until it exits, so
    the next run sees this draft. Callers still refuse a path already on main first,
    as before (it may mean the person meant to edit that question).
    """
    root = _resolve_bank_root(bank_root)
    with _new_question_lock(root):
        taken = _paths_held_by_drafts(root, layout) | set(list_question_files(root, layout=layout, fetch=False))
        yield free_question_path(relative_path, taken)


def read_question_metadata(relative_path: str, bank_root: Optional[str] = None, layout: str = "native") -> str:
    """
    Read a question's metadata (.md) file as of the remote main branch —
    the companion to read_question_file() for the XML. Returns "" (not an
    error) if no metadata file exists yet, since older questions predating
    the metadata feature simply won't have one, and that's a normal state
    to handle rather than a failure.
    """
    root = _resolve_bank_root(bank_root)
    root_folder = _layout_for(layout).root_folder
    safe_relative = _validate_relative_path(_logs_path_for(relative_path), layout=layout)
    _run(["git", "fetch", "origin", "main"], cwd=root)
    try:
        return _read_blob_at_rev("origin/main", f"{root_folder}/{safe_relative}", root)
    except RuntimeError:
        return ""


def read_question_plan(relative_path: str, bank_root: Optional[str] = None, layout: str = "native") -> str:
    """
    Read a question's current-state plan (.plan.md) file as of the remote
    main branch (see agents/question_plan.py) — the third per-question
    file, alongside the XML and the metadata log. Returns "" if none
    exists yet, same tolerant-of-missing behavior as
    read_question_metadata() (a question predating this feature, or one
    whose session was never approved/merged, simply won't have one).

    Also "" when the file holds only the boilerplate a new question starts
    with (is_placeholder_plan(), 2026-10-13): that note is no description,
    and passing it on would make the Planner skip reconstructing a real one
    and the Concierge quote the note as if it were the question's
    description.
    """
    root = _resolve_bank_root(bank_root)
    root_folder = _layout_for(layout).root_folder
    safe_relative = _validate_relative_path(_description_path_for(relative_path), layout=layout)
    _run(["git", "fetch", "origin", "main"], cwd=root)
    try:
        return _plan_or_nothing(_read_blob_at_rev("origin/main", f"{root_folder}/{safe_relative}", root))
    except RuntimeError:
        return ""


# === The plan file while a draft exists (issue #6 part B, 2026-10-13) ========
#
# Michele's decision: the plan and the question's description are ONE file
# (the one _description_path_for() names). While a draft exists, the file on
# the draft's branch holds the working plan: the Planner saves its drafts
# there (save_plan_draft), finalize_plan and a review's revised plan write it
# too, and the person edits it by hand in the web app's plan editor. Once the
# question is added to the bank, the Planner rewrites it as the description
# (describe_final_question), exactly as before. The helpers below are the
# only way the pipeline and the web app read or write it, so the path always
# comes from the layout (native or gitsync) and never from a hardcoded folder.


def _plan_or_nothing(text: str) -> str:
    """
    The plan text as read, or "" when it is the placeholder: the boilerplate
    a new question's plan file starts with is a note, never a plan, so every
    reader here treats it as nothing (agents/question_plan.py's
    is_placeholder_plan(), the one test of that, imported above).
    """
    return "" if is_placeholder_plan(text) else text


def read_branch_plan(session: EditingSession, relative_path: str) -> str:
    """
    The plan file as it is on `session`'s branch: "" when the branch has no
    plan file, or only the placeholder. Read from git (the branch's last
    commit), like read_session_files(), so a hand save committed by another
    process is seen as soon as it lands, whatever is checked out.
    """
    root_folder = _layout_for(session.layout).root_folder
    plan_relative = _validate_relative_path(_description_path_for(relative_path), layout=session.layout)
    try:
        text = _read_blob_at_rev(session.branch_name, f"{root_folder}/{plan_relative}", session.bank_root)
    except RuntimeError:
        return ""
    return _plan_or_nothing(text)


def read_plan_at(bank_root: str, layout: str, relative_path: str, ref: Optional[str], fetch: bool = True) -> str:
    """
    The plan file of `relative_path` at `ref`: "" for none, or only the
    placeholder. Built for the web app's plan editor, which reads either a
    draft's branch or the bank itself.

    `ref` None or "main" reads the bank as it is on GitHub (origin/main,
    fetched first, the same read as read_question_plan()). Any other value
    is a branch name, read from the local clone first (a save made from
    this computer is there before anything else) and from origin's copy of
    it when the clone has no such branch, or when origin's copy is ahead of
    the local one: a fetch moves only origin/<branch>, so after someone
    else pushed to the draft the local branch is stale, and a save checked
    against it would overwrite their push (second review of 2026-10-13).
    `fetch=False`: the bank was fetched a moment ago, for several questions at once.
    """
    root_folder = _layout_for(layout).root_folder
    plan_relative = _validate_relative_path(_description_path_for(relative_path), layout=layout)
    path = f"{root_folder}/{plan_relative}"
    if ref in (None, "", "main", "origin/main"):
        if fetch:
            _run(["git", "fetch", "origin", "main"], cwd=bank_root)
        revisions = ["origin/main"]
    elif _is_strictly_behind(ref, f"origin/{ref}", bank_root):
        revisions = [f"origin/{ref}"]
    else:
        revisions = [ref, f"origin/{ref}"]
    for revision in revisions:
        try:
            return _plan_or_nothing(_read_blob_at_rev(revision, path, bank_root))
        except RuntimeError:
            continue
    return ""


def _is_strictly_behind(local: str, remote: str, cwd: str) -> bool:
    """True when both refs exist, differ, and `local` is an ancestor of `remote` (the remote is ahead)."""
    try:
        local_sha = _run(["git", "rev-parse", "--verify", local], cwd=cwd).strip()
        if local_sha == _run(["git", "rev-parse", "--verify", remote], cwd=cwd).strip():
            return False
        _run(["git", "merge-base", "--is-ancestor", local, remote], cwd=cwd)
        return True
    except RuntimeError:
        return False


def commit_plan(session: EditingSession, relative_path: str, plan: str, message: str) -> None:
    """
    Write `plan` as the question's plan file on `session`'s branch: one
    commit, pushed (and the branch's PR opened if it has none, like every
    commit_progress() call). Only the plan file changes: the question's XML
    is written back exactly as it already is on the branch (commit_progress
    always writes the XML; giving it the branch's own copy keeps it as it
    is), and the metadata log is left alone.

    Nothing is committed when the branch already holds this exact plan: git
    refuses an empty commit, and "saved" is already true.
    """
    on_branch = read_branch_plan(session, relative_path)
    if on_branch.strip() and on_branch.strip() == plan.strip():
        return
    xml, _metadata, _fields = read_session_files(session, relative_path)
    commit_progress(session, relative_path, xml, message, plan_content=plan.rstrip() + "\n")


def read_session_files(session: EditingSession, relative_path: str,
                       bank_root: Optional[str] = None) -> tuple:
    """
    Read a question's current XML, metadata, and fields as of the
    SESSION'S OWN BRANCH — not main. This is the read every agent uses
    DURING an active editing session: the work-in-progress lives on the
    session branch (each passing round is committed there), and main only
    ever holds finished, merged questions — so reading from main
    mid-session would show stale content and miss what the previous agent
    in this same session just did.

    Returns (xml_content, metadata_content, fields_content).
    metadata_content is "" if the branch has no metadata file yet (e.g. a
    question from before that feature existed); fields_content is "" the
    same way for a question that predates the folder-per-question layout
    (2026-07-17) — see agents/retrieved_authoring.py's legacy-question
    handling for how Author is asked to bootstrap one. Reads via
    `git show <branch>:...` so it reflects the branch's latest COMMITTED
    state regardless of what's checked out in the working tree, matching
    read_question_file()'s "read from git, not the working tree" approach.
    """
    root = bank_root or session.bank_root
    root_folder = _layout_for(session.layout).root_folder
    xml_relative = _validate_relative_path(relative_path, layout=session.layout)
    md_relative = _validate_relative_path(_logs_path_for(relative_path), layout=session.layout)
    fields_relative = _validate_relative_path(_fields_path_for(relative_path), layout=session.layout)
    branch = session.branch_name

    xml_content = _read_blob_at_rev(branch, f"{root_folder}/{xml_relative}", root)
    try:
        metadata_content = _read_blob_at_rev(branch, f"{root_folder}/{md_relative}", root)
    except RuntimeError:
        metadata_content = ""
    try:
        fields_content = _read_blob_at_rev(branch, f"{root_folder}/{fields_relative}", root)
    except RuntimeError:
        fields_content = ""
    return xml_content, metadata_content, fields_content


def _worktrees_container(registry_root: str) -> str:
    """
    Where every session's dedicated worktree lives: a sibling directory
    next to the registered clone, never inside it — keeping worktrees out
    of `registry_root`'s own working tree means `git status` in the
    registered clone never shows them as clutter, and there's no risk of
    one being mistaken for tracked content.
    """
    return registry_root.rstrip("/\\") + "-worktrees"


def _worktree_dir_for(registry_root: str, branch_name: str) -> str:
    """
    The deterministic directory a given branch's worktree lives in —
    derived purely from the branch name, so recovering from a crash never
    needs anything beyond the branch name itself.

    SHORT AND FIXED-LENGTH ON PURPOSE, not the branch name embedded
    verbatim: confirmed live, 2026-07-21 — a real worktree checkout failed
    outright with git's own "Filename too long", on ordinary, already-
    reasonable per-question files (e.g. `<topic>_description.md`, well
    within the existing folder-per-question convention — not just the
    genuinely-oversized legacy raw-export filenames a bank might also
    contain). The old version of this function embedded the ENTIRE branch
    name — "question-edit/" + up to a 40-char slug (_SLUG_MAX_LENGTH) +
    "-" + a timestamp + "-" + a uuid8, up to ~80 characters — into the
    worktree's own directory name, on top of the registered clone's own
    (already long) path. That alone ate most of Windows' ~260-character
    MAX_PATH budget before a single file's own relative path even
    started (measured directly: as little as ~109 characters were left
    for `questions/<folder>/<file>` in the worst case — see
    PROJECT_LOG.md for the full numbers). This directory is a purely
    internal implementation detail (see _worktrees_container()'s own
    docstring — nobody browses it by hand), so it doesn't need to
    preserve the branch name's full length to stay useful: a fixed, short
    hash keeps this deterministic (same branch always maps to the same
    directory, preserving crash-recovery reuse — see _ensure_worktree())
    and collision-safe in practice (16 hex characters = 64 bits, plenty
    for this project's actual session volumes), while giving back nearly
    all of that ~80 characters to the content path instead. A short,
    truncated prefix of the branch's own descriptive part is kept ahead
    of the hash purely so a directory listing still hints at which
    question a worktree belongs to — not load-bearing for anything.
    """
    digest = hashlib.sha256(branch_name.encode("utf-8")).hexdigest()[:16]
    readable_prefix = branch_name.split("/", 1)[-1][:16].rstrip("-")
    return os.path.join(_worktrees_container(registry_root), f"{readable_prefix}-{digest}")


def _find_worktree_for_branch(registry_root: str, branch_name: str) -> Optional[str]:
    """
    The path git already has `branch_name` checked out at, via `git
    worktree list`, or None if no worktree currently holds it. Used by
    _ensure_worktree() to detect a crash-recovery case: a worktree from an
    earlier, crashed run that's still on disk and still perfectly usable.

    Normalized via os.path.normpath: `git worktree list --porcelain`
    always emits forward-slash paths, even on Windows, while every path
    this module builds itself (_worktree_dir_for, via os.path.join) uses
    the OS-native separator — confirmed directly, comparing the two
    without normalizing made a freshly-created worktree and the "same"
    one found later via this function compare unequal on Windows.
    """
    listing = _run(["git", "worktree", "list", "--porcelain"], cwd=registry_root)
    current_path = None
    for line in listing.splitlines():
        if line.startswith("worktree "):
            current_path = os.path.normpath(line[len("worktree "):])
        elif line == f"branch refs/heads/{branch_name}":
            return current_path
    return None


def worktree_of_branch(bank_root: str, branch_name: str) -> Optional[str]:
    """
    The folder `branch_name` is checked out in for this bank, as git itself
    lists it, or None when no worktree holds it (or the folder is gone).
    What a hand-edit save checks a record's worktree_path against, rather
    than trusting a folder the page sent back (agents/app_service.py's
    _verified_session, 2026-10-07).
    """
    path = _find_worktree_for_branch(bank_root, branch_name)
    return path if path and os.path.isdir(path) else None


def _ensure_worktree(registry_root: str, branch_name: str, create_new: bool) -> str:
    """
    Create — or, recovering from an earlier crash, reuse — the dedicated
    worktree for `branch_name`, and return its path. This is what lets two
    sessions run at once against the same bank: each gets its own
    checkout, so one session's commit_progress() checking out its branch
    never disturbs another session's in-flight round (see EditingSession's
    docstring for the full reasoning).

    `create_new=True` (start_editing_session): the branch doesn't exist
    yet — created fresh off `origin/main`. `create_new=False`
    (resume_editing_session): the branch already exists, either as a
    local branch (a worktree existed once and this reuses/recreates it)
    or only on origin (this machine has never worked on it before).

    CRASH RECOVERY, NOT JUST THE HAPPY PATH: given how often a run can die
    mid-session (see PROJECT_LOG.md), the ordinary case here is resuming
    after a crash, not after a clean shutdown — so this treats that as the
    expected case, not a rare fallback branch:
      - If git already has this branch checked out somewhere AND that
        directory still exists on disk, that's an earlier run's own
        worktree — reuse it as-is, uncommitted changes and all (the crash
        happened mid-round, before anything passed the STACK-API check
        and got committed, so there's nothing to lose — see
        commit_progress()'s docstring on why only passing rounds commit).
      - If git still THINKS the branch is checked out somewhere but that
        directory is gone (the process died mid-`git worktree add`, or
        someone deleted the folder by hand), `git worktree prune` clears
        the stale administrative record so a fresh `add` below can
        succeed instead of failing with "already checked out".
    """
    existing = _find_worktree_for_branch(registry_root, branch_name)
    if existing is not None:
        if os.path.isdir(existing):
            return existing
        _run(["git", "worktree", "prune"], cwd=registry_root)

    # Windows' classic ~260-character MAX_PATH limit makes `git worktree add`
    # fail outright ("Filename too long") on any branch whose tree still
    # contains a pre-cleanup long filename — confirmed live, 2026-07-22 (see
    # PROJECT_LOG.md): resuming a branch forked before the
    # shorten-long-legacy-filenames chore was merged crashed the whole
    # pipeline over this one git setting. core.longpaths is purely permissive
    # (it only allows longer paths; nothing depends on paths staying short)
    # and local to this one clone, so it's set unconditionally here — cheap,
    # idempotent, and safe to repeat on every call — rather than only
    # reacted to after a crash.
    _run(["git", "config", "core.longpaths", "true"], cwd=registry_root)

    # Same idea, second per-clone setting: the import-safe pre-commit hook
    # (agents/bank_hooks.py). Git never shares hooks through a clone, so a
    # colleague's clone of a bank has none until something installs it; doing
    # it here means every bank the pipeline edits gets it (2026-09-25).
    # Installing in the main clone covers every worktree of it. Never allowed
    # to stop a session: this is a guard for hand-made commits, and the
    # pipeline's own writes are made import-safe by commit_progress() anyway.
    try:
        install_hook(registry_root)
    except (OSError, subprocess.CalledProcessError) as e:
        print(f"warning: could not install the import-safe pre-commit hook in {registry_root}: {e}", file=sys.stderr)

    path = _worktree_dir_for(registry_root, branch_name)
    os.makedirs(_worktrees_container(registry_root), exist_ok=True)
    if create_new:
        # Always off origin/main: a bank's default branch is required to be
        # main (see CLAUDE.md), and no caller has ever branched off anything
        # else — the configurable base_ref this used to take was removed
        # 2026-08-10 as an untested, unused parameter on a real git call.
        _run(["git", "worktree", "add", "-b", branch_name, path, "origin/main"], cwd=registry_root)
    else:
        local_branches = _run(["git", "branch", "--list", branch_name], cwd=registry_root)
        if local_branches.strip():
            _run(["git", "worktree", "add", path, branch_name], cwd=registry_root)
        else:
            _run(["git", "worktree", "add", "-b", branch_name, path, f"origin/{branch_name}"], cwd=registry_root)
    return path


def _remove_worktree(registry_root: str, worktree_path: str) -> None:
    """
    Remove a session's dedicated worktree, tolerating it already being
    gone — called from merge_pr()/close_pr()/delete_branch() (the branch
    can't be deleted while a worktree still has it checked out) and from
    prune_stale_worktrees(), which can legitimately race with one of
    those. `--force` because a crashed session can easily leave
    uncommitted changes sitting in the worktree (see _ensure_worktree()'s
    docstring) — nothing of value is ever there, since only passing
    rounds get committed.
    """
    try:
        _run(["git", "worktree", "remove", "--force", worktree_path], cwd=registry_root)
    except RuntimeError as e:
        if "not a working tree" not in str(e) and "No such file or directory" not in str(e):
            raise


def start_editing_session(
    relative_path: Optional[str] = None, bank_root: Optional[str] = None, layout: str = "native",
) -> tuple:
    """
    Start a new editing session: read the existing file's content (if
    `relative_path` is given — None means a brand-new question, nothing to
    read), and create a dedicated branch and worktree off the latest main.

    `layout` is recorded on the returned session (see EditingSession) so
    every later read/write against it — read_session_files(),
    commit_progress(), the folder-migration decision in
    reserve_editing_session_for_edit() — stays consistent with the bank it
    was actually opened against, without the caller having to pass it
    again at every step.

    Returns (session, existing_content) — existing_content is None for a
    brand-new question.
    """
    root = _resolve_bank_root(bank_root)

    existing_content = None
    if relative_path is not None:
        existing_content = read_question_file(relative_path, bank_root=root, layout=layout)

    # Just a fetch, not a checkout: `root` (the shared registered clone)
    # never needs to be ON main locally for this — the new worktree below
    # is created directly from `origin/main`, so two sessions starting at
    # the same moment never contend for a single checked-out branch here.
    _run(["git", "fetch", "origin", "main"], cwd=root)

    slug = _slugify(relative_path or "new-question")
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    # A short random suffix, not just the timestamp: two sessions on the
    # same question starting within the same second used to be safe only
    # because nothing actually ran two sessions at once — now that
    # concurrent sessions are the point (see EditingSession's docstring),
    # a second-resolution timestamp alone WILL collide, and
    # `git worktree add -b` fails outright on a branch name that already
    # exists. uuid4 costs nothing and makes a collision impossible rather
    # than just unlikely.
    unique_suffix = uuid.uuid4().hex[:6]
    branch_name = f"question-edit/{slug}-{timestamp}-{unique_suffix}"
    worktree_path = _ensure_worktree(root, branch_name, create_new=True)

    session = EditingSession(
        branch_name=branch_name, relative_path=relative_path, bank_root=root, worktree_path=worktree_path,
        layout=layout,
    )
    return session, existing_content


def _list_xml_files_on_ref(ref: str, root: str, layout: str = "native") -> list:
    """
    Every question .xml path (relative to the bank's root folder — see
    BankLayout) that exists on `ref` (a branch or commit-ish). Excludes
    any filename BankLayout.excluded_filenames flags as not really a
    question — for a gitsync bank, its own `gitsync_category.xml` markers.
    """
    root_folder = _layout_for(layout).root_folder
    excluded_filenames = _layout_for(layout).excluded_filenames
    output = _run(["git", "ls-tree", "-r", "--name-only", ref, "--", root_folder], cwd=root)
    prefix = root_folder + "/"
    return [
        line[len(prefix):] for line in output.splitlines()
        if line.startswith(prefix) and line.endswith(".xml")
        and os.path.basename(line) not in excluded_filenames
    ]


def list_unfinished_sessions(bank_root: Optional[str] = None, layout: str = "native", fetch: bool = True) -> list:
    """
    List every open PR against the question bank — sessions that were
    started but never merged or closed. Lets the Concierge answer "which
    questions are unfinished" and offer to resume one via
    resume_editing_session(), instead of starting a fresh branch for
    something already in progress. `fetch=False` skips the git download
    (see fetch_bank()); the open-PR list itself always asks the host.
    """
    root = _resolve_bank_root(bank_root)
    if fetch:
        _run(["git", "fetch", "origin"], cwd=root)
    raw = _run(["gh", "pr", "list", "--state", "open", "--limit", _PR_LIST_LIMIT, "--json", "headRefName,title,url"], cwd=root)
    prs = json.loads(raw) if raw else []

    sessions = []
    for pr in prs:
        branch_name = pr["headRefName"]
        relative_paths = _list_xml_files_on_ref(f"origin/{branch_name}", root, layout=layout)
        sessions.append(UnfinishedSession(
            branch_name=branch_name, title=pr["title"], pr_url=pr["url"], relative_paths=relative_paths,
        ))
    return sessions


def branch_exists_on_origin(branch_name: str, bank_root: Optional[str] = None) -> bool:
    """Is there a branch of exactly this name on the bank's GitHub repo? Asks the host itself (one ls-remote), not the local copy."""
    root = _resolve_bank_root(bank_root)
    return bool(_run(["git", "ls-remote", "--heads", "origin", f"refs/heads/{branch_name}"], cwd=root).strip())


def questions_changed_on_branch(
    branch_name: str, bank_root: Optional[str] = None, layout: str = "native", fetch: bool = True,
) -> list:
    """
    Which question(s) an open branch is actually about — every question
    .xml path (relative to the bank's root folder — see BankLayout) whose own file, or one of its
    companion files (metadata log, description, fields — see
    _logs_path_for and friends), differs between the branch and `main`.

    WHY NOT UnfinishedSession.relative_paths: a branch carries the WHOLE
    bank (nothing is ever deleted from a branch — see
    agents/planned_authoring.py's _resolve_resumed_relative_path), so that
    list names every question in the bank, not the one this branch works
    on. Even a branch that has only just been reserved shows up here: a
    reservation commits a real metadata entry (reserve_editing_session_for_edit),
    so the companion file differs from main's. Built 2026-09-09 for the
    dev UI's "go straight to the Planner" jump (agents/planned_authoring.py's
    resolve_navigation), which needs to know whether a picked question has
    an open session, and which one. `layout` (2026-09-15, folded in when
    the gitsync-bank support merged) picks the root folder, so a gitsync
    bank's branches are matched under top/ rather than looking empty.
    `fetch=False` skips the download (see fetch_bank()).
    """
    root = _resolve_bank_root(bank_root)
    root_folder = _layout_for(layout).root_folder
    prefix = root_folder + "/"
    if fetch:
        _run(["git", "fetch", "origin", "main", branch_name], cwd=root)
    changed = _run(
        ["git", "diff", "--name-only", f"origin/main...origin/{branch_name}", "--", root_folder], cwd=root,
    )
    changed_files = {
        line[len(prefix):] for line in changed.splitlines() if line.startswith(prefix)
    }
    if not changed_files:
        return []
    matched = []
    for xml_path in _list_xml_files_on_ref(f"origin/{branch_name}", root, layout=layout):
        companions = {
            xml_path, _logs_path_for(xml_path), _description_path_for(xml_path), _fields_path_for(xml_path),
        }
        if companions & changed_files:
            matched.append(xml_path)
    return matched


def fetch_bank(bank_root: Optional[str] = None) -> bool:
    """
    Download the bank's remote state once — main and every branch — so the
    read helpers above can then be called with fetch=False and answer from
    the local copy. Built 2026-09-29 for the dev UI's navigation row:
    measured on a real bank, every fetch costs ~1.7s, and each question
    pick paid one or more of them, while the same `git log` read locally
    takes ~0.04s. The trade-off is staleness: a commit pushed from
    elsewhere after this call is only seen after the next one.

    True when the download changed something: a branch moved, appeared or
    went (issue #42: a reader drops what it listed only then).
    """
    root = _resolve_bank_root(bank_root)
    before = _remote_heads(root)
    _run(["git", "fetch", "origin", "--prune"], cwd=root)
    return _remote_heads(root) != before


def _remote_heads(root: str) -> str:
    """Every branch of the remote as the local copy last saw it, with its commit: one local git call."""
    return _run(["git", "for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes/origin"], cwd=root)


def remote_heads(bank_root: Optional[str] = None) -> str:
    """_remote_heads for a bank: what a reader compares with what it last listed (agents/app_service.py)."""
    return _remote_heads(_resolve_bank_root(bank_root))


def remote_branch_commits(bank_root: Optional[str] = None) -> dict:
    """
    {branch name: its latest commit} for every branch of the bank's remote,
    as this copy last downloaded it (one local git call, no network).

    WHY (2026-11-10): what a draft holds, and which questions it touches,
    depend only on its branch's commit and main's. Kept under those two
    commits, they are worked out once and never go stale: any change to the
    draft is a new commit, so a new key (BankBrowser, bank_requests.list_drafts).
    """
    root = _resolve_bank_root(bank_root)
    prefix = "refs/remotes/origin/"
    commits = {}
    for line in _remote_heads(root).splitlines():
        ref, _, commit = line.strip().partition(" ")
        if ref.startswith(prefix) and commit:
            commits[ref[len(prefix):]] = commit
    return commits


def open_pull_request_branches(bank_root: Optional[str] = None) -> list:
    """
    The branch of every open pull request on the bank's GitHub repo: the
    same one gh call list_unfinished_sessions() makes, without its read of
    every file on every branch (30 open drafts: 30 git calls, ~4 s, for a
    list the bank browser never used; measured 2026-11-10).
    """
    root = _resolve_bank_root(bank_root)
    raw = _run(["gh", "pr", "list", "--state", "open", "--limit", _PR_LIST_LIMIT, "--json", "headRefName,title,url"], cwd=root)
    return [pr["headRefName"] for pr in (json.loads(raw) if raw else [])]


READS_AT_ONCE = 8


def at_once(work, items: list) -> list:
    """
    [work(item), ...], several at a time: for reads of the local copy, a git process each. One after another, a
    bank with 35 open drafts took 18 s to list at the app's first opening (2026-12-28), nearly all of it waiting for
    Windows to start git. Never for a download or anything that writes: two of those in one clone clash.
    """
    items = list(items)
    if len(items) < 2:
        return [work(item) for item in items]
    with ThreadPoolExecutor(max_workers=READS_AT_ONCE) as pool:
        # Each with this thread's context: whose GitHub login it is travels there.
        return [done.result() for done in [pool.submit(contextvars.copy_context().run, work, item) for item in items]]


@dataclass
class QuestionVersion:
    """
    One commit in a question's history, for a UI's "which version to
    preview" dropdown (2026-09-09). `ref_label` says which line of history
    it comes from — "main", or the open session branch's name — since the
    dropdown shows both in one list. `path_at_commit`: where the question
    was in that commit, when a move put it somewhere else since (issue #32);
    None when it was where it is now. read_version_xml() reads it there.
    """
    commit: str
    date: str
    subject: str
    ref_label: str
    path_at_commit: Optional[str] = None


def list_question_versions(
    relative_path: str, bank_root: Optional[str] = None, branch_name: Optional[str] = None, layout: str = "native",
    fetch: bool = True,
) -> list:
    """
    Every commit that changed this question's .xml, newest first: the
    open session branch's own commits (if `branch_name` is given) on top,
    then main's. Read-only; one fetch. Pair with read_version_xml to get
    the XML of any entry. `layout` picks the root folder the path lives
    under (see BankLayout). `fetch=False` skips the download (see
    fetch_bank()).

    A MOVED QUESTION KEEPS ITS VERSIONS (issue #32, 2026-10-23): the log
    follows the file across exact renames (a move by hand is a `git mv`
    with nothing else changed, agents/bank_admin.py), and each version
    older than a move records the path it had then (`path_at_commit`).
    The move itself is not a version: Moodle makes none for a change of
    category.

    A DRAFT ADDED TO THE BANK IS ONE VERSION (2026-10-30): main's log
    follows its first parent only, so the merge counts once and the
    draft's own commits (each build round, each save) don't.
    """
    root = _resolve_bank_root(bank_root)
    root_folder = _layout_for(layout).root_folder
    safe_relative = _validate_relative_path(relative_path, layout=layout)
    refs = ["main"] + ([branch_name] if branch_name else [])
    if fetch:
        _run(["git", "fetch", "origin", *refs], cwd=root)

    prefix = root_folder + "/"

    def _relative(path: str) -> str:
        return path[len(prefix):] if path.startswith(prefix) else path

    def _moved_from(commit: str, path: str) -> Optional[str]:
        """The path this commit moved `path` from, unchanged (an exact rename, R100), else None."""
        try:
            output = _run(["git", "-c", "core.quotepath=off", "diff-tree", "-r", "--name-status", "-M100%",
                           "--diff-filter=R", f"{commit}^", commit], cwd=root)
        except RuntimeError:
            return None  # the first commit: it has no parent, so it moved nothing
        for line in output.splitlines():
            fields = line.split("\t")
            if len(fields) == 3 and fields[2] == path:
                return fields[1]
        return None

    def _log(rev_range: str, label: str, first_parent: bool = False) -> list:
        # Not `git log --follow`: it also follows COPIES, so a new question made from a
        # similar one would inherit that one's history (seen on the stand-in bank: 71%
        # alike). Only an exact rename is followed: the path's own log, and where its
        # oldest commit is a move into it, the old path's log before that commit.
        # `first_parent`: main's own line only, so a draft added to the bank (a merge)
        # is ONE version, not one per commit the draft made on its branch (a new AI
        # question opened as "Version 3 of 3", walk of 2026-10-30).
        versions, name, until = [], safe_relative, rev_range
        for _ in range(50):  # a question moved more than 50 times: the rest is left out
            # %x1f (the ASCII unit separator) can't appear in a commit subject,
            # so the three fields split back apart unambiguously.
            output = _run(["git", "-c", "core.quotepath=off", "log", *(["--first-parent"] if first_parent else []),
                           "--format=%H%x1f%cI%x1f%s", until, "--", f"{root_folder}/{name}"], cwd=root)
            found = []
            for line in output.splitlines():
                commit, date, subject = (line.split("\x1f", 2) + ["", ""])[:3]
                found.append(QuestionVersion(commit=commit, date=date, subject=subject, ref_label=label,
                                             path_at_commit=None if name == safe_relative else name))
            if not found:
                break
            old = _moved_from(found[-1].commit, f"{root_folder}/{name}")
            if old is None:
                versions.extend(found)
                break
            versions.extend(found[:-1])  # the move alone changes nothing in it: not a version (Moodle makes none)
            name = _relative(old)
            before = f"{found[-1].commit}^"
            until = f"{rev_range.split('..')[0]}..{before}" if ".." in rev_range else before
        return versions

    versions = []
    if branch_name:
        versions.extend(_log(f"origin/main..origin/{branch_name}", branch_name))
    versions.extend(_log("origin/main", "main", first_parent=True))
    return versions


def read_question_file_at_commit(
    commit: str, relative_path: str, bank_root: Optional[str] = None, layout: str = "native",
) -> str:
    """The question's XML as of one specific commit (see list_question_versions), under the layout's root folder. Raises ValueError if absent there."""
    root = _resolve_bank_root(bank_root)
    root_folder = _layout_for(layout).root_folder
    safe_relative = _validate_relative_path(relative_path, layout=layout)
    try:
        return _read_blob_at_rev(commit, f"{root_folder}/{safe_relative}", root)
    except RuntimeError:
        raise ValueError(f"No file found at '{relative_path}' in commit {commit}.")


def read_version_xml(
    version: "QuestionVersion", relative_path: str, bank_root: Optional[str] = None, layout: str = "native",
) -> str:
    """
    One listed version's XML (list_question_versions), read where the
    question was in that commit: before a move, its old path (issue #32).
    ValueError if absent there.
    """
    return read_question_file_at_commit(version.commit, version.path_at_commit or relative_path,
                                        bank_root=bank_root, layout=layout)


def question_path_known(relative_path: str, bank_root: Optional[str] = None, layout: str = "native") -> bool:
    """
    Whether any branch this clone knows of (main or a draft) has ever held
    this question: one local `git log`, no download. For checking a name an
    agent gives before the screen moves to it (agents/show_page_tool.py).
    """
    root = _resolve_bank_root(bank_root)
    root_folder = _layout_for(layout).root_folder
    safe_relative = _validate_relative_path(relative_path, layout=layout)
    return bool(_run(["git", "log", "--all", "-1", "--format=%H", "--", f"{root_folder}/{safe_relative}"], cwd=root))


def read_question_file_on_branch(
    relative_path: str, branch_name: str, bank_root: Optional[str] = None, layout: str = "native",
) -> str:
    """
    The question's XML as it stands on an open branch (one fetch of that
    branch), for previewing unfinished work before it is merged (issue #26).
    Raises ValueError if the branch or the file on it doesn't exist.
    """
    root = _resolve_bank_root(bank_root)
    try:
        _run(["git", "fetch", "origin", branch_name], cwd=root)
    except RuntimeError:
        raise ValueError(f"There is no branch '{branch_name}' on the bank's repo.")
    try:
        return read_question_file_at_commit(f"origin/{branch_name}", relative_path, bank_root=root, layout=layout)
    except ValueError:
        raise ValueError(f"No file found at '{relative_path}' on branch '{branch_name}'.")


def _list_worktree_branches(registry_root: str) -> list:
    """
    Every `(path, branch_name)` pair `git worktree list` currently knows
    about for this clone, `branch_name` being None for a detached-HEAD
    entry (shouldn't happen for anything this module creates, but not
    assumed). Split out from _find_worktree_for_branch() above purely so
    prune_stale_worktrees() doesn't have to re-parse the same porcelain
    output format a second time.
    """
    listing = _run(["git", "worktree", "list", "--porcelain"], cwd=registry_root)
    pairs = []
    current_path = None
    for line in listing.splitlines():
        if line.startswith("worktree "):
            # normpath: see _find_worktree_for_branch()'s docstring —
            # git's porcelain output is always forward-slash, even here.
            current_path = os.path.normpath(line[len("worktree "):])
        elif line.startswith("branch refs/heads/"):
            pairs.append((current_path, line[len("branch refs/heads/"):]))
        elif line == "detached":
            pairs.append((current_path, None))
    return pairs


def _worktree_is_young(path: str) -> bool:
    """
    Whether a worktree folder was made (or last had an entry added) under 30
    minutes ago. Added 2026-10-22: a new draft's worktree exists a few seconds
    before its PR does, and another sitting's sweep in that gap deleted it. At 6
    runs at once (the batch default) that gap is hit. st_birthtime is the
    creation time on Windows; elsewhere the folder's last change is used.
    """
    try:
        stat = os.stat(_long_path(path))
    except OSError:
        return False
    made = getattr(stat, "st_birthtime", None) or stat.st_mtime
    return time.time() - made < _YOUNG_DRAFT_SECONDS


def _worktrees_to_prune(worktree_branches: list, live_branches: set, young_paths: frozenset = frozenset()) -> list:
    """
    Pure decision logic behind prune_stale_worktrees(), pulled out so it's
    directly testable without a real `gh` call — same reasoning as
    _pr_body_with_closing_line() above. Given every `(path, branch_name)`
    pair currently checked out and the set of branches with a currently
    open PR, returns the paths safe to remove.

    Two guards, both deliberate:
    - Only `question-edit/` branches are ever candidates — this module
      never touches a worktree it didn't create itself, in case something
      else on the machine happens to use the same registered clone.
    - A branch with an open PR is never a candidate, no matter how long
      its worktree has sat idle — "does this PR still exist" is the one
      question this module lets GitHub itself answer, rather than
      guessing from local state like a timestamp (see module docstring's
      "GitHub is the source of truth").

    A third, since 2026-10-22: a worktree in `young_paths` (made under 30
    minutes ago, _worktree_is_young) is left alone even without a PR, since
    its PR may simply not exist yet.
    """
    return [
        path for path, branch in worktree_branches
        if branch and branch.startswith("question-edit/") and branch not in live_branches
        and path not in young_paths
    ]


def prune_stale_worktrees(bank_root: Optional[str] = None) -> list:
    """
    Remove every session worktree that's no longer backed by an open PR —
    the backstop for a run that crashed before merge_pr()/close_pr() ever
    got to remove its own worktree (see EditingSession's docstring; with
    this project's current maturity, crashing mid-session is the common
    case, not the rare one). Returns the branch names actually removed.

    Meant to be called alongside list_unfinished_sessions() (see
    agents/concierge.py) rather than folded into it: both query the exact
    same "which branches have an open PR" data, but keeping the cleanup a
    separate, explicitly-named call means a stray worktree's disappearance
    is traceable to a specific call site, and any future reader of this
    module that just wants to list unfinished sessions isn't surprised by
    a deletion happening underneath it.

    Also runs `git worktree prune` first, clearing administrative records
    for any worktree directory that's already gone from disk entirely
    (e.g. deleted by hand, or lost mid-`git worktree add` crash) — cheap,
    and needed for _worktrees_to_prune()'s removal loop below to only ever
    see worktrees that still genuinely exist.

    A `git fetch`/`gh pr list` failure (a transient network blip, not a
    real bug) is swallowed here rather than raised — confirmed live,
    2026-07-22 (see PROJECT_LOG.md): this function runs as a side effect of
    every `list_unfinished_sessions()` call (see agents/concierge.py), a
    far more common operation than the cleanup sweep it rides along with,
    so a flaky connection crashed the whole pipeline over a backstop sweep
    nothing else depends on completing. Returns an empty list (nothing
    pruned this round) instead; the next call gets another chance.
    """
    root = _resolve_bank_root(bank_root)
    _run(["git", "worktree", "prune"], cwd=root)
    try:
        _run(["git", "fetch", "origin"], cwd=root)
        raw = _run(["gh", "pr", "list", "--state", "open", "--limit", _PR_LIST_LIMIT, "--json", "headRefName"], cwd=root)
    except RuntimeError:
        return []
    live_branches = {pr["headRefName"] for pr in (json.loads(raw) if raw else [])}

    worktree_branches = _list_worktree_branches(root)
    removed_branches = []
    young_paths = frozenset(path for path, _ in worktree_branches if path and _worktree_is_young(path))
    for path in _worktrees_to_prune(worktree_branches, live_branches, young_paths):
        _remove_worktree(root, path)
        branch = next(b for p, b in worktree_branches if p == path)
        removed_branches.append(branch)
    return removed_branches


def create_issue(title: str, body: str, parent: Optional[int] = None, bank_root: Optional[str] = None) -> int:
    """
    Create a real GitHub issue against the question bank — a sub-issue of
    `parent` if given (via `gh`'s own native sub-issue support,
    `--parent`), a standalone/parent issue otherwise. Returns the new
    issue's number.

    WHY REAL GITHUB SUB-ISSUES, NOT A LABEL/NAMING CONVENTION: confirmed
    2026-07-18 that `gh issue create --parent <number>` is real, native
    support (not a preview/beta-only feature) — the same "let the real
    system enforce the fact, don't invent a parallel bookkeeping
    convention" reasoning this project already applies elsewhere (real
    sub-issues over label conventions, a deterministic XML assembler over
    an LLM hand-writing markup). This is Concierge's one deliberate,
    explicit exception to "agents never write to GitHub directly" (see
    module docstring) — issue creation, unlike branch/PR writes, has no
    later approval gate to wait for; Michele's own call (2026-07-18) was
    that the Concierge should have total freedom to create issues,
    including parent ones, as part of helping the user shape one well.
    """
    root = _resolve_bank_root(bank_root)
    args = ["gh", "issue", "create", "--title", title, "--body", body]
    if parent is not None:
        args += ["--parent", str(parent)]
    output = _run(args, cwd=root)
    url = output.strip().splitlines()[-1]
    return int(url.rstrip("/").rsplit("/", 1)[-1])


def _prs_referencing_issue(prs: list, number: int) -> list:
    """
    Which of these open PRs serve issue `number` — the pure filter behind
    view_issue()'s "branches" key, split out so it's testable without `gh`.

    The tie is the exact closing line _derive_closing_line() writes into
    every PR body: "Closes #N." or "Part of #N." — matched verbatim,
    trailing period included, so #1 can never match inside #12. Both ends
    of the contract are this module's own code, which is what makes a
    plain substring check the honest tool here rather than a fragile one.
    """
    matches = []
    for pr in prs:
        body = pr.get("body") or ""
        closes = f"Closes #{number}." in body
        if closes or f"Part of #{number}." in body:
            matches.append({
                "branch": pr.get("headRefName", ""),
                "title": pr.get("title", ""),
                "pr_url": pr.get("url", ""),
                "closes_on_merge": closes,
            })
    return matches


def view_issue(number: int, bank_root: Optional[str] = None) -> dict:
    """
    Fetch a GitHub issue's current title/body/state/url/parent/sub-issues
    and comments (since 2026-10-23: a photo attached to an existing issue
    is a comment, and no agent saw it) fresh from GitHub — never cached anywhere, since an issue can be
    edited after creation and every reader (Concierge, Planner) should see
    its live content, the same "stateless, fetch fresh from the source of
    truth" principle already used for a question's own XML/metadata.
    Raises RuntimeError if the issue doesn't exist.

    Also returns, under "branches", the open review requests already tied
    to this issue (branch, title, pr_url, closes_on_merge). The tie lives
    only in each PR's body ("Closes #N."/"Part of #N.", written by
    push_and_open_pr()) and nowhere on the issue itself — so before this,
    an agent reading an issue had to CORRELATE folder names against the
    unfinished-sessions list to know a branch already served it. Found
    live 2026-09-01, second Ghana-bank sitting: Concierge offered to
    reserve a second branch for an issue whose branch it had itself
    reserved the day before. Michele's call: make the system state the
    fact rather than ask the agent to deduce it.
    """
    root = _resolve_bank_root(bank_root)
    raw = _run(
        ["gh", "issue", "view", str(number), "--json", "number,title,body,state,url,parent,subIssues,comments"],
        cwd=root,
    )
    issue = json.loads(raw)
    raw_prs = _run(["gh", "pr", "list", "--state", "open", "--limit", _PR_LIST_LIMIT, "--json", "headRefName,title,url,body"], cwd=root)
    issue["branches"] = _prs_referencing_issue(json.loads(raw_prs) if raw_prs else [], issue["number"])
    return issue


def list_open_issues(bank_root: Optional[str] = None) -> list:
    """
    Every open issue's number/title/url — lets the Concierge check whether
    an existing issue already covers what the user is describing, as part
    of a real conversation about it (Michele's own call, 2026-07-18: this
    is never a decision the Concierge makes unilaterally unless the user
    explicitly says to choose for them — it proposes, the user confirms).
    """
    root = _resolve_bank_root(bank_root)
    raw = _run(["gh", "issue", "list", "--state", "open", "--json", "number,title,url"], cwd=root)
    return json.loads(raw) if raw else []


def edit_issue(
    number: int,
    bank_root: Optional[str] = None,
    title: Optional[str] = None,
    body: Optional[str] = None,
    parent: Optional[int] = None,
    remove_parent: bool = False,
    state: Optional[str] = None,
    close_reason: Optional[str] = None,
    comment: Optional[str] = None,
) -> None:
    """
    Apply real edits to an existing GitHub issue — title/body, re-parenting
    (or detaching from its current parent), closing/reopening, and/or
    posting a comment, in that order, any subset of which may be given.
    Every argument left at its default is simply left alone; this never
    guesses at a value the caller didn't provide.

    Same "total freedom, no later approval gate" territory as create_issue()
    above (see that function's docstring, and this module's own docstring
    on the one deliberate exception to "agents never write to GitHub
    directly") — Michele's own call (2026-07-20) was that an issue editor
    should be able to do everything a human editing the issue by hand on
    GitHub could do, as many times as a sitting needs.

    `parent`/`remove_parent` are mutually exclusive (set a new parent, or
    detach from the current one) — the caller (see
    agents/planned_authoring.py's _execute_issue_edit) is responsible for
    never passing both. `state` is "OPEN" or "CLOSED"; `close_reason` (one
    of gh's own "completed"/"not planned"/"duplicate") only takes effect
    when `state` is "CLOSED".

    Raises RuntimeError (via _run) if `number` doesn't refer to a real
    issue, or any individual `gh` call fails — same failure signal every
    other write in this module already uses; nothing here is caught or
    softened, so a partial failure (e.g. title updated, then the close
    fails) is reported honestly rather than silently swallowed.
    """
    root = _resolve_bank_root(bank_root)

    edit_args = ["gh", "issue", "edit", str(number)]
    if title is not None:
        edit_args += ["--title", title]
    if body is not None:
        edit_args += ["--body", body]
    if parent is not None:
        edit_args += ["--parent", str(parent)]
    elif remove_parent:
        edit_args += ["--remove-parent"]
    if len(edit_args) > 4:
        _run(edit_args, cwd=root)

    if comment is not None:
        _run(["gh", "issue", "comment", str(number), "--body", comment], cwd=root)

    if state == "CLOSED":
        close_args = ["gh", "issue", "close", str(number)]
        if close_reason:
            close_args += ["--reason", close_reason]
        _run(close_args, cwd=root)
    elif state == "OPEN":
        _run(["gh", "issue", "reopen", str(number)], cwd=root)


@contextlib.contextmanager
def discarded_on_failure(session: "EditingSession"):
    """
    Delete a reservation's branch, locally and on GitHub, if the block fails,
    then let the error through. In the 2026-10-12 round each failed
    reservation left its stub branch behind (one pushed to GitHub), and the
    retry made another. Only for a reservation: it holds nothing but the stub.
    Deleting the branch on GitHub also closes a draft PR already opened for it.
    """
    try:
        yield
    except BaseException:
        try:
            delete_branch(session)
        except (RuntimeError, OSError):
            pass  # best effort: the reservation's own error is the one to report
        raise


def create_new_question_stub(
    relative_path: str, issue_ref: str, closes_on_merge: bool = False, bank_root: Optional[str] = None,
    layout: str = "native",
) -> "EditingSession":
    """
    Eagerly create the empty stub for a brand-new question — the NEW-side
    counterpart of reserve_editing_session_for_edit() below. Same
    three-file stub (empty XML, fresh metadata, fresh plan) a session's
    first commit has always used (see run_planned_pipeline's own inline
    NEW-question handling), but carries `issue_ref` in its very first
    metadata entry from the start — every branch created through the
    issue-linked-branch feature (see PROJECT_LOG.md, 2026-07-18) belongs
    to an issue from the moment it exists, not retroactively.

    `closes_on_merge` is recorded in that same first entry (see
    MetadataEntry.closes_on_merge's docstring) — push_and_open_pr() reads
    it back to decide "Closes #N" vs "Part of #N" on every PR update,
    rather than the caller having to remember to say so on every call.

    Callers must have already validated/nested `relative_path` and
    checked it doesn't already exist — this function does neither, same
    division of responsibility as reserve_editing_session_for_edit()
    (git mechanics here, business validation in the caller).
    """
    session, _ = start_editing_session(relative_path=None, bank_root=bank_root, layout=layout)
    metadata = new_metadata_file(relative_path)
    body = f"Question reserved as part of issue {issue_ref}." if issue_ref else "Question reserved."
    metadata = append_entry(metadata, MetadataEntry(
        sequence=1, agent="concierge", body=body, issue_ref=issue_ref, closes_on_merge=closes_on_merge,
    ))
    # No explicit bank_root here either, same reasoning as
    # reserve_editing_session_for_edit() below: this must land in the
    # session's own worktree (commit_progress()'s default), not whatever
    # `bank_root` the caller passed in to resolve the shared clone.
    with discarded_on_failure(session):
        commit_progress(
            session, relative_path, "", "Start new question (empty stub)",
            metadata_content=metadata, plan_content=new_plan_file(relative_path),
        )
    return session


def reserve_editing_session_for_edit(
    relative_path: str, issue_ref: str, reservation_note: str,
    closes_on_merge: bool = False, bank_root: Optional[str] = None, layout: str = "native",
) -> tuple:
    """
    Eagerly create a real branch/PR for an EDIT that hasn't actually
    started yet — the EDIT-side equivalent of a brand-new question's empty
    XML stub (see run_planned_pipeline's NEW-question handling). Unlike
    NEW, an EDIT has no empty file to write as a placeholder — the
    question already exists with real content on `main` — so there's
    nothing to change in the XML to give the branch a first, real commit.

    Solves this by committing a real, meaningful diff to the *metadata*
    file instead: an appended entry recording `issue_ref` (see
    MetadataEntry.issue_ref — this is what lets Planner and later agents
    retrieve which issue this branch belongs to) plus a human-readable
    `reservation_note`, with the XML content carried over completely
    unchanged. This reuses commit_progress() exactly as-is (it already
    pushes and opens the PR on a session's first commit) rather than
    needing a new git primitive like an empty commit — the metadata
    change alone is a real, honest diff.

    `closes_on_merge` is recorded in that same entry — see
    create_new_question_stub()'s matching docstring note above; same
    reasoning applies here.

    Built 2026-07-18 as part of the issue-linked-branch feature (see
    PROJECT_LOG.md) — Michele's call was that every issue should specify
    every branch that will close it, created eagerly at issue-creation
    time, for both new questions AND edits to existing ones.

    AUTO-MIGRATES A STILL-FLAT QUESTION, ADDED 2026-07-24: before doing
    anything else, hands `relative_path` to
    _migrate_flat_question_to_folder() — a no-op if it's already in the
    folder-per-question convention, otherwise a real commit on this same
    session's branch that moves it there. Every read/write below this
    point uses whatever that returns (`final_relative_path`), not the
    original `relative_path` — the two only ever differ for a
    just-migrated question, but a caller that kept using the original flat
    path from here on would be pointed at a path that no longer exists on
    this branch. Returns (session, final_relative_path) — not just
    `session` — for exactly that reason: the caller's own PR title,
    push_and_open_pr() call, etc. all need the real path too.

    SKIPPED ENTIRELY WHEN THE BANK'S LAYOUT DOESN'T SUPPORT IT (added for
    gitsync-bank support — see BankLayout.supports_folder_per_question):
    moving a gitsync-tracked file into a new folder would leave it at a
    path gitsync's own manifest no longer recognizes, so a gitsync bank
    must never be auto-reorganized — `final_relative_path` is just
    `relative_path`, unchanged, for a bank tagged that way.
    """
    session, existing_content = start_editing_session(relative_path=relative_path, bank_root=bank_root, layout=layout)
    with discarded_on_failure(session):
        return _reserve_for_edit(session, relative_path, existing_content, issue_ref, reservation_note,
                                 closes_on_merge, bank_root, layout)


def _reserve_for_edit(session, relative_path, existing_content, issue_ref, reservation_note,
                      closes_on_merge, bank_root, layout) -> tuple:
    """reserve_editing_session_for_edit()'s work once its branch exists."""
    root = bank_root or session.bank_root
    if _layout_for(layout).supports_folder_per_question:
        # No explicit bank_root here, deliberately: migration is a real checkout
        # + git-mv + commit sequence, which — same reasoning as commit_progress()
        # below — must run in THIS session's own worktree, not whatever shared
        # registered clone `bank_root` the caller passed in for read-only use.
        final_relative_path = _migrate_flat_question_to_folder(session, relative_path)
    else:
        final_relative_path = relative_path
    existing_metadata = read_question_metadata(relative_path, bank_root=root, layout=layout)
    if not existing_metadata.strip():
        existing_metadata = new_metadata_file(final_relative_path)
    entry = MetadataEntry(
        sequence=next_sequence(existing_metadata), agent="concierge", body=reservation_note,
        issue_ref=issue_ref, closes_on_merge=closes_on_merge,
    )
    new_metadata = append_entry(existing_metadata, entry)
    # No explicit bank_root here, deliberately: commit_progress() should
    # write into THIS session's own worktree (its default,
    # session.worktree_path), not the shared registered clone `root` used
    # just above for the metadata read — see EditingSession's docstring.
    commit_progress(
        session, final_relative_path, existing_content, f"Reserve for editing: {final_relative_path}",
        metadata_content=new_metadata,
    )
    session.relative_path = final_relative_path
    return session, final_relative_path


def open_pr_url_for_branch(branch_name: str, bank_root: Optional[str] = None) -> Optional[str]:
    """
    The URL of `branch_name`'s OPEN pull request — None when the branch has
    no PR at all, or has one that isn't open.

    `gh pr view` finds ANY PR ever opened from a branch, open or not —
    confirmed live 2026-07-24: a branch whose PR had been closed (via an
    earlier session's ABANDON — that closes the PR but deliberately leaves
    the branch itself in place, resumable) still had `gh pr view` return
    that closed PR's URL. session.pr_url then looked "already set" to
    commit_progress()'s own lazy-open check, so no new PR ever got opened
    for the real work that session went on to do — and merge_pr()'s
    `gh pr merge` on that same branch failed outright with "Pull Request
    is not mergeable" once the session was approved, losing the approval
    instead of losing it earlier where it'd be cheaper to notice. Only an
    OPEN PR counts as "already have one"; anything else (closed, or none
    at all) is treated the same as no PR, letting commit_progress() open a
    fresh one for the branch's next commit.

    Split out of resume_editing_session() on 2026-08-26 for
    agents/human_edit.py, which commits on a branch from a session rebuilt
    out of a progress-log record — one that may predate the branch's PR —
    and must not let commit_progress() open a second one; and for
    agents/planning_session.py's per-turn resync, where the same
    "somebody else may just have opened it" question arises in reverse.
    """
    root = _resolve_bank_root(bank_root)
    try:
        raw = _run(["gh", "pr", "view", branch_name, "--json", "url,state"], cwd=root)
        parsed = json.loads(raw) if raw else None
        return parsed["url"] if parsed and parsed.get("state") == "OPEN" else None
    except RuntimeError:
        return None


def resume_editing_session(branch_name: str, bank_root: Optional[str] = None, layout: str = "native") -> tuple:
    """
    Resume an existing, unfinished session's branch instead of starting a
    new one — gives it a dedicated worktree (reusing one already left by
    an earlier, crashed run of this same branch if there is one — see
    _ensure_worktree()) and reports which question file(s) exist on it
    (see UnfinishedSession.relative_paths — almost always exactly one).

    Returns (session, relative_paths). Pulls to sync the branch to the
    remote's latest state, same pattern start_editing_session() already
    uses for `main` — the local clone is disposable working state, GitHub
    is the source of truth (see module docstring), so syncing local to
    match origin here is consistent with that, not a new risk.

    Also looks up and sets the branch's existing OPEN PR URL (via `gh pr
    view`) — resuming usually targets a branch that already has an open PR
    (see agents/concierge.py's list_unfinished_sessions(), the usual path
    that offers a branch_name to resume), so without this, commit_progress()'s
    own lazy PR-open logic would try to create a SECOND PR for an
    already-open branch and fail. None if no PR is found, OR if one exists
    but isn't open — `gh pr view` returns ANY PR ever opened from a branch
    regardless of state, and a CLOSED-but-not-merged one (e.g. from an
    earlier session's ABANDON, which closes the PR but deliberately leaves
    the branch itself in place, resumable) is not a real, mergeable PR to
    treat as "already have one" — confirmed live 2026-07-24: trusting a
    closed PR's URL here let a whole session's real work happen against a
    branch with no usable PR, only for merge_pr()'s own `gh pr merge` to
    fail at the very end with "Pull Request is not mergeable," losing the
    approval where it's most expensive to lose it. commit_progress() opens
    a fresh PR on its own in either case.
    """
    root = _resolve_bank_root(bank_root)
    _run(["git", "fetch", "origin", branch_name], cwd=root)

    worktree_path = _ensure_worktree(root, branch_name, create_new=False)
    # Not `git pull` (a merge): a copy left behind by a refused push would clash on every resume (issue #43).
    # On a clash the draft takes the colleague's version and this copy's commits stay under refs/kept/.
    _catch_up_with_origin(branch_name, worktree_path)

    relative_paths = _list_xml_files_on_ref(branch_name, root, layout=layout)

    # Only an OPEN PR counts — see open_pr_url_for_branch() for the live
    # 2026-07-24 failure behind that rule.
    pr_url = open_pr_url_for_branch(branch_name, bank_root=root)

    session = EditingSession(
        branch_name=branch_name,
        relative_path=relative_paths[0] if relative_paths else None,
        bank_root=root,
        worktree_path=worktree_path,
        pr_url=pr_url,
        layout=layout,
    )
    return session, relative_paths


def session_baseline_sequence(session: EditingSession, relative_path: str, bank_root: Optional[str] = None) -> int:
    """
    The metadata sequence number (see agents/question_metadata.py) at which
    THIS session's own entries begin — i.e. one past however many entries
    already existed, from earlier already-merged sessions, at the point
    this branch forked from main. Used with entries_since() to feed an
    agent only the current session's history, not the question's entire
    cross-session past (see entries_since()'s docstring for why).

    Computed via the branch's merge-base with main, so it's correct whether
    the session was just started or is being resumed later — nothing needs
    to be separately stored anywhere; it's fully derivable from git's own
    history. Returns 1 (meaning "everything belongs to this session") for a
    brand-new question, where no metadata existed at the fork point at all.
    """
    root = bank_root or session.bank_root
    root_folder = _layout_for(session.layout).root_folder
    _run(["git", "fetch", "origin", "main"], cwd=root)
    merge_base = _run(["git", "merge-base", session.branch_name, "origin/main"], cwd=root)

    md_relative = _validate_relative_path(_logs_path_for(relative_path), layout=session.layout)
    try:
        baseline_metadata = _read_blob_at_rev(merge_base, f"{root_folder}/{md_relative}", root)
    except RuntimeError:
        baseline_metadata = ""
    return next_sequence(baseline_metadata)


def stored_form(content: str, bank_root: Optional[str]) -> str:
    """
    A question as the bank stores it: import-safe (make_import_safe), and as the
    bank's own settings want it (agents/bank_settings.py, 2026-11-24): stamped with
    the STACK version of its Moodle, its parts' feedback at the end when the bank
    puts it there. What commit_progress writes, and what a record of "the question
    as the branch now holds it" must carry, or the next save sees a different
    version (the browser test, 2026-11-24: Save draft refused the second time).
    """
    from agents import bank_settings  # imported here: bank_settings imports this module
    content = bank_settings.apply(make_import_safe(content), bank_settings.settings_for(bank_root))
    # Ended as Moodle's gitsync ends it: without the newline, each question saved here came back from Moodle as changed (2026-12-31, the real plugin).
    return content.rstrip("\n") + "\n" if content.strip() else content


_draft_locks_guard = threading.Lock()
_draft_locks = {}   # (bank, branch) -> its lock


def writing_draft(bank_root: str, branch_name: str) -> threading.RLock:
    """
    One writer at a time on a draft: `with writing_draft(...)`. An author's second look and the person's Save draft reached
    git in the same second, and the save was refused with "Command failed: git ... commit" (2026-12-31). Whoever reads the
    draft to decide whether to write holds it over both.
    """
    with _draft_locks_guard:
        return _draft_locks.setdefault((os.path.normcase(os.path.abspath(bank_root)), branch_name), threading.RLock())


def commit_progress(session: EditingSession, relative_path: str, content: str, message: str,
                    metadata_content: Optional[str] = None, plan_content: Optional[str] = None,
                    bank_root: Optional[str] = None, push: bool = True) -> None:
    """_commit_progress, one writer at a time on the draft (writing_draft)."""
    with writing_draft(session.bank_root, session.branch_name):
        _commit_progress(session, relative_path, content, message, metadata_content, plan_content, bank_root, push)


def _commit_progress(session: EditingSession, relative_path: str, content: str, message: str,
                     metadata_content: Optional[str], plan_content: Optional[str],
                     bank_root: Optional[str], push: bool) -> None:
    """
    Write `content` to `relative_path` (under the session's own bank's
    root folder — see BankLayout, resolved from `session.layout`) and
    commit it on the session's branch. Called only for a round whose
    result already passed the STACK-API check — not every attempt, so the
    branch's history stays meaningful rather than cluttered with broken
    states.

    `push=False`: commit only, on a branch that already has its PR, for a
    caller that pushes once right after, before a merge (push_if_ahead, or
    push_and_open_pr): each push is ~2-3 s of an Add to bank (2026-11-29).
    A branch with no PR yet is pushed anyway, since that push opens it.

    If `metadata_content` is given, the question's companion .md metadata
    file (see _logs_path_for) is written and committed in the SAME
    commit as the XML — so the XML and its metadata history never drift out
    of sync, and one commit always tells the whole story of one round (the
    XML change via git's own diff, the reasoning behind it via the metadata
    append). Left as None (the default) writes/commits only the XML,
    preserving the original behavior for any caller not yet passing
    metadata.

    If `plan_content` is given, the question's plan file (the path
    _description_path_for() names; see agents/question_plan.py) is written
    and committed in the same way. Since issue #6 part B (2026-10-13) that
    one file is the working plan while the draft exists and the question's
    description once it is in the bank, so it is passed at several moments:
    a session's very first commit (the boilerplate, see
    is_placeholder_plan()); every plan save on the branch, by the Planner
    (save_plan_draft, finalize_plan, a review's revised plan) or by hand in
    the plan editor (commit_plan() above); and the moment a session is
    approved and merged (the description, written over the working plan).
    A commit that leaves it out leaves the file as it is.

    The question's companion fields file is GONE (2026-07-26): the .xml is
    the single source of truth now, and "fields" is an in-memory view over it
    (see agents/question_fields_bridge.py). Any stale fields file left on the
    branch from the old two-file layout is git-rm'd here, in this same commit,
    the first time the question is touched — see below.

    ALWAYS PUSHES, AND OPENS THE PR ON THE VERY FIRST COMMIT:
    Every commit made here is pushed to `origin` immediately, as part of
    this same call — nothing is ever left sitting only in the local clone
    between commits. The one exception is `push=False` (above), for the
    commits made just before a merge, which the same caller pushes once,
    seconds later. Previously, a session's branch stayed purely local
    until agents/planned_authoring.py's build loop first got a passing
    round and called push_and_open_pr() itself — meaning Concierge's own
    stub commit, and Planner's whole planning conversation, were invisible
    on GitHub until Author's first success. Michele's own call: nothing
    should depend on a persistent local clone at all by the time this is a
    real web service, and short of that, GitHub should be the live,
    authoritative record of a session at every point, not just once a
    build round first passes. If no PR exists yet for this session
    (session.pr_url is None), one is opened here with a generic
    title/body, since no plan/build result exists yet at a session's very
    first commit — a caller that later knows more (e.g.
    agents/planned_authoring.py, once a real plan and build result exist)
    can call push_and_open_pr() directly with a richer title/body, which
    UPDATES the same PR rather than opening a second one (see that
    function's docstring). Every commit after the first is just a plain
    push, since the PR already exists by then — this never overwrites a
    richer title/body a later, explicit push_and_open_pr() call already
    set.

    ALWAYS explicitly checks out session.branch_name first, rather than
    trusting that the working tree is already on it — confirmed directly
    that without this, a commit silently lands on whatever branch happens
    to be checked out (e.g. left on `main` by an unrelated earlier read),
    while read_session_files() keeps reading the session branch via `git
    show`, unaffected by the working tree — so the two would silently
    disagree about what "the current state" is, with no error raised
    anywhere. Cheap and safe to call even when already on the right
    branch.

    RUNS IN THE SESSION'S OWN WORKTREE, NOT THE SHARED CLONE: `bank_root`
    left at its default resolves to `session.worktree_path`, not
    `session.bank_root` — this is the one function in this module that
    actually checks out a branch and edits real files on disk, which is
    exactly the operation that isn't safe to share across concurrent
    sessions (see EditingSession's docstring). Every other function here
    only reads via `git show`/`ls-tree` or talks to `gh`, neither of which
    cares what's checked out, so they keep using the shared clone.
    """
    root = bank_root or session.worktree_path
    _run(["git", "checkout", session.branch_name], cwd=root)

    to_add = []

    xml_full_path = _safe_questions_filesystem_path(relative_path, root, layout=session.layout)
    os.makedirs(os.path.dirname(_long_path(xml_full_path)), exist_ok=True)
    # The bank holds IMPORT-SAFE XML only (Michele's rule, 2026-08-26: "da ora in poi
    # non deve piu' succedere"): every element Moodle's importer would otherwise fill
    # with its own default (STACK 4.11.1 turns a missing <falsescore> into 1) is written
    # out explicitly here, at the one place the pipeline lands a question in the bank -
    # Michele imports straight from the bank folders, so the export path alone is not
    # enough. Idempotent: an already-explicit question is stored unchanged.
    # And as the bank's own settings want it (stored_form).
    with open(_long_path(xml_full_path), "w", encoding="utf-8") as f:
        f.write(stored_form(content, session.bank_root))
    to_add.append(os.path.relpath(xml_full_path, root))

    if metadata_content is not None:
        md_relative = _logs_path_for(relative_path)
        md_full_path = _safe_questions_filesystem_path(md_relative, root, layout=session.layout)
        os.makedirs(os.path.dirname(_long_path(md_full_path)), exist_ok=True)
        with open(_long_path(md_full_path), "w", encoding="utf-8") as f:
            f.write(metadata_content)
        to_add.append(os.path.relpath(md_full_path, root))

    if plan_content is not None:
        plan_relative = _description_path_for(relative_path)
        plan_full_path = _safe_questions_filesystem_path(plan_relative, root, layout=session.layout)
        os.makedirs(os.path.dirname(_long_path(plan_full_path)), exist_ok=True)
        with open(_long_path(plan_full_path), "w", encoding="utf-8") as f:
            f.write(plan_content)
        to_add.append(os.path.relpath(plan_full_path, root))

    # The companion fields file is GONE (2026-07-26): the .xml is now the single
    # source of truth, and "fields" is an in-memory view over it (see
    # agents/question_fields_bridge.py and the PROJECT_LOG 2026-07-26 entry). Any
    # stale fields file left on the branch from the old two-file layout is removed
    # here, in this same commit, the first time the question is touched — a
    # self-cleaning migration off the old layout (Michele's call: git rm on touch,
    # not a bulk migration commit). `--ignore-unmatch` makes this a no-op once gone.
    fields_full_path = _safe_questions_filesystem_path(_fields_path_for(relative_path), root, layout=session.layout)
    if os.path.exists(_long_path(fields_full_path)):
        _run(["git", "rm", "-f", "--quiet", "--ignore-unmatch",
              os.path.relpath(fields_full_path, root)], cwd=root)

    for git_relative in to_add:
        _run(["git", "add", git_relative], cwd=root)
    # The same as the draft has it (a version put back that it already is): nothing to commit, and nothing wrong. Until
    # 2026-12-30 a teacher read "Command failed: git -c core.quotepath=off ... commit" (T08).
    if _run(["git", "diff", "--cached", "--name-only"], cwd=root).strip():
        _run(["git", "commit", "-m", message], cwd=root)
    elif session.pr_url is None:
        return

    if not push and session.pr_url is not None:
        return
    _push_branch(session.branch_name, root)
    if session.pr_url is None:
        generic_title = f"Question: {relative_path}"
        generic_body = (
            "Work in progress — a session is actively authoring this question. "
            "See the commit history and its metadata file for what's happened so far."
        )
        pr_url = _run(
            ["gh", "pr", "create", "--title", generic_title, "--body", generic_body, "--head", session.branch_name],
            cwd=root,
        )
        session.pr_url = pr_url.strip().splitlines()[-1]


def _branch_metadata(session: EditingSession, root: str, relative_path: str) -> str:
    """The question's log file as the session's branch holds it ("" when it has none)."""
    root_folder = _layout_for(session.layout).root_folder
    md_relative = _validate_relative_path(_logs_path_for(relative_path), layout=session.layout)
    try:
        return _read_blob_at_rev(session.branch_name, f"{root_folder}/{md_relative}", root)
    except RuntimeError:
        return ""


def _pr_body(session: EditingSession, root: str, body: str, relative_path: Optional[str]) -> str:
    """
    The PR's whole text: `body`, the issue-closing line from the question's
    log, and the draft's mark that this computer's assistant is writing it
    (agents/draft_mark.py): `gh pr edit --body` overwrites the whole text,
    so the mark this process holds goes back in.
    """
    full_body = _pr_body_with_closing_line(body, _branch_metadata(session, root, relative_path)) if relative_path else body
    from agents import draft_mark
    kept = draft_mark.kept_line(root, session.branch_name)
    return draft_mark.with_line(full_body, kept) if kept else full_body


def _pr_body_with_closing_line(body: str, metadata: str) -> str:
    """
    Append "Closes #N."/"Part of #N." to `body`, derived from whatever
    issue_ref/closes_on_merge is recorded in `metadata` — "" (no issue_ref
    recorded) leaves `body` untouched. Pure string logic, pulled out of
    push_and_open_pr() so it's directly testable without touching git/gh
    — see that function's own docstring for why this exists.
    """
    full_body = body.strip()
    issue_ref = parse_issue_ref(metadata)
    if issue_ref:
        closing_line = f"Closes {issue_ref}." if parse_closes_on_merge(metadata) else f"Part of {issue_ref}."
        full_body = f"{full_body}\n\n{closing_line}" if full_body else closing_line
    return full_body


def push_and_open_pr(
    session: EditingSession, relative_path: str, title: str, body: str, bank_root: Optional[str] = None,
) -> str:
    """
    Push the session's branch, and ensure its PR has this title/body plus
    the correct issue-closing line: creates one if none exists yet
    (shouldn't normally happen by the time this is called —
    commit_progress() already opens one, generically, on a session's very
    first commit — but handled rather than assumed), or UPDATES an
    already-open PR's title/body if one does exist. This is how a caller
    that knows more than commit_progress() did (e.g.
    agents/planned_authoring.py, once a real plan and build result exist)
    replaces that generic placeholder with something meaningful, without
    ever opening a second PR for the same session.

    ALWAYS APPENDS THE ISSUE-CLOSING LINE ITSELF, EVERY CALL:
    Reads `issue_ref`/`closes_on_merge` fresh from THIS SESSION'S OWN
    BRANCH's metadata file (not main — the branch may not be merged yet)
    and appends "Closes #N."/"Part of #N." to whatever `body` the caller
    passes, rather than trusting the caller to have included it. Fixes a
    real bug found live (2026-07-19, PROJECT_LOG.md): this function's `gh
    pr edit --body` is a full overwrite, not an append, so a caller that
    built a body without the closing line (e.g.
    agents/planned_authoring.py's post-build-round update, which only
    knows the plan text) silently destroyed a closing line an EARLIER
    call had correctly set — the PR could sit fully merged forever
    without ever auto-closing its issue, with no error anywhere. Moving
    the closing wording here, derived fresh every time from the one
    place it's actually recorded (see MetadataEntry.issue_ref/
    closes_on_merge), means no caller can forget it — same "forced
    derivation over remember-to-include" reasoning as KEY_FACTS.
    `relative_path` is needed only for this metadata read.
    """
    root = bank_root or session.bank_root
    _push_branch(session.branch_name, root)

    full_body = _pr_body(session, root, body, relative_path)

    if session.pr_url is None:
        pr_url = _run(
            ["gh", "pr", "create", "--title", title, "--body", full_body, "--head", session.branch_name],
            cwd=root,
        )
        session.pr_url = pr_url.strip().splitlines()[-1]
    else:
        _run(["gh", "pr", "edit", session.branch_name, "--title", title, "--body", full_body], cwd=root)
    return session.pr_url


_MERGE_RETRYABLE_ERRORS = (
    "Base branch was modified",
    # GitHub computes a PR's `mergeable` field ASYNCHRONOUSLY after any
    # push — right after commit_progress() pushes the final-description
    # commit (immediately before this is called), that field can still be
    # "UNKNOWN" for a few seconds, and gh pr merge fails with exactly this
    # message during that window. Confirmed real, not a genuine conflict
    # (2026-07-14 live run): `gh pr view --json mergeable,mergeStateStatus`
    # on the exact PR that hit this showed MERGEABLE/CLEAN moments later,
    # with no retry or manual fix needed — same transient-response shape
    # as the "Base branch was modified" case above, just a different
    # GitHub-side cause.
    "Pull Request is not mergeable",
)
_MERGE_MAX_ATTEMPTS = 3
_MERGE_RETRY_DELAY_SECONDS = 3


def merge_pr(session: EditingSession, bank_root: Optional[str] = None, title: Optional[str] = None,
             body: Optional[str] = None, relative_path: Optional[str] = None) -> list:
    """
    MERGED HERE, IN ONE PUSH (since 2026-11-30; Michele's Add to bank took
    41 s, most of it round trips to GitHub): the branch is merged into main
    on this copy's git objects, touching no working folder
    (_merge_by_push), and one atomic push moves main and deletes the branch
    on origin. GitHub marks the PR merged by itself, and the merge commit
    carries the issue-closing line (checked live on test-stack-questions,
    PR #232 and issue #231). The commits made just before with `push=False`
    go up in that same push. A protected main refuses it: then GitHub's own
    merge, as below. `title`/`body` (with `relative_path`, for the closing
    line): the PR's text, set alongside the merge, never stopping it.

    Merge the session's PR into main and delete its branch, both locally and
    on origin. Called exactly once, only when the outer loop
    (agents/planned_authoring.py) returns a genuine, just-given "approved"
    result — see module docstring for why this is the one deliberate
    exception to "agents never touch GitHub."

    Branch deletion on merge is unconditional (unlike close_pr(), which
    leaves an abandoned session's branch in place by default) — per
    Michele's own "delete branches when questions are merged" instruction
    (2026-07-09): once merged, the branch's commits are already preserved
    on main via the merge commit, so the branch ref itself is pure
    accumulation with no history-preservation value. `--delete-branch`
    handles both the remote ref and, if this branch is currently checked
    out locally, switching back to the base branch and removing it locally
    too — same mechanism as delete_branch() below, done in one call.

    Retries a few times on either of two known-transient GitHub
    mergePullRequest GraphQL errors (see _MERGE_RETRYABLE_ERRORS) — "Base
    branch was modified..." (confirmed directly, first live
    multilingual-edit run, 2026-07-09) and "Pull Request is not
    mergeable" (confirmed directly, 2026-07-14 live run) — neither was a
    real conflict: in both cases the PR was clean and mergeable moments
    later, and a plain retry of the exact same command succeeded. Any
    other failure (a genuine conflict, an actually-closed PR, etc.) is
    not retried — it's raised straight through, same as before.

    REMOVES THE SESSION'S WORKTREE FIRST: `--delete-branch` (and `git
    branch -D` in delete_branch() below) both fail outright on a branch
    that's still checked out anywhere — which this session's own worktree
    always is, right up until this call — so the worktree has to go
    before the branch can (see _remove_worktree()). This is a normal,
    successful end to a session, not a crash, so unlike
    prune_stale_worktrees() there's no need to check anything first: this
    session's own worktree is unconditionally done being needed.

    THE TIDY-UP NEVER BLOCKS THE MERGE (finding 2 of the live batch test,
    2026-10-22): the merge is GitHub's, and needs neither the folder nor the
    local branch gone. So the merge is made first, without `--delete-branch`
    (which, failing on a local branch still checked out, failed the whole
    command after GitHub had merged, the Concierge's merge of #168 that
    night), then the folder and the branches are removed, each failure only
    returned: a folder left behind is removed by prune_stale_worktrees once
    the PR is no longer open. And merges take turns with the bank's other
    pushes and merges (_bank_writes_take_turns).

    Returns what the tidy-up left behind, in words ([] when nothing); the
    caller says so in the session's log.
    """
    root = bank_root or session.bank_root
    left = []
    text_update = _update_pr_text_alongside(session, root, title, body, relative_path, left)
    try:
        with _bank_writes_take_turns(root):
            merged = _merge_by_push(session.branch_name, root, _merge_message(session, root, relative_path))
            if merged:
                left += _tidy_up_after_merge(root, session.branch_name, session.worktree_path, on_origin=False)
        if not merged:
            # Main is protected: GitHub's own merge, as before 2026-11-30.
            push_if_ahead(session)
            with _bank_writes_take_turns(root):
                _merge_open_pr(session.branch_name, root)
                left += _tidy_up_after_merge(root, session.branch_name, session.worktree_path)
            _run(["git", "fetch", "origin", "--prune"], cwd=root)  # GitHub made the merge: see it here
    finally:
        if text_update is not None:
            text_update.join()
    return left


class MergeConflict(RuntimeError):
    """The draft and the bank's current version changed the same lines: nothing was merged or sent."""


# A push to main refused because main is protected (GitHub's GH006, or a hook that says so).
_PROTECTED_REFUSALS = ("protected branch", "GH006")
_MERGE_PUSH_ATTEMPTS = 3


def _merge_by_push(branch_name: str, root: str, message: str, source: str = "", seen: str = "") -> bool:
    """
    Merge `branch_name` (or `source`, a commit made on top of it) into origin's main on git's objects alone
    (`merge-tree --write-tree`, then `commit-tree` with both parents), and
    push it with the branch's deletion, atomically: both or neither. True
    when merged; False when main is protected (the caller then asks GitHub).

    Main moved since this copy last saw it (a colleague's merge): the push
    is refused, main is fetched, and the merge made again. The same lines
    changed on both: MergeConflict, nothing sent. The caller holds the
    bank's write lock. `seen`: the branch's commit on origin as this copy
    read it; saved again by a colleague since, nothing is sent either.
    """
    source = source or branch_name
    lease = [f"--force-with-lease=refs/heads/{branch_name}:{seen}"] if seen else []
    delete_branch = _has_ref(f"refs/remotes/origin/{branch_name}", root)
    for attempt in range(1, _MERGE_PUSH_ATTEMPTS + 1):
        try:
            tree = _run(["git", "merge-tree", "--write-tree", "origin/main", source], cwd=root).splitlines()[0]
        except RuntimeError as exc:
            raise MergeConflict("The draft and the bank's current version changed the same lines, so it can't be "
                                f"merged as it is. Nothing was sent. ({_first_line(exc)})") from exc
        merge = _run(["git", "commit-tree", tree, "-p", "origin/main", "-p", source, "-m", message], cwd=root)
        refs = [f"{merge}:refs/heads/main"] + ([f":refs/heads/{branch_name}"] if delete_branch else [])
        try:
            _run(["git", "push", "--atomic", *lease, "origin", *refs], cwd=root)
            return True
        except RuntimeError as exc:
            text = str(exc)
            if any(refusal in text for refusal in _PROTECTED_REFUSALS):
                return False
            if "stale info" in text:
                raise MergeConflict("The draft was saved again on another computer while it was being added, so nothing "
                                    "was sent. Open it again to see its newest version.") from exc
            if "remote ref does not exist" in text and delete_branch:
                delete_branch = False  # gone from origin already: the merge alone
                continue
            if "[rejected]" not in text or attempt == _MERGE_PUSH_ATTEMPTS:
                raise
            _run(["git", "fetch", "origin", "main"], cwd=root)
    return False  # not reached: the last attempt returns or raises


def _has_ref(ref: str, root: str) -> bool:
    return _git_succeeds(["show-ref", "--verify", "--quiet", ref], root)


def _merge_message(session: EditingSession, root: str, relative_path: Optional[str]) -> str:
    """GitHub's own merge message, with the issue-closing line (push_and_open_pr's) when the question's log has one."""
    number = (session.pr_url or "").rstrip("/").rsplit("/", 1)[-1]
    head = f"Merge pull request #{number} from {session.branch_name}" if number.isdigit() else f"Merge {session.branch_name}"
    closing = _pr_body_with_closing_line("", _branch_metadata(session, root, relative_path)) if relative_path else ""
    return f"{head}\n\n{closing}" if closing else head


def _update_pr_text_alongside(session, root, title, body, relative_path, left: list):
    """
    The PR's title and text set by a thread running alongside the merge (two
    round trips to GitHub at once, not one after the other), or None with
    nothing to set. Its failure is only something left, in words.
    """
    if title is None and body is None:
        return None
    args = ["gh", "pr", "edit", session.branch_name]
    if title is not None:
        args += ["--title", title]
    if body is not None:
        args += ["--body", _pr_body(session, root, body, relative_path)]

    def update():
        try:
            _run(args, cwd=root)
        except RuntimeError as exc:
            left.append(f"its pull request's text ({_first_line(exc)})")

    thread = threading.Thread(target=update, name="pr-text", daemon=True)
    thread.start()
    return thread


def _merge_open_pr(branch_name: str, root: str) -> None:
    """`gh pr merge` on the branch's open PR, branch kept, retried on GitHub's known transient refusals."""
    for attempt in range(1, _MERGE_MAX_ATTEMPTS + 1):
        try:
            _run(["gh", "pr", "merge", branch_name, "--merge"], cwd=root)
            return
        except RuntimeError as e:
            error_text = str(e)
            if not any(retryable in error_text for retryable in _MERGE_RETRYABLE_ERRORS) or attempt == _MERGE_MAX_ATTEMPTS:
                raise
            time.sleep(_MERGE_RETRY_DELAY_SECONDS)


_TIDY_UP_ATTEMPTS = 3
_TIDY_UP_DELAY_SECONDS = 1.0


def catch_up_main(bank_root: Optional[str] = None, fetch: bool = True) -> bool:
    """
    The clone's checked-out main brought forward to the remote's, fast-forward only (Michele, 2026-12-03:
    the questions a batch added were merged on GitHub, but the clone stayed 34 commits behind, so the
    Planner's search, which reads the clone's files (agents/plan_library.py), never saw them). Only when
    the clone is on main with no change of its own to tracked files; a file of its own that the update
    would overwrite makes git refuse, and nothing is changed. Never raises: True when it went forward
    or already was there, False when it was left as it is.
    """
    try:
        root = _resolve_bank_root(bank_root)
        if _run(["git", "branch", "--show-current"], cwd=root).strip() != "main":
            return False
        if _run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=root).strip():
            return False
        if fetch:
            _run(["git", "fetch", "origin", "main"], cwd=root)
        _run(["git", "merge", "--ff-only", "origin/main"], cwd=root)
        return True
    except (RuntimeError, OSError):
        return False


def _tidy_up_after_merge(root: str, branch_name: str, worktree_path: Optional[str], on_origin: bool = True) -> list:
    """
    After a merge: the draft's folder, its branch on origin and its local
    branch removed. Never raises; returns what was left, in words. The
    folder is tried a few times, a second apart: on Windows a file another
    program has open (an editor, an indexer) blocks it for a moment.
    """
    left = []
    folder_gone = True
    if worktree_path:
        for attempt in range(1, _TIDY_UP_ATTEMPTS + 1):
            try:
                _remove_worktree(root, worktree_path)
                break
            except RuntimeError as e:
                if attempt == _TIDY_UP_ATTEMPTS:
                    folder_gone = False
                    left.append(f"its working folder ({_first_line(e)}); it is removed later, "
                                "once its pull request is no longer open")
                else:
                    time.sleep(_TIDY_UP_DELAY_SECONDS)
    try:
        if on_origin:  # False: the merge's own push deleted it
            _run(["git", "push", "origin", "--delete", branch_name], cwd=root)
    except RuntimeError as e:
        if "remote ref does not exist" not in str(e):
            left.append(f"its branch on GitHub ({_first_line(e)})")
    if folder_gone:
        try:
            _run(["git", "branch", "-D", branch_name], cwd=root)
        except RuntimeError as e:
            if "not found" not in str(e):
                left.append(f"its local branch ({_first_line(e)})")
    # The merged question in the clone's own files too, for the search; our own push left origin/main up to date here.
    catch_up_main(root, fetch=on_origin)
    return left


def _first_line(error: BaseException) -> str:
    """A failed command's first line of git's own message (the line after "Command failed: ...")."""
    lines = [line.strip() for line in str(error).splitlines() if line.strip()]
    return lines[1] if len(lines) > 1 else (lines[0] if lines else "")


def close_pr(session: EditingSession, bank_root: Optional[str] = None) -> None:
    """
    Close the session's PR without merging — used when the outer loop is
    abandoned or rejected to nothing. The branch itself is left in place by
    default (cheap, and preserves history, per Michele's own "GitHub has
    history" reasoning) — see delete_branch() below for the one deliberate
    way it can be removed instead, only on the user's own explicit say-so.

    The WORKTREE, unlike the branch, is always removed here — it's this
    session's disposable local working directory, not something GitHub
    history needs kept around; a later resume_editing_session() on this
    same branch just creates a fresh one.
    """
    root = bank_root or session.bank_root
    _remove_worktree(root, session.worktree_path)
    _run(["gh", "pr", "close", session.branch_name], cwd=root)


def delete_branch(session: EditingSession, bank_root: Optional[str] = None) -> None:
    """
    Delete the session's branch, both locally and on origin — called ONLY
    when the user has just explicitly said, in that same session, that they
    want it gone (see agents/planned_authoring.py's abandon handling). Never
    automatic: close_pr() already leaves an abandoned session's branch in
    place by default, exactly as before — this is purely the one additional
    option Michele asked for on top of that, not a change to the default.

    Removes the session's worktree first — deleting a branch that's still
    checked out somewhere is a git error ("cannot delete branch checked
    out"), and this session's own worktree always has it checked out right
    up until this call (no `git checkout main` needed any more: with each
    session in its own worktree, the shared registered clone was never on
    this branch to begin with).

    The remote deletion is best-effort: a session abandoned during planning
    (before any build round ever passed) never had push_and_open_pr() called
    at all, so the branch may exist only locally — confirmed directly, this
    is a real case, not a hypothetical. "Remote ref does not exist" is
    treated as already-satisfied rather than an error; any OTHER failure
    still raises normally, since that could be a real problem (e.g. no
    network) worth surfacing rather than silently swallowing.
    """
    root = bank_root or session.bank_root
    _remove_worktree(root, session.worktree_path)
    try:
        _run(["git", "push", "origin", "--delete", session.branch_name], cwd=root)
    except RuntimeError as e:
        if "remote ref does not exist" not in str(e):
            raise
    _run(["git", "branch", "-D", session.branch_name], cwd=root)


# ---------------------------------------------------------------------------
# CONCIERGE ADMIN TOOLS (2026-07-23) — see module docstring, "A SECOND,
# BROADER EXCEPTION." Everything above this line is scoped to questions/ and
# to one session's own branch; everything below acts on ANY path in the repo
# and pushes straight to `main`, no PR. Called directly by agents/concierge.py.
# ---------------------------------------------------------------------------

def list_repo_files(bank_root: Optional[str] = None) -> list:
    """
    List every file in the whole repo (not just questions/) as of the
    remote main branch — the admin-tools counterpart to
    list_question_files(), unfiltered and repo-wide.
    """
    root = _resolve_bank_root(bank_root)
    _run(["git", "fetch", "origin", "main"], cwd=root)
    output = _run(["git", "ls-tree", "-r", "--name-only", "origin/main"], cwd=root)
    return [line for line in output.splitlines() if line]


def read_repo_file(relative_path: str, bank_root: Optional[str] = None, fetch: bool = True) -> str:
    """
    Read any file's content anywhere in the repo (not just questions/) as
    of the remote main branch — the admin-tools counterpart to
    read_question_file(). Raises ValueError if the path is unsafe or
    doesn't exist.

    `fetch=False` reads main as this clone last fetched it, with no network
    call: for a file read on every agent turn (agents/rules.py's bank rules).
    """
    root = _resolve_bank_root(bank_root)
    safe_relative = _validate_relative_path(relative_path)
    if fetch:
        _run(["git", "fetch", "origin", "main"], cwd=root)
    try:
        return _read_blob_at_rev("origin/main", safe_relative, root)
    except RuntimeError:
        raise ValueError(f"No file found at '{relative_path}' in the bank's main branch.")


def _scratch_clone(bank_root: str) -> str:
    """
    A disposable, throwaway clone of the bank's own remote, in its own temp
    directory — what write_repo_file()/delete_repo_file()/
    merge_branch_to_main()'s plain-merge path actually edit and commit in,
    rather than the shared registered clone (bank_root) or any session's
    worktree. Neither of those is safe to reuse here: every other function
    in this module only reads bank_root via `git show`/`ls-tree` or talks to
    `gh`, neither of which cares what's checked out there, so an actual
    `git checkout` + edit would be the first thing in this module to risk
    colliding with that; and there's no EditingSession/worktree for an admin
    action to borrow, since it isn't tied to any one question or branch. A
    fresh clone per call is the simplest way to get an isolated working tree
    with zero risk of colliding with a concurrent session or another admin
    call — cheap here, same reasoning tests/conftest.py's `bank` fixture
    gives for using a real repo instead of mocking git.

    Caller is responsible for _cleanup_scratch_clone()-ing the returned
    directory once done.
    """
    remote_url = _run(["git", "remote", "get-url", "origin"], cwd=bank_root)
    scratch_path = tempfile.mkdtemp(prefix="concierge-admin-")
    # core.longpaths, as the registered clone has it (see _ensure_worktree...): a bank exported from Moodle
    # keeps its long category names, and a clone under the temp folder passed Windows' 260 characters
    # (2026-11-25, the Trieste bank's settings: "Filename too long").
    _run(["git", "-c", "core.longpaths=true", "clone", remote_url, scratch_path], cwd=bank_root)
    _run(["git", "config", "core.longpaths", "true"], cwd=scratch_path)
    _run(["git", "config", "user.email", "concierge@stack-agents.local"], cwd=scratch_path)
    _run(["git", "config", "user.name", "Concierge"], cwd=scratch_path)
    return scratch_path


def _cleanup_scratch_clone(scratch_path: str) -> None:
    """Best-effort removal of a _scratch_clone() directory once a caller is done with it."""
    shutil.rmtree(scratch_path, ignore_errors=True)


def _safe_repo_filesystem_path(relative_path: str, repo_root: str) -> str:
    """
    Resolve relative_path to a real filesystem path under repo_root,
    refusing anything that would escape it — same commonpath-based check as
    _safe_questions_filesystem_path() above, just rooted at the whole repo
    instead of its questions/ subfolder, since these admin tools are
    allowed to touch any file in the bank, not only questions/.
    """
    repo_root_abs = os.path.abspath(repo_root)
    candidate = os.path.abspath(os.path.join(repo_root_abs, relative_path))
    if os.path.commonpath([repo_root_abs, candidate]) != repo_root_abs:
        raise ValueError(f"'{relative_path}' is not a valid repo path.")
    return candidate


def write_repo_file(relative_path: str, content: str, message: str, bank_root: Optional[str] = None) -> None:
    """
    Create or overwrite any file anywhere in the repo and push the commit
    straight to `main` — no branch, no PR. Part of the Concierge admin
    tools (see module docstring); the caller (agents/concierge.py) only
    invokes this when the user's current message explicitly asked for it.
    """
    root = _resolve_bank_root(bank_root)
    safe_relative = _validate_relative_path(relative_path)
    scratch_path = _scratch_clone(root)
    try:
        full_path = _safe_repo_filesystem_path(safe_relative, scratch_path)
        os.makedirs(os.path.dirname(_long_path(full_path)), exist_ok=True)
        # Same import-safety guard as commit_progress(): a STACK question must never
        # reach the bank compact, whichever door it comes through.
        if safe_relative.endswith(".xml") and '<question type="stack">' in content:
            content = make_import_safe(content).rstrip("\n") + "\n"
        with open(_long_path(full_path), "w", encoding="utf-8") as f:
            f.write(content)
        _run(["git", "add", safe_relative], cwd=scratch_path)
        _run(["git", "commit", "-m", message], cwd=scratch_path)
        _run(["git", "push", "origin", "main"], cwd=scratch_path)
    finally:
        _cleanup_scratch_clone(scratch_path)


def _is_externally_tracked_question(safe_relative: str, layout: str) -> bool:
    """
    Whether `safe_relative` (an already-validated, whole-repo-relative
    path) looks like an existing question in a bank whose layout is
    managed outside this project (see BankLayout.managed_externally) —
    i.e. a .xml file under the layout's root folder that isn't one of its
    own housekeeping files (BankLayout.excluded_filenames). Used by
    delete_repo_file() to refuse deleting (or, via delete-then-write,
    renaming) one, since this project can't also update whatever external
    bookkeeping tracks it.
    """
    layout_info = _layout_for(layout)
    if not layout_info.managed_externally:
        return False
    prefix = layout_info.root_folder + "/"
    return (
        safe_relative.startswith(prefix) and safe_relative.endswith(".xml")
        and os.path.basename(safe_relative) not in layout_info.excluded_filenames
    )


def delete_repo_file(
    relative_path: str, message: str, bank_root: Optional[str] = None, layout: str = "native",
) -> None:
    """
    Delete any file anywhere in the repo and push the commit straight to
    `main` — no branch, no PR. Part of the Concierge admin tools (see
    module docstring); the caller (agents/concierge.py) only invokes this
    when the user's current message explicitly asked for it. Raises
    ValueError if the file doesn't exist on main.

    REFUSES TO DELETE AN EXISTING QUESTION IN AN EXTERNALLY-MANAGED BANK
    (e.g. gitsync — see BankLayout.managed_externally and
    _is_externally_tracked_question()): this project has no way to also
    update whatever bookkeeping outside it tracks that file (gitsync's own
    manifest, keyed by path), so deleting it here would silently leave
    that bookkeeping pointing at a file that no longer exists — and since
    a rename is only ever a delete of the old path plus a write of the
    new one, refusing the delete half refuses the whole operation. Every
    other file in such a bank (datasets, its own category markers, a
    README) is unaffected — only something that looks like one of its
    actual questions is refused.
    """
    root = _resolve_bank_root(bank_root)
    safe_relative = _validate_relative_path(relative_path)
    if _is_externally_tracked_question(safe_relative, layout):
        raise ValueError(
            f"Refusing to delete '{relative_path}' — this bank's layout ('{layout}') is tracked by "
            f"bookkeeping outside this project (e.g. Moodle's qbank_gitsync plugin), and deleting or "
            f"renaming a question here would leave that bookkeeping pointing at a file that no longer "
            f"exists. Delete or rename it there instead."
        )
    scratch_path = _scratch_clone(root)
    try:
        full_path = _safe_repo_filesystem_path(safe_relative, scratch_path)
        if not os.path.isfile(full_path):
            raise ValueError(f"No file found at '{relative_path}' in the bank's main branch.")
        _run(["git", "rm", safe_relative], cwd=scratch_path)
        _run(["git", "commit", "-m", message], cwd=scratch_path)
        _run(["git", "push", "origin", "main"], cwd=scratch_path)
    finally:
        _cleanup_scratch_clone(scratch_path)


# --- Binary files: the bank's shared materials (agents/materials.py, 2026-10-12) ---
#
# A bank's shared materials (notes, exercise sheets, a PDF of a book) live in
# its `materials/` folder on main, so collaborators get them through git
# (Michele, 2026-10-12). The helpers above read and write text; these read and
# write bytes. Same rules: reads from the local copy of origin/main, writes
# through a scratch clone straight to main, as the person who added the file.


def list_repo_folder(folder: str, bank_root: Optional[str] = None, fetch: bool = True) -> list:
    """
    [(path, blob sha, size in bytes)] for every file under `folder` on the
    remote main branch, recursively. Empty when the folder doesn't exist.
    """
    root = _resolve_bank_root(bank_root)
    safe_folder = _validate_relative_path(folder)
    if fetch:
        _run(["git", "fetch", "origin", "main"], cwd=root)
    # ls-tree -l line format: "<mode> <type> <sha> <size>\t<path>"
    listing = _run(["git", "ls-tree", "-r", "-l", "origin/main", "--", safe_folder], cwd=root)
    files = []
    for line in listing.splitlines():
        info, _, path = line.partition("\t")
        parts = info.split()
        if len(parts) == 4 and parts[1] == "blob":
            files.append((path, parts[2], int(parts[3])))
    return files


def read_repo_blob_bytes(blob_sha: str, bank_root: Optional[str] = None) -> bytes:
    """A file's bytes by its blob sha (from list_repo_folder): no fetch, no path quirks (see _read_blob_at_rev)."""
    root = _resolve_bank_root(bank_root)
    if not re.fullmatch(r"[0-9a-f]{40,64}", blob_sha):
        raise ValueError(f"'{blob_sha}' is not a git object id.")
    result = subprocess.run(["git", "cat-file", "blob", blob_sha], cwd=root, stdin=subprocess.DEVNULL, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"Command failed: git cat-file blob {blob_sha}\n{result.stderr.decode('utf-8', 'replace').strip()}")
    return result.stdout


def _commit_as_the_person(scratch_path: str) -> None:
    """
    Let a scratch clone's commit carry the person's own git identity (their
    global user.name/user.email), not _scratch_clone()'s "Concierge": they,
    not an agent, added the file. Falls back to a plain app identity when
    the machine has none, so the commit still happens.
    """
    for key, fallback in (("user.email", "stack-authoring@localhost"), ("user.name", APP_NAME)):
        subprocess.run(["git", "config", "--local", "--unset", key], cwd=scratch_path, stdin=subprocess.DEVNULL,
                       capture_output=True)
        own = subprocess.run(["git", "config", key], cwd=scratch_path, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True, encoding="utf-8")
        if own.returncode != 0 or not own.stdout.strip():
            _run(["git", "config", key, fallback], cwd=scratch_path)


def write_repo_files_bytes(files: dict, message: str, bank_root: Optional[str] = None) -> None:
    """
    Add or replace several files ({repo-relative path: bytes}) in ONE commit
    pushed straight to main, as the person (see _commit_as_the_person). For
    the bank's shared materials only: the person asked for each file to be
    shared, in the app, at that moment.
    """
    _commit_files({_validate_relative_path(path): data for path, data in files.items()}, message, _resolve_bank_root(bank_root))


def write_question_files(files: dict, message: str, bank_root: Optional[str] = None, layout: str = "native") -> None:
    """
    Add several questions ({path relative to the questions' folder: XML}) in ONE commit pushed straight to main, as the
    person, each in the form the bank stores (stored_form). For questions the person brings in from a file and asked,
    at that moment, to have in the bank (agents/bring_in.py); anything an assistant writes goes through a draft.
    """
    root = _resolve_bank_root(bank_root)
    folder = _layout_for(layout).root_folder
    _commit_files({f"{folder}/{_validate_relative_path(path, layout=layout)}": stored_form(xml, root).encode("utf-8")
                   for path, xml in files.items()}, message, root)


def _commit_files(files: dict, message: str, root: str) -> None:
    """{whole-repo path, already validated: bytes} in one commit pushed to main."""
    scratch_path = _scratch_clone(root)
    try:
        _commit_as_the_person(scratch_path)
        for safe_relative, data in files.items():
            full_path = _safe_repo_filesystem_path(safe_relative, scratch_path)
            os.makedirs(os.path.dirname(_long_path(full_path)), exist_ok=True)
            with open(_long_path(full_path), "wb") as f:
                f.write(data)
            _run(["git", "add", "--", safe_relative], cwd=scratch_path)
        _run(["git", "commit", "-m", message], cwd=scratch_path)
        _run(["git", "push", "origin", "main"], cwd=scratch_path)
    finally:
        _cleanup_scratch_clone(scratch_path)
    _run(["git", "fetch", "origin", "main"], cwd=root)  # so the next listing sees it at once


def delete_repo_paths(paths: list, message: str, bank_root: Optional[str] = None) -> None:
    """Remove several files in ONE commit pushed straight to main, as the person; a path already gone is skipped."""
    root = _resolve_bank_root(bank_root)
    scratch_path = _scratch_clone(root)
    try:
        _commit_as_the_person(scratch_path)
        removed = 0
        for relative_path in paths:
            safe_relative = _validate_relative_path(relative_path)
            if os.path.isfile(_safe_repo_filesystem_path(safe_relative, scratch_path)):
                _run(["git", "rm", "--", safe_relative], cwd=scratch_path)
                removed += 1
        if removed:
            _run(["git", "commit", "-m", message], cwd=scratch_path)
            _run(["git", "push", "origin", "main"], cwd=scratch_path)
    finally:
        _cleanup_scratch_clone(scratch_path)
    _run(["git", "fetch", "origin", "main"], cwd=root)


def create_repo_branch(branch_name: str, bank_root: Optional[str] = None) -> None:
    """
    Create a new remote branch off `main`'s current tip — a plain ref-to-ref
    push with no local checkout involved, so it's safe to call regardless of
    what's checked out anywhere else (the shared registered clone, or any
    session's own worktree). Part of the Concierge admin tools (see module
    docstring).

    Always off `main`: a bank's default branch is required to be main (see
    CLAUDE.md). This used to take a configurable `base_ref`, removed
    2026-08-10 — no caller ever set it, including tests, so it was untested
    behaviour on a real push.
    """
    root = _resolve_bank_root(bank_root)
    _run(["git", "fetch", "origin", "main"], cwd=root)
    _run(["git", "push", "origin", f"origin/main:refs/heads/{branch_name}"], cwd=root)


def delete_repo_branch(branch_name: str, bank_root: Optional[str] = None) -> None:
    """
    Delete a branch outright, on origin, regardless of whether it's tied
    to any known editing session — the admin-tools counterpart to the
    existing session-scoped delete_branch() above. No local checkout
    involved, so it's safe even if some other session's worktree has a
    different branch checked out at the same time.
    """
    root = _resolve_bank_root(bank_root)
    _run(["git", "push", "origin", "--delete", branch_name], cwd=root)


def discard_draft(branch_name: str, bank_root: Optional[str] = None) -> list:
    """
    A draft the person asked to throw away (a batch they abandoned, agents/
    batch.py's abandon()): its open pull request closed unmerged, then its
    working folder, its branch on origin and its local branch removed, as
    after a merge. Returns what was left, in words; [] when it is all gone.

    THE gh CALL IS UNTESTED, as close_pr()'s: tests stub this function.
    """
    root = _resolve_bank_root(bank_root)
    left = []
    try:
        if pr_state(branch_name, bank_root=root) == "OPEN":
            _run(["gh", "pr", "close", branch_name], cwd=root)
    except RuntimeError as e:
        left.append(f"its pull request ({_first_line(e)})")
    return left + _tidy_up_after_merge(root, branch_name, _find_worktree_for_branch(root, branch_name))


def pr_state(branch_name: str, bank_root: Optional[str] = None) -> str:
    """The state of the branch's pull request on GitHub: "OPEN", "MERGED" or "CLOSED"; "" when it has none."""
    root = _resolve_bank_root(bank_root)
    try:
        raw = _run(["gh", "pr", "view", branch_name, "--json", "state"], cwd=root)
    except RuntimeError as e:
        if "no pull requests found" in str(e).lower():
            return ""
        raise
    return str((json.loads(raw) if raw else {}).get("state") or "").upper()


_CLOSING = re.compile(r"\b(?:closes|fixes|resolves) ((?:[\w.-]+/[\w.-]+)?#\d+)", re.IGNORECASE)


def merge_branch_to_main(branch_name: str, bank_root: Optional[str] = None, reviewed: Optional[dict] = None,
                         closes: Optional[list] = None) -> None:
    """
    Merge a draft's branch into `main` and delete it: In progress's Add to
    bank, a batch's, and the Concierge's (only when the person's own message
    asked for it, agents/concierge.py).

    AS merge_pr DOES IT, IN ONE PUSH (2026-12-30; Michele: "why does adding to
    bank take long?"). It copied the whole bank twice into scratch folders and
    made seven round trips to GitHub one after the other; now one fetch, the
    review marks and the merge made here on git's objects, and one atomic push
    (_merge_by_push). GitHub marks the pull request merged by itself. A
    protected main still asks GitHub for its own merge.

    `reviewed`: {path: XML} of the questions the person approves by adding
    them; their marks go in with it. `closes`: the issue numbers it closes,
    when the caller knows them; else read from the pull request's text. The
    commit says them, as merge_pr's does.
    """
    root = _resolve_bank_root(bank_root)
    if closes is None:
        try:
            text = json.loads(_run(["gh", "pr", "view", branch_name, "--json", "body"], cwd=root) or "{}").get("body") or ""
        except (RuntimeError, ValueError):
            text = ""   # no pull request: nothing to close
        named = list(dict.fromkeys(_CLOSING.findall(text)))
    else:
        named = [f"#{number}" for number in closes]
    message = "\n\n".join([f"Merge {branch_name}", *(["\n".join(f"Closes {issue}." for issue in named)] if named else [])])
    with _bank_writes_take_turns(root):
        _run(["git", "fetch", "origin", "main", branch_name], cwd=root)
        seen = source = _run(["git", "rev-parse", f"origin/{branch_name}"], cwd=root)
        if reviewed:
            try:
                source, _ = _with_review_marks(seen, reviewed, ["person"], root)
            except (RuntimeError, ValueError, OSError) as exc:   # a mark that can't be written never stops the merge
                print(f"Review marks not written for {branch_name}: {exc}", file=sys.stderr)
        if _merge_by_push(branch_name, root, message, source=source, seen=seen):
            _tidy_up_after_merge(root, branch_name, _find_worktree_for_branch(root, branch_name), on_origin=False)
            return
        if source != seen:
            _run(["git", "push", "origin", f"{source}:refs/heads/{branch_name}"], cwd=root)

    # Main is protected: GitHub's own merge of its pull request, else a plain one.
    try:
        pr_state_now = json.loads(_run(["gh", "pr", "view", branch_name, "--json", "state"], cwd=root) or "{}").get("state")
    except RuntimeError:
        pr_state_now = None
    if pr_state_now == "OPEN":
        # As merge_pr: the merge first, taking turns; a draft's folder still holding the branch
        # (an Add to bank that crashed) no longer fails a merge GitHub has made.
        with _bank_writes_take_turns(root):
            _merge_open_pr(branch_name, root)
            _tidy_up_after_merge(root, branch_name, _find_worktree_for_branch(root, branch_name))
        _run(["git", "fetch", "origin", "--prune"], cwd=root)
        return

    scratch_path = _scratch_clone(root)
    try:
        _run(["git", "fetch", "origin", branch_name], cwd=scratch_path)
        _run(["git", "merge", f"origin/{branch_name}", "--no-edit"], cwd=scratch_path)
        _run(["git", "push", "origin", "main"], cwd=scratch_path)
    finally:
        _cleanup_scratch_clone(scratch_path)
    delete_repo_branch(branch_name, bank_root=root)
