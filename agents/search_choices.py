"""
What the similar-questions search found and what the person chose (Michele, 2026-11-28: "more and more
questions will just be available when people try to create them").

One line of JSON for each moment, appended to experiments/similar_choices.jsonl (untracked, this machine's own
record, like the progress log):

- "searched": the request (agents/similar_questions.py's REQUEST_FIELDS), the plans code found, the ones the
  readers proposed whole;
- "not_searched": a request that said what it was missing, so the Planner asked first;
- "shown": the plans put on the page as cards;
- "chosen": one taken, `how` = start_from (the card's button, or the Planner's start_from after a yes) or
  build_as_is;
- "none": the person took none of the cards shown.

`question` (the question's file) pairs a conversation's lines. The number to watch is how often a request
ends with "chosen" instead of a plan from nothing; each "none" on a clear request names a question the banks
don't have yet. `python -m agents.search_choices` prints both.

Writing never fails a planning conversation: a full disk or a locked file loses the line, not the plan.
"""

import json
import os
import sys
from datetime import datetime, timezone

LOG_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "experiments",
                        "similar_choices.jsonl")
KINDS = ("searched", "not_searched", "shown", "chosen", "none")


def record(kind: str, **fields) -> None:
    """Append one moment; never raises."""
    line = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "kind": kind, **fields}
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read(path: str = "") -> list:
    """Every line recorded, oldest first; a broken line skipped."""
    lines = []
    try:
        with open(path or LOG_PATH, encoding="utf-8") as f:
            for raw in f:
                try:
                    lines.append(json.loads(raw))
                except ValueError:
                    continue
    except OSError:
        return []
    return lines


def summary(lines: list) -> dict:
    """
    Per question: whether it was searched, shown cards, took one or none. `taken` is the share of the questions
    searched that started from a found plan; `gaps` are the requests whose cards were all turned down.
    """
    questions = {}
    for line in lines:
        q = questions.setdefault(line.get("question", ""), {"searched": False, "shown": False, "chosen": False,
                                                            "none": False, "request": {}})
        kind = line.get("kind")
        if kind == "searched":
            q["searched"], q["request"] = True, line.get("request") or q["request"]
        elif kind in ("shown", "chosen", "none"):
            q[kind] = True
    searched = [q for q in questions.values() if q["searched"]]
    chosen = [q for q in searched if q["chosen"]]
    return {"questions searched": len(searched),
            "shown cards": sum(q["shown"] for q in searched),
            "started from a found plan": len(chosen),
            "taken": round(len(chosen) / len(searched), 2) if searched else 0.0,
            "gaps": [q["request"] for q in searched if q["none"] and not q["chosen"]]}


def main(argv: list) -> int:
    found = summary(read(argv[0] if argv else ""))
    for key, value in found.items():
        if key != "gaps":
            print(f"{key}: {value}")
    print(f"turned down, all cards ({len(found['gaps'])}):")
    for request in found["gaps"]:
        print("  - " + "; ".join(f"{k}: {v}" for k, v in request.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
