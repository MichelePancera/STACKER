"""
Moving and deleting a bank's questions by hand (Michele, 2026-10-23: "I
cannot change the position of a question from one category to another. I
cannot delete by hand a question"). A block with a stated contract, as issue
#27 shapes pipeline steps: the web app's bank page uses it today, and a
Concierge tool can wrap the same two calls later.

    check_change(...)  -> BankChange: what would move or go, and every
                          reason it can't, in words. Changes nothing.
    apply_change(...)  -> the change made: ONE branch and pull request for
                          the whole change (every ticked question), merged
                          at once, so the bank's history keeps a record of it
                          (Michele's choice, 2026-10-23). A merge that fails
                          leaves the pull request open: it shows In progress.

Since 2026-12-30 (a tester tidying a collection): TAG, tags put on or taken off
every ticked question; RENAME, one question's title; and RESTORE, a deleted question back from the bank's
history as it was (deleted_questions() lists them), with its review and
Community marks.

A CATEGORY IS A FOLDER (agents/app_service.py's question_category): moving a
question is moving its files. In a native bank the question's own folder
(questions/<category>/<name>/<name>.xml, with its plan, fields and log next
to it) moves whole; an older flat file (<category>/<name>.xml) moves with
whichever companion files it has. A new category is made by moving into it;
an emptied one is gone, as git keeps no empty folders. No XML is rewritten
(the bank stays import-safe as it is). A question's review mark
(reviews/<its path>.json, agents/question_review.py, #28) moves with it, and
goes when it goes, in the same commit; so does its Community mark
(sharing/<its path>.json, agents/question_sharing.py).

REFUSED, each with its reason:
- a question with an open draft: the draft would add it back, or conflict;
- a question a quiz uses in a fixed slot (the quiz names it by path), and a
  change that leaves a quiz's random pick short (agents/quiz.py's own check,
  before against after). Quizzes on the bank's main only: a quiz's open
  draft isn't looked at (it is checked again when it is saved);
- MOVING in a bank Moodle's qbank_gitsync manages: gitsync keys a question
  by its file's path, so a moved file becomes a NEW Moodle question and the
  old one an orphan (docs/webapp/research_gitsync.md, "Rename or move").
  Deleting there is allowed: Moodle keeps the question until the next
  gitsync sync, which offers to delete it, one confirmation each;
- a place that is taken, or a category that can't be a folder.

`held`: {question path: [open draft branches]}, and `quiz_drafts`, the
open quiz drafts: both from in_progress() (issue #33), which the callers
ask first, so the checks themselves ask GitHub nothing.
"""

import hashlib
import os
import re
import time
from dataclasses import dataclass, field
from typing import Optional

from agents import question_bank, quiz
from agents.new_question import save_path_for
from agents.question_details import TAGS, details_of, with_details
from agents.question_settings import apply_settings
from agents.question_review import REVIEWS_FOLDER, mark_path
from agents.question_sharing import SHARING_FOLDER
from agents.question_sharing import mark_path as sharing_mark_path
from agents.app_name import APP_NAME

MOVE, DELETE, TAG, RESTORE, RENAME = "move", "delete", "tag", "restore", "rename"
ACTIONS = (MOVE, DELETE, TAG, RESTORE, RENAME)
DELETED_SHOWN = 100
BRANCH_PREFIX = "bank-edit/"

# Said once over a gitsync bank's delete (a warning, not a refusal).
GITSYNC_DELETE_NOTE = ("This bank is linked to Moodle through gitsync: Moodle keeps these questions until the "
                       "next sync, which offers to delete each one and asks you first.")
NATIVE_DELETE_NOTE = ("Copies already imported into Moodle stay there. The question's past versions stay in "
                      "the bank's history: Deleted questions, on the bank's list, brings it back.")
GITSYNC_MOVE_REFUSAL = ("This bank is linked to Moodle through gitsync, which knows each question by its "
                        "file's place: a moved question would become a new question in Moodle and the old one "
                        "would be left behind. Move it in Moodle instead, then export the bank again.")


@dataclass
class BankChange:
    """
    What a move or delete would do. `moves`: [(from, to)] whole-repo paths
    (files, or a question's whole folder); `deletes`: whole-repo paths.
    `refusals` empty means it can be applied; `notes` are said to the
    person before they confirm; `moved`: {question path: its new path}.
    """
    action: str
    questions: list
    category: str = ""
    moves: list = field(default_factory=list)
    deletes: list = field(default_factory=list)
    refusals: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    moved: dict = field(default_factory=dict)
    add_tags: list = field(default_factory=list)      # TAG
    remove_tags: list = field(default_factory=list)
    title: str = ""                                   # RENAME: the one question's new title
    brings: list = field(default_factory=list)        # RESTORE: [(the commit that still has it, whole-repo path)]

    def as_dict(self) -> dict:
        return {"action": self.action, "questions": list(self.questions), "category": self.category,
                "moves": [{"from": a, "to": b} for a, b in self.moves], "deletes": list(self.deletes),
                "refusals": list(self.refusals), "notes": list(self.notes), "moved": dict(self.moved)}


