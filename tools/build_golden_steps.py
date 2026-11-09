"""
Build the golden examples per step from the banks (2026-11-02;
docs/small_steps_pipeline.md §7, step 1 "Examples per step").

WHY. Each Small steps step gets two or three solved examples of that very
step, from the finished questions whose plan is most like the one being
built (agents/golden_steps.py's similar()). This writes the corpus they are
drawn from, once, so a build only reads a file.

WHAT IT READS, for each case of tools/author_bench/bank_cases.json: the plan
as the Planner locked it (tools/author_bench.py's load_case, from the bank's
"Planner: plan finalized" commit) and the question's latest XML (the case's
`final` commit, questions/<path>/<leaf>.xml), both with `git show` in the
bank's local clone: read-only, no network, no model. The plan is the first
one locked; the XML may have been revised after it, so a piece can hold
what a later round added.

WHAT IT WRITES: reference/examples/golden_steps.json, {"about", "steps":
[{id, bank, path, set, plan, core, gradings, text}]}, an entry for every
question that gave at least one piece; and prints the counts, with the main
reasons pieces were dropped.

    python tools/build_golden_steps.py
"""

import json
import os
import subprocess
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.golden_steps import GOLDEN_STEPS_PATH, steps_from_xml  # noqa: E402
from agents.question_banks import resolve_bank  # noqa: E402

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_PATH = os.path.join(PROJECT_ROOT, "tools", "author_bench", "bank_cases.json")
ABOUT = ("Golden replies per Small steps step (core, gradings, text), read from the banks' finished questions "
         "by tools/build_golden_steps.py (agents/golden_steps.py); plan = the first locked plan, pieces = the "
         "question's latest XML. Drawn from by agents/golden_steps.py's similar().")


def _git_show(root: str, commit: str, path: str) -> str:
    """A file's text at a commit of a bank clone, or "" when it isn't there."""
    result = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root, capture_output=True, text=True,
                            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    return result.stdout if result.returncode == 0 else ""


def main() -> None:
    # Imported here: tools/author_bench.py imports the whole build side, and only main needs it.
    from tools.author_bench import load_case

    with open(CASES_PATH, encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    steps, reasons, skipped = [], Counter(), Counter()
    roots = {}
    for case in cases:
        if case["bank"] not in roots:
            bank = resolve_bank(case["bank"])
            roots[case["bank"]] = bank.path if getattr(bank, "layout", "native") == "native" else ""
        root = roots[case["bank"]]
        if not root:
            skipped["the bank isn't a native one"] += 1
            continue
        try:
            plan = load_case(case, root)[0]
        except Exception as error:  # noqa: BLE001 - a plan that doesn't read is a case skipped, said below
            skipped[f"no plan ({type(error).__name__})"] += 1
            continue
        leaf = case["path"].rsplit("/", 1)[-1]
        xml = _git_show(root, case["final"], f"questions/{case['path']}/{leaf}.xml")
        if not xml:
            skipped["no XML at the final commit"] += 1
            continue
        why = []
        pieces = steps_from_xml(xml, why)
        reasons.update(why)
        if pieces["core"] or pieces["gradings"] or pieces["text"]:
            steps.append({"id": case["id"], "bank": case["bank"], "path": case["path"], "set": case["set"],
                          "plan": plan, **pieces})
        else:
            skipped["no piece derived"] += 1

    os.makedirs(os.path.dirname(GOLDEN_STEPS_PATH), exist_ok=True)
    with open(GOLDEN_STEPS_PATH, "w", encoding="utf-8") as f:
        json.dump({"about": ABOUT, "steps": steps}, f, ensure_ascii=False, indent=1)

    cores = sum(1 for s in steps if s["core"])
    gradings = sum(len(s["gradings"]) for s in steps)
    texts = sum(1 for s in steps if s["text"])
    print(f"{len(cases)} cases -> {len(steps)} entries: {cores} cores, {gradings} gradings "
          f"(in {sum(1 for s in steps if s['gradings'])} entries), {texts} texts.")
    by_set = Counter(s["set"] for s in steps)
    print("Entries by set: " + ", ".join(f"{name} {count}" for name, count in by_set.most_common()))
    if skipped:
        print("Cases skipped: " + "; ".join(f"{why} ({count})" for why, count in skipped.most_common()))
    print("Pieces dropped, by reason:")
    for why, count in reasons.most_common():
        print(f"  {count:3d}  {why}")
    print(f"Written to {GOLDEN_STEPS_PATH}")


if __name__ == "__main__":
    main()
