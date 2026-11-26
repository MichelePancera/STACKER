"""
Seeds the open bank (agents/open_bank.py) from STACK's question library, HELM left out (Michele, 2026-11-26).

    python tools/build_open_bank.py --out C:/path/to/STACKER-open-bank
    python tools/build_open_bank.py --out ... --words-from C:/path/to/old/plan_library.json

FREE: no model is called. For every question of the library (STACK_SOURCE_DIR in .env) it writes, under
questions/<the library's folders>/<name>/:
- <name>.xml, the question written out import-safe (agents/moodle_import_defaults.py), as every bank holds it;
- <name>_description.md, its plan, written by code from the plan form (agents/plan_form.py's to_plan_text);
- <name>_logs.md, where it came from (file, STACK commit), its licence, and what was done to it;
and index/plan_library.json, the plan library entry of each (agents/plan_library.py), the Planner's search;
index/examples_catalog.json, the same questions as the Author's examples (agents/examples_catalog.py's
Example records, as tools/build_examples_catalog.py makes them: a question whose fields view can't be made
is left out of it, as there); and README.md. Each question is read and parsed once, for all three.

THE WORDS. A plan read by code alone has the parts, the boxes, what counts as right and the mistakes, but
not what the question tests or each mistake means: those are the plan reader's words, one billed call per
question. --words-from carries the words of a plan library built before (tools/build_plan_library.py),
by the question's id, so they aren't paid for twice; the questions without any are listed at the end.

Run it into a clone of the repo; it rewrites what it wrote before and removes question folders the library no
longer has. Committing and pushing are left to the person running it.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from dataclasses import asdict

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from agents.examples_catalog import example_from, library_dir  # noqa: E402
from agents.moodle_import_defaults import make_import_safe  # noqa: E402
from agents.open_bank import CATALOG_RELATIVE, INDEX_RELATIVE, QUESTIONS_FOLDER, folder_for, leaf_name  # noqa: E402
from agents.plan_form import from_rows, to_plan_text  # noqa: E402
from agents.plan_library import _entry, carry_words, library_questions, load_library  # noqa: E402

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
"""


def _stack_commit(source_dir: str) -> str:
    try:
        return subprocess.run(["git", "-C", source_dir, "log", "-1", "--format=%h %cs"], capture_output=True,
                              text=True, timeout=30).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _log_text(path: str, question, commit: str, worded: bool) -> str:
    plan_by = "code, with the plan reader's words" if worded else "code only (the plan reader's words not written yet)"
    return (f"# Metadata — {path}/{leaf_name(path)}.xml\n\n"
            f"## Entry 1 — open bank seed\n\n"
            f"- **Source:** STACK question library, `samplequestions/stacklibrary/{question.source}`"
            f"{' (question ' + question.key.split('#')[1] + ' of the file)' if '#' in question.key else ''}, "
            f"STACK commit {commit}.\n"
            f"- **Title:** {question.title}\n"
            f"- **Licence:** {question.licence}, by STACK's authors.\n"
            f"- **Changed:** written out import-safe; plan written by {plan_by}.\n")


def build(out_dir: str, words_from: str = "", source_dir: str = "") -> dict:
    """Writes the open bank into `out_dir`; returns the counts."""
    source_dir = source_dir or library_dir()
    if not source_dir or not os.path.isdir(source_dir):
        raise SystemExit("STACK_SOURCE_DIR isn't set to a clone of STACK's source (README step 4).")
    old = load_library(words_from) if words_from else {}
    commit = _stack_commit(source_dir)
    questions_root = os.path.join(out_dir, QUESTIONS_FOLDER)
    taken, written, entries, unreadable, no_words = set(), set(), [], [], []
    examples, no_example = [], []
    for question in library_questions(source_dir, unreadable):
        example = example_from(question)
        if example is None:
            no_example.append(question.key)
        else:
            examples.append(example)
        entry = _entry("library", question.key, question.title, question.topic, question.licence, question.source,
                       question.model, own=False)
        before = old.get(entry.id)
        if before is not None and before.words:
            entry.rows, entry.words = carry_words(entry.rows, before.rows), True
        else:
            no_words.append(entry.id)
        entry.path = folder_for(question.key, taken)
        entry.question = ""   # the XML is in the repo; the index stays small
        folder = os.path.join(questions_root, *entry.path.split("/"))
        os.makedirs(folder, exist_ok=True)
        leaf = leaf_name(entry.path)
        files = {
            f"{leaf}.xml": '<?xml version="1.0" encoding="UTF-8"?>\n<quiz>\n'
                           + make_import_safe(question.xml) + "\n</quiz>\n",
            f"{leaf}_description.md": to_plan_text(from_rows(entry.rows)) + "\n",
            f"{leaf}_logs.md": _log_text(entry.path, question, commit, entry.words),
        }
        for name, text in files.items():
            with open(os.path.join(folder, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        written.add(os.path.normcase(os.path.normpath(folder)))
        entries.append(entry)
    # A folder from an earlier run whose question the library no longer has.
    removed = 0
    for dirpath, dirs, files in os.walk(questions_root, topdown=False):
        if any(f.endswith(".xml") for f in files) and os.path.normcase(os.path.normpath(dirpath)) not in written:
            shutil.rmtree(dirpath)
            removed += 1
    os.makedirs(os.path.dirname(os.path.join(out_dir, INDEX_RELATIVE)), exist_ok=True)
    with open(os.path.join(out_dir, INDEX_RELATIVE), "w", encoding="utf-8", newline="\n") as f:
        json.dump([asdict(e) for e in entries], f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, CATALOG_RELATIVE), "w", encoding="utf-8", newline="\n") as f:
        json.dump([asdict(e) for e in examples], f, ensure_ascii=False, indent=1)
    with open(os.path.join(out_dir, "README.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(README.replace("{commit}", commit))
    return {"questions": len(entries), "with words": len(entries) - len(no_words), "without words": no_words,
            "examples": len(examples), "not examples": no_example,
            "unreadable": unreadable, "removed": removed, "stack commit": commit}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, help="the open bank's local clone")
    parser.add_argument("--words-from", default="", help="a plan library built before, to carry its words")
    args = parser.parse_args()
    counts = build(args.out, args.words_from)
    print(f"{counts['questions']} questions written ({counts['with words']} with the plan reader's words), "
          f"from STACK {counts['stack commit']}; {counts['removed']} old folders removed.")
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