def _name(path: str) -> str:
    """A question as the refusals name it: its file name without .xml."""
    return os.path.splitext(os.path.basename(path))[0]


def _files_on_main(root: str, repo_path: str) -> list:
    """Every file on origin/main at or under `repo_path`."""
    listing = question_bank._run(["git", "ls-tree", "-r", "--name-only", "origin/main", "--", repo_path], cwd=root)
    return [line for line in listing.splitlines() if line]


def _question_files(root: str, layout: str, path: str) -> tuple:
    """
    (what moves or goes as one, [whole-repo paths]): a native question's own
    folder, or a flat file with the companion files it has.
    """
    root_folder = question_bank._layout_for(layout).root_folder
    if layout == "native" and question_bank._is_folder_per_question_convention(path):
        folder = f"{root_folder}/{os.path.dirname(path)}"
        return folder, [folder]
    companions = [path, question_bank._logs_path_for(path), question_bank._description_path_for(path),
                  question_bank._fields_path_for(path)]
    present = set(_files_on_main(root, f"{root_folder}/{os.path.dirname(path)}" if os.path.dirname(path) else root_folder))
    return f"{root_folder}/{path}", [f"{root_folder}/{p}" for p in companions if f"{root_folder}/{p}" in present]


def _new_path(path: str, category: str, layout: str) -> str:
    """The question's path in `category` (its own folder kept in a native bank). ValueError in words."""
    file_name = os.path.basename(path)
    if layout == "native" and question_bank._is_folder_per_question_convention(path):
        file_name = f"{_name(path)}/{file_name}"
    return save_path_for(category, file_name)


def _quiz_refusals(root: str, layout: str, questions: list, after: set, quiz_drafts: Optional[dict] = None) -> list:
    """
    Every quiz this change would break, in words: a fixed slot's question, or
    a random pick left short. The quizzes on main, and each open quiz draft's
    (`quiz_drafts`: quiz.open_quiz_drafts, issue #33), read on its branch: a
    draft merged later would break just the same.
    """
    before = set(question_bank._list_xml_files_on_ref("origin/main", root, layout=layout))
    refusals = []
    places = [("origin/main", stem, "") for stem in quiz._quiz_stems_on_ref("origin/main", root, layout)]
    for branch in sorted(quiz_drafts or {}):
        places += [(f"origin/{branch}", stem, " draft") for stem in quiz._quiz_stems_on_ref(f"origin/{branch}", root, layout)
                   if quiz.draft_branch(stem) == branch]
    for ref, stem, draft in places:
        try:
            one = quiz.read_quiz_at(stem, ref, root, layout)
        except ValueError:
            continue
        pending = " (not in the bank yet)" if draft else ""
        used = [q.question for q in one.questions if not q.in_quiz_folder and q.question in questions]
        if used:
            names = ", ".join(f"'{_name(p)}'" for p in used)
            them = "it" if len(used) == 1 else "them"
            refusals.append(f"The quiz{draft} '{one.name}'{pending} uses {names}: take {them} out of the quiz first"
                            + (", or add the draft to the bank or close it." if draft else "."))
            continue
        if not one.randomslots:
            continue
        folder_questions = quiz._quiz_folder_questions(stem, ref, root, layout)
        was = set(quiz.quiz_problems(one, before, layout, folder_questions))
        new = [p for p in quiz.quiz_problems(one, after, layout, folder_questions) if p not in was]
        refusals.extend(f"The quiz{draft} '{one.name}'{pending} would no longer work: {p}" for p in new)
    return refusals


