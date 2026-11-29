"""
A community bank, ready for STACKER: a STACK bank someone shared, in gitsync's shape (tools/split_moodle_export.py),
gets what the open bank has (Michele, 2026-11-27; issue #74's pass applied to the community's banks): a plan and a
log beside every STACK question, the index STACKER reads, and the list of questions left out of it, with why.

    python tools/build_community_bank.py --bank C:/path/to/repo --source "STACK for Calculus, Moodle export 2026-11-27"

Run it after the check (tools/check_open_bank.py --bank <repo> --out <repo>/quality), which it reads.

WHAT IT WRITES, in the bank's repo (top/ stays gitsync's: only questions and category markers):
- stacker/<path>/<leaf>_description.md, its description (Michele, 2026-11-28: the final plan with what a student sees
  and the implementation notes, as an approved question has; agents/plan_form.py's to_description_text), written
  by code: the notes from its log's entries after the first and from its check. A description code wrote carries a
  mark with its text's fingerprint (code_wrote()): the build writes it again while it is as code left it, and
  leaves one a person changed as they wrote it. stacker/<path>/<leaf>_logs.md, its log, whose first entry names the
  source and the licence ("not stated" when the export states none: never guessed).
- index/plan_library.json and index/examples_catalog.json: every STACK question the check passed, as the open
  bank's index has them (ids `open:<bank>/<path>`), the plan reader's words carried from the index before.
- TEMPORARY (Michele, 2026-11-27: "maybe temporary, yes"): a plan's GOAL is the authors' own description of the
  question (its Moodle question description, `<p id="description">`), marked as theirs, until the plan reader's words
  or a decision replace it. Our plans are otherwise in our own words; this one copies theirs.
- A tree whose root isn't listed first gets it listed first (agents/prt_root.py: Moodle reads the root from the
  links, the STACK-API from the order, so such a tree grades wrongly in STACKER), with an entry in its log.
- quality/excluded.md: the questions left out of the index, each with its level and the check's first finding.
  Left out, not deleted: the file stays in top/, so anyone can fix it, and the next build takes it back in.
- README.md.

WHO IS LEFT OUT: a question the check put at 3 (fails STACK's checks) or 2 (a grading problem), or that it couldn't
check. One that passes with warnings, or fails only our house rules, is in: a starting point the Author improves.
"""

import argparse
import json
import os
import re
import sys
from dataclasses import asdict

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from agents.examples_catalog import example_from, topic_of  # noqa: E402
from agents.open_bank import CATALOG_RELATIVE, INDEX_RELATIVE  # noqa: E402
from agents.plan_form import CODE, from_rows, to_description_text, to_rows  # noqa: E402
from agents.plan_library import LibraryQuestion, _entry, carry_words, load_library  # noqa: E402
from agents.plan_search import plan_keywords  # noqa: E402
from agents.prt_root import root_first  # noqa: E402
from tools.check_open_bank import _HOUSE_RULE, gitsync_questions  # noqa: E402
from tools.split_moodle_export import CONCEPT_HIDDEN  # noqa: E402

SEED_ENTRY = "community bank seed"
# DRAFT wording for Michele: how such an example is described in the Author's examples table (its Level column).
COMMUNITY_LEVEL = "community bank question"
LEFT_OUT_LEVELS = (3, 2, -1)
_ENTRY_HEADING = re.compile(r"^## Entry \d+ — ", re.M)

README = """# {name}

A STACK question bank shared by its community, kept in the shape Moodle's qbank_gitsync plugin syncs, and made
ready for STACKER (IDEMS's assistant for writing STACK questions).

- `top/`: the questions, one Moodle XML file each, in their categories (gitsync's own layout). Every STACK question
  is written out import-safe: no element left to Moodle's importer to fill with its own default.
- `stacker/`: beside each STACK question, its plan (`_description.md`, written by code) and its log (`_logs.md`:
  where it came from, its licence, and every change since, with why).
- `quality/`: the free check every STACK question went through (the checks a STACKER build gets, on STACK
  {engine}): `report.md` worst first, `results.jsonl`, and `excluded.md`, the questions left out of the index;
  `duplicates.md`, when there is one, the copies removed (one copy of each question is kept, here or in another
  bank STACKER reads) and the look-alikes left for their authors.
- `index/`: what STACKER reads, the questions the check passed.

Source: {source}. Licence: {licence}.

A question left out is not deleted: fix it, and the next build takes it back in. Improving a question is a commit
with its log entry saying what changed and why.

On Windows, clone with `git clone -c core.longpaths=true ...`: a plan's path repeats its question's name, and some
pass Windows' 260-character limit.
"""


_AUTHORS_DESCRIPTION = re.compile(r'<p id="description">(.*?)</p>', re.S)
_TAG = re.compile(r"<[^>]+>")
AUTHORS_GOAL = "(the authors' description, for now) "
LINK_NOTE = "the design document's link in the question description removed (the line kept)"


