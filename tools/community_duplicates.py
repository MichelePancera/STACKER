"""
The community banks' duplicates (Michele, 2026-11-28: "We don't want the duplicates"): one copy of each question
kept, across all the banks given and against the open bank, the others removed.

    python tools/community_duplicates.py C:/banks/community/*                 # what it would remove: changes nothing
    python tools/community_duplicates.py --remove C:/banks/community/*        # removes them
    python tools/community_duplicates.py --open-bank C:/banks/STACKER-open-bank --remove C:/banks/community/*

Then each bank is built again (tools/build_community_bank.py), so its index and README follow.

WHAT A DUPLICATE IS. The same question text, the same question variables and the same grading (same_question()):
what each tree does (its value, feedback variables, and each node's test, answers, options, scores, penalties and
next nodes), not how it is written. So `1.0000000` and `1`, a node's description, a comment, CDATA or `<p>` around
feedback, the test cases, the deployed variants and the inputs' settings don't make two questions different;
measured on the eight banks (2026-11-28), those are what told most copies apart. Two questions with the same text
and variables whose grading differs are not removed: they are listed for their authors (one may be a fix of the
other).

WHICH COPY STAYS (rank()): the one in the index (its check passed), then the lower check level, then Stats Gold's
(the curated set), then the one with more fixes in its log, more test cases, more deployed variants, the shorter
path. A copy the open bank already holds (STACK's library) is the open bank's: the community copy goes. Measured
on the eight banks, every copy removed had the same fixes as the one kept (the fixes were applied to every copy).

WHAT IS WRITTEN. A removed copy's question, plan and log go, and its check record; the kept copy's log gets an
entry naming each copy removed and where it was; each bank's quality/duplicates.md lists both, and the pairs left
for the authors.
"""

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import sys
from collections import defaultdict

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from tools.check_open_bank import gitsync_questions  # noqa: E402

GOLD = "stats-gold"   # the curated statistics set: its copy stays
_QUESTION = re.compile(r'<question type="stack">.*?</question>', re.S)
_CDATA = re.compile(r"<!\[CDATA\[(.*?)\]\]>", re.S)
_ENTRY_HEADING = re.compile(r"^## Entry \d+ — ", re.M)


def _field(xml: str, tag: str) -> str:
    found = re.search(rf"<{tag}(?:\s[^>]*)?>(.*?)</{tag}>", xml, re.S)
    return found.group(1) if found else ""


def _bare(text: str) -> str:
    """Without CDATA, entities and any white space."""
    return re.sub(r"\s+", "", html.unescape(_CDATA.sub(r"\1", text)))


def _code(text: str) -> str:
    """Maxima as compared: comments and white space aside."""
    return _bare(re.sub(r"/\*.*?\*/", "", html.unescape(_CDATA.sub(r"\1", text)), flags=re.S))


def _number(text: str) -> str:
    try:
        return repr(float(_bare(text)))
    except ValueError:
        return _bare(text)


def grading(xml: str) -> str:
    """What the question's trees do, written one way whatever the formatting."""
    trees = []
    for prt in re.findall(r"<prt>.*?</prt>", xml, re.S):
        nodes = []
        for node in re.findall(r"<node>.*?</node>", prt, re.S):
            nodes.append("|".join(
                [_bare(_field(node, "name")), _bare(_field(node, "answertest"))]
                + [_code(_field(node, tag)) for tag in ("sans", "tans", "testoptions")]
                + [_number(_field(node, tag)) for tag in ("truescore", "falsescore", "truepenalty", "falsepenalty")]
                + [_bare(_field(node, tag)) for tag in ("truenextnode", "falsenextnode", "truescoremode", "falsescoremode")]))
        head = re.sub(r"<node>.*", "", prt, flags=re.S)
        trees.append("|".join([_bare(_field(head, "name")), _number(_field(head, "value")),
                               _code(_field(head, "feedbackvariables"))] + sorted(nodes)))
    return "#".join(sorted(trees))


def text_and_variables(xml: str) -> str:
    return _bare(_field(xml, "questiontext")) + "§" + _code(_field(xml, "questionvariables"))


def same_question(xml: str) -> str:
    """Two questions with the same of this are duplicates."""
    return hashlib.sha1((text_and_variables(xml) + "§" + grading(xml)).encode("utf-8")).hexdigest()


def _levels(bank_dir: str) -> dict:
    path, levels = os.path.join(bank_dir, "quality", "results.jsonl"), {}
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    record = json.loads(line)
                    levels[record["path"]] = record.get("level", -1)
    return levels


