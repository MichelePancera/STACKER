"""
A community bank's questions described as our pipeline describes an approved one, by a person's own Claude (a Claude
Code session on their subscription): GOAL, DESCRIPTION, STRUCTURE, RANDOMIZATION, ANSWER TESTS, FEEDBACK and
IMPLEMENTATION NOTES, written from the whole question, with a rough score of its quality and its faults (Michele,
2026-11-28: "Each question should have a real full description like the one we create with the pipeline. Then that
is the basis for the search"; "It can give a rough score, very rough score, of the quality of it ... A very simple
but also very efficient and working question can be perfectly fine").

    python tools/describe_by_hand.py dump  --bank C:/banks/community/calculus --out C:/tmp/calculus [--size 20]
        writes the describer's instructions (instructions.md) and the bank's indexed questions, in batches
        (batch_01.md, ...): each a block `=== <id>` then the question whole, the rows code read and the check's
        finding. --only <id,id,...> or --first <n> for a trial.
    (Claude answers each batch in a file beside it, reply_01.md: `=== <id>` then the description, then the QUALITY and
    PROBLEMS lines)
    python tools/describe_by_hand.py apply --bank C:/banks/community/calculus --out C:/tmp/calculus
        checks every reply (every section, in order; QUALITY a whole number 1 to 5 with a reason; PROBLEMS; every
        `name` in backticks one the question has), writes those that pass as the question's description
        (stacker/<path>/<leaf>_description.md), a log entry saying so (so the build keeps it: a log past its first
        entry is a description no longer code's), and quality/review.jsonl and review.md; writes retry.md for the
        rest, for one more round (answered in reply_retry.md).

Then build the bank again (tools/build_community_bank.py): a description written here is kept, and is the plan its
index carries. Nothing here calls a model.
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

SECTIONS = ("GOAL", "DESCRIPTION", "STRUCTURE", "RANDOMIZATION", "ANSWER TESTS", "FEEDBACK", "IMPLEMENTATION NOTES",
            "KEYWORDS")   # KEYWORDS since 2026-11-29: the plan words are part of the plan
QUESTION_LIMIT = 20000          # the question whole, long sections shortened first (agents/plan_library.py's fit)
_BLOCK = re.compile(r"^=== (\S+)[ \t]*$", re.M)
_SECTION = re.compile(r"^(" + "|".join(re.escape(s) for s in SECTIONS) + r"):", re.M)
_QUALITY = re.compile(r"^QUALITY \| *([0-9]+) *\| *(.+)$", re.M)
_PROBLEMS = re.compile(r"^PROBLEMS \| *(.+)$", re.M)
_NAME = re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`")
REVIEW_RELATIVE = os.path.join("quality", "review.jsonl")
ENTRY_TITLE = "description written from the question"

# DRAFT (Michele and Claude, 2026-11-28; to go over together before it becomes an agent of the app). Its description
# lines follow the Planner's final_description and its reconstruction of an old question (agents/planner.py).
INSTRUCTIONS = """You describe questions of a STACK question bank (auto-graded mathematics questions) as STACKER's Planner describes a question when a teacher approves it: for a teacher who is choosing a question or editing it months later, with no memory of how it was made. A search reads these descriptions to find a question for a teacher's request, and a teacher reads them to decide.

Write, for each question, these sections in this order, each starting on its own line with its name and a colon:
GOAL: one sentence: what the student practises or shows.
DESCRIPTION: what a student sees and does: the task in words with its mathematics (for example "solve 3^(2x-1) = 81 for x"), what is given, how many parts, what kind of answer each box takes.
STRUCTURE: the parts and how they depend on each other (a later part marked from an earlier answer, parts shown together or one after another).
RANDOMIZATION: what is drawn at random, from where, and any condition on the draw; "None: the values are fixed." when nothing is.
ANSWER TESTS: for each part, the right answer and what counts as right (any equivalent form, an exact form, decimal places, a tolerance, a set in any order).
FEEDBACK: the mistakes it recognises and the marks each gets, the hints shown, and the worked solution if there is one.
IMPLEMENTATION NOTES: only what a reader of the question's code would not see at once: the reason for a non-obvious choice, a fragile spot, a fault. "Nothing notable beyond the above." when there is nothing.
KEYWORDS: the usual English names of its topic and its course or level, comma separated: the words a teacher would search with.

- State plainly what the question shows; say "appears to" for what you infer; if you can't tell why something is there, say so. Never invent.
- Write in English, in your own words. You may quote the question's mathematics and short phrases; don't copy its paragraphs.
- Name a variable or a tree in backticks only as the question names it (`ta1`, `prt2`).
- A tree's last node scoring 0 with nothing to test (`1 = 1`) is the end of the marking, not a mistake.
- The question below is the whole of its fields, defaults included; long sections may be shortened, marked "[... N characters left out ...]".

