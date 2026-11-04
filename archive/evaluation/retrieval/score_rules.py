"""
Score the deterministic lookup table (agents/reference_rules.py) against the
frozen record of what agents actually fetched (archive/evaluation/retrieval/snapshot/).

WHAT IT ANSWERS
---------------
recall     of the pages an agent really asked for, how many would the table
           have handed over for free, without a tool round-trip?
volume     how many pages does the table suggest per question? A table that
           suggests everything trivially reaches perfect recall and is useless
           — this number is what stops us fooling ourselves.
sheet      how many of the real fetches were for a page that already has a
overlap    condensed cheat-sheet? NOTE, 2026-08-01: this used to ask whether
           the page was in the always-injected core block, and read 11/20.
           Core is retired, so it now asks about the cheat-sheet corpus and
           reads 17/20 — a HIGHER number for a WEAKER claim. 11 meant "the
           agent already had this text in front of it"; 17 means "a sheet
           exists that the Retriever could have chosen". Do not compare the
           two figures directly.

HONEST LIMITS OF THIS SCORE
---------------------------
1. The snapshot holds each question's FINAL xml, but the fetch happened while
   the question was being written. So we score the table against a slightly
   later version of the question than the agent could see. It cuts both ways:
   a construct the agent went to read about before adding it will not be in
   the "before" xml at all.
2. A fetch is evidence that an agent WANTED a page, not that it needed it, and
   silence is not evidence a page was useless. So recall here is a floor on
   usefulness, not a measure of quality.
3. The sample is small: 20 real fetches across 42 questions. Treat differences
   of one or two as noise.

Run:  python archive/evaluation/retrieval/score_rules.py
"""

import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))

from agents.reference_rules import suggest_reference_pages  # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
_SNAPSHOT = os.path.join(_HERE, "snapshot")


def _load_questions() -> dict:
    """question_id -> its xml text, for every snapshot question that has one."""
    questions = {}
    root = os.path.join(_SNAPSHOT, "questions")
    for bank in sorted(os.listdir(root)):
        for filename in sorted(os.listdir(os.path.join(root, bank))):
            with open(os.path.join(root, bank, filename), "r", encoding="utf-8") as f:
                questions[filename[: -len(".xml")]] = f.read()
    return questions


def main() -> None:
    questions = _load_questions()
    with open(os.path.join(_SNAPSHOT, "fetches.csv"), "r", encoding="utf-8") as f:
        events = list(csv.DictReader(f))

    fetches = [e for e in events if e["kind"] == "fetched"]

    # What the table would suggest, per question.
    suggested = {qid: suggest_reference_pages(xml) for qid, xml in questions.items()}
    per_question_counts = [len(v) for v in suggested.values()]

    hit, miss, no_xml = [], [], []
    core_waste = []
    for event in fetches:
        qid, page = event["question_id"], event["reference_path"]
        if qid not in suggested:
            no_xml.append(event)
            continue
        by_path = {s.path: s for s in suggested[qid]}
        if page in by_path:
            hit.append(event)
            if by_path[page].has_cheat_sheet:
                core_waste.append(event)
        else:
            miss.append(event)
            # A page can be core-duplicated even when the table missed it.
            core_pages = {s.path for s in suggested[qid] if s.has_cheat_sheet}
            del core_pages

    print(f"Real fetches scored: {len(fetches)}  ({len(no_xml)} skipped: no xml in snapshot)")
    scored = len(hit) + len(miss)
    if scored:
        print(f"  table would have supplied it : {len(hit)}/{scored}  ({100 * len(hit) / scored:.0f}%)")
        print(f"  table missed it              : {len(miss)}/{scored}")
    print()
    print("Suggestions per question (the cost side):")
    if per_question_counts:
        ordered = sorted(per_question_counts)
        print(f"  min {ordered[0]}   median {ordered[len(ordered) // 2]}   max {ordered[-1]}"
              f"   mean {sum(ordered) / len(ordered):.1f}")
    print()
    print("Misses — what the table does NOT know how to predict:")
    for event in sorted(miss, key=lambda e: e["reference_path"]):
        print(f"  {event['reference_path']}   ({event['question_id'][:44]})")
    print()
    print("Fetches for a page that already has a cheat-sheet (pure waste, table or no table):")
    already_core = [e for e in fetches if _is_core(e["reference_path"])]
    for event in sorted(already_core, key=lambda e: e["reference_path"]):
        print(f"  {event['reference_path']}   ({event['question_id'][:44]})")
    print(f"  -> {len(already_core)}/{len(fetches)} of all real fetches")


def _is_core(page: str) -> bool:
    """
    Was this fetch for a page the agent already had a condensed version of?

    Repointed at cheat-sheets/ on 2026-08-01. It used to look in
    reference/stack-docs/core/, which was deleted when the always-injected
    block was retired — and os.path.isfile() on a missing folder is False,
    not an error, so this silently reported 0/20 instead of 11/20. A metric
    that answers "no waste found" when its input is gone is worse than one
    that crashes, so it now asserts the corpus is there.
    """
    sheets_root = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(_HERE))), "reference", "stack-docs", "cheat-sheets"
    )
    if not os.path.isdir(sheets_root):
        raise RuntimeError(f"cheat-sheet corpus missing at {sheets_root} — this score would be meaningless")
    return os.path.isfile(os.path.join(sheets_root, page[len("stack-docs/"):].replace("/", os.sep)))


if __name__ == "__main__":
    main()
