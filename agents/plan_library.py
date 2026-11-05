"""
The plan library: a plan for every question the small Planner can learn from (Michele, 2026-11-05),
searchable by the person and by the Planner (agents/plan_search.py). Built once, before any planning,
by tools/build_plan_library.py, into reference/plans/plan_library.json (out of git, like the examples
catalog: other people's content, built from its sources on each machine).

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

import json
import os
import re
from dataclasses import asdict, dataclass, field, fields as dataclass_fields
from typing import Callable, Iterator, Optional

from agents.plan_form import ASSISTANT, CODE, PlanForm, accept_category, apply_rows, from_rows, read_rows, to_rows
from agents.plan_reader import form_from_question
from agents.small_steps_format import ReplyError

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIBRARY_PATH = os.path.join(PROJECT_ROOT, "reference", "plans", "plan_library.json")
# Left out of the library's sources: non-commercial (issue #52).
EXCLUDED_LICENCES = ("CC BY-NC 4.0",)
# The rows the plan reader writes; everything else is code's. A part's ACCEPT only to say in words what
# code read as a property or "other" (its category stays code's).
WORDS_KEYS = {"GOAL", "ASKS", "COURSE", "CASES", "KEYWORDS", "PART ASK", "PART MISTAKE", "PART ACCEPT"}
# A run this many words long shared with the question's own text is copying, not our words.
COPIED_RUN = 8


@dataclass
class PlanEntry:
    id: str                  # "library:Topics/.../file#2", "bank:Test bank/calculus/product_rule"
    title: str
    kind: str                # "library" or "bank"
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


def library_entries(source_dir: str) -> tuple:
    """(entries, ids that couldn't be read) from STACK's library in a clone of its source, HELM left out."""
    from agents.examples_catalog import (LIBRARY_FOLDER, LIBRARY_SOURCES, _CDATA, _CODE_FOLDER, _NAME, _QUESTION,
                                         _category_description, topic_of)
    from agents.question_model import parse_question_xml
    root = os.path.join(source_dir, LIBRARY_FOLDER)
    entries, unreadable = [], []
    for folder, _level, licence in LIBRARY_SOURCES:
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
                        unreadable.append(key)
                        continue
                    title = _NAME.search(xml)
                    title = _CDATA.sub(r"\1", title.group(1)).strip() if title else name[:-4]
                    entries.append(_entry("library", key, title, topic, licence, source, model, own=False))
    return entries, unreadable


def bank_entries(banks: Optional[list] = None) -> tuple:
    """
    (entries, paths that couldn't be read) from the person's native banks: every question folder's
    XML, and its plan when its log holds one (agreed_plan()).
    """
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


def save_library(entries: list, path: str = LIBRARY_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump([asdict(e) for e in entries], f, ensure_ascii=False, indent=1)


def load_library(path: str = LIBRARY_PATH) -> dict:
    """id -> PlanEntry; {} when the library hasn't been built (tools/build_plan_library.py)."""
    if not os.path.isfile(path):
        return {}
    known = {f.name for f in dataclass_fields(PlanEntry)}
    with open(path, encoding="utf-8") as f:
        return {item["id"]: PlanEntry(**{k: v for k, v in item.items() if k in known}) for item in json.load(f)}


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


def words_message(entry: PlanEntry) -> str:
    """What the plan reader is shown: the question, the rows code read, the agreed plan for a bank question."""
    form = entry.form()
    parts = len(form.parts)
    blocks = [f"THE QUESTION ({entry.title}; {entry.topic or entry.source}):\n{entry.question.strip()[:12000]}",
              f"THE ROWS CODE READ FROM IT:\n{entry.rows.strip() or '(none)'}"]
    if entry.plan.strip():
        blocks.append(f"THE PLAN ITS TEACHER AGREED:\n{entry.plan.strip()[:6000]}")
    wanted = ["GOAL", "ASKS", "COURSE", "CASES", "KEYWORDS"] + [f"PART {n} ASK" for n in range(1, parts + 1)]
    mistakes = [f"PART {p.number} MISTAKE" for p in form.parts if p.mistakes]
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
    for row in rows:
        bits = row.key.split()
        if bits[0] == "PART" and int(bits[1]) not in parts:
            problems.append(f"line {row.line}: the question has no part {bits[1]}")
        if row.key.endswith("ACCEPT") and int(bits[1]) in parts:
            ours = accept_category(parts[int(bits[1])].accept)[0]
            if ours not in ("property", "other") or accept_category(row.cells[0])[0] != ours:
                problems.append(f"line {row.line}: what counts as right is code's; you may only say in words "
                                f"what `{parts[int(bits[1])].accept}` checks, starting the same way")
        if row.key.endswith("MISTAKE"):
            expressions = {re.sub(r"\s+", "", m.expression) for m in parts.get(int(bits[1])).mistakes} \
                if int(bits[1]) in parts else set()
            if re.sub(r"\s+", "", row.cells[0]) not in expressions:
                problems.append(f"line {row.line}: a mistake's expression is code's; keep `{row.cells[0]}` "
                                f"as it was, only its hint is yours")
        if entry.kind == "library":
            copied = copied_run(" ".join(row.cells), entry.question)
            if copied:
                problems.append(f"line {row.line} copies the question's words (\"{copied}\"): say it in your own words")
    # The MISTAKE rows a reply gives for a part replace its list: all of them, or none.
    for number, part in parts.items():
        given = sum(1 for row in rows if row.key == f"PART {number} MISTAKE")
        if given and given != len(part.mistakes):
            problems.append(f"part {number} has {len(part.mistakes)} mistakes: write every one again, or none")
    if problems:
        raise ReplyError("; ".join(problems))
    new, _changed, _kept = apply_rows(form, rows, ASSISTANT)
    from dataclasses import replace
    return replace(entry, rows=to_rows(new), words=True)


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


def entries_for(library: dict, kinds: tuple = ("library", "bank")) -> Iterator[PlanEntry]:
    for entry in library.values():
        if entry.kind in kinds:
            yield entry
