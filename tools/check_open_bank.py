"""
The open bank's quality pass, its first part (issue #74, Michele, 2026-11-26): every question through the checks a
build gets, on the local STACK-API at today's version, to know which to fix first. Free: no model is called.

    python tools/check_open_bank.py                       # every question, 6 at a time; resumes where it stopped
    python tools/check_open_bank.py --limit 10 --workers 2
    python tools/check_open_bank.py --report              # the summary of what was checked so far
    python tools/check_open_bank.py --bank C:/path/to/a-gitsync-bank --out C:/path/to/a-gitsync-bank/quality

A BANK IN GITSYNC'S SHAPE (2026-11-27, the community's banks, tools/split_moodle_export.py): every STACK question
under top/, one a file, its plan beside it in the parallel stacker/ tree (stacker/<path>/<leaf>_description.md);
other question types are not checked. --out writes the results and the report there (the bank's own quality/).

WHAT EACH QUESTION GETS: agents/authoring_loop.py's check_with_engine, as a build's round: the question stamped with
the default STACK version, the answers worth trying (the model answers in several forms, the named mistakes) tried on
every variant, then STACK's render and the question's own tests, the display read on every variant. And its plan read
for a code-written oddity (a right answer that is a draw, `rand(`).

WHAT IT WRITES: experiments/open_bank_check/results.jsonl, one line a question, and report.md: the questions by how
bad, worst first:
  3  fails STACK's checks (it doesn't render, its own tests fail, the display is broken);
  2  its grading has a problem (a model answer short of full marks on some variant, a mistake on the wrong node...);
  1  passes, with warnings (a clumsy display, a route no test reaches, variants left out);
  0  clean.
"""

import argparse
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

OUT_DIR = os.path.join(PROJECT_ROOT, "experiments", "open_bank_check")
RESULTS = os.path.join(OUT_DIR, "results.jsonl")
REPORT = os.path.join(OUT_DIR, "report.md")
BANK_NAME = "the open bank"
LEVELS = {3: "fails STACK's checks", 2: "grading problems", 1: "passes, with warnings", 0: "clean"}
# A question whose only grading findings are our house rules, not STACK's (a matrix of numbers taking a letter in
# a cell, costing a try for a typo): Michele's to decide for STACK's library, so the report keeps them apart
# (between 2 and 1, so worst first still holds). A stray letter given full marks is NOT one of them: read one by
# one (2026-11-27), 2 of the 25 were trees that never compared the answer with the right one (any fraction in
# lowest terms got full marks), so it stays a grading problem to read.
HOUSE_RULES = 1.5
LEVELS[HOUSE_RULES] = "our house rules only (a matrix cell taking a letter)"
_HOUSE_RULE = re.compile(r"accepts a letter in its cells")
# A plan line where code read a draw as the right answer ("right answer 9+rand(6)").
_ODD_PLAN = re.compile(r"right answer[^\n]*\brand\w*\(", re.I)


def question_folders(bank_dir: str) -> list:
    """
    (its path, the xml file, the plan file) of every question, in a stable order: a folder under questions/, or in a
    bank in gitsync's shape a STACK question's file under top/ (its path without .xml).
    """
    root = os.path.join(bank_dir, "questions")
    if not os.path.isdir(root) and os.path.isdir(os.path.join(bank_dir, "top")):
        return gitsync_questions(bank_dir)
    found = []
    for dirpath, dirs, files in os.walk(root):
        dirs.sort()
        leaf = os.path.basename(dirpath)
        if f"{leaf}.xml" in files:
            relative = os.path.relpath(dirpath, root).replace(os.sep, "/")
            found.append((relative, os.path.join(dirpath, f"{leaf}.xml"),
                          os.path.join(dirpath, f"{leaf}_description.md")))
    return found


def gitsync_questions(bank_dir: str) -> list:
    """Every STACK question of a bank in gitsync's shape: (path under top/ without .xml, its file, its plan)."""
    top, found = os.path.join(bank_dir, "top"), []
    for dirpath, dirs, files in os.walk(top):
        dirs.sort()
        for name in sorted(files):
            if not name.endswith(".xml") or name == "gitsync_category.xml":
                continue
            path = os.path.join(dirpath, name)
            with open(path, encoding="utf-8", errors="replace") as f:
                if '<question type="stack">' not in f.read():
                    continue
            relative = os.path.relpath(path, top).replace(os.sep, "/")[:-4]
            leaf = relative.rsplit("/", 1)[-1]
            found.append((relative, path, os.path.join(bank_dir, "stacker", *relative.split("/"), f"{leaf}_description.md")))
    return found