def in_progress(bank_root: str, layout: str, held: dict) -> tuple:
    """
    What is in progress in the bank, for a move or delete (issue #33), as
    (held, quiz_drafts). `held`: {question path: [branches]} from the open
    pull requests (the bank browser's open_session_branches), to which this
    adds every question-edit/ branch pushed in the last 30 minutes, whose
    pull request may not be open yet (the rule question_bank uses for a new
    question's name). `quiz_drafts`: the open quiz drafts (one GitHub call).
    The bank page's route and the Concierge both ask here, so they agree.
    """
    root = question_bank._resolve_bank_root(bank_root)
    question_bank._run(["git", "fetch", "origin", "--prune"], cwd=root)
    held = {path: list(branches) for path, branches in (held or {}).items()}
    known = {branch for branches in held.values() for branch in branches}
    refs = question_bank._run(["git", "for-each-ref", "--format=%(refname:short) %(committerdate:unix)",
                               "refs/remotes/origin/question-edit/"], cwd=root)
    now = time.time()
    for line in refs.splitlines():
        ref, _, stamp = line.strip().rpartition(" ")
        branch = ref[len("origin/"):] if ref.startswith("origin/") else ref
        if not ref or branch in known or not stamp.isdigit():
            continue
        if now - int(stamp) >= question_bank._YOUNG_DRAFT_SECONDS:
            continue  # older with no pull request: abandoned, as everywhere else
        for path in question_bank.questions_changed_on_branch(branch, bank_root=root, layout=layout, fetch=False):
            held.setdefault(path, []).append(branch)
    return held, quiz.open_quiz_drafts(root)


def deleted_questions(bank_root: str, layout: str, fetch: bool = True) -> list:
    """
    The questions taken out of the bank and not there now, the last first: [{"path", "title", "category", "when", "by",
    "commit"}] (`commit`: the one that took it out). A moved question isn't one: git sees the same file elsewhere.
    """
    from agents.app_service import question_category
    root = question_bank._resolve_bank_root(bank_root)
    if fetch:
        question_bank._run(["git", "fetch", "origin", "main"], cwd=root)
    folder = question_bank._layout_for(layout).root_folder
    log = question_bank._run(["git", "-c", "core.quotepath=off", "log", "origin/main", "-M", "--diff-filter=D", "--name-only",
                              "--format=%x01%H%x02%cI%x02%an", "--", folder], cwd=root)
    now, found = set(question_bank._list_xml_files_on_ref("origin/main", root, layout=layout)), {}
    for entry in log.split("\x01")[1:]:
        head, *files = entry.splitlines()
        commit, when, by = head.split("\x02")
        for name in filter(None, files):
            path = name[len(folder) + 1:]
            if path.endswith(".xml") and path not in now and path not in found and len(found) < DELETED_SHOWN:
                found[path] = {"path": path, "title": question_bank.derive_question_title(path), "when": when, "by": by,
                               "category": question_category(path, layout), "commit": commit}
    return list(found.values())


def _restored(change: BankChange, root: str, layout: str, on_main: set) -> None:
    gone = {one["path"]: one["commit"] for one in deleted_questions(root, layout, fetch=False)}
    folder = question_bank._layout_for(layout).root_folder
    for path in change.questions:
        if path in on_main:
            change.refusals.append(f"'{_name(path)}' is in the bank already.")
        elif path not in gone:
            change.refusals.append(f"'{_name(path)}' isn't among the bank's deleted questions.")
        else:
            before = gone[path] + "^"
            whole = layout == "native" and question_bank._is_folder_per_question_convention(path)
            unit = [os.path.dirname(path)] if whole else [path, *(f(path) for f in (
                question_bank._logs_path_for, question_bank._description_path_for, question_bank._fields_path_for))]
            for wanted in [*(f"{folder}/{p}" for p in unit), mark_path(path), sharing_mark_path(path)]:
                if question_bank._run(["git", "ls-tree", "-r", "--name-only", before, "--", wanted], cwd=root).strip():
                    change.brings.append((before, wanted))


def _some(tags) -> list:
    return list(dict.fromkeys(t.strip() for one in tags or [] for t in str(one).split(",") if t.strip()))


