"""
The plan words moved into the plans (Michele, 2026-11-29: "the plan words generally speaking, they should be part of
the plan ... I don't want to have another file with the plan words"). The words the plan reader wrote (its course and
search words) become the plan's KEYWORDS section; the search reads it there (agents/plan_search.py's plan_keywords),
and an index is rebuilt by code from the plans, never a second source of the words.

    python tools/words_into_plans.py community --bank C:/banks/community/calculus
        each described question's `_description.md` gets KEYWORDS from its index's COURSE and KEYWORDS rows (before
        the mark of who wrote it); then build the bank again (tools/build_community_bank.py), which keeps only code's
        rows for a question whose plan has KEYWORDS
    python tools/words_into_plans.py open --bank C:/banks/STACKER-open-bank
        the open bank's descriptions (questions/<path>/<leaf>_description.md) get KEYWORDS from its index's rows; its
        descriptions are code's, written from those rows, so its index keeps them until the descriptions are written
        from the questions (an issue of 2026-11-29)
    python tools/words_into_plans.py own
        the person's own banks (reference/plans/private_written.json, on this computer): a written description gets
        KEYWORDS inside it, a question with a plan agreed in its log keeps one `keywords` line beside it; the words'
        rows are dropped; the private index is built again

Nothing calls a model; a question with no words yet is left as it is (its next description writes KEYWORDS).
"""

import argparse
import json
import os
import re
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from agents.plan_form import from_rows  # noqa: E402
from agents.plan_form import CODE  # noqa: E402
from agents.plan_search import plan_keywords  # noqa: E402

_MARK = re.compile(r"\n*<!-- written from the question.*?-->\s*$", re.S)


def keywords_of(rows: str) -> str:
    """The course and search words a plan's rows hold, as one KEYWORDS line ("" when none)."""
    form = from_rows(rows or "", CODE)
    return ", ".join(v.strip() for v in (form.get("COURSE"), form.get("KEYWORDS")) if v and v.strip())


def with_keywords(text: str, keywords: str) -> str:
    """`text` with KEYWORDS last, before the mark of who wrote it; as it was when it has KEYWORDS or none are given."""
    if not keywords or plan_keywords(text):
        return text
    mark = _MARK.search(text)
    body, tail = (text[:mark.start()], text[mark.start():]) if mark else (text.rstrip(), "\n" if text.endswith("\n") else "")
    return f"{body.rstrip()}\n\nKEYWORDS: {keywords}{tail}"


def community(bank_dir: str) -> dict:
    from tools.describe_by_hand import questions
    moved = skipped = 0
    for _key, (entry, _fields, _xml_path, plan_path) in questions(bank_dir).items():
        keywords = keywords_of(entry.get("rows", ""))
        if not keywords or not os.path.isfile(plan_path):
            skipped += 1
            continue
        with open(plan_path, encoding="utf-8") as f:
            text = f.read()
        new = with_keywords(text, keywords)
        if new != text:
            with open(plan_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(new)
            moved += 1
    return {"moved": moved, "without words": skipped}


def open_bank(bank_dir: str) -> dict:
    from agents.plan_library import load_library
    moved = skipped = 0
    for entry in load_library(os.path.join(bank_dir, "index", "plan_library.json")).values():
        keywords = keywords_of(entry.rows)
        leaf = (entry.path or "").rsplit("/", 1)[-1]
        plan_path = os.path.join(bank_dir, "questions", *(entry.path or "").split("/"), f"{leaf}_description.md")
        if not keywords or not leaf or not os.path.isfile(plan_path):
            skipped += 1
            continue
        with open(plan_path, encoding="utf-8") as f:
            text = f.read()
        new = with_keywords(text, keywords)
        if new != text:
            with open(plan_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(new)
            moved += 1
    return {"moved": moved, "without words": skipped}


def own() -> dict:
    from agents.plan_library import private_library, read_private_written, save_private_written
    written = read_private_written()
    described = kept_beside = 0
    for qid, kept in written.items():
        keywords = keywords_of(kept.pop("rows", "") or "")
        if not keywords:
            continue
        if kept.get("description"):
            kept["description"] = with_keywords(kept["description"], keywords)
            described += 1
        else:
            kept["keywords"] = keywords
            kept_beside += 1
    save_private_written(written)
    rebuilt = private_library(rebuild=True)
    with_kw = sum(1 for e in rebuilt.values() if plan_keywords(e.plan))
    return {"in descriptions": described, "beside agreed plans": kept_beside,
            "questions": len(rebuilt), "with KEYWORDS in the plan": with_kw}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("where", choices=("community", "open", "own"))
    parser.add_argument("--bank", help="community: the bank's clone")
    args = parser.parse_args()
    done = {"community": lambda: community(args.bank), "open": lambda: open_bank(args.bank), "own": own}[args.where]()
    print(json.dumps(done))
    return 0


if __name__ == "__main__":
    sys.exit(main())