def _indexed(bank_dir: str) -> set:
    path = os.path.join(bank_dir, "index", "plan_library.json")
    if not os.path.isfile(path):
        return set()
    with open(path, encoding="utf-8") as f:
        return {entry["path"] for entry in json.load(f)}


def _log_path(bank_dir: str, relative: str) -> str:
    return os.path.join(bank_dir, "stacker", *relative.split("/"), f"{relative.rsplit('/', 1)[-1]}_logs.md")


def bank_questions(bank_dir: str) -> list:
    """Every STACK question of a community bank, with what rank() and the grouping need."""
    bank = os.path.basename(os.path.normpath(bank_dir))
    levels, indexed, found = _levels(bank_dir), _indexed(bank_dir), []
    for relative, xml_path, _plan in gitsync_questions(bank_dir):
        with open(xml_path, encoding="utf-8", errors="replace") as f:
            match = _QUESTION.search(f.read())
        if not match:
            continue
        xml = match.group(0)
        log = _log_path(bank_dir, relative)
        entries = len(_ENTRY_HEADING.findall(open(log, encoding="utf-8").read())) if os.path.isfile(log) else 0
        found.append({"bank": bank, "dir": bank_dir, "path": relative, "key": same_question(xml),
                      "text_vars": hashlib.sha1(text_and_variables(xml).encode("utf-8")).hexdigest(),
                      "whole": hashlib.sha1(_bare(re.sub(r"<name>.*?</name>|<idnumber>.*?</idnumber>", "", xml,
                                                         flags=re.S)).encode("utf-8")).hexdigest(),
                      "indexed": relative in indexed, "level": levels.get(relative, -1), "fixes": max(0, entries - 1),
                      "tests": xml.count("<qtest>"), "seeds": xml.count("<deployedseed>")})
    return found


def rank(question: dict) -> tuple:
    """Lower stays: see the module's WHICH COPY STAYS."""
    level = question["level"] if question["level"] >= 0 else 9
    return (not question["indexed"], level, question["bank"] != GOLD, -question["fixes"], -question["tests"],
            -question["seeds"], len(question["path"]), question["bank"], question["path"])


def open_bank_questions(open_dir: str) -> dict:
    """same_question() -> the open bank question's folder, for the open bank's own copies."""
    found, root = {}, os.path.join(open_dir, "questions")
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            if name.endswith(".xml"):
                with open(os.path.join(dirpath, name), encoding="utf-8", errors="replace") as f:
                    match = _QUESTION.search(f.read())
                if match:
                    found[same_question(match.group(0))] = os.path.relpath(dirpath, root).replace(os.sep, "/")
    return found


def plan(questions: list, open_copies: dict) -> tuple:
    """
    (removals, left for the authors). A removal: {"removed": question, "kept": question or None, "open": folder or
    "", "exact": the whole XML the same}. Left for the authors: groups with the same text and variables, grading
    different.
    """
    groups = defaultdict(list)
    for question in questions:
        groups[question["key"]].append(question)
    removals = []
    for key, group in groups.items():
        group.sort(key=rank)
        if key in open_copies:   # the open bank's own: every community copy goes
            removals += [{"removed": q, "kept": None, "open": open_copies[key], "exact": False} for q in group]
            continue
        kept = group[0]
        removals += [{"removed": q, "kept": kept, "open": "", "exact": q["whole"] == kept["whole"]} for q in group[1:]]
    alike = defaultdict(list)
    for question in questions:
        alike[question["text_vars"]].append(question)
    left = [group for group in alike.values() if len({q["key"] for q in group}) > 1]
    return removals, left


def _where(question: dict) -> str:
    return f"{question['bank']}: `{question['path']}`"


def _kept_entry(number: int, removed: list) -> str:
    lines = [f"\n## Entry {number} — its copies removed (STACKER issue #74)\n",
             "- **Changed:** nothing in this question. Its copies, the same text, variables and grading, were removed:"]
    lines += [f"  - {_where(r['removed'])}{' (the same file)' if r['exact'] else ' (its test cases, variants, inputs or feedback differed)'}"
              for r in removed]
    lines.append("- **Why:** one copy of each question in the banks STACKER reads (Michele, 2026-11-28). This one was "
                 "kept: in the index, its check level, then its fixes, tests and variants (tools/community_duplicates.py).")
    return "\n".join(lines) + "\n"


