"""
Failures by kind (2026-11-05): every failure of an Author bench run sorted
by the step that failed and what kind of failure it was, runs side by side.

WHY. With 20 builds a side, a pass rate can't show a change of 5 points
(about plus or minus 20). A change aims at one kind of failure (EVAL at
Maxima's runtime errors, a better choice of seeds at the grading and the
draws), and a kind counted over every round of every build moves far more
than the pass rate does: a yardstick agreed with Michele on 2026-11-05. The
kinds come from a reading of the 733 Maxima-side failures of 571 Small steps
builds on GLM-5.3 Flash (that day's keyword sort), with the misses it showed
fixed: a writer's tag error counted as grading because "prt_ans2" matched
"PRT", the text author's reading of the drawn values counted as a draw only
by the word "drawn", an unknown function as "other".

WHAT IT READS: each run folder's results.json (tools/author_bench.py). Only
each build's first attempt counts (`failures`): a run with simulated-user
rounds (--user-rounds) keeps those rounds' failures apart, so its counts
compare with a run without them.

    python tools/failure_kinds.py experiments/author_bench/<run> [<run> ...]
    python tools/failure_kinds.py --write experiments/author_bench/<run>    # also kinds.json in each folder
"""
import argparse
import json
import os
import re
import sys
from collections import Counter

# Order matters: the first pattern that matches names the kind. The specific ones come first: the text
# author's reading of the drawn values says "equals" and "zero" too, and a writer's tag error names prt_ans1.
KINDS = [
    # The variants designer's lines (2026-11-06), checked by code on many draws: before every other kind, as a
    # line's own text may say "equals", "zero" or "not defined".
    ("draw: a variants designer's line fails on some draws (code's check)", r"of THE VARIANTS|THE VARIANTS has lines|"
                                                                            r"compute the CHECKS lines"),
    ("draw: a degenerate or wrong draw, by the text author's reading", r"text author's reading, on the drawn values"),
    ("text: the wording, by the text author's reading", r"text author's reading"),
    ("solver: the blind student disagrees", r"student solved .*disagrees|solved \d+ variant|student's answer differs"),
    ("grading: a named mistake doesn't end on its own node", r"doesn't end on its own node"),
    ("grading: the right answer scored 0", r"got score (?:0|None) \(expected 1\)|Expected last node of \S+-1-T|"
                                           r"model answers? (?:don't|doesn't) get full marks"),
    ("mistake: equals the answer or another mistake", r"named mistake .*(?:equals|itself|simplifies to)|"
                                                      r"same as the model answer|collid|coincide|is equal to"),
    ("Maxima: syntax (not Maxima, prose, brackets)", r"Not Maxima yet|reads as prose|leaves `[\[(]` open|closes nothing|"
                                                     r"not valid Maxima|syntax error|missing \* characters|"
                                                     r"Error\(s\) in question-variables|doubled commas|unbalanced"),
    ("Maxima: a function unknown, forbidden or given wrong arguments", r"neither Maxima nor STACK has a function|"
                                                                       r"STACK forbids|forbidden function|"
                                                                       r"takes \d+ arguments?;|unknown function"),
    ("Maxima: a variable used but never defined", r"isn't defined|not defined|Still not defined|doesn't exist"),
    ("choice: no option marked right", r"did not indicate at least one correct answer"),
    ("Maxima: runtime error", r"Render failed|generated the following error|errors? at runtime|Maxima error|CAS error|"
                              r"invalid session"),
    ("text: answer boxes, tags and [[if]]", r"\[\[(?:input|validation|feedback):|answer box|\[\[\s*(?:if|elif)\b|"
                                            r"depends on the student's answer|tests `is\("),
    ("display: a sign twice, a delimiter, a value not printed", r"sign written twice|delimiter|never printed|"
                                                               r"bare negative factor|prints in the right form|"
                                                               r"Leftover unevaluated CASText|Maxima as typed|"
                                                               r"lost its backslash"),
    ("feedback: a route told nothing or a slot missing", r"told nothing|FEEDBACK <slot>"),
    ("draw: too few different variants", r"only \d+ differ|too few different questions"),
    ("draw: breaks a condition", r"every draw|division by zero|degenerate|draws? (?:that|where|with)"),
    # The reply's format before grading's words: a format error quotes the line it wants (`| score |`), names
    # a variable `tans`, or says an answer test is one STACK name (review of 2026-11-05: both counted as grading).
    ("reply unreadable (format)", r"line has the form|may only add|names one STACK answer test|"
                                  r"There is no \w+ section|could not be parsed|didn't read"),
    # TANS in capitals only, STACK's own field: `tans` in a list of names is a variable.
    ("grading: other (PRT, qtest, answer test)", r"\bPRT\b|qtest|answer test|\bgrades\b|\bNODE\b|(?-i:\bTANS\b)|"
                                                 r"full marks|\bscore"),
    ("engine unreachable or a crash", r"UNREACHABLE|Traceback|timed out|non-empty content|Error code: \d+|"
                                      r"credit balance|invalid_request_error|'type': 'error'|cut off|max_tokens|"
                                      r"idle timeout"),
]
OTHER = "other"
NAMES = [name for name, _ in KINDS] + [OTHER]


