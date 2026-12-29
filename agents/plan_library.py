"""
The plan library: a plan for every question the small Planner can learn from (Michele, 2026-11-05),
searchable by the person and by the Planner (agents/plan_search.py).

WHERE IT IS READ FROM (since 2026-11-26, the open bank; PROJECT_LOG.md of that day). load_library() joins
two indexes: the open bank's (index/plan_library.json in its clone, OPEN_BANK_DIR; committed there, so
nothing is built for it on this machine) for STACK's library, and the private index of the person's own
banks, built here by code and kept up to date by itself (private_library() below). Before, the whole
library was one local build (reference/plans/plan_library.json, gitignored), and where it wasn't built the
Planner's similar questions were empty without a word.

TWO SOURCES.
- STACK's question library, in a clone of STACK's source (STACK_SOURCE_DIR), **without HELM**: its
  questions are CC BY-NC (non-commercial) and the app may one day be paid for (Michele, 2026-11-05;
  issues #52 and #53). The rest is CC BY-SA; each entry keeps its source and licence, and the library
  is used for search and inspiration: no text of a library question is copied into an entry.
- The person's own banks (question_banks.json, the native layout): each question with the plan the
  teacher agreed for it, when its log holds one.

WHAT AN ENTRY HOLDS. The form code reads from the question (agents/plan_reader.py), and, once written,
the words a plan reader agent adds in our own words (what it tests, what each part asks, what each
mistake means): write_words() below, one small call per entry, checked by code (the rows read, the
right keys, no run of the question's own words copied).
"""

import hashlib
import json
import os
import re
import subprocess
import threading
import time
from dataclasses import asdict, dataclass, field, fields as dataclass_fields
from typing import Callable, Iterator, Optional

from agents.plan_form import (ASSISTANT, CODE, PlanForm, accept_category, apply_rows, box_key, from_rows, key_bits,
                              read_rows, to_rows)
from agents.examples_catalog import EXCLUDED_LICENCES  # non-commercial, left out (issue #52)
from agents.plan_reader import form_from_question
from agents.small_steps_format import ReplyError

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The rows the plan reader writes; everything else is code's. A part's ACCEPT only to say in words what
# code read as a property or "other" (its category stays code's).
WORDS_KEYS = {"GOAL", "ASKS", "COURSE", "CASES", "KEYWORDS", "PART ASK", "PART MISTAKE", "PART ACCEPT"}
# A run this many words long shared with the question's own text is copying, not our words.
COPIED_RUN = 8


@dataclass
class PlanEntry:
    id: str                  # "library:Topics/.../file#2", "bank:Test bank/calculus/product_rule", "open:Topics/x/y"
    title: str
    # "library": seeded into the open bank from STACK's library (still so once changed or marked golden: its id
    # stays the seed's); "open": any other question of the open bank, such as a contribution or a golden
    # question that isn't STACK's (tools/build_open_bank.py); "bank": the person's own banks (the private index).
    kind: str
    topic: str = ""          # where it sits: the library's folders, or the bank's category
    licence: str = ""
    source: str = ""         # its file in STACK's library, or bank/path
    rows: str = ""           # the form, as rows (agents/plan_form.py)
    words: bool = False      # the plan reader's words are in `rows`
    description: str = ""    # what it asks, in the question's first words: for the search only, never shown
    fingerprint: list = field(default_factory=list)   # the Maxima it computes (agents/examples_search.py)
    tags: list = field(default_factory=list)          # its STACK features (agents/examples_catalog.py)
    plan: str = ""           # bank questions: the plan the teacher agreed, as it was written
    question: str = ""       # the question's fields view, for the plan reader (dropped when saved: rebuilt)
    path: str = ""           # in the open bank: the question's folder under questions/ (agents/open_bank.py)
    # Santiago's golden questions (agents/golden.py; not golden_steps): marked by a `<name>_golden.md` in the
    # folder, whose text is `golden_why`. An index written before 2026-11-26 reads them as these defaults.
    golden: bool = False
    golden_why: str = ""
    # The community bank it is from (agents/community_banks.py; "calculus"), set when its index is read: "" else.
    community: str = ""
    # A rough quality, 1 to 5 (5: works and teaches its point), from its bank's quality/review.jsonl or the person's
    # own banks' written descriptions; 0 when unknown. The search puts the better of good matches first (Michele,
    # 2026-11-30: "prioritize golden, then 5 then 4"); a question STACKER's check failed counts at most 2.
    quality: int = 0

    def form(self) -> PlanForm:
        return from_rows(self.rows, CODE) if self.rows.strip() else PlanForm()


