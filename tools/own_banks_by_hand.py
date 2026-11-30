"""
A full description for the person's OWN banks' questions, its search words (KEYWORDS) part of it, written by their
own Claude (a Claude Code session on their subscription), as the community banks' were (tools/describe_by_hand.py).
Michele, 2026-11-29, on "576 questions have no plan words, and only 84 have a plan": "fix this"; and, the same day,
"the plan words ... should be part of the plan": no words of their own any more (tools/words_into_plans.py moved
those written that morning).

    python tools/own_banks_by_hand.py dump  --out C:/tmp/own [--size 15]
        writes instructions.md and the questions that still lack a description or, with a plan agreed in their log,
        their KEYWORDS, in batches (batch_01.md, ...): each question a block `=== Q0001` (keys.json says which
        question each key is: the ids have spaces)
    (Claude answers each batch in reply_01.md: `=== Q0001`, then `--- description` and the description with its
    KEYWORDS, QUALITY and PROBLEMS lines; or, where the block asks only for them, `--- keywords` and one line)
    python tools/own_banks_by_hand.py dump  --out C:/tmp/own-redo --redo-not-stack
        the same, after marking the questions that aren't STACK's to be written again (until 2026-11-29 they were
        shown through the STACK fields view, which hid their options and their key)
    python tools/own_banks_by_hand.py apply --out C:/tmp/own [--by "Claude Opus"]
        checks every reply (describe_by_hand's read_reply()), keeps what passes in reference/plans/private_written.json,
        writes retry.md for the rest, and builds the private index again, so the search reads them at once

Nothing goes into the banks themselves: no file, no commit. The descriptions stay on this computer, beside the private
index, as private as it is. A question with a plan its teacher agreed keeps that plan (only its KEYWORDS are written);
a description is used for the question it was written from, and dropped when the question changes. Nothing here calls
a model.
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

from agents.plan_library import (fit_question, private_banks, private_entries, private_library, question_hash,  # noqa: E402
                                 read_private_written, save_private_written)
from agents.plan_search import plan_keywords  # noqa: E402
from tools.describe_by_hand import INSTRUCTIONS as DESCRIBE_INSTRUCTIONS, QUESTION_LIMIT, ReplyProblem, read_reply  # noqa: E402

_BLOCK = re.compile(r"^=== (Q\d+)[ 	]*$", re.M)
_PART = re.compile(r"^--- (keywords|description)[ 	]*$", re.M)

INSTRUCTIONS = """This run describes questions of a teacher's own STACK bank, with the app's own instructions:

{describe}

# HOW TO ANSWER (this run only)