def authors_description(xml: str) -> str:
    """The authors' description of the question, on one line, from its Moodle question description; or ""."""
    found = _AUTHORS_DESCRIPTION.search(xml)
    text = " ".join(_TAG.sub(" ", found.group(1)).split()) if found else ""
    return "" if text.lower().strip("[]. ") in ("", "n/a", "na") else text


def with_authors_goal(rows: str, xml: str) -> str:
    """The plan's rows with GOAL the authors' description, when the question has one (temporary)."""
    description = authors_description(xml)
    if not description:
        return rows
    form = from_rows(rows)
    form.values["GOAL"] = AUTHORS_GOAL + description
    form.origin["GOAL"] = CODE
    return to_rows(form)


def _log_text(relative: str, title: str, source: str, licence: str, link_hidden: bool = False) -> str:
    changed = "written out import-safe; " + (f"{LINK_NOTE}; " if link_hidden else "") + "plan written by code."
    return (f"# Metadata — top/{relative}.xml\n\n"
            f"## Entry 1 — {SEED_ENTRY}\n\n"
            f"- **Source:** {source}.\n"
            f"- **Title:** {title}\n"
            f"- **Licence:** {licence}.\n"
            f"- **Changed:** {changed}\n")


def _link_entry(number: int) -> str:
    return (f"\n## Entry {number} — design-document link removed\n\n"
            f"- **Changed:** {LINK_NOTE}.\n"
            f"- **Why:** often a team's own document (Michele, 2026-11-27).\n")


def _root_entry(number: int, trees: list) -> str:
    return (f"\n## Entry {number} — tree roots listed first (STACKER issue #74)\n\n"
            f"- **Changed:** in {', '.join(trees)}, the root (the node no other node points to) is now listed first; "
            f"nothing else moved.\n"
            f"- **Why:** Moodle reads a tree's root from its links, the STACK-API from the order, so on the STACK-API "
            f"(STACKER, PreTeXt books) this tree started at the wrong node. Unchanged in Moodle.\n")


# The mark a description code wrote ends with: the fingerprint of the text above it. Edited by hand, the text no
# longer matches, and the build leaves it alone.
_CODE_MARK = re.compile(r"\n*<!-- written by code \(([0-9a-f]{12})\); edit it and the build keeps your text -->\s*$")


def _fingerprint(text: str) -> str:
    import hashlib
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:12]


def with_code_mark(text: str) -> str:
    return f"{text.strip()}\n\n<!-- written by code ({_fingerprint(text)}); edit it and the build keeps your text -->\n"


def code_wrote(text: str) -> bool:
    """Whether a description is as code wrote it (its mark's fingerprint is its text's)."""
    found = _CODE_MARK.search(text or "")
    return bool(found) and _fingerprint(text[:found.start()]) == found.group(1)


_ENTRY = re.compile(r"^## Entry \d+ — (.+?)\n(.*?)(?=^## Entry |\Z)", re.M | re.S)


def implementation_notes(log: str, record) -> str:
    """
    What the description's notes say, by code: each change its log records after the first entry (what changed and
    why), and what the check found when it found something.
    """
    notes = []
    for title, body in _ENTRY.findall(log or ""):
        if title.startswith(SEED_ENTRY):
            continue
        changed = re.search(r"\*\*Changed:\*\*\s*(.+)", body)
        why = re.search(r"\*\*Why:\*\*\s*(.+)", body)
        if title.startswith("its copies removed"):
            count = len(re.findall(r"^\s+- ", body, re.M))
            notes.append(f"- {count} cop{'y' if count == 1 else 'ies'} of it removed from the banks (its log names them).")
        elif changed:
            notes.append(f"- {changed.group(1).strip().rstrip('.')}" + (f": {why.group(1).strip().rstrip('.')}" if why else "") + ".")
    if record is not None and record.get("level", 0) > 0:
        from tools.check_open_bank import first_finding
        finding = first_finding(record).strip()
        if finding:
            notes.append(f"- STACKER's check (level {record['level']}): {finding[:300]}")
    return "\n".join(notes)


