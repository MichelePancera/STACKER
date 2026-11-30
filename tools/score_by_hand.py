"""
A rough quality score (1 to 5) and the faults seen, for the open bank's questions, written by the person's own Claude
(Claude Code subagents on their subscription) with no description: the score the search orders by (Michele,
2026-11-30: "search should prioritize golden, then 5 then 4"; "I want to minimize opus usage but I want the scores").
The community banks' questions got theirs with their descriptions (tools/describe_by_hand.py); the open bank's full
descriptions are issue #80.

    python tools/score_by_hand.py dump  --bank C:/banks/STACKER-open-bank --out C:/tmp/scores [--size 40]
        writes instructions.md and the questions not scored yet, in batches (batch_01.md, ...): each a block
        `=== S0001` (keys.json says which question each key is)
    (a model answers each batch in reply_01.md: `=== S0001`, then the QUALITY and PROBLEMS lines)
    python tools/score_by_hand.py apply --bank ... --out ... --by "Claude Sonnet"
        checks every reply (the describer's own rules for the two lines), keeps what passes in the bank's
        quality/review.jsonl (as the community banks keep theirs) and quality/review.md, and writes retry.md

WHICH MODEL. Measured 2026-11-30 on 60 community questions Opus had scored, 12 at each score: Sonnet gave the same
score for 65%, within one point for 93%, never scored a good one (4-5) as broken (1-2), and scored 2 of the 24 Opus
had at 1-2 as a 4 (it missed faults in their marking trees). So the index caps a question STACKER's check failed
at 2, whatever its score (agents/plan_library.py).

Nothing here calls a model.
"""

import argparse
import datetime
import json
import os
import re
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from tools.describe_by_hand import QUESTION_LIMIT, write_review_md, _PROBLEMS, _QUALITY  # noqa: E402

_BLOCK = re.compile(r"^=== (S\d+)[ \t]*$", re.M)
REVIEW_RELATIVE = os.path.join("quality", "review.jsonl")

# The describer's QUALITY and PROBLEMS lines (tools/describe_by_hand.py), alone (agreed minimal, 2026-11-29).
INSTRUCTIONS = """You score STACK questions (auto-graded mathematics questions) for a teacher deciding whether to use one as it is.

For each question block `=== Snnnn`, answer with the same `=== Snnnn` line, then two lines:
QUALITY | <1 to 5> | <a short reason>
PROBLEMS | <each real fault, separated by ";", or "none">

QUALITY: 5, works and teaches its point; 4, a small flaw; 3, usable after a fix; 2, needs real work; 1, broken or misleading. Simple and working is a 5.
PROBLEMS: faults only (a wrong key, a correct answer marked wrong, a name never defined, draws that break it), not taste. Trace the marking: what each answer box is compared with, and whether every answer that should count does.
The question is the whole of its fields, defaults included; long sections may be shortened, marked "[... N characters left out ...]". A question that isn't STACK's (Moodle multiple choice, true/false) is shown as its XML: its key is in its answers' fractions.
Nothing else: no commentary, no code fences.
"""


def questions(bank_dir: str) -> dict:
    """path -> (title, the question as a model reads it): every question of the bank's index, its fields view with
    its defaults (or its XML, for one that isn't STACK's)."""
    from agents.examples_catalog import _fields_view
    from agents.plan_library import fit_question, load_library
    from agents.question_fields_bridge import render_fields_view
    from agents.question_model import parse_question_xml
    from tools.own_banks_by_hand import is_stack
    found = {}
    for entry in load_library(os.path.join(bank_dir, "index", "plan_library.json")).values():
        if not entry.path:
            continue
        leaf = entry.path.rsplit("/", 1)[-1]
        xml_path = os.path.join(bank_dir, "questions", *entry.path.split("/"), f"{leaf}.xml")
        if not os.path.isfile(xml_path):
            continue
        with open(xml_path, encoding="utf-8", errors="replace") as f:
            xml = f.read()
        if is_stack(xml):
            try:
                text = _fields_view(parse_question_xml(xml if "<quiz" in xml else f"<quiz>{xml}</quiz>"), render_fields_view)
            except Exception:   # the fields view refuses a few: those are shown as their XML
                text = xml
        else:
            text = xml
        found[entry.path] = (entry.title, fit_question(text, QUESTION_LIMIT))
    return found


