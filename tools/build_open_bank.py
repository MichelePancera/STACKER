"""
Seeds the open bank (agents/open_bank.py) from STACK's question library, HELM left out (Michele, 2026-11-26),
and indexes every question the open bank holds, seeded or not.

    python tools/build_open_bank.py --out C:/path/to/STACKER-open-bank
    python tools/build_open_bank.py --out ... --words-from C:/path/to/old/plan_library.json

FREE: no model is called. For every question of the library (STACK_SOURCE_DIR in .env) it writes, under
questions/<the library's folders>/<name>/:
- <name>.xml, the question written out import-safe (agents/moodle_import_defaults.py), as every bank holds it;
- <name>_description.md, its description (the final plan, what a student sees, the implementation notes; Michele,
  2026-11-28), written by code from the plan form (agents/plan_form.py's to_description_text);
- <name>_logs.md, where it came from (file, STACK commit), its licence, and what was done to it;
and index/plan_library.json, the plan library entry of each (agents/plan_library.py), the Planner's search;
index/examples_catalog.json, the same questions as the Author's examples (agents/examples_catalog.py's
Example records, as tools/build_examples_catalog.py makes them: a question whose fields view can't be made
is left out of it, as there); and README.md. Each question is read and parsed once, for all three.

WHAT IT MANAGES, AND WHAT IT LEAVES ALONE. The open bank also holds questions that are not STACK's: golden
questions (agents/golden.py) and, later, what people give back. Until 2026-11-26 a rebuild deleted every
folder the library didn't have, so it would have wiped them. Now a folder is the seed's to rewrite or remove
only when its log says the seed wrote it and nothing else happened to it since: the log's only entry is
"## Entry 1 — open bank seed", and there is no `<name>_golden.md`. Every other folder is left exactly as it
is, and indexed from its own files (seed_folder() and index_from_files() below):
- a seeded question changed since (its log has a later entry) or marked golden keeps its id ("library:<key>",
  the seed's) and is never rewritten, not even when STACK's library changes it or drops it;
- any other question folder is kind "open", id "open:<folder>" in the plan index and the catalog alike (the
  prefix keeps it apart from STACK's ids, and off the shelf of STACK's Features and Templates that the
  Author always sees); its plan is its `_description.md`, its source and licence its log's
  "- **Source:** ..." and "- **Licence:** ..." lines.
A folder's path is kept from one run to the next (the seed's log names the library question it holds), and a
new library question never gets a folder a question already has.

THE WORDS. A plan read by code alone has the parts, the boxes, what counts as right and the mistakes, but
not what the question tests or each mistake means: those are the plan reader's words, one billed call per
question. --words-from carries the words of a plan library built before (tools/build_plan_library.py),
by the question's id, so they aren't paid for twice; the clone's own index is read for them too, so a rebuild
without --words-from loses none. The questions without any are listed at the end.

Run it into a clone of the repo. Committing and pushing are left to the person running it.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from typing import Optional

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from agents.examples_catalog import (EXCLUDED_LICENCES, LIBRARY_SOURCES, example_from, library_dir,  # noqa: E402
                                     topic_of)
from agents.golden import read_golden  # noqa: E402
from agents.moodle_import_defaults import make_import_safe  # noqa: E402
from agents.open_bank import CATALOG_RELATIVE, INDEX_RELATIVE, QUESTIONS_FOLDER, folder_for, leaf_name  # noqa: E402
from agents.plan_form import from_rows, to_description_text  # noqa: E402
from agents.plan_library import (LibraryQuestion, _entry, carry_words, library_questions,  # noqa: E402
                                 load_library)

README = """# STACKER open bank

Questions with their plans, shared by every STACKER instance: the Planner and the Author start from one of
these when it fits what is asked, instead of writing from scratch. Internal testing for now.

- `questions/<topic folders>/<name>/`: the question (`<name>.xml`, import-safe Moodle XML), its plan
  (`<name>_description.md`) and its log (`<name>_logs.md`: where it came from, its licence, what changed).
- `index/plan_library.json`: the search index STACKER's Planner reads (one entry per question).
- `index/examples_catalog.json`: the same questions as examples for STACKER's AI author (their fields, tags
  and topic).

## Where the questions come from