def _entry(kind: str, key: str, title: str, topic: str, licence: str, source: str, model, own: bool,
           plan: str = "") -> PlanEntry:
    """One entry from a parsed question: its form by code, its search features."""
    from agents.examples_catalog import _fields_view, compact_fields, description_of, tags_of
    from agents.examples_search import fingerprint
    from agents.question_fields_bridge import render_fields_view
    form = form_from_question(model, own=own, source=source, licence=licence)
    try:
        view = compact_fields(_fields_view(model, render_fields_view))
    except Exception:   # the fields view refuses a few questions; the entry stays, its search features thinner
        view = ""
    return PlanEntry(id=f"{kind}:{key}", title=title, kind=kind, topic=topic, licence=licence, source=source,
                     rows=to_rows(form), description=description_of(view) if view else "",
                     fingerprint=sorted(fingerprint(view)) if view else [], tags=tags_of(view) if view else [],
                     plan=plan, question=view)


@dataclass
class LibraryQuestion:
    """One question of STACK's library as read from its file: what the plan library and the open bank need."""
    key: str        # its file in the library without .xml, "#2" for the second question of a file
    title: str
    topic: str
    licence: str
    source: str     # its file in the library
    xml: str        # the <question> element, as STACK's file has it
    model: object   # the parsed question (agents/question_model.py)
    level: str = "" # how far it can be trusted as an example (examples_catalog.LIBRARY_SOURCES)


def library_questions(source_dir: str, unreadable: Optional[list] = None) -> Iterator[LibraryQuestion]:
    """
    Every question of STACK's library in a clone of its source, HELM left out, in the same order on every
    machine. A question the reader can't parse is skipped, its key added to `unreadable` when given.
    """
    from agents.examples_catalog import (LIBRARY_FOLDER, LIBRARY_SOURCES, _CDATA, _CODE_FOLDER, _NAME, _QUESTION,
                                         _category_description, topic_of)
    from agents.question_model import parse_question_xml
    root = os.path.join(source_dir, LIBRARY_FOLDER)
    for folder, level, licence in LIBRARY_SOURCES:
        if licence in EXCLUDED_LICENCES:
            continue
        category_info = {}
        for dirpath, dirs, files in os.walk(os.path.join(root, folder)):
            dirs.sort()
            relative_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
            if _CODE_FOLDER.match(os.path.basename(dirpath)):
                category_info[relative_dir] = _category_description(dirpath)
            topic = topic_of(relative_dir.split("/"), category_info)
            for name in sorted(files):
                if not name.endswith(".xml") or name == "gitsync_category.xml":
                    continue
                with open(os.path.join(dirpath, name), encoding="utf-8", errors="replace") as f:
                    questions = _QUESTION.findall(f.read())
                source = f"{relative_dir}/{name}"
                for number, xml in enumerate(questions, 1):
                    key = source[:-4] + (f"#{number}" if len(questions) > 1 else "")
                    try:
                        model = parse_question_xml(f"<quiz>{xml}</quiz>")
                    except Exception:   # a question the reader can't parse is left out, and counted
                        if unreadable is not None:
                            unreadable.append(key)
                        continue
                    title = _NAME.search(xml)
                    title = _CDATA.sub(r"\1", title.group(1)).strip() if title else name[:-4]
                    yield LibraryQuestion(key, title, topic, licence, source, xml, model, level)


def library_entries(source_dir: str) -> tuple:
    """(entries, ids that couldn't be read) from STACK's library in a clone of its source, HELM left out."""
    unreadable = []
    entries = [_entry("library", q.key, q.title, q.topic, q.licence, q.source, q.model, own=False)
               for q in library_questions(source_dir, unreadable)]
    return entries, unreadable


