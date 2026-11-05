"""
Make the Author bench's larger case files from the banks (2026-11-02;
docs/small_steps_pipeline.md §7, step 0).

WHY. The ten hand-picked cases (tools/author_bench/cases.json), run once
each, can't tell a better step from luck. Every "Planner: plan finalized"
commit in a bank is a plan as the Planner locked it, and the question it
became is in the same bank: a case, and its golden answer. This reads them
all and writes one file the bench takes with --cases-file.

WHAT A CASE IS: the first finalized plan of each question (a new
question's build; a later one is a revision), the bank, the commit, the
question's path, and from the question's latest version: its answer boxes,
its answer tests, and its set:
- "simple": one or two answer boxes Small steps builds (algebraic,
  numerical, matrix) and none of JSXGraph, Parsons, GeoGebra or units;
- "choice": the same, with a choice box among them (step 4 of the plan);
- "other": everything else.

    python tools/bench_cases.py            # writes tools/author_bench/bank_cases.json
"""

import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.question_banks import list_known_banks  # noqa: E402
from tools.author_bench import load_case  # noqa: E402

OUT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "author_bench",
                        "bank_cases.json")
BUILT_TYPES = {"algebraic", "numerical", "matrix"}
CHOICE_TYPES = {"dropdown", "radio", "checkbox", "boolean"}
SPECIAL = ("[[jsxgraph", "[[parsons", "[[geogebra", "<type>units</type>")


def _git(root: str, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", stdin=subprocess.DEVNULL)
    return result.stdout if result.returncode == 0 else ""


def _question_path(root: str, commit: str) -> str:
    """The question a finalized-plan commit is about: `topic/name`, from its logs file."""
    for line in _git(root, "show", "--name-only", "--format=", commit).splitlines():
        match = re.match(r"^questions/(.+)/([^/]+)/\2_logs\.md$", line.strip())
        if match:
            return f"{match.group(1)}/{match.group(2)}"
    return ""


def describe(xml: str) -> dict:
    """The answer boxes, the answer tests and the set of a question's XML."""
    inputs = re.findall(r"<input>.*?<type>(.*?)</type>", xml, re.S)
    tests = sorted(set(re.findall(r"<answertest>(.*?)</answertest>", xml)))
    special = any(mark in xml.lower() for mark in SPECIAL)
    kinds = set(inputs)
    if 1 <= len(inputs) <= 2 and not special and kinds <= BUILT_TYPES:
        kind = "simple"
    elif 1 <= len(inputs) <= 2 and not special and kinds <= BUILT_TYPES | CHOICE_TYPES:
        kind = "choice"
    else:
        kind = "other"
    return {"inputs": inputs, "tests": tests, "set": kind}


def bank_cases(name: str, root: str) -> list:
    """Every question's first finalized plan in one bank, oldest first, with its latest version described."""
    found, seen = [], set()
    log = _git(root, "log", "--all", "--reverse", "--format=%h", "--grep=Planner: plan finalized")
    for commit in log.split():
        path = _question_path(root, commit)
        if not path or path in seen:
            continue
        seen.add(path)
        leaf = path.rsplit("/", 1)[-1]
        xml_path = f"questions/{path}/{leaf}.xml"
        final = _git(root, "log", "--all", "-1", "--format=%h", "--", xml_path).strip()
        xml = _git(root, "show", f"{final}:{xml_path}") if final else ""
        if not xml:
            continue  # the plan was never built into a question
        try:
            load_case({"id": path, "commit": commit, "path": path}, root)
        except Exception:  # noqa: BLE001 - a plan the bench can't read is no case
            continue
        found.append({"bank": name, "commit": commit, "path": path, "final": final, **describe(xml)})
    return found


def main() -> None:
    cases = []
    for bank in list_known_banks():
        if getattr(bank, "layout", "native") != "native":
            continue
        cases += bank_cases(bank.name, bank.path)
    for number, case in enumerate(cases, 1):
        case["id"] = f"B{number}"
        case["covers"] = ", ".join(case["tests"]) + "; " + ", ".join(case["inputs"])
    doc = {"about": "Every question's first finalized plan in the native banks, with its set (tools/bench_cases.py). "
                    "Run with tools/author_bench.py --cases-file tools/author_bench/bank_cases.json --set simple.",
           "cases": [{key: case[key] for key in ("id", "bank", "commit", "path", "final", "set", "inputs", "tests",
                                                 "covers")} for case in cases]}
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    counts = {kind: sum(c["set"] == kind for c in cases) for kind in ("simple", "choice", "other")}
    print(f"{len(cases)} cases: {counts}. Written to {OUT_PATH}")


if __name__ == "__main__":
    main()