def check_change(bank_root: str, layout: str, action: str, paths: list, category: str = "",
                 held: Optional[dict] = None, fetch: bool = True,
                 quiz_drafts: Optional[dict] = None, add_tags=(), remove_tags=(), title: str = "") -> BankChange:
    """
    What moving `paths` into `category` (action MOVE), or deleting them
    (DELETE), would do, and every reason it can't. Reads the local copy of
    the bank's main, downloaded first unless `fetch` is False. Changes nothing.
    """
    root = question_bank._resolve_bank_root(bank_root)
    if action not in ACTIONS:
        raise ValueError(f"Unknown change '{action}': it is one of {', '.join(ACTIONS)}.")
    if fetch:
        question_bank._run(["git", "fetch", "origin", "main"], cwd=root)
    questions = []
    for path in paths:
        safe = question_bank._validate_relative_path(path, layout=layout)
        if safe not in questions:
            questions.append(safe)
    change = BankChange(action=action, questions=questions, category=_tidy_category(category) if action == MOVE else "")
    if not questions:
        change.refusals.append("No question was chosen.")
        return change
    if action == MOVE and question_bank._layout_for(layout).managed_externally:
        change.refusals.append(GITSYNC_MOVE_REFUSAL)
        return change

    on_main = set(question_bank._list_xml_files_on_ref("origin/main", root, layout=layout))
    held = held or {}
    if action == RESTORE:
        _restored(change, root, layout, on_main)
        return change
    if action == TAG:
        change.add_tags = _some(add_tags)
        change.remove_tags = [t for t in _some(remove_tags) if t not in change.add_tags]
        if not change.add_tags and not change.remove_tags:
            change.refusals.append("Write a tag to add, or choose one to take off.")
    if action == RENAME:
        change.title = " ".join(title.split())
        if not change.title or len(questions) != 1:
            change.refusals.append("Write its new name.")
    in_place = action in (TAG, RENAME)
    root_folder = question_bank._layout_for(layout).root_folder
    after = set(on_main)
    landing: dict = {}
    # The questions' review marks (agents/question_review.py, #28): a mark moves with its question and goes
    # with it, so a moved question stays reviewed and a deleted one leaves nothing behind.
    marks = set(_files_on_main(root, REVIEWS_FOLDER))
    # Its Community mark (agents/question_sharing.py) too: a moved question stays shared, a deleted one leaves none.
    shared = set(_files_on_main(root, SHARING_FOLDER))
    for path in questions:
        if path not in on_main:
            change.refusals.append(f"'{_name(path)}' isn't in the bank (it may be a draft not added yet).")
            continue
        if held.get(path):
            change.refusals.append(f"'{_name(path)}' has a draft that isn't in the bank yet. Add the draft to "
                                   f"the bank or close it first, so it doesn't "
                                   + ("put its old tags back." if action == TAG else "put its old name back." if action == RENAME else "bring the question back."))
            continue
        if in_place:
            continue
        unit, files = _question_files(root, layout, path)
        after.discard(path)
        if action == DELETE:
            change.deletes.extend(files)
            if mark_path(path) in marks:
                change.deletes.append(mark_path(path))
            if sharing_mark_path(path) in shared:
                change.deletes.append(sharing_mark_path(path))
            continue
        try:
            new = _new_path(path, change.category, layout)
        except ValueError as exc:
            change.refusals.append(str(exc))
            return change
        if new == path:
            change.refusals.append(f"'{_name(path)}' is already in {change.category or 'the top category'}.")
            continue
        new_unit = f"{root_folder}/{os.path.dirname(new)}" if unit != f"{root_folder}/{path}" else f"{root_folder}/{new}"
        if new in on_main or new in landing or held.get(new) or _files_on_main(root, new_unit):
            change.refusals.append(f"There is already a question called '{_name(path)}' in "
                                   f"{change.category or 'the top category'}.")
            continue
        landing[new] = path
        change.moved[path] = new
        after.add(new)
        if unit == f"{root_folder}/{path}":   # a flat file: each companion next to it
            old_dir, new_dir = os.path.dirname(path), os.path.dirname(new)
            for f in files:
                rest = f[len(f"{root_folder}/{old_dir}/") if old_dir else len(f"{root_folder}/"):]
                change.moves.append((f, f"{root_folder}/{new_dir}/{rest}" if new_dir else f"{root_folder}/{rest}"))
        else:
            change.moves.append((unit, new_unit))
        if mark_path(path) in marks:
            change.moves.append((mark_path(path), mark_path(new)))
        if sharing_mark_path(path) in shared:
            change.moves.append((sharing_mark_path(path), sharing_mark_path(new)))
    if in_place:
        return change
    change.refusals.extend(_quiz_refusals(root, layout, questions, after, quiz_drafts))
    if action == DELETE:
        change.notes.append(GITSYNC_DELETE_NOTE if question_bank._layout_for(layout).managed_externally
                            else NATIVE_DELETE_NOTE)
    return change


def _tidy_category(category: str) -> str:
    """'algebra / linear', however it was typed ('algebra/linear ', '/algebra//linear')."""
    return " / ".join(part.strip() for part in (category or "").split("/") if part.strip())


def _branch_for(change: BankChange) -> str:
    """A branch name saying what the change is, unique enough (a short hash of what it touches)."""
    words = re.sub(r"[^a-z0-9]+", "-", f"{change.action} {_name(change.questions[0])}".lower()).strip("-")[:40]
    digest = hashlib.sha1("\n".join([change.action, change.category, change.title, *change.add_tags, "-", *change.remove_tags, *change.questions]).encode("utf-8")).hexdigest()
    return f"{BRANCH_PREFIX}{words}-{digest[:7]}"