def bank_entries(banks: Optional[list] = None) -> tuple:
    """
    (entries, paths that couldn't be read) from the person's native banks: every question folder's
    XML, its plan when its log holds one (agreed_plan()), and its golden mark (agents/golden.py; issue #73).
    """
    from agents.golden import read_golden
    from agents.question_banks import list_known_banks
    from agents.question_model import parse_question_xml
    entries, unreadable = [], []
    for bank in banks if banks is not None else list_known_banks():
        name = getattr(bank, "name", None) or bank["name"]
        path = getattr(bank, "path", None) or bank["path"]
        layout = getattr(bank, "layout", None) or (bank.get("layout") if isinstance(bank, dict) else None) or "native"
        if layout != "native" or not os.path.isdir(os.path.join(path, "questions")):
            continue
        for dirpath, dirs, files in os.walk(os.path.join(path, "questions")):
            dirs.sort()
            folder = os.path.basename(dirpath)
            xml_name = f"{folder}.xml"
            if xml_name not in files:
                continue
            relative = os.path.relpath(dirpath, os.path.join(path, "questions")).replace(os.sep, "/")
            with open(os.path.join(dirpath, xml_name), encoding="utf-8", errors="replace") as f:
                xml = f.read()
            try:
                model = parse_question_xml(xml if "<quiz" in xml else f"<quiz>{xml}</quiz>")
            except Exception:
                unreadable.append(f"{name}/{relative}")
                continue
            plan = ""
            log_path = os.path.join(dirpath, f"{folder}_logs.md")
            if os.path.isfile(log_path):
                with open(log_path, encoding="utf-8", errors="replace") as f:
                    plan = agreed_plan(f.read())
            topic = relative.rsplit("/", 1)[0] if "/" in relative else ""
            entries.append(_entry("bank", f"{name}/{relative}", model.title or folder, topic, "", f"{name}/{relative}",
                                  model, own=True, plan=plan))
            why = read_golden(dirpath)
            entries[-1].golden, entries[-1].golden_why = why is not None, why or ""
    return entries, unreadable


def agreed_plan(metadata: str) -> str:
    """
    The last plan a question's log says was agreed: the last "plan locked" entry, or, in a log written
    before that label (2026-10), the last Planner entry's fenced body. The author bench reads plans the
    same way (tools/author_bench.py's load_case).
    """
    from agents.question_metadata import _FENCED_BODY, _split_entries, latest_entry_body
    plan = latest_entry_body(metadata, "planner", "plan locked")
    if plan.strip():
        return plan
    planner_entries = [e for e in _split_entries(metadata) if "— planner (" in e.split("\n", 1)[0]]
    match = _FENCED_BODY.search(planner_entries[-1]) if planner_entries else None
    return match.group(2) if match else ""


def save_library(entries: list, path: str) -> None:
    """The entries as a plan library file (a list), at `path`: the tools' own files (tools/build_plan_library.py)."""
    _write_json(path, [_saved(e) for e in entries])


def _saved(entry: PlanEntry) -> dict:
    # The question's fields view is rebuilt from its source each time: not stored twice.
    return {**asdict(entry), "question": ""}


def _write_json(path: str, data) -> None:
    """Written to a file beside it first, then put in place: a Planner reading it never finds half a file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    partial = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(partial, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(partial, path)


def _read_index(path: str) -> tuple:
    """
    (id -> PlanEntry, what it was built from or None) from a plan library file: a list of entries (the open
    bank's index, a tool's file) or the private index's {"built_from": ..., "entries": [...]}.
    """
    if not os.path.isfile(path):
        return {}, None
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    built_from = data.get("built_from") if isinstance(data, dict) else None
    items = data.get("entries", []) if isinstance(data, dict) else data
    known = {f.name for f in dataclass_fields(PlanEntry)}
    return {item["id"]: PlanEntry(**{k: v for k, v in item.items() if k in known}) for item in items}, built_from


FAILED_CHECK_QUALITY = 2   # the most a question STACKER's check failed counts for (Sonnet missed such faults, 2026-11-30)


def bank_quality(bank_dir: str) -> dict:
    """
    path -> quality (1 to 5) of a bank's questions: its quality/review.jsonl's scores, capped at FAILED_CHECK_QUALITY
    for a question its quality/results.jsonl says STACKER's check failed (also one with no score). {} when it has
    neither file.
    """
    def lines(name: str) -> list:
        try:
            with open(os.path.join(bank_dir, "quality", name), encoding="utf-8") as f:
                return [json.loads(line) for line in f if line.strip()]
        except (OSError, ValueError):
            return []
    failed = {r.get("path") for r in lines("results.jsonl") if r.get("failed")}
    quality = {}
    for review in lines("review.jsonl"):
        try:
            score = max(1, min(5, int(review.get("score", 0))))
        except (TypeError, ValueError):
            continue
        quality[review.get("path")] = min(score, FAILED_CHECK_QUALITY) if review.get("path") in failed else score
    for path in failed - set(quality):
        quality[path] = FAILED_CHECK_QUALITY
    return quality


def _with_quality(entries: dict, bank_dir: str) -> dict:
    """The entries of a bank's index, each with its quality (bank_quality(), by its path)."""
    quality = bank_quality(bank_dir)
    for entry in entries.values():
        if entry.path in quality:
            entry.quality = quality[entry.path]
    return entries


