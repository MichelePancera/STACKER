"""
The plan reader's words for a community bank's plans, written by a person's own Claude (a Claude Code session on
their subscription) instead of the app's billed call (Michele, 2026-11-28: "Can't we use you with the subscription
to do it?"). The same message the plan reader gets, the same prompt, the same checks: only who answers differs.

    python tools/plan_words_by_hand.py dump  --bank C:/banks/community/calculus --out C:/tmp/calculus [--size 60]
        writes the plan reader's instructions (instructions.md) and the questions without words yet, in batches
        (batch_01.md, ...): each question a block `=== <id>` then its message
    (Claude answers each batch in a file beside it, reply_01.md: `=== <id>` then the rows, nothing else)
    python tools/plan_words_by_hand.py apply --bank C:/banks/community/calculus --out C:/tmp/calculus
        checks every reply with the app's own apply_words() (the rows read, only the words' keys, no part beyond the
        question's, the mistakes' expressions kept, no run of 8 of the question's words copied), puts those that pass
        into the bank's index/plan_library.json, and writes retry.md: each one that didn't, its message and why, for
        one more round (answered in reply_retry.md, applied the same way)

Then build the bank again (tools/build_community_bank.py): the words are carried, and a plan the build still writes
(a log with only its first entry) is rewritten with them. Nothing here calls a model.
"""

import argparse
import json
import os
import re
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from agents.plan_library import apply_words, load_library, words_message  # noqa: E402
from agents.small_steps_format import ReplyError  # noqa: E402

_BLOCK = re.compile(r"^=== (\S+)[ \t]*$", re.M)
INSTRUCTIONS = """{prompt}

HOW TO ANSWER (this run only: the app's plan reader gets one question a call). Each question below is a block that
starts `=== <id>`. Answer in the reply file with the same blocks, in any order: the line `=== <id>`, then only the
rows its message asks for, `KEY | value`, one a line. Nothing else: no commentary, no code fences.
"""


def entries_with_questions(bank_dir: str) -> dict:
    """
    id -> PlanEntry of the bank's index, each with its question's fields view (the index doesn't keep it), read
    again from its file as tools/build_community_bank.py reads it.
    """
    from agents.examples_catalog import _fields_view, compact_fields
    from agents.question_fields_bridge import render_fields_view
    from agents.question_model import parse_question_xml
    index = load_library(os.path.join(bank_dir, "index", "plan_library.json"))
    for entry in index.values():
        path = os.path.join(bank_dir, "top", *entry.path.split("/")) + ".xml"
        with open(path, encoding="utf-8", errors="replace") as f:
            model = parse_question_xml(f.read())
        try:
            entry.question = compact_fields(_fields_view(model, render_fields_view))
        except Exception:   # the fields view refuses a few questions: those are left out of the run
            entry.question = ""
    return index


def blocks(text: str) -> dict:
    """`=== <id>` blocks: id -> the text under it."""
    found, marks = {}, list(_BLOCK.finditer(text))
    for mark, after in zip(marks, marks[1:] + [None]):
        found[mark.group(1)] = text[mark.end():after.start() if after else len(text)].strip()
    return found


def dump(bank_dir: str, out: str, size: int) -> None:
    from agents.definitions import agent_prompt
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(INSTRUCTIONS.format(prompt=agent_prompt("plan_reader").strip()))
    wanted = [e for e in entries_with_questions(bank_dir).values() if not e.words and e.question.strip()]
    wanted.sort(key=lambda e: e.id)
    for number, start in enumerate(range(0, len(wanted), size), 1):
        with open(os.path.join(out, f"batch_{number:02d}.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(f"=== {e.id}\n{words_message(e)}" for e in wanted[start:start + size]) + "\n")
    print(f"{len(wanted)} questions without words, in {-(-len(wanted) // size)} batches of up to {size}, in {out}.")


def apply(bank_dir: str, out: str) -> None:
    index_path = os.path.join(bank_dir, "index", "plan_library.json")
    entries = entries_with_questions(bank_dir)
    replies = {}
    for name in sorted(os.listdir(out)):
        if name.startswith("reply_") and name.endswith(".md"):
            with open(os.path.join(out, name), encoding="utf-8") as f:
                replies.update(blocks(f.read()))   # a later file (reply_retry.md) wins
    written, problems = {}, {}
    for key, reply in replies.items():
        entry = entries.get(key)
        if entry is None or entry.words:
            continue
        try:
            written[key] = apply_words(entry, reply)
        except ReplyError as problem:
            problems[key] = (str(problem), reply)
    with open(index_path, encoding="utf-8") as f:
        saved = json.load(f)
    for item in saved:
        if item["id"] in written:
            item["rows"], item["words"] = written[item["id"]].rows, True
    with open(index_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(saved, f, ensure_ascii=False, indent=1)
    missing = [e.id for e in entries.values() if not e.words and e.id not in written and e.id not in problems
               and e.question.strip()]
    with open(os.path.join(out, "retry.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join(f"=== {key}\n{words_message(entries[key])}\n\nYOUR LAST REPLY DIDN'T READ: {why}\n"
                            f"Reply again, in the format asked. It was:\n{reply[:3000]}"
                            for key, (why, reply) in sorted(problems.items())) + "\n")
    print(f"{len(written)} written into {index_path}; {len(problems)} refused (retry.md); "
          f"{len(missing)} still without a reply; {sum(e.words for e in entries.values())} had words before.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=("dump", "apply"))
    parser.add_argument("--bank", required=True, help="the community bank's repo")
    parser.add_argument("--out", required=True, help="the folder for the batches and the replies")
    parser.add_argument("--size", type=int, default=60, help="questions a batch")
    args = parser.parse_args()
    (dump(args.bank, args.out, args.size) if args.step == "dump" else apply(args.bank, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