def _message(change: BankChange) -> str:
    count = len(change.questions)
    what = f"'{_name(change.questions[0])}'" if count == 1 else f"{count} questions"
    title = (f"Move {what} to {change.category or 'the top category'}" if change.action == MOVE
             else f"Tag {what}: {', '.join([*('+' + t for t in change.add_tags), *('-' + t for t in change.remove_tags)])}"[:200] if change.action == TAG
             else f"Rename {what}: {change.title}"[:200] if change.action == RENAME
             else f"Bring back {what}" if change.action == RESTORE else f"Delete {what}")
    return title + "\n\n" + "\n".join(f"- {p}" for p in change.questions)


def _rewrite(change: BankChange, scratch: str, layout: str) -> None:
    """The tags put on and taken off, or the new name, in each file; every other byte as it was."""
    folder = question_bank._layout_for(layout).root_folder
    for path in change.questions:
        full = question_bank._long_path(question_bank._safe_repo_filesystem_path(f"{folder}/{path}", scratch))
        with open(full, encoding="utf-8", newline="") as f:
            xml = f.read()
        if change.action == RENAME:
            new = apply_settings(xml, f"NAME: {change.title}")
        else:
            now = _some([details_of(xml)[TAGS]])
            wanted = _some([*(t for t in now if t not in change.remove_tags), *change.add_tags])
            new = xml if wanted == now else with_details(xml, {TAGS: ", ".join(wanted)})
        if new != xml:
            with open(full, "w", encoding="utf-8", newline="") as f:
                f.write(new)
            question_bank._run(["git", "add", "--", f"{folder}/{path}"], cwd=scratch)


def apply_change(bank_root: str, layout: str, action: str, paths: list, category: str = "",
                 held: Optional[dict] = None, quiz_drafts: Optional[dict] = None, add_tags=(), remove_tags=(), title: str = "") -> dict:
    """
    Make the change, checked again first (ValueError with every refusal
    when it can't): one commit as the person on a new branch, its pull
    request, merged at once. Returns {"branch", "url", "merged", "problem",
    "moved"} (`moved`: {question path: its new path}):
    `merged` False when GitHub didn't merge it, `problem` then saying why;
    the pull request is left open. RuntimeError when git or gh fails before.
    """
    root = question_bank._resolve_bank_root(bank_root)
    change = check_change(root, layout, action, paths, category, held=held, quiz_drafts=quiz_drafts,
                          add_tags=add_tags, remove_tags=remove_tags, title=title)
    if change.refusals:
        raise ValueError(" ".join(change.refusals))
    branch, message = _branch_for(change), _message(change)
    scratch = question_bank._scratch_clone(root)
    try:
        question_bank._commit_as_the_person(scratch)
        question_bank._run(["git", "checkout", "-B", branch, "origin/main"], cwd=scratch)
        for old, new in change.moves:
            parent = os.path.dirname(question_bank._safe_repo_filesystem_path(new, scratch))
            os.makedirs(question_bank._long_path(parent), exist_ok=True)
            question_bank._run(["git", "mv", "--", old, new], cwd=scratch)
        for gone in change.deletes:
            question_bank._run(["git", "rm", "-r", "-q", "--", gone], cwd=scratch)
        for commit, wanted in change.brings:
            question_bank._run(["git", "checkout", commit, "--", wanted], cwd=scratch)
        if action in (TAG, RENAME):
            _rewrite(change, scratch, layout)
            if not question_bank._run(["git", "diff", "--cached", "--name-only"], cwd=scratch).strip():
                raise ValueError("They have these tags already: nothing to change." if action == TAG else "It has this name already.")
        question_bank._run(["git", "commit", "-m", message], cwd=scratch)
        question_bank._run(["git", "push", "--force", "origin", branch], cwd=scratch)
    finally:
        question_bank._cleanup_scratch_clone(scratch)
    title, _, body = message.partition("\n\n")
    made = question_bank._run(["gh", "pr", "create", "--base", "main", "--head", branch, "--title", title,
                               "--body", body + f"\n\nMade by hand from the {APP_NAME} app."], cwd=root)
    url = (made.strip().splitlines() or [""])[-1]  # gh prints the pull request's address last
    try:
        question_bank.merge_branch_to_main(branch, bank_root=root)
    except RuntimeError as exc:
        return {"branch": branch, "url": url, "merged": False, "moved": change.moved,
                "problem": f"GitHub didn't merge it, so the change waits In progress as a draft: {exc}"}
    question_bank._run(["git", "fetch", "origin", "--prune"], cwd=root)
    return {"branch": branch, "url": url, "merged": True, "problem": "", "moved": change.moved}