Each question below is a block that starts `=== Q0001`. Answer in the reply file with the same blocks, in any order:
the line `=== Q0001`, then, when the block says DESCRIBE: yes, the line `--- description`, the eight sections, and the
QUALITY and PROBLEMS lines; when it says KEYWORDS ONLY (its teacher agreed a plan, shown), the line `--- keywords`
and one line: the usual English names of its topic and its course or level, comma separated. Write in English,
whatever language the question is in. Nothing else: no commentary, no code fences.
"""


def own_questions() -> list:
    """The own banks' questions as the private index reads them (with any words or description kept), and each one's
    fields view with its defaults, for the describer."""
    from agents.examples_catalog import _fields_view
    from agents.question_fields_bridge import render_fields_view
    from agents.question_model import parse_question_xml
    banks = {b.name: b.path for b in private_banks()}
    entries, _unreadable = private_entries(list(private_banks()))
    found = []
    for entry in sorted(entries, key=lambda e: e.id):
        name, relative = entry.source.split("/", 1)
        folder = relative.rsplit("/", 1)[-1]
        xml_path = os.path.join(banks[name], "questions", *relative.split("/"), f"{folder}.xml")
        with open(xml_path, encoding="utf-8", errors="replace") as f:
            xml = f.read()
        if not is_stack(xml):
            # A Moodle multiple choice, true/false, cloze...: the STACK fields view hides its options and its
            # key, and the describer then calls it broken (2026-11-29, 146 of them). Shown as its XML.
            found.append((entry, xml.strip()))
            continue
        try:
            fields = _fields_view(parse_question_xml(xml if "<quiz" in xml else f"<quiz>{xml}</quiz>"), render_fields_view)
        except Exception:   # the fields view refuses a few questions: those are left out of the run
            fields = ""
        found.append((entry, fields))
    return found


def is_stack(xml: str) -> bool:
    """Whether a question file holds a STACK question (a file with no type said is taken as one)."""
    kind = re.search(r'<question\s+type="([^"]+)"', xml)
    return kind is None or kind.group(1) == "stack"


def wants(entry, written: dict) -> tuple:
    """(KEYWORDS wanted, description wanted) for one question: a description carries its own KEYWORDS."""
    kept = written.get(entry.id) or {}
    if kept.get("redo"):   # written from a view that hid part of it: again
        return False, True
    if not entry.plan.strip() and kept.get("question_hash") != question_hash(entry):
        return False, True
    return not plan_keywords(entry.plan), False


def message(entry, fields: str, describe: bool) -> str:
    """The question shown once, whole, with its defaults; its agreed plan when it has one; what to write."""
    blocks = [f"THE QUESTION ({entry.title}; {entry.topic or entry.source}):\n{fit_question(fields, QUESTION_LIMIT)}",
              "STACKER'S CHECK: not run on this bank"]
    if not describe and entry.plan.strip():
        blocks.append(f"THE PLAN ITS TEACHER AGREED:\n{entry.plan.strip()[:6000]}")
    blocks.append("DESCRIBE: yes" if describe else "KEYWORDS ONLY (its teacher agreed a plan)")
    return "\n\n".join(blocks)


def read_keywords(text: str) -> str:
    """A `--- keywords` part: one line of comma-separated words, "KEYWORDS:" allowed in front."""
    line = re.sub(r"^KEYWORDS:\s*", "", (text or "").strip())
    if not line or "\n" in line or "|" in line:
        raise ReplyProblem("the keywords are one line of words separated by commas, nothing else")
    return line


def mark_not_stack_for_redo() -> int:
    """Mark every question that isn't STACK's to be written again (its words and description were written from
    the STACK fields view, which hid its options and key). Answers how many."""
    written = read_private_written()
    marked = 0
    for entry, fields in own_questions():
        if fields.lstrip().startswith("<") and entry.id in written:
            written[entry.id]["redo"] = True
            marked += 1
    save_private_written(written)
    return marked


def dump(out: str, size: int) -> None:
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(INSTRUCTIONS.format(describe=DESCRIBE_INSTRUCTIONS.strip()))
    written = read_private_written()
    wanted = []
    for entry, fields in own_questions():
        need_keywords, describe = wants(entry, written)
        if fields.strip() and (need_keywords or describe):
            wanted.append((entry, fields, describe))
    keys = {f"Q{n:04d}": entry.id for n, (entry, _f, _d) in enumerate(wanted, 1)}
    with open(os.path.join(out, "keys.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(keys, f, ensure_ascii=False, indent=1)
    for number, start in enumerate(range(0, len(wanted), size), 1):
        with open(os.path.join(out, f"batch_{number:02d}.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(f"=== Q{start + i + 1:04d}\n{message(entry, fields, describe)}"
                                for i, (entry, fields, describe) in enumerate(wanted[start:start + size])) + "\n")
    print(f"{len(wanted)} questions ({sum(d for *_r, d in wanted)} to describe), in {-(-len(wanted) // size)} "
          f"batches of up to {size}, in {out}.")


def blocks(text: str) -> dict:
    found, marks = {}, list(_BLOCK.finditer(text))
    for mark, after in zip(marks, marks[1:] + [None]):
        found[mark.group(1)] = text[mark.end():after.start() if after else len(text)].strip()
    return found


def parts(reply: str) -> dict:
    """A reply's `--- keywords` and `--- description` parts."""
    marks = list(_PART.finditer(reply))
    return {m.group(1): reply[m.end():after.start() if after else len(reply)].strip()
            for m, after in zip(marks, marks[1:] + [None])}


def apply(out: str, by: str = "Claude Opus") -> None:
    with open(os.path.join(out, "keys.json"), encoding="utf-8") as f:
        keys = json.load(f)
    replies = {}
    for name in sorted(os.listdir(out)):
        if name.startswith("reply_") and name.endswith(".md"):
            with open(os.path.join(out, name), encoding="utf-8") as f:
                replies.update(blocks(f.read()))   # a later file (reply_retry.md) wins
    questions = {entry.id: (entry, fields) for entry, fields in own_questions()}
    written = read_private_written()
    today = datetime.date.today().isoformat()
    keywords_done = described = 0
    problems = {}
    for key, reply in sorted(replies.items()):
        qid = keys.get(key)
        if qid not in questions:
            continue
        entry, fields = questions[qid]
        need_keywords, describe = wants(entry, written)
        got, why = parts(reply), []
        kept = dict(written.get(qid) or {})
        if need_keywords:
            try:
                kept["keywords"] = read_keywords(got.get("keywords", ""))
                keywords_done += 1
            except ReplyProblem as problem:
                why.append(f"the keywords: {problem}")
        if describe:
            try:
                description, score, reason, faults = read_reply(got.get("description", ""), fields)
                kept.update(description=description, question_hash=question_hash(entry), score=score, reason=reason,
                            problems=faults)
                kept.pop("rows", None)
                described += 1
            except ReplyProblem as problem:
                why.append(f"the description: {problem}")
        if kept.get("redo") and not why:
            del kept["redo"]
        if kept != (written.get(qid) or {}):
            kept.update(title=entry.title, by=by, date=today)
            written[qid] = kept
        if why:
            problems[key] = ("; ".join(why), reply)
    save_private_written(written)
    with open(os.path.join(out, "retry.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join(
            f"=== {key}\n{message(questions[keys[key]][0], questions[keys[key]][1], wants(questions[keys[key]][0], written)[1])}"
            f"\n\nYOUR LAST REPLY DIDN'T READ: {why}\nReply again, in the format asked (only what is still wanted: "
            f"the keywords if they were refused, the description if it was). It was:\n{reply[:4000]}"
            for key, (why, reply) in sorted(problems.items())) + "\n")
    rebuilt = private_library(rebuild=True)
    with_keywords = sum(1 for e in rebuilt.values() if plan_keywords(e.plan))
    with_plan = sum(1 for e in rebuilt.values() if e.plan.strip())
    print(f"{keywords_done} keywords and {described} descriptions written; {len(problems)} refused (retry.md). "
          f"The private index now: {len(rebuilt)} questions, {with_plan} with a plan or description, "
          f"{with_keywords} with KEYWORDS.")


