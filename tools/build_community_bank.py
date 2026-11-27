"""
A community bank, ready for STACKER: a STACK bank someone shared, in gitsync's shape (tools/split_moodle_export.py),
gets what the open bank has (Michele, 2026-11-27; issue #74's pass applied to the community's banks): a plan and a
log beside every STACK question, the index STACKER reads, and the list of questions left out of it, with why.

    python tools/build_community_bank.py --bank C:/path/to/repo --source "STACK for Calculus, Moodle export 2026-11-27"

Run it after the check (tools/check_open_bank.py --bank <repo> --out <repo>/quality), which it reads.

WHAT IT WRITES, in the bank's repo (top/ stays gitsync's: only questions and category markers):
- stacker/<path>/<leaf>_description.md, the plan, written by code; stacker/<path>/<leaf>_logs.md, its log, whose
  first entry names the source and the licence ("not stated" when the export states none: never guessed). A
  question whose log has more than that first entry (a fix, a person's change) keeps its plan as it is.
- index/plan_library.json and index/examples_catalog.json: every STACK question the check passed, as the open
  bank's index has them (ids `open:<bank>/<path>`), the plan reader's words carried from the index before.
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
from agents.plan_form import from_rows, to_plan_text  # noqa: E402
from agents.plan_library import LibraryQuestion, _entry, carry_words, load_library  # noqa: E402
from tools.check_open_bank import _HOUSE_RULE, gitsync_questions  # noqa: E402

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
  {engine}): `report.md` worst first, `results.jsonl`, and `excluded.md`, the questions left out of the index.
- `index/`: what STACKER reads, the questions the check passed.

Source: {source}. Licence: {licence}.

A question left out is not deleted: fix it, and the next build takes it back in. Improving a question is a commit
with its log entry saying what changed and why.
"""


def _log_text(relative: str, title: str, source: str, licence: str) -> str:
    return (f"# Metadata — top/{relative}.xml\n\n"
            f"## Entry 1 — {SEED_ENTRY}\n\n"
            f"- **Source:** {source}.\n"
            f"- **Title:** {title}\n"
            f"- **Licence:** {licence}.\n"
            f"- **Changed:** written out import-safe; plan written by code.\n")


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
        first = (record["failed"] or [""])[0].replace("\n", " ")
        return f"level {record['level']}: {first[:300]}"
    return ""


def build(bank_dir: str, source: str, licence: str = "not stated") -> dict:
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
        before = earlier.get(entry.id)
        if before is not None:
            entry.rows, entry.words = carry_words(entry.rows, before.rows), True
        folder = os.path.dirname(plan_path)
        log_path = os.path.join(folder, f"{leaf}_logs.md")
        log = open(log_path, encoding="utf-8").read() if os.path.isfile(log_path) else ""
        if len(_ENTRY_HEADING.findall(log)) <= 1:   # only the seed's entry: still the build's to write
            os.makedirs(folder, exist_ok=True)
            for path, text in ((plan_path, to_plan_text(from_rows(entry.rows)) + "\n"),
                               (log_path, _log_text(relative, title, source, licence))):
                with open(path, "w", encoding="utf-8", newline="\n") as f:
                    f.write(text)
        else:
            entry.plan = open(plan_path, encoding="utf-8").read().strip() if os.path.isfile(plan_path) else ""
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
    args = parser.parse_args()
    counts = build(args.bank, args.source, args.licence)
    print(f"{counts['indexed']} indexed ({counts['examples']} as examples), {counts['left out']} left out, "
          f"{len(counts['unreadable'])} unreadable.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