def kind_of(text: str) -> str:
    """The kind of one failure, from its text."""
    for name, pattern in KINDS:
        if re.search(pattern, text or "", re.I | re.S):
            return name
    return OTHER


def step_of(text: str) -> str:
    """
    The step a failure names: `[maxima grading ans3] ...` -> "maxima grading" (the answer box dropped,
    so the steps add up over a question's parts). Ours' failures name none: "-".
    """
    match = re.match(r"\s*\[([a-z][a-z ]*?)(?: ans\d+)?\]", text or "")
    return match.group(1) if match else "-"


def sort_run(results: list) -> dict:
    """One run's failures by kind and by step, and its failed builds by the kind of their last failure."""
    by_kind, by_step, last_kind, last_step = Counter(), Counter(), Counter(), Counter()
    failures = []
    for result in results:
        for failure in result.get("failures") or []:
            kind, step = kind_of(failure["text"]), step_of(failure["text"])
            by_kind[kind] += 1
            by_step[step] += 1
            failures.append({"case": result["case"], "run": result.get("run", 0), "round": failure.get("round"),
                             "step": step, "kind": kind, "text": failure["text"][:300]})
        if not result.get("succeeded") and result.get("failures"):
            # Where a failed build stopped: what its last round still failed on.
            last = result["failures"][-1]["text"]
            last_kind[kind_of(last)] += 1
            last_step[step_of(last)] += 1
    return {"builds": len(results), "passed": sum(bool(r.get("succeeded")) for r in results),
            "failures": sum(by_kind.values()), "by_kind": dict(by_kind), "by_step": dict(by_step),
            "failed_by_last_kind": dict(last_kind), "failed_by_last_step": dict(last_step),
            "each": failures}


def load_run(folder: str) -> tuple:
    """(the run's short name, its results) from a run folder."""
    with open(os.path.join(folder, "results.json"), encoding="utf-8") as f:
        doc = json.load(f)
    label = doc.get("label") or os.path.basename(os.path.normpath(folder))
    return re.sub(r"^small_steps-", "", label), doc.get("results", [])


def _cell(count: int, total: int) -> str:
    return f"{count} ({100 * count / total:.0f}%)" if count and total else ("0" if not count else str(count))


def _rows(title: str, runs: list, key: str, total_key: str, order: list) -> list:
    """One table: a row per kind (or step), a column per run, each count with its share of the run's total."""
    names = [n for n in order if any(summary[key].get(n) for _, summary in runs)]
    names += sorted({n for _, summary in runs for n in summary[key]} - set(names))
    lines = [f"| {title} | " + " | ".join(label for label, _ in runs) + " |", "|---" * (len(runs) + 1) + "|"]
    for name in names:
        lines.append(f"| {name} | " + " | ".join(_cell(summary[key].get(name, 0), summary[total_key])
                                                 for _, summary in runs) + " |")
    return lines


def table(runs: list) -> str:
    """The runs side by side: failures by kind, by step, and where the failed builds stopped."""
    for _, summary in runs:
        summary["failed"] = summary["builds"] - summary["passed"]
    head = ["| | " + " | ".join(label for label, _ in runs) + " |", "|---" * (len(runs) + 1) + "|",
            "| builds | " + " | ".join(str(s["builds"]) for _, s in runs) + " |",
            "| passed | " + " | ".join(_cell(s["passed"], s["builds"]) for _, s in runs) + " |",
            "| failures (every round) | " + " | ".join(str(s["failures"]) for _, s in runs) + " |"]
    steps = sorted({step for _, s in runs for step in s["by_step"]})
    parts = [head,
             _rows("Failures by kind", runs, "by_kind", "failures", NAMES),
             _rows("Failures by step", runs, "by_step", "failures", steps),
             _rows("Failed builds: the kind of the last failure", runs, "failed_by_last_kind", "failed", NAMES),
             _rows("Failed builds: the step of the last failure", runs, "failed_by_last_step", "failed", steps)]
    return "\n\n".join("\n".join(part) for part in parts) + "\n"


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="An Author bench run's failures, by kind and by step.")
    parser.add_argument("folders", nargs="+", help="run folders under experiments/author_bench/")
    parser.add_argument("--write", action="store_true", help="also write kinds.json next to each results.json")
    parser.add_argument("--other", action="store_true", help="print the failures no kind caught, to add one")
    args = parser.parse_args(argv)
    runs = []
    for folder in args.folders:
        if not os.path.isfile(os.path.join(folder, "results.json")):
            # A run stopped before its end writes none (V6, 2026-11-04): said, and the others still count.
            print(f"(no results.json in {folder}: skipped)", file=sys.stderr)
            continue
        label, results = load_run(folder)
        summary = sort_run(results)
        runs.append((label, summary))
        if args.write:
            with open(os.path.join(folder, "kinds.json"), "w", encoding="utf-8") as f:
                json.dump({"label": label, **summary}, f, ensure_ascii=False, indent=1)
    sys.stdout.reconfigure(encoding="utf-8")
    print(table(runs))
    if args.other:
        for label, summary in runs:
            for failure in summary["each"]:
                if failure["kind"] == OTHER:
                    print(f"[{label}] {failure['case']} round {failure['round']}: {failure['text'][:220]}")


if __name__ == "__main__":
    main()