Seeded from STACK's question library (`samplequestions/stacklibrary` in
[STACK's source](https://github.com/maths/moodle-qtype_stack), commit {commit}), by STACKER's
`tools/build_open_bank.py`. STACK's licence page says: "The other STACK sample questions and materials,
contained in the subdirectories of `samplequestions/`, is Licensed under the Creative Commons
Attribution-ShareAlike 4.0 International License" (https://creativecommons.org/licenses/by-sa/4.0/).
The HELM collection is left out: it is CC BY-NC 4.0.

Changes made to each question: written out import-safe (every element Moodle's importer would otherwise fill
with its own default), and a plan written for it. Each question's log names its source file.

## Golden questions

A question is golden when its folder also holds `<name>_golden.md`: why it is exemplary, in free Markdown.
The index marks it (`golden: true`, and the file's text as `golden_why`), and a golden question that fits what
is asked is proposed ahead of one that fits about as well. A rebuild never rewrites or removes a golden
question.

## Other questions

A question folder the seed didn't write (its log doesn't start with "## Entry 1 — open bank seed"), or one
changed since (its log has a later entry), is never rewritten or removed by a rebuild, and is indexed as it
is: its plan is its `_description.md`, its source and licence its log's `- **Source:** ...` and
`- **Licence:** ...` lines.
"""

SEED_ENTRY = "open bank seed"
# A log's entry headings, "## Entry 1 — open bank seed".
_ENTRY_HEADING = re.compile(r"^## Entry \d+ — (.+?)\s*$", re.M)
# The seed entry's source: the library file, and which question of it when the file holds several.
_SEED_SOURCE = re.compile(r"samplequestions/stacklibrary/([^`]+?\.xml)`(?: \(question (\d+) of the file\))?")


def _log_line(log: str, label: str) -> str:
    """The text of a log's "- **<label>:** ..." line (the first one), "" when there is none."""
    match = re.search(rf"^- \*\*{label}:\*\*[ \t]*(.+?)[ \t]*$", log, re.M)
    return match.group(1) if match else ""


def _stack_commit(source_dir: str) -> str:
    try:
        return subprocess.run(["git", "-C", source_dir, "log", "-1", "--format=%h %cs"], capture_output=True,
                              text=True, timeout=30).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _log_text(path: str, question, commit: str, worded: bool) -> str:
    # seed_folder() reads this back: keep its heading and its Source line as they are.
    plan_by = "code, with the plan reader's words" if worded else "code only (the plan reader's words not written yet)"
    return (f"# Metadata — {path}/{leaf_name(path)}.xml\n\n"
            f"## Entry 1 — {SEED_ENTRY}\n\n"
            f"- **Source:** STACK question library, `samplequestions/stacklibrary/{question.source}`"
            f"{' (question ' + question.key.split('#')[1] + ' of the file)' if '#' in question.key else ''}, "
            f"STACK commit {commit}.\n"
            f"- **Title:** {question.title}\n"
            f"- **Licence:** {question.licence}, by STACK's authors.\n"
            f"- **Changed:** written out import-safe; plan written by {plan_by}.\n")


# --- The folders already in the clone -------------------------------------------------------------------

@dataclass
class Folder:
    """A question folder found in the clone, and what its log and its golden mark say."""
    path: str                 # under questions/, with "/"
    log: str                  # its `<name>_logs.md`, "" when it has none
    seed_key: str             # the library question the seed wrote here ("Topics/x/file#2"), "" when not seeded
    seed_only: bool           # the seed's entry is the log's only one: nothing happened to it since
    golden_why: Optional[str] # its `<name>_golden.md` (agents/golden.py), None when it isn't golden

    @property
    def managed(self) -> bool:
        """The seed's to rewrite or remove: seeded, unchanged since, and not golden."""
        return bool(self.seed_key) and self.seed_only and self.golden_why is None


def seed_folder(log: str, path: str) -> tuple:
    """
    (the library key the seed wrote, whether nothing else is in the log) from the log of the question at
    `path`; ("", False) when its first entry isn't the seed's, or the log names another folder (a seeded
    folder copied or moved by a person, log and all, is theirs: never removed as a duplicate). The key is
    the library file without .xml, "#N" for its Nth question, as agents/plan_library.py's
    library_questions() names it.
    """
    entries = _ENTRY_HEADING.findall(log)
    names_this_folder = log.startswith(f"# Metadata — {path}/{leaf_name(path)}.xml\n")
    if not entries or entries[0] != SEED_ENTRY or not names_this_folder:
        return "", False
    source = _SEED_SOURCE.search(log)
    if not source:
        return "", False
    key = source.group(1)[:-4] + (f"#{source.group(2)}" if source.group(2) else "")
    return key, len(entries) == 1


def question_folders(questions_root: str) -> dict:
    """path under questions/ -> Folder, for every folder holding `<its name>.xml`."""
    found = {}
    for dirpath, dirs, files in os.walk(questions_root):
        dirs.sort()
        name = os.path.basename(dirpath)
        if f"{name}.xml" not in files:
            continue
        path = os.path.relpath(dirpath, questions_root).replace(os.sep, "/")
        log_file = os.path.join(dirpath, f"{name}_logs.md")
        log = ""
        if os.path.isfile(log_file):
            with open(log_file, encoding="utf-8", errors="replace") as f:
                log = f.read()
        key, seed_only = seed_folder(log, path)
        found[path] = Folder(path, log, key, seed_only, read_golden(dirpath))
    return found


def _level_of(key: str) -> str:
    """How far a seeded question can be trusted as an example, from its library folder (LIBRARY_SOURCES)."""
    top = key.split("/", 1)[0]
    return next((level for folder, level, _licence in LIBRARY_SOURCES if folder == top), "")


# Every question of the open bank not seeded from STACK's library: its kind in the plan index, and the
# prefix of its id there and in the examples catalog.
OPEN_KIND = "open"
# DRAFT wording for Michele: how such an example is described in the Author's examples table (its Level column).
OPEN_LEVEL = "open bank question"


def index_from_files(folder: Folder, questions_root: str, question: Optional[LibraryQuestion] = None):
    """
    (PlanEntry, Example or None) of a question folder the seed doesn't rewrite, read from its own files; None
    when its XML can't be parsed. `question` is the library question it was seeded from, when the library
    still has it: its title, topic and licence are the library's. A seeded folder keeps the seed's id, so the
    plan reader's words written for it are still found.
    """
    from agents.question_model import parse_question_xml
    directory = os.path.join(questions_root, *folder.path.split("/"))
    leaf = leaf_name(folder.path)
    with open(os.path.join(directory, f"{leaf}.xml"), encoding="utf-8", errors="replace") as f:
        xml = f.read()
    try:
        model = parse_question_xml(xml if "<quiz" in xml else f"<quiz>{xml}</quiz>")
    except Exception:
        return None
    plan = ""
    description = os.path.join(directory, f"{leaf}_description.md")
    if os.path.isfile(description) and not folder.seed_only:
        # A seeded folder untouched since has the plan code wrote, already in its rows: only a plan a
        # person wrote or changed is worth searching as written.
        with open(description, encoding="utf-8", errors="replace") as f:
            plan = f.read().strip()
    licence = (question.licence if question else "") or \
        re.split(r",| by ", _log_line(folder.log, "Licence"), maxsplit=1)[0].strip().rstrip(".")
    if folder.seed_key:
        kind, key = "library", folder.seed_key
        source_match = _SEED_SOURCE.search(folder.log)
        source = question.source if question else (source_match.group(1) if source_match else "")
        level = question.level if question else _level_of(folder.seed_key)
        example_id = folder.seed_key
    else:
        kind, key = OPEN_KIND, folder.path
        source = _log_line(folder.log, "Source").rstrip(".")
        level = OPEN_LEVEL
        example_id = f"{OPEN_KIND}:{folder.path}"
    # Its own files first: a person may have edited a golden or changed question's name.
    title = model.title or _log_line(folder.log, "Title") or (question.title if question else "") or leaf
    topic = question.topic if question else topic_of(folder.path.split("/")[:-1])
    entry = _entry(kind, key, title, topic, licence, source, model, own=False, plan=plan)
    entry.path, entry.question = folder.path, ""
    as_library = LibraryQuestion(example_id, title, topic, licence, source, xml, model, level)
    example = example_from(as_library)
    if folder.golden_why is not None:
        entry.golden, entry.golden_why = True, folder.golden_why
        if example is not None:
            example.golden, example.golden_why = True, folder.golden_why
    return entry, example


def _earlier_words(out_dir: str, words_from: str) -> dict:
    """
    id -> PlanEntry with the plan reader's words, from the clone's own index and from --words-from (which
    wins): what a rebuild carries, so no word paid for is lost.
    """
    earlier = {}
    for path in (os.path.join(out_dir, INDEX_RELATIVE), words_from):
        if not path:
            continue
        try:
            earlier.update({key: e for key, e in load_library(path).items() if e.words})
        except (OSError, ValueError):   # an index that can't be read: nothing to carry from it
            pass
    return earlier


def build(out_dir: str, words_from: str = "", source_dir: str = "") -> dict:
    """Writes the open bank into `out_dir`; returns the counts."""
    source_dir = source_dir or library_dir()
    if not source_dir or not os.path.isdir(source_dir):
        raise SystemExit("STACK_SOURCE_DIR isn't set to a clone of STACK's source (README step 4).")
    old = _earlier_words(out_dir, words_from)
    commit = _stack_commit(source_dir)
    questions_root = os.path.join(out_dir, QUESTIONS_FOLDER)
    existing = question_folders(questions_root)
    # Where each seeded question already is; every folder there is taken, so a new one gets another.
    seeded_at = {folder.seed_key: path for path, folder in existing.items() if folder.seed_key}
    taken = {path.lower() for path in existing}
    entries, unreadable, no_words = [], [], []
    examples, no_example, kept, left_out = [], [], [], []
    library = list(library_questions(source_dir, unreadable))
    if not library:
        # A wrong STACK_SOURCE_DIR would otherwise remove every seeded folder.
        raise SystemExit(f"No question read from STACK's library in {source_dir}: nothing written, nothing removed.")

    def add(entry, example) -> None:
        entries.append(entry)
        if example is None:
            no_example.append(entry.id)
        else:
            examples.append(example)
        if not entry.words:
            no_words.append(entry.id)

    def carry(entry) -> None:
        before = old.get(entry.id)
        if before is not None:
            entry.rows, entry.words = carry_words(entry.rows, before.rows), True

    def from_files(folder: Folder, question: Optional[LibraryQuestion]) -> None:
        read = index_from_files(folder, questions_root, question)
        if read is None:
            unreadable.append(f"{QUESTIONS_FOLDER}/{folder.path}")
        elif read[0].licence in EXCLUDED_LICENCES:
            left_out.append(read[0].id)   # kept in the repo, never read by an assistant (issue #52)
        else:
            carry(read[0])
            add(*read)
        kept.append(folder.path)

    placed = set()
    for question in library:
        path = seeded_at.get(question.key) or folder_for(question.key, taken)
        placed.add(path)
        there = existing.get(path)
        if there is not None and not there.managed:
            from_files(there, question)   # golden, or changed since it was seeded: left as it is
            continue
        entry = _entry("library", question.key, question.title, question.topic, question.licence, question.source,
                       question.model, own=False)
        carry(entry)
        entry.path = path
        entry.question = ""   # the XML is in the repo; the index stays small
        folder = os.path.join(questions_root, *path.split("/"))
        os.makedirs(folder, exist_ok=True)
        leaf = leaf_name(path)
        files = {
            f"{leaf}.xml": '<?xml version="1.0" encoding="UTF-8"?>\n<quiz>\n'
                           + make_import_safe(question.xml) + "\n</quiz>\n",
            f"{leaf}_description.md": to_description_text(from_rows(entry.rows)) + "\n",
            f"{leaf}_logs.md": _log_text(path, question, commit, entry.words),
        }
        for name, text in files.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        add(entry, example_from(question))
    # The folders no library question went to this run: a seeded one the library no longer has is removed,
    # unless it changed since or is golden; any other is left as it is, and indexed.
    removed = 0
    for path in sorted(set(existing) - placed):
        folder = existing[path]
        if folder.managed:
            shutil.rmtree(os.path.join(questions_root, *path.split("/")))
            removed += 1
        else:
            from_files(folder, None)
    os.makedirs(os.path.dirname(os.path.join(out_dir, INDEX_RELATIVE)), exist_ok=True)
    with open(os.path.join(out_dir, INDEX_RELATIVE), "w", encoding="utf-8", newline="\n") as f:
        json.dump([asdict(e) for e in entries], f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, CATALOG_RELATIVE), "w", encoding="utf-8", newline="\n") as f:
        json.dump([asdict(e) for e in examples], f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(README.replace("{commit}", commit))
    return {"questions": len(entries), "with words": len(entries) - len(no_words), "without words": no_words,
            "examples": len(examples), "not examples": no_example,
            "unreadable": unreadable, "removed": removed, "stack commit": commit,
            "kept": kept, "golden": [e.id for e in entries if e.golden], "left out": left_out}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, help="the open bank's local clone")
    parser.add_argument("--words-from", default="", help="a plan library built before, to carry its words")
    args = parser.parse_args()
    counts = build(args.out, args.words_from)
    print(f"{counts['questions']} questions indexed ({counts['with words']} with the plan reader's words), "
          f"from STACK {counts['stack commit']}; {counts['removed']} old folders removed.")
    if counts["kept"]:
        print(f"{len(counts['kept'])} folders left as they are and indexed from their own files (not the seed's, "
              f"changed since, or golden): {', '.join(counts['kept'][:10])}{' ...' if len(counts['kept']) > 10 else ''}")
    if counts["golden"]:
        print(f"{len(counts['golden'])} golden: {', '.join(counts['golden'])}")
    if counts["left out"]:
        print(f"{len(counts['left out'])} left out of the indexes for their licence: {', '.join(counts['left out'])}")
    print(f"{counts['examples']} of them in the examples catalog"
          + (f"; {len(counts['not examples'])} left out of it (no fields view): {', '.join(counts['not examples'][:10])}"
             if counts["not examples"] else "") + ".")
    if counts["unreadable"]:
        print(f"{len(counts['unreadable'])} the reader couldn't parse, left out: {', '.join(counts['unreadable'][:20])}")
    if counts["without words"]:
        print(f"{len(counts['without words'])} without words yet (a billed plan reader run): "
              f"{', '.join(counts['without words'][:10])}{' ...' if len(counts['without words']) > 10 else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