def _results(bank_dir: str) -> dict:
    """path -> the check's record (a later check of the same question wins); {} when it wasn't checked."""
    path, found = os.path.join(bank_dir, "quality", "results.jsonl"), {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    record = json.loads(line)
                    found[record["path"]] = record
    return found


def left_out_because(record) -> str:
    """Why a question stays out of the index, "" when it goes in."""
    if record is None:
        return "not checked"
    house_rules_only = record["level"] == 2 and record["failed"] and all(_HOUSE_RULE.search(m) for m in record["failed"])
    if record["level"] in LEFT_OUT_LEVELS and not house_rules_only:
        from tools.check_open_bank import first_finding
        return f"level {record['level']}: {first_finding(record)[:400]}"
    return ""


def build(bank_dir: str, source: str, licence: str = "not stated", rewrite: bool = False) -> dict:
    """
    The bank made ready (see the module). `rewrite`: write every description again, also one with no mark of code's
    (written before the marks, 2026-11-28); only for a bank no person has edited yet.
    """
    from agents.question_model import parse_question_xml
    name = os.path.basename(os.path.normpath(bank_dir))
    results = _results(bank_dir)
    index_path = os.path.join(bank_dir, INDEX_RELATIVE)
    earlier = {}
    if os.path.isfile(index_path):
        earlier = {key: e for key, e in load_library(index_path).items() if e.words}
    entries, examples, excluded, unreadable = [], [], [], []
    for relative, xml_path, plan_path in gitsync_questions(bank_dir):
        with open(xml_path, encoding="utf-8", errors="replace") as f:
            xml = f.read()
        xml, rooted = root_first(xml)
        if rooted:
            with open(xml_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(xml)
        try:
            model = parse_question_xml(xml)
        except Exception:   # a question the reader can't parse stays out, and is listed
            unreadable.append(relative)
            continue
        leaf = relative.rsplit("/", 1)[-1]
        title = model.title or leaf
        topic = topic_of(relative.split("/")[:-1])
        entry = _entry("open", f"{name}/{relative}", title, topic, licence, f"{name}/top/{relative}.xml", model,
                       own=False)
        entry.path, entry.question = relative, ""
        entry.rows = with_authors_goal(entry.rows, xml)
        code_rows = entry.rows
        before = earlier.get(entry.id)
        if before is not None:
            entry.rows, entry.words = carry_words(entry.rows, before.rows), True
        folder = os.path.dirname(plan_path)
        log_path = os.path.join(folder, f"{leaf}_logs.md")
        log = open(log_path, encoding="utf-8").read() if os.path.isfile(log_path) else ""
        os.makedirs(folder, exist_ok=True)
        if len(_ENTRY_HEADING.findall(log)) <= 1:   # only the seed's entry: still the build's to write
            log = _log_text(relative, title, source, licence, CONCEPT_HIDDEN in xml)
            with open(log_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(log)
        elif CONCEPT_HIDDEN in xml and LINK_NOTE not in log:   # a log already past its seed entry: an entry of its own
            with open(log_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(_link_entry(len(_ENTRY_HEADING.findall(log)) + 1))
        if rooted:
            with open(log_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(_root_entry(len(_ENTRY_HEADING.findall(open(log_path, encoding="utf-8").read())) + 1, rooted))
        log = open(log_path, encoding="utf-8").read()
        before = open(plan_path, encoding="utf-8").read() if os.path.isfile(plan_path) else ""
        if not before.strip() or code_wrote(before) or rewrite or len(_ENTRY_HEADING.findall(log)) <= 1:
            text = to_description_text(from_rows(entry.rows), implementation_notes(log, results.get(relative)))
            with open(plan_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(with_code_mark(text))
        else:   # a person's description: theirs, and what the plan reader is shown as the plan agreed
            entry.plan = before.strip()
            if plan_keywords(entry.plan):
                # Its search words are in the plan (2026-11-29): the index keeps only what code reads, never a
                # second copy of the words.
                entry.rows, entry.words = code_rows, False
        why = left_out_because(results.get(relative))
        if why:
            excluded.append((relative, why))
            continue
        entries.append(entry)
        example = example_from(LibraryQuestion(f"open:{name}/{relative}", title, topic, licence,
                                               entry.source, xml, model, COMMUNITY_LEVEL))
        if example is not None:
            examples.append(example)
    os.makedirs(os.path.dirname(index_path), exist_ok=True)
    with open(index_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump([asdict(e) for e in entries], f, ensure_ascii=False, indent=1)
    with open(os.path.join(bank_dir, CATALOG_RELATIVE), "w", encoding="utf-8", newline="\n") as f:
        json.dump([asdict(e) for e in examples], f, ensure_ascii=False, indent=1)
    os.makedirs(os.path.join(bank_dir, "quality"), exist_ok=True)
    lines = [f"# Left out of the index ({len(excluded) + len(unreadable)})", "",
             "Each stays in top/: fix it, and the next build takes it back in.", ""]
    lines += [f"- `{relative}`: {why}" for relative, why in excluded]
    lines += [f"- `{relative}`: STACKER's reader can't parse it" for relative in unreadable]
    with open(os.path.join(bank_dir, "quality", "excluded.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    engine = os.environ.get("STACKER_ENGINE_NAME", "4.13 (2026062900), the local STACK-API")
    with open(os.path.join(bank_dir, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(README.format(name=name, source=source, licence=licence, engine=engine))
    return {"indexed": len(entries), "examples": len(examples), "left out": len(excluded), "unreadable": unreadable}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bank", required=True, help="the bank's repo, in gitsync's shape")
    parser.add_argument("--source", required=True, help="where its questions came from, for each log")
    parser.add_argument("--licence", default="not stated", help="its licence, only when the source states one")
    parser.add_argument("--rewrite", action="store_true",
                        help="write every description again, also those with no mark of code's (a bank no person edited)")
    args = parser.parse_args()
    counts = build(args.bank, args.source, args.licence, args.rewrite)
    print(f"{counts['indexed']} indexed ({counts['examples']} as examples), {counts['left out']} left out, "
          f"{len(counts['unreadable'])} unreadable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