def _added_entries(bank_dir: str) -> dict:
    """id -> PlanEntry of the open bank's questions sent in since its index was built (open_bank.added())."""
    from agents.open_bank import added
    known = {f.name for f in dataclass_fields(PlanEntry)}
    entries = {}
    for item in added(bank_dir):
        try:
            entry = PlanEntry(**{k: v for k, v in item["entry"].items() if k in known})
            if item.get("quality"):
                entry.quality = max(1, min(5, int(item["quality"])))
        except (TypeError, ValueError):
            continue
        entries[entry.id] = entry
    return entries


def load_library(path: Optional[str] = None) -> dict:
    """
    id -> PlanEntry. With a path, that file alone ({} when it isn't there): the tools read their own files so.
    Without, the library the Planner searches: the open bank's index (STACK's library and what people give
    back, public), the community banks' (agents/community_banks.py, since 2026-11-28; each entry says which in
    `community`) and the private index of this person's own banks, kept up to date (private_library()).
    {} when none has anything: similar_questions says why (agents/open_bank.py's status()).
    """
    if path:
        return _read_index(path)[0]
    from agents.community_banks import bank_of, index_paths
    from agents.open_bank import index_path, open_bank_dir
    library = {}
    folder = open_bank_dir()
    if folder:
        try:
            library.update(_with_quality(_read_index(index_path(folder))[0], folder))
        except (OSError, ValueError):   # a clone mid-pull, a broken file: the private part still serves
            pass
        library.update(_added_entries(folder))
    for community_index in index_paths():
        try:
            entries = _with_quality(_read_index(community_index)[0],
                                    os.path.dirname(os.path.dirname(community_index)))
        except (OSError, ValueError):   # the same: that bank is left out this time
            continue
        for key, entry in entries.items():
            if key not in library:      # the open bank's own copy wins (tools/community_duplicates.py)
                entry.community = bank_of(entry.source)
                library[key] = entry
    library.update(private_library())
    return library


# --- The private index: the person's own banks, on this machine only ---------------------------------
#
# The person's banks are searched as the open bank is, but their questions never go into the open bank
# (Michele, 2026-11-26: "we still use them"). Their index is built here, free (code reads every question:
# no model), into a file git ignores, and built again by itself when a bank changed: each bank's HEAD
# commit is kept in the file, and a different one, a bank added or a bank removed means it is out of date.
# The plan reader's words already written for a question are carried across a rebuild (carry_words), so a
# commit to a bank never throws away what was paid for.

PRIVATE_INDEX_ENV = "PRIVATE_PLAN_INDEX"
PRIVATE_INDEX_PATH = os.path.join(PROJECT_ROOT, "reference", "plans", "private_index.json")
# Two Planners of a batch may both find it out of date: one builds it, the other waits and reads it.
_private_lock = threading.Lock()


def private_index_path() -> str:
    """PRIVATE_PLAN_INDEX when set (the tests' own file), else reference/plans/private_index.json (gitignored)."""
    return (os.environ.get(PRIVATE_INDEX_ENV) or "").strip() or PRIVATE_INDEX_PATH


def private_banks() -> list:
    """
    The person's banks the private index covers: the native ones (a gitsync bank has no plans), never the
    open bank itself (added as a bank in Settings, it would be indexed twice, as the person's own).
    [] when no bank is configured: the open bank alone is searched.
    """
    from agents.open_bank import open_bank_dir
    from agents.question_banks import list_known_banks
    try:
        banks = list_known_banks()
    except RuntimeError:
        return []
    open_folder = open_bank_dir()

    def same(a: str, b: str) -> bool:
        return bool(a and b) and os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))

    return [b for b in banks if (getattr(b, "layout", "native") or "native") == "native" and not same(b.path, open_folder)]