def read_reviews(bank_dir: str) -> dict:
    path = os.path.join(bank_dir, REVIEW_RELATIVE)
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["path"]: r for r in (json.loads(line) for line in f if line.strip())}


def dump(bank_dir: str, out: str, size: int) -> None:
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(INSTRUCTIONS)
    done = read_reviews(bank_dir)
    wanted = sorted(path for path in questions(bank_dir) if path not in done)
    found = questions(bank_dir)
    keys = {f"S{n:04d}": path for n, path in enumerate(wanted, 1)}
    with open(os.path.join(out, "keys.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(keys, f, ensure_ascii=False, indent=1)
    items = list(keys.items())
    for number, start in enumerate(range(0, len(items), size), 1):
        with open(os.path.join(out, f"batch_{number:02d}.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(f"=== {key}\nTHE QUESTION ({found[path][0]}):\n{found[path][1]}"
                                for key, path in items[start:start + size]) + "\n")
    print(f"{len(items)} questions to score, in {-(-len(items) // size)} batches of up to {size}, in {out}.")


def read_score(reply: str) -> tuple:
    """(score, reason, faults), or ValueError saying what to fix."""
    quality, problems = _QUALITY.search(reply or ""), _PROBLEMS.search(reply or "")
    if not quality or not 1 <= int(quality.group(1)) <= 5:
        raise ValueError("the line `QUALITY | <1 to 5> | <a short reason>` is missing or its score isn't 1 to 5")
    if not problems:
        raise ValueError("the line `PROBLEMS | <faults, or none>` is missing")
    found = problems.group(1).strip()
    faults = [] if found.lower().rstrip(".") == "none" else [p.strip() for p in found.split(";") if p.strip()]
    return int(quality.group(1)), quality.group(2).strip(), faults


def apply(bank_dir: str, out: str, by: str) -> None:
    with open(os.path.join(out, "keys.json"), encoding="utf-8") as f:
        keys = json.load(f)
    replies = {}
    for name in sorted(os.listdir(out)):
        if name.startswith("reply_") and name.endswith(".md"):
            with open(os.path.join(out, name), encoding="utf-8") as f:
                text = f.read()
            marks = list(_BLOCK.finditer(text))
            for mark, after in zip(marks, marks[1:] + [None]):
                replies[mark.group(1)] = text[mark.end():after.start() if after else len(text)]
    reviews = read_reviews(bank_dir)
    today = datetime.date.today().isoformat()
    written, problems = 0, {}
    for key, reply in sorted(replies.items()):
        path = keys.get(key)
        if path is None:
            continue
        try:
            score, reason, faults = read_score(reply)
        except ValueError as why:
            problems[key] = str(why)
            continue
        reviews[path] = {"path": path, "score": score, "reason": reason, "problems": faults, "by": by, "date": today}
        written += 1
    os.makedirs(os.path.join(bank_dir, "quality"), exist_ok=True)
    with open(os.path.join(bank_dir, REVIEW_RELATIVE), "w", encoding="utf-8", newline="\n") as f:
        for path in sorted(reviews):
            f.write(json.dumps(reviews[path], ensure_ascii=False) + "\n")
    write_review_md(bank_dir, reviews)
    with open(os.path.join(out, "retry.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(f"{key} ({keys[key]}): {why}" for key, why in sorted(problems.items())) + "\n")
    print(f"{written} scored; {len(problems)} refused (retry.md); {len(reviews)} of the bank scored.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=("dump", "apply"))
    parser.add_argument("--bank", required=True, help="a native bank with an index (the open bank's clone)")
    parser.add_argument("--out", required=True, help="the folder for the batches and the replies")
    parser.add_argument("--size", type=int, default=40, help="questions a batch")
    parser.add_argument("--by", default="Claude Sonnet", help="apply: the model that wrote the replies")
    args = parser.parse_args()
    dump(args.bank, args.out, args.size) if args.step == "dump" else apply(args.bank, args.out, args.by)
    return 0


if __name__ == "__main__":
    sys.exit(main())