def remove(removals: list, left: list) -> None:
    """Removes the copies and writes each bank's quality/duplicates.md and the kept copies' log entries."""
    by_kept = defaultdict(list)
    for removal in removals:
        question = removal["removed"]
        bank_dir, relative = question["dir"], question["path"]
        os.remove(os.path.join(bank_dir, "top", *relative.split("/")) + ".xml")
        shutil.rmtree(os.path.dirname(_log_path(bank_dir, relative)), ignore_errors=True)
        if removal["kept"] is not None:
            by_kept[(removal["kept"]["dir"], removal["kept"]["path"])].append(removal)
    for (bank_dir, relative), removed in by_kept.items():
        log = _log_path(bank_dir, relative)
        if os.path.isfile(log):
            text = open(log, encoding="utf-8").read()
            with open(log, "a", encoding="utf-8", newline="\n") as f:
                f.write(_kept_entry(len(_ENTRY_HEADING.findall(text)) + 1, removed))
    gone = defaultdict(set)
    for removal in removals:
        gone[removal["removed"]["dir"]].add(removal["removed"]["path"])
    for bank_dir, paths in gone.items():
        results = os.path.join(bank_dir, "quality", "results.jsonl")
        if os.path.isfile(results):
            with open(results, encoding="utf-8") as f:
                kept_lines = [line for line in f if line.strip() and json.loads(line)["path"] not in paths]
            with open(results, "w", encoding="utf-8", newline="\n") as f:
                f.writelines(kept_lines)
    _remove_empty_categories({r["removed"]["dir"] for r in removals})
    write_reports(removals, left)


def _remove_empty_categories(bank_dirs: set) -> None:
    """A category left with only its marker (gitsync_category.xml) and no question or subcategory goes too."""
    for bank_dir in bank_dirs:
        top = os.path.join(bank_dir, "top")
        for dirpath, _dirs, _files in os.walk(top, topdown=False):   # the deepest first, so a parent left empty goes too
            if dirpath != top and set(os.listdir(dirpath)) <= {"gitsync_category.xml"}:
                shutil.rmtree(dirpath)
        plans = os.path.join(bank_dir, "stacker")   # and the plans' folders left empty beside them
        for dirpath, _dirs, _files in os.walk(plans, topdown=False):
            if dirpath != plans and not os.listdir(dirpath):
                os.rmdir(dirpath)


def write_reports(removals: list, left: list) -> None:
    banks = {r["removed"]["dir"] for r in removals} | {q["dir"] for group in left for q in group}
    for bank_dir in sorted(banks):
        mine = [r for r in removals if r["removed"]["dir"] == bank_dir]
        alike = [group for group in left if any(q["dir"] == bank_dir for q in group)]
        lines = [f"# Duplicates ({len(mine)} removed)", "",
                 "One copy of each question stays in the banks STACKER reads: the same text, variables and grading "
                 "(test cases, variants, inputs' settings and feedback aside) is a duplicate. Found and removed by "
                 "STACKER's tools/community_duplicates.py, 2026-11-28.", ""]
        if mine:
            lines += ["## Removed", ""]
            for r in sorted(mine, key=lambda r: r["removed"]["path"]):
                kept = f"the open bank's `{r['open']}`" if r["open"] else _where(r["kept"])
                lines.append(f"- `{r['removed']['path']}`: a copy of {kept}{' (the same file)' if r['exact'] else ''}")
            lines.append("")
        if alike:
            lines += ["## The same question text and variables, graded differently (kept, for their authors)", ""]
            for group in alike:
                lines.append("- " + "; ".join(_where(q) for q in sorted(group, key=lambda q: (q["bank"], q["path"]))))
            lines.append("")
        os.makedirs(os.path.join(bank_dir, "quality"), exist_ok=True)
        with open(os.path.join(bank_dir, "quality", "duplicates.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("banks", nargs="+", help="the community banks' repos, in gitsync's shape")
    parser.add_argument("--open-bank", default="", help="the open bank's clone: its copies stay there")
    parser.add_argument("--remove", action="store_true", help="remove them (without it, only what would go)")
    args = parser.parse_args()
    questions = [q for bank in args.banks for q in bank_questions(bank)]
    removals, left = plan(questions, open_bank_questions(args.open_bank) if args.open_bank else {})
    per_bank = defaultdict(int)
    for removal in removals:
        per_bank[removal["removed"]["bank"]] += 1
    print(f"{len(questions)} questions; {len(removals)} copies to remove "
          f"({sum(r['exact'] for r in removals)} the same file, {sum(bool(r['open']) for r in removals)} the open bank's); "
          f"{len(left)} groups graded differently, kept. Per bank: {dict(sorted(per_bank.items()))}")
    if args.remove:
        remove(removals, left)
        print("Removed. Build each bank again: tools/build_community_bank.py --bank <repo> --source <its source>.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