def check_one(relative: str, xml_path: str, plan_path: str, client) -> dict:
    """One question's record: its level, what failed or warned, and how long it took."""
    from agents.authoring_loop import check_with_engine
    started = time.time()
    with open(xml_path, encoding="utf-8") as f:
        xml = f.read()
    plan = open(plan_path, encoding="utf-8").read() if os.path.isfile(plan_path) else ""
    record = {"path": relative, "odd_plan": bool(_ODD_PLAN.search(plan))}
    try:
        engine = check_with_engine(xml, client, None, say=lambda *a, **k: None)
    except Exception as error:  # noqa: BLE001 - one question's crash is recorded; the others go on
        record.update(level=3, failed=[f"the check crashed: {type(error).__name__}: {error}"], warnings=[])
    else:
        check = engine.check_result
        if check is not None and check.connection_error:
            record.update(level=-1, failed=[f"unchecked: {check.connection_error}"], warnings=[])
        elif check is not None and not check.passed:
            record.update(level=3, failed=list(check.messages), warnings=list(engine.warnings))
        elif engine.observation.problems:
            record.update(level=2, failed=list(engine.observation.problems), warnings=list(engine.warnings))
        else:
            record.update(level=1 if engine.warnings else 0, failed=[], warnings=list(engine.warnings))
    # A root not listed first: Moodle starts there, the STACK-API at the first node listed (agents/prt_root.py), so
    # the findings above are the API's reading of a tree Moodle reads otherwise. Named as the cause, first.
    from agents.prt_root import misplaced_roots
    misplaced = misplaced_roots(xml)
    if misplaced and record["level"] >= 0:
        record["failed"] = [
            f"{tree}: its root is node {root}, but node {first} is listed first: Moodle starts at {root}, the STACK-API "
            f"at {first}. List node {root} first (nothing else changes in Moodle)." for tree, root, first in misplaced
        ] + record["failed"]
        record["level"] = max(record["level"], 2)
    record["seconds"] = round(time.time() - started, 1)
    return record


def run(bank_dir: str, workers: int, limit: int) -> None:
    from agents.stack_api_client import StackApiClient
    os.makedirs(OUT_DIR, exist_ok=True)
    done = set()
    if os.path.isfile(RESULTS):
        with open(RESULTS, encoding="utf-8") as f:
            done = {json.loads(line)["path"] for line in f if line.strip() and json.loads(line).get("level", -1) >= 0}
    todo = [q for q in question_folders(bank_dir) if q[0] not in done]
    if limit:
        todo = todo[:limit]
    print(f"{len(done)} checked before; {len(todo)} to check now, {workers} at a time.")
    client, lock, count = StackApiClient(), threading.Lock(), [0]

    def one(question):
        record = check_one(*question, client)
        with lock:
            with open(RESULTS, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
            count[0] += 1
            if count[0] % 25 == 0 or count[0] == len(todo):
                print(f"  {count[0]} of {len(todo)}", flush=True)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        list(pool.map(one, todo))


_SAYS_NOTHING = re.compile(r"test case\(s\) failed —\s*$")


def first_finding(record) -> str:
    """
    A record's first finding on one line. When it is a seed's bare header ("Seed 3: 1 test case(s) failed — ", the
    engine giving no message), the first failing tree's line is added: the header alone says nothing (a report of
    nine such lines, 2026-11-27).
    """
    findings = [m.replace("\n", " ") for m in (record["failed"] or record["warnings"] or [""])]
    first = findings[0]
    if _SAYS_NOTHING.search(first):
        tree = next((m.strip() for m in findings[1:] if ", PRT '" in m), "")
        first = first.rstrip() + " " + tree if tree else first
    return first


def report() -> str:
    """The summary, worst first, written to report.md; returns its text."""
    records = {}
    with open(RESULTS, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                record = json.loads(line)
                records[record["path"]] = record   # a later check of the same question wins
    for record in records.values():
        if record["level"] == 2 and all(_HOUSE_RULE.search(m) for m in record["failed"]):
            record["level"] = HOUSE_RULES
    rows = sorted(records.values(), key=lambda r: (-r["level"], r["path"]))
    order = (3, 2, HOUSE_RULES, 1, 0, -1)
    counts = {level: sum(1 for r in rows if r["level"] == level) for level in order}
    lines = [f"# The quality pass on {BANK_NAME}: the checks (issue #74)", "",
             f"{len(rows)} questions checked, {time.strftime('%Y-%m-%d %H:%M')}.", ""]
    lines += [f"- {LEVELS.get(level, 'unchecked (the engine did not answer)')}: {counts[level]}" for level in order]
    lines.append(f"- plans with a draw read as the right answer: {sum(1 for r in rows if r.get('odd_plan'))}")
    for level in (3, 2, HOUSE_RULES, 1):
        group = [r for r in rows if r["level"] == level]
        if group:
            lines += ["", f"## {LEVELS[level]} ({len(group)})", ""]
            for r in group:
                lines.append(f"- `{r['path']}`: {first_finding(r)[:320]}")
    text = "\n".join(lines) + "\n"
    with open(REPORT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return text


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--bank", default="", help="the open bank's clone (default: OPEN_BANK_DIR / the app's copy)")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--report", action="store_true", help="only write the summary of what was checked")
    parser.add_argument("--out", default="", help="where the results and the report go (default experiments/open_bank_check)")
    args = parser.parse_args()
    global OUT_DIR, RESULTS, REPORT, BANK_NAME
    if args.out:
        OUT_DIR = args.out
        RESULTS, REPORT = os.path.join(OUT_DIR, "results.jsonl"), os.path.join(OUT_DIR, "report.md")
    if args.bank:
        BANK_NAME = os.path.basename(os.path.normpath(args.bank))
    if not args.report:
        from agents.open_bank import open_bank_dir
        run(args.bank or open_bank_dir(), args.workers, args.limit)
    print(report().split("\n\n## ")[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
