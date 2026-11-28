"""
The similar-questions search's benchmark (2026-11-28): teachers' loose requests, each with the question it is
about, searched the way the Planner's similar_questions searches, and counted.

    python tools/search_bench.py [folder]

The folder (default experiments/search_bench/, untracked: the targets name questions of private banks) holds:

- targets.json: [{"id": <the library id of the question asked for>, ...}, ...], in the requests' order;
- one or more request files, `=== Q01` blocks in that order: either the request restated in the tool's fields
  (`Topic: ...` lines, agents/similar_questions.py's REQUEST_FIELDS) or plain search words.

For each file: how many requests find their question in code's first 6 and first 12 (the finder reads the
first SHORTLIST_PLANS), first, and the mean reciprocal rank. Free and quick: no model is called. Rerun after a
change to the search, the index or the banks' words; the first run's numbers are in the log of 2026-11-28.
"""

import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

DEFAULT_FOLDER = os.path.join(ROOT, "experiments", "search_bench")


def blocks(path: str, count: int) -> list:
    """The `=== Qnn` blocks of a file, in order, "" for a missing one."""
    text = open(path, encoding="utf-8").read()
    found = dict(re.findall(r"^=== (Q\d+)\s*\n(.*?)(?=^=== Q|\Z)", text, re.M | re.S))
    return [found.get(f"Q{n:02d}", "").strip() for n in range(1, count + 1)]


def search_words(block: str) -> str:
    """A block's search text: a restated request's searched fields, else the block as plain words."""
    from agents.similar_questions import request_fields, request_search_text
    lines = dict((k.lower(), v) for k, v in re.findall(r"^(\w+):\s*(.*)$", block, re.M))
    fields = request_fields(lines)
    return request_search_text(fields) if fields.get("topic") else re.sub(r"\s+", " ", block)


def ranks(index, words: list, targets: list) -> list:
    out = []
    for w, target in zip(words, targets):
        order = [entry.id for entry, _score in index.propose(w, k=200)]
        out.append(order.index(target) + 1 if target in order else 10 ** 6)
    return out


def main(argv: list) -> int:
    folder = argv[0] if argv else DEFAULT_FOLDER
    targets = [t["id"] for t in json.load(open(os.path.join(folder, "targets.json"), encoding="utf-8"))]
    from agents.plan_library import load_library
    from agents.plan_search import PlanIndex
    library = load_library()
    absent = [t for t in targets if t not in library]
    if absent:
        print(f"Not in the library on this machine ({len(absent)}): {', '.join(absent[:5])}")
    index = PlanIndex(library)
    n = len(targets)
    print(f"{'requests':<28}{'first 6':>9}{'first 12':>10}{'first':>7}{'MRR':>7}")
    for name in sorted(f for f in os.listdir(folder) if f.endswith(".md")):
        found = ranks(index, [search_words(b) for b in blocks(os.path.join(folder, name), n)], targets)
        print(f"{name:<28}{sum(r <= 6 for r in found):>6}/{n}{sum(r <= 12 for r in found):>7}/{n}"
              f"{sum(r == 1 for r in found):>4}/{n}{sum(1 / r for r in found) / n:>7.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
