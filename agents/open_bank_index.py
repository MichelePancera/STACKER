"""
The open bank's index read from its own files: one question folder -> its plan-index entry and its example for
the Author (index_from_files), and every folder of a clone with what its log and golden mark say
(question_folders).

Here, not in tools/build_open_bank.py, since the app needs it too: a Community question sent to the open bank is
indexed in the same commit (agents/open_bank_contributions.py), and the installed app carries agents/ but not
tools/ (Michele, 2026-11-30: installed copies should do all a developer's copy does). The rebuild imports it
from here.
"""

import os
import re
from dataclasses import dataclass
from typing import Optional

from agents.examples_catalog import LIBRARY_SOURCES, example_from, topic_of
from agents.golden import read_golden
from agents.open_bank import leaf_name
from agents.plan_library import LibraryQuestion, _entry

SEED_ENTRY = "open bank seed"
# A log's entry headings, "## Entry 1 — open bank seed".
_ENTRY_HEADING = re.compile(r"^## Entry \d+ — (.+?)\s*$", re.M)
# The seed entry's source: the library file, and which question of it when the file holds several.
_SEED_SOURCE = re.compile(r"samplequestions/stacklibrary/([^`]+?\.xml)`(?: \(question (\d+) of the file\))?")


def _log_line(log: str, label: str) -> str:
    """The text of a log's "- **<label>:** ..." line (the first one), "" when there is none."""
    match = re.search(rf"^- \*\*{label}:\*\*[ \t]*(.+?)[ \t]*$", log, re.M)
    return match.group(1) if match else ""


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
    from agents.question_bank import _long_path
    from agents.question_model import parse_question_xml
    directory = os.path.join(questions_root, *folder.path.split("/"))
    leaf = leaf_name(folder.path)
    with open(_long_path(os.path.join(directory, f"{leaf}.xml")), encoding="utf-8", errors="replace") as f:
        xml = f.read()
    try:
        model = parse_question_xml(xml if "<quiz" in xml else f"<quiz>{xml}</quiz>")
    except Exception:
        return None
    plan = ""
    description = os.path.join(directory, f"{leaf}_description.md")
    if os.path.isfile(_long_path(description)) and not folder.seed_only:
        # A seeded folder untouched since has the plan code wrote, already in its rows: only a plan a
        # person wrote or changed is worth searching as written.
        with open(_long_path(description), encoding="utf-8", errors="replace") as f:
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