Then two lines:
QUALITY | <1 to 5> | <a short reason>
PROBLEMS | <each real fault, separated by ";", or "none">
QUALITY is a rough score for a teacher deciding whether to use it as it is: 5, it works and teaches its point well; 4, good, a small flaw; 3, usable after a fix; 2, needs real work; 1, broken or misleading. A simple, efficient question that works is a 5: being short or easy is not a flaw.
PROBLEMS are faults of the question only: a wrong answer key, a mistake that can never be matched, a name used but never defined, a correct answer marked wrong, random values that break it. Not matters of taste.

HOW TO ANSWER (this run only). Each question is a block that starts `=== <id>`. Answer in the reply file with the same blocks, in any order: the line `=== <id>`, then the eight sections, then the QUALITY and PROBLEMS lines. Nothing else: no commentary, no code fences.
"""


def questions(bank_dir: str) -> dict:
    """id -> (the index's entry as a dict, the question's fields view, its XML file, its description file)."""
    from agents.examples_catalog import _fields_view
    from agents.question_fields_bridge import render_fields_view
    from agents.question_model import parse_question_xml
    from tools.check_open_bank import gitsync_questions
    with open(os.path.join(bank_dir, "index", "plan_library.json"), encoding="utf-8") as f:
        index = {e["path"]: e for e in json.load(f)}
    found = {}
    for relative, xml_path, plan_path in gitsync_questions(bank_dir):
        entry = index.get(relative)
        if entry is None:   # left out of the index by its check: not described until it is fixed
            continue
        with open(xml_path, encoding="utf-8", errors="replace") as f:
            model = parse_question_xml(f.read())
        try:
            fields = _fields_view(model, render_fields_view)
        except Exception:   # the fields view refuses a few questions: those are left out of the run
            fields = ""
        found[entry["id"]] = (entry, fields, xml_path, plan_path)
    return found


def _checks(bank_dir: str) -> dict:
    from tools.build_community_bank import _results
    return _results(bank_dir)


def message(entry: dict, fields: str, record) -> str:
    from agents.plan_library import fit_question
    from tools.check_open_bank import first_finding
    finding = first_finding(record).strip() if record and record.get("level", 0) > 0 else ""
    return (f"THE QUESTION ({entry['title']}; {entry['topic']}):\n{fit_question(fields, QUESTION_LIMIT)}\n\n"
            f"THE ROWS CODE READ FROM IT (to check yourself against, not to copy):\n{entry['rows']}\n\n"
            f"STACKER'S CHECK: {finding or 'it passed'}")


def blocks(text: str) -> dict:
    """`=== <id>` blocks: id -> the text under it."""
    found, marks = {}, list(_BLOCK.finditer(text))
    for mark, after in zip(marks, marks[1:] + [None]):
        found[mark.group(1)] = text[mark.end():after.start() if after else len(text)].strip()
    return found


def dump(bank_dir: str, out: str, size: int, only: str = "", first: int = 0) -> None:
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "instructions.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(INSTRUCTIONS)
    found, records = questions(bank_dir), _checks(bank_dir)
    wanted = sorted(key for key, (_e, fields, _x, _p) in found.items() if fields.strip())
    if only:
        wanted = [key for key in wanted if key in {k.strip() for k in only.split(",")}]
    if first:
        wanted = wanted[:first]
    for number, start in enumerate(range(0, len(wanted), size), 1):
        with open(os.path.join(out, f"batch_{number:02d}.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n\n".join(f"=== {key}\n{message(found[key][0], found[key][1], records.get(found[key][0]['path']))}"
                                for key in wanted[start:start + size]) + "\n")
    print(f"{len(wanted)} questions, in {-(-len(wanted) // size)} batches of up to {size}, in {out}.")


class ReplyProblem(ValueError):
    pass


def read_reply(reply: str, fields: str) -> tuple:
    """(the description, the score, its reason, the problems), or ReplyProblem saying what to fix."""
    marks = list(_SECTION.finditer(reply))
    names = [m.group(1) for m in marks]
    if names != list(SECTIONS):
        missing = [s for s in SECTIONS if s not in names]
        raise ReplyProblem(f"the sections must be {', '.join(SECTIONS)}, each once and in that order"
                           + (f"; missing: {', '.join(missing)}" if missing else f"; found: {', '.join(names)}"))
    quality, problems = _QUALITY.search(reply), _PROBLEMS.search(reply)
    if not quality or not 1 <= int(quality.group(1)) <= 5:
        raise ReplyProblem("the line `QUALITY | <1 to 5> | <a short reason>` is missing or its score isn't 1 to 5")
    if not problems:
        raise ReplyProblem("the line `PROBLEMS | <faults, or none>` is missing")
    description = reply[marks[0].start():min(quality.start(), problems.start())].strip()
    unknown = sorted({n for n in _NAME.findall(description) if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", fields)})
    if unknown:
        raise ReplyProblem(f"these names in backticks aren't in the question: {', '.join(unknown)}; "
                           "name only what the question names, or drop the backticks")
    found = problems.group(1).strip()
    faults = [] if found.lower().rstrip(".") == "none" else [p.strip() for p in found.split(";") if p.strip()]
    return description, int(quality.group(1)), quality.group(2).strip(), faults


def _log_entry(log: str, score: int, by: str) -> str:
    number = len(re.findall(r"^## Entry \d+", log, re.M)) + 1
    return (f"\n## Entry {number} — {ENTRY_TITLE}\n\n"
            f"- **Changed:** the description written from the whole question by {by} (tools/describe_by_hand.py): "
            f"what a student sees and does, its marking and its notes; a rough quality of {score} of 5 "
            f"(quality/review.jsonl).\n"
            f"- **Why:** each question should have a full description like the one the pipeline writes, the basis "
            f"for the search (Michele, 2026-11-28).\n")


def apply(bank_dir: str, out: str, by: str = "Claude Opus") -> None:
    found = questions(bank_dir)
    replies = {}
    for name in sorted(os.listdir(out)):
        if name.startswith("reply_") and name.endswith(".md"):
            with open(os.path.join(out, name), encoding="utf-8") as f:
                replies.update(blocks(f.read()))   # a later file (reply_retry.md) wins
    review_path = os.path.join(bank_dir, REVIEW_RELATIVE)
    reviews = {}
    if os.path.isfile(review_path):
        with open(review_path, encoding="utf-8") as f:
            reviews = {r["path"]: r for r in (json.loads(line) for line in f if line.strip())}
    records = _checks(bank_dir)
    written, problems = 0, {}
    today = datetime.date.today().isoformat()
    for key, reply in replies.items():
        if key not in found:
            continue
        entry, fields, _xml_path, plan_path = found[key]
        if reviews.get(entry["path"], {}).get("reply") == reply:
            continue   # already applied
        try:
            description, score, reason, faults = read_reply(reply, fields)
        except ReplyProblem as problem:
            problems[key] = (str(problem), reply)
            continue
        os.makedirs(os.path.dirname(plan_path), exist_ok=True)
        with open(plan_path, "w", encoding="utf-8", newline="\n") as f:
            f.write(f"{description}\n\n<!-- written from the question by {by}, {today}; edit it and the build keeps your text -->\n")
        leaf = entry["path"].rsplit("/", 1)[-1]
        log_path = os.path.join(os.path.dirname(plan_path), f"{leaf}_logs.md")
        log = open(log_path, encoding="utf-8").read() if os.path.isfile(log_path) else ""
        if ENTRY_TITLE not in log:
            with open(log_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(_log_entry(log, score, by))
        reviews[entry["path"]] = {"path": entry["path"], "score": score, "reason": reason, "problems": faults,
                                  "by": by, "date": today, "reply": reply}
        written += 1
    os.makedirs(os.path.dirname(review_path), exist_ok=True)
    with open(review_path, "w", encoding="utf-8", newline="\n") as f:
        for path in sorted(reviews):
            f.write(json.dumps(reviews[path], ensure_ascii=False) + "\n")
    write_review_md(bank_dir, reviews)
    with open(os.path.join(out, "retry.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n\n".join(f"=== {key}\n{message(found[key][0], found[key][1], records.get(found[key][0]['path']))}\n\n"
                            f"YOUR LAST REPLY DIDN'T READ: {why}\nReply again, in the format asked. It was:\n{reply[:4000]}"
                            for key, (why, reply) in sorted(problems.items())) + "\n")
    described = sum(1 for key, (e, *_r) in found.items() if e["path"] in reviews)
    print(f"{written} written; {len(problems)} refused (retry.md); {described} of {len(found)} described.")


def write_review_md(bank_dir: str, reviews: dict) -> None:
    """quality/review.md: how many at each score, and every question with a fault the describer named."""
    counts = {n: sum(1 for r in reviews.values() if r["score"] == n) for n in range(5, 0, -1)}
    lines = ["# The describer's review (rough)", "",
             "Each question's quality as the model that described it judged it, 1 to 5 (5: works and teaches its point "
             "well; a simple question that works is a 5), and the faults it named. Not checked by code or a person: "
             "read a fault in the question before fixing it.", "",
             " · ".join(f"{n}: {counts[n]}" for n in counts), ""]
    flagged = sorted((r for r in reviews.values() if r["problems"]), key=lambda r: (r["score"], r["path"]))
    lines += [f"## Faults named ({len(flagged)})", ""]
    lines += [f"- `{r['path']}` ({r['score']}/5): " + "; ".join(r["problems"]) for r in flagged]
    with open(os.path.join(bank_dir, "quality", "review.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=("dump", "apply"))
    parser.add_argument("--bank", required=True, help="the community bank's repo")
    parser.add_argument("--out", required=True, help="the folder for the batches and the replies")
    parser.add_argument("--size", type=int, default=20, help="questions a batch")
    parser.add_argument("--only", default="", help="dump: only these ids, comma separated")
    parser.add_argument("--first", type=int, default=0, help="dump: only the first n")
    parser.add_argument("--by", default="Claude Opus", help="apply: the model that wrote the replies")
    args = parser.parse_args()
    if args.step == "dump":
        dump(args.bank, args.out, args.size, args.only, args.first)
    else:
        apply(args.bank, args.out, args.by)
    return 0


if __name__ == "__main__":
    sys.exit(main())