def dump_scores(out: str, size: int) -> None:
    """The own questions with no score yet (a plan agreed in their log, so never described), for a score alone, in
    tools/score_by_hand.py's format and instructions (Michele, 2026-11-30)."""
    from tools.score_by_hand import INSTRUCTIONS as SCORE_INSTRUCTIONS
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(SCORE_INSTRUCTIONS)
    written = read_private_written()
    wanted = [(entry, fields) for entry, fields in own_questions()
              if fields.strip() and not (written.get(entry.id) or {}).get("score")]
    keys = {f"S{n:04d}": entry.id for n, (entry, _f) in enumerate(wanted, 1)}
    with open(os.path.join(out, "keys.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(keys, f, ensure_ascii=False, indent=1)
    for number, start in enumerate(range(0, len(wanted), size), 1):
        with open(os.path.join(out, f"batch_{number:02d}.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(f"=== S{start + i + 1:04d}\nTHE QUESTION ({entry.title}):\n{fit_question(fields, QUESTION_LIMIT)}"
                                for i, (entry, fields) in enumerate(wanted[start:start + size])) + "\n")
    print(f"{len(wanted)} own questions to score, in {-(-len(wanted) // size)} batches of up to {size}, in {out}.")


def apply_scores(out: str, by: str) -> None:
    """The scores of dump_scores()'s batches, kept beside the descriptions (score, reason, problems)."""
    from tools.score_by_hand import read_score
    with open(os.path.join(out, "keys.json"), encoding="utf-8") as f:
        keys = json.load(f)
    written = read_private_written()
    marks_re = re.compile(r"^=== (S\d+)[ \t]*$", re.M)
    done, refused = 0, []
    for name in sorted(os.listdir(out)):
        if not (name.startswith("reply_") and name.endswith(".md")):
            continue
        with open(os.path.join(out, name), encoding="utf-8") as f:
            text = f.read()
        marks = list(marks_re.finditer(text))
        for mark, after in zip(marks, marks[1:] + [None]):
            qid = keys.get(mark.group(1))
            if qid is None:
                continue
            try:
                score, reason, faults = read_score(text[mark.end():after.start() if after else len(text)])
            except ValueError as why:
                refused.append(f"{mark.group(1)}: {why}")
                continue
            kept = dict(written.get(qid) or {})
            kept.update(score=score, reason=reason, problems=faults, score_by=by,
                        score_date=datetime.date.today().isoformat())
            written[qid] = kept
            done += 1
    save_private_written(written)
    private_library(rebuild=True)
    print(f"{done} scored; {len(refused)} refused" + (":\n" + "\n".join(refused) if refused else "."))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=("dump", "apply", "dump-scores", "apply-scores"))
    parser.add_argument("--out", required=True, help="the folder for the batches and the replies")
    parser.add_argument("--size", type=int, default=15, help="questions a batch")
    parser.add_argument("--by", default="Claude Opus", help="apply: the model that wrote the replies")
    parser.add_argument("--redo-not-stack", action="store_true",
                        help="dump: first mark the questions that aren't STACK's (shown as their XML) to be written again")
    args = parser.parse_args()
    if args.step == "dump" and args.redo_not_stack:
        print(f"{mark_not_stack_for_redo()} questions that aren't STACK's marked to be written again.")
    {"dump": lambda: dump(args.out, args.size), "apply": lambda: apply(args.out, args.by),
     "dump-scores": lambda: dump_scores(args.out, args.size),
     "apply-scores": lambda: apply_scores(args.out, args.by)}[args.step]()
    return 0


if __name__ == "__main__":
    sys.exit(main())