def bank_head(path: str) -> str:
    """The commit a bank's clone has checked out, or "" when git can't say (then the index isn't rebuilt each time)."""
    try:
        # stdin named, as every program the app starts (the desktop app's own standard input can be lost).
        result = subprocess.run(["git", "-C", path, "rev-parse", "HEAD"], capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def bank_stamps(banks: list) -> dict:
    """What the private index is built from: each bank's name, folder and checked-out commit."""
    return {b.name: {"path": b.path, "head": bank_head(b.path)} for b in banks}


def private_written_path() -> str:
    """
    What was written for the person's own questions, beside the private index and as private (gitignored):
    id -> {"rows": the plan reader's words, "description": the full description, "question_hash", the score...}
    (tools/own_banks_by_hand.py, 2026-11-29). A file of its own, so a rebuild of the index can't lose it, as
    150 questions' words were lost between 2026-11-26 and 11-28.
    """
    return os.path.join(os.path.dirname(os.path.abspath(private_index_path())), "private_written.json")


def read_private_written() -> dict:
    try:
        with open(private_written_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_private_written(written: dict) -> None:
    _write_json(private_written_path(), written)


def question_hash(entry: PlanEntry) -> str:
    """The question as code read it, in short: a description is kept for the question it was written from."""
    return hashlib.sha1((entry.question or "").encode("utf-8")).hexdigest()


def private_entries(banks: list, *earlier: dict) -> tuple:
    """
    (entries, paths that couldn't be read) of `banks`, read by code, each with the words written for it
    (private_written.json) or, failing that, of an earlier build when one of `earlier` (id -> PlanEntry, the
    first that has words wins) has them; and, when its log holds no agreed plan, the description written for
    it, as its plan, while the question is the one it was written from.
    """
    entries, unreadable = bank_entries(banks)
    written = read_private_written()
    for i, entry in enumerate(entries):
        kept = written.get(entry.id) or {}
        before = next((old[entry.id] for old in earlier if entry.id in old and old[entry.id].words), None)
        if kept.get("rows"):   # words written before 2026-11-29, until tools/words_into_plans.py moves them
            entries[i].rows, entries[i].words = carry_words(entry.rows, kept["rows"]), True
        elif before is not None:
            entries[i].rows, entries[i].words = carry_words(entry.rows, before.rows), True
        if not entry.plan.strip() and kept.get("description") and kept.get("question_hash") == question_hash(entry):
            entries[i].plan = kept["description"]
            entries[i].quality = int(kept.get("score") or 0)
        elif entry.plan.strip() and kept.get("keywords") and "KEYWORDS:" not in entry.plan:
            # A plan agreed in its log: its search words, kept here since the bank isn't written to.
            entries[i].plan = f"{entry.plan.rstrip()}\n\nKEYWORDS: {kept['keywords']}"
        if kept.get("score") and not entries[i].quality:   # a plan agreed in its log, scored alone (2026-11-30)
            entries[i].quality = int(kept["score"])
    return entries, unreadable


def save_private_index(entries: list, stamps: dict, path: Optional[str] = None) -> None:
    _write_json(path or private_index_path(),
                {"built_from": stamps, "entries": [_saved(e) for e in entries if e.kind == "bank"]})


# When each bank's clone was last brought forward for the search (path -> time.monotonic()), and how often.
_caught_up: dict = {}
CATCH_UP_EVERY = 120  # seconds


def _catch_up(banks: list) -> None:
    """
    Each bank's clone brought forward to its remote's main before the index is checked (a question merged on
    GitHub, by a batch, a colleague or another computer, is then searchable; question_bank.catch_up_main).
    At most every CATCH_UP_EVERY seconds a bank: a download costs a second or two.
    """
    from agents.question_bank import catch_up_main
    now = time.monotonic()
    for bank in banks:
        if now - _caught_up.get(bank.path, -CATCH_UP_EVERY) >= CATCH_UP_EVERY:
            _caught_up[bank.path] = now
            catch_up_main(bank.path)


def private_library(rebuild: bool = False) -> dict:
    """
    id -> PlanEntry of the person's own banks, from the private index; built first when it is missing or a
    bank changed since, or when `rebuild` (new words or descriptions written for them). Never fails the
    Planner: a bank that can't be read, or a file that can't be written, leaves what could be read.
    """
    path = private_index_path()
    banks = private_banks()
    _catch_up(banks)
    stamps = bank_stamps(banks)
    try:
        entries, built_from = _read_index(path)
    except (OSError, ValueError):
        entries, built_from = {}, None
    if built_from == stamps and not rebuild:
        return entries
    with _private_lock:
        try:   # another thread may have built it while this one waited
            again, built_from = _read_index(path)
            if built_from == stamps and not rebuild:
                return again
        except (OSError, ValueError):
            pass
        try:
            fresh, _unreadable = private_entries(banks, entries)
        except Exception:   # a bank the reader trips on: the index as it was, built again next time
            return entries
        try:
            save_private_index(fresh, stamps, path)
        except OSError:
            pass
        return {e.id: e for e in fresh}


def library_signature() -> tuple:
    """
    Changes whenever load_library() would give something else: the open bank's index (its file's time), the
    community banks' indexes (theirs), and the private index's banks. Cheap (a git call per bank), so a long-running server can ask it before each
    plan and search a library built again only when it changed (agents/similar_questions.py).
    """
    from agents.community_banks import index_paths
    from agents.open_bank import ADDED_RELATIVE, index_path, open_bank_dir
    folder = open_bank_dir()
    index = index_path(folder) if folder else ""
    added = os.path.join(folder, ADDED_RELATIVE) if folder else ""

    def modified(path: str) -> float:
        try:
            return os.path.getmtime(path) if path else 0.0
        except OSError:
            return 0.0

    community = tuple((path, modified(path)) for path in index_paths())
    # What was written for the person's own questions (tools/own_banks_by_hand.py) changes the library too.
    return (index, modified(index), modified(added), json.dumps(bank_stamps(private_banks()), sort_keys=True), community,
            modified(private_written_path()))


# --- The plan reader's words ------------------------------------------------------------------------

def _word_list(text: str) -> list:
    text = re.sub(r"\{[@#].*?[@#]\}|\\\(|\\\)|<[^>]+>|\[\[[^\]]*\]\]", " ", text or "")
    return re.findall(r"[a-z0-9']+", text.lower())


def copied_run(written: str, source: str, length: int = COPIED_RUN) -> str:
    """The first run of `length` words `written` shares with `source`, or "": our words must be our own."""
    words, seen = _word_list(written), set()
    source_words = _word_list(source)
    for i in range(len(source_words) - length + 1):
        seen.add(tuple(source_words[i:i + length]))
    for i in range(len(words) - length + 1):
        if tuple(words[i:i + length]) in seen:
            return " ".join(words[i:i + length])
    return ""


# How much of a question the plan reader is shown. A longer one is fitted (fit_question), not cut at the end.
QUESTION_LIMIT = 12000
# The question format's top-level sections (agents/author_fields.py's _TOP_LEVEL_KEYWORDS), a node too.
_SECTION = re.compile(r"^(?=(?:QUESTIONTEXT|QUESTIONVARIABLES|GENERALFEEDBACK|QUESTIONNOTE|PENALTY|INPUT|PRT|QTEST|"
                      r"DEVIATIONS|NODE)\b)", re.M)
_LEFT_OUT = "\n[... {n} characters left out ...]\n"


def fit_question(text: str, limit: int = QUESTION_LIMIT) -> str:
    """
    A question's text in at most `limit` characters, the longest sections shortened first, each to the same
    length, so every section keeps its start. Until 2026-11-28 it was cut at the end: 122 of the community
    banks' 1,551 questions lost their marking trees behind a long worked solution or graph code, and the
    mistakes' hints were written from the rows alone.
    """
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    sections = [part for part in _SECTION.split(text) if part]
    mark = len(_LEFT_OUT.format(n=99999))

    def size(cap: int) -> int:
        return sum(len(part) if len(part) <= cap else cap + mark for part in sections)

    low, high = 0, max(len(part) for part in sections)
    while low < high:                     # the longest each section may keep, so all fit
        middle = (low + high + 1) // 2
        low, high = (middle, high) if size(middle) <= limit else (low, middle - 1)
    if low < 200:                         # too many sections to keep a start of each: the end cut, as before
        return text[:limit]
    return "".join(part if len(part) <= low else part[:low].rstrip() + _LEFT_OUT.format(n=len(part) - low)
                   for part in sections)


def words_message(entry: PlanEntry) -> str:
    """What the plan reader is shown: the question, the rows code read, the agreed plan for a bank question."""
    form = entry.form()
    parts = len(form.parts)
    blocks = [f"THE QUESTION ({entry.title}; {entry.topic or entry.source}):\n{fit_question(entry.question)}",
              f"THE ROWS CODE READ FROM IT:\n{entry.rows.strip() or '(none)'}"]
    if entry.plan.strip():
        blocks.append(f"THE PLAN ITS TEACHER AGREED:\n{entry.plan.strip()[:6000]}")
    wanted = ["GOAL", "ASKS", "COURSE", "CASES", "KEYWORDS"] + [f"PART {n} ASK" for n in range(1, parts + 1)]
    mistakes = [box_key(p.number, "MISTAKE", b.name) for p in form.parts for b in p.boxes if b.mistakes]
    blocks.append("WRITE THESE ROWS: " + ", ".join(wanted)
                  + (f"; and again every {', '.join(mistakes)} row, with its hint" if mistakes else ""))
    return "\n\n".join(blocks)


def apply_words(entry: PlanEntry, reply: str) -> PlanEntry:
    """
    The plan reader's reply checked and put into the entry's form: the rows read, only the words' keys,
    no part beyond the question's, the mistakes' expressions unchanged, and (for STACK's library) no run
    of the question's own words copied. A problem is a ReplyError naming it, for a free retry.
    """
    form = entry.form()
    rows = read_rows(reply, allowed=WORDS_KEYS)
    problems = []
    parts = {p.number: p for p in form.parts}

    def box_of(number: int, name: str):
        part = parts.get(number)
        if part is None:
            return None
        return part.named(name) if name else (part.boxes[0] if len(part.boxes) == 1 else None)

    for row in rows:
        number, sub, name = key_bits(row.key)
        if number and number not in parts:
            problems.append(f"line {row.line}: the question has no part {number}")
        box = box_of(number, name) if number in parts and sub in ("ACCEPT", "MISTAKE") else None
        if sub == "ACCEPT" and number in parts:
            ours = accept_category(box.accept if box else "")[0]
            if ours not in ("property", "other") or accept_category(row.cells[0])[0] != ours:
                problems.append(f"line {row.line}: what counts as right is code's; you may only say in words "
                                f"what `{box.accept if box else ''}` checks, starting the same way")
        if sub == "MISTAKE":
            expressions = {re.sub(r"\s+", "", m.expression) for m in box.mistakes} if box else set()
            if re.sub(r"\s+", "", row.cells[0]) not in expressions:
                problems.append(f"line {row.line}: a mistake's expression is code's; keep `{row.cells[0]}` "
                                f"as it was, only its hint is yours")
        if entry.kind in ("library", "open"):   # not the person's own question: its words are never copied
            # A mistake's expression is code's (it may be the question's own Maxima): only its hint is checked.
            copied = copied_run(" ".join(row.cells[2:] if sub == "MISTAKE" else row.cells), entry.question)
            if copied:
                problems.append(f"line {row.line} copies the question's words (\"{copied}\"): say it in your own words")
    # The MISTAKE rows a reply gives for a box replace its list: all of them, or none.
    for number, part in parts.items():
        for box in part.boxes:
            key = box_key(number, "MISTAKE", box.name)
            given = sum(1 for row in rows if row.key == key)
            if given and given != len(box.mistakes):
                problems.append(f"`{key}`: {len(box.mistakes)} mistakes: write every one again, or none")
    if problems:
        raise ReplyError("; ".join(problems))
    new, _changed, _kept = apply_rows(form, rows, ASSISTANT)
    from dataclasses import replace
    return replace(entry, rows=to_rows(new), words=True)


def carry_words(code_rows: str, worded_rows: str) -> str:
    """
    The rows code reads today with the plan reader's words of an earlier reading kept, so a rebuild after
    a change to the reader (the parts read by their labels, 2026-11-06) costs no new words: what the
    question tests, its kind, course, cases and search words; and, when the boxes are the same in number,
    what each part asks (the asks of the boxes a part now holds, joined), a property or "other" said in
    words, and each mistake's hint by its expression. When the boxes differ, the question changed: its
    parts' words are left out.
    """
    fresh, old = from_rows(code_rows, CODE), from_rows(worded_rows, CODE)
    for key in ("GOAL", "ASKS", "COURSE", "CASES", "KEYWORDS"):
        if old.get(key):
            fresh.values[key] = old.get(key)
    old_boxes = [(p, b) for p in old.parts for b in p.boxes]
    new_boxes = [(p, b) for p in fresh.parts for b in p.boxes]
    if len(old_boxes) != len(new_boxes):
        return to_rows(fresh)
    for part in fresh.parts:
        asks = []
        for (old_part, old_box), (new_part, new_box) in zip(old_boxes, new_boxes):
            if new_part is not part:
                continue
            if old_part.ask and old_part.ask not in asks:
                asks.append(old_part.ask)
            if accept_category(old_box.accept)[0] == accept_category(new_box.accept)[0] in ("property", "other"):
                new_box.accept = old_box.accept
            # Each hint goes to the mistake in the same place with the same expression, else to the first one
            # left with that expression: two mistakes may read alike (`0`) and still have their own hints.
            def bare(text: str) -> str:
                return re.sub(r"\s+", "", text)

            left = list(range(len(old_box.mistakes)))   # the old mistakes not matched yet, by place
            for index, mistake in enumerate(new_box.mistakes):
                if index in left and bare(old_box.mistakes[index].expression) == bare(mistake.expression):
                    match = index
                else:
                    match = next((i for i in left if bare(old_box.mistakes[i].expression) == bare(mistake.expression)), None)
                if match is not None:
                    left.remove(match)
                    mistake.hint = old_box.mistakes[match].hint or mistake.hint
        if asks:
            part.ask = "; ".join(asks)
    return to_rows(fresh)


def write_words(entry: PlanEntry, ask: Callable[[str], str], retries: int = 2) -> PlanEntry:
    """
    The entry with the plan reader's words, `ask` being one call to it (message -> reply). A reply that
    doesn't pass apply_words goes back with what was wrong, `retries` times, free; then the entry stays
    as code read it.
    """
    message = words_message(entry)
    reply = ask(message)
    for attempt in range(retries + 1):
        try:
            return apply_words(entry, reply)
        except ReplyError as problem:
            if attempt == retries:
                return entry
            reply = ask(f"{message}\n\nYOUR LAST REPLY DIDN'T READ: {problem}\nReply again, in the format asked. "
                        f"It was:\n{reply[:3000]}")
    return entry


def entries_for(library: dict, kinds: tuple = ("library", "open", "bank")) -> Iterator[PlanEntry]:
    for entry in library.values():
        if entry.kind in kinds:
            yield entry


def _own_id(bank_name: str, path: str) -> str:
    """The private index's id of a question of the person's bank, from the app's path (a/b/c/c.xml is a/b/c)."""
    folder = path[:-len(".xml")] if path.endswith(".xml") else path
    head, _sep, leaf = folder.rpartition("/")
    if head and head.rsplit("/", 1)[-1] == leaf:
        folder = head
    return f"bank:{bank_name}/{folder}"


def own_question_quality(bank_name: str, path: str) -> dict:
    """{"score", "reason", "problems"} of one of the person's own questions, from its written description's review on
    this computer (tools/own_banks_by_hand.py); {} when it has none."""
    kept = read_private_written().get(_own_id(bank_name, path)) or {}
    if not kept.get("score"):
        return {}
    return {"score": int(kept["score"]), "reason": kept.get("reason", ""), "problems": list(kept.get("problems") or [])}


def description_here(bank_name: str, path: str) -> tuple:
    """
    (text, where it is from) of the description this computer holds for one of the person's own questions, for
    its page when the bank's description file has none (2026-11-29): the one written from the question
    (tools/own_banks_by_hand.py) or the plan agreed in its log. ("", "") when there is none.
    """
    folder = path[:-len(".xml")] if path.endswith(".xml") else path   # the app's path names the file:
    head, _sep, leaf = folder.rpartition("/")                          # a/b/c/c.xml is the question a/b/c
    if head and head.rsplit("/", 1)[-1] == leaf:
        folder = head
    entry = private_library().get(f"bank:{bank_name}/{folder}")
    if entry is None or not entry.plan.strip():
        return "", ""
    kept = read_private_written().get(entry.id) or {}
    if kept.get("description") and entry.plan.strip() == kept["description"].strip():
        when = f" on {kept['date']}" if kept.get("date") else ""
        return entry.plan.strip(), f"Written from the question by {kept.get('by') or 'an AI'}{when}, on this computer only."
    return entry.plan.strip(), "The plan agreed when it was made, from its history, on this computer only."
