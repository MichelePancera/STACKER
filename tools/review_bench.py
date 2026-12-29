"""
The review bench: the Planner's review turn, alone, on drafts whose defects
we already know (2026-10-20, evening; PROJECT_LOG.md of that day).

WHY. To know whether a change makes the Planner a better reviewer (its
instructions, a tool, the facts the summary shows, the model or the effort),
a live test is the wrong measure: every run is a new question with new
mistakes, so two runs can't be compared, and each costs ~$5 with someone
playing the user. Here the drafts stay the same, so the count of defects
found before and after a change is a fair comparison. One call per case and
model: ~$2-4 for the 10 cases on 3 models.

WHAT A CASE IS (tools/review_bench/cases.json): a draft as it went to review
in a real sitting, named by its bank commit (the "Build round N" commit, so
the XML and the session's metadata, plan included, are those of that
moment), the deviations its Author reported (taken from that run's log, as
they are not in the metadata), and what a good review flags (`must_find`),
or `clean` when there is nothing real to flag.

WHAT RUNS: exactly the first turn of a review (agents/planning_session.py's
run_review_conversation and agents/planner.py's plan_turn): the Planner's
system prompt, the session history as its tail, the review message with the
summary the current code builds, and PLANNER_TOOLS. Two differences, both
kept on purpose: the issue's text is not added (it repeats the request the
plan already holds, and fetching it would call GitHub on every case), and
only the read-only tools work (reading a reference page, try_answer and
show_question on the local engine, recording the decision): saving a rule, reporting a problem or editing instructions are
refused, so a bench run changes nothing anywhere.

THE VERDICTS are a person's (or Claude's) reading of the replies, written
next to them in the .md this writes: "did it find this?" can be said in too
many ways to check by string.

    python tools/review_bench.py --label baseline
    python tools/review_bench.py --label trial --cases C3
    python tools/review_bench.py --label no-facts --without-new-facts   # the summary before 2026-10-20 (evening)
    python tools/review_bench.py --label students --students            # the two students try each draft first

WITH THE STUDENTS (2026-10-22, session 3): `--students` runs the breaker and
the typical student once per case, on the draft, before the reviews (their
findings are saved next to the report and reused by every model and
repeat, so the reviews compare on the same findings). `--students-from` reuses
a saved file instead, at no cost. The report lists each case's findings too,
so the students can be graded on the known defects on their own.

Billed: each case costs one real call per model (more if it reads pages).
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.agent_settings import RECOMMENDED  # noqa: E402
from tools import only_haiku  # noqa: E402
from agents.answer_probes import answer_probes  # noqa: E402
from agents.stack_api_client import StackApiClient  # noqa: E402
from agents.author import _tool_executor  # noqa: E402
from agents.backend_router import build_backend  # noqa: E402
from agents.planner import (  # noqa: E402
    PLANNER_TOOLS, READ_REFERENCE_FILE_TOOL, REVIEW_RESULT_INSTRUCTIONS_TEMPLATE, _SIGNAL_TOOL_NAMES,
    build_planner_system_prompt, build_review_signal_executor,
)
from agents.pricing import response_cost_usd  # noqa: E402
from agents.question_banks import resolve_bank  # noqa: E402
from agents.planning_session import PLAN_LOCKED_LABEL  # noqa: E402
from agents.question_metadata import entries_since, latest_entry_body  # noqa: E402
from agents.reference_cache import ReferenceCache  # noqa: E402
from agents.retrieved_authoring import BuildResult, summarize_build_result  # noqa: E402
from agents.review_checks import REVIEW_CHECK_TOOL_NAMES  # noqa: E402
from agents.session import new_session, use_session  # noqa: E402
from agents.students import STUDENTS, StudentFinding, as_records, findings_text, run_students  # noqa: E402

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_PATH = os.path.join(PROJECT_ROOT, "tools", "review_bench", "cases.json")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "experiments", "review_bench")
DEFAULT_MODELS = [only_haiku.HAIKU]
# The tools that only read: everything else is refused (see the module docstring).
_READ_ONLY_TOOLS = {READ_REFERENCE_FILE_TOOL["name"]}


def _git_show(bank_root: str, commit: str, path: str) -> str:
    """A file's text at a commit of the bank clone (read-only)."""
    result = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=bank_root, capture_output=True,
                            text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    if result.returncode != 0:
        raise RuntimeError(f"git show {commit}:{path} failed: {result.stderr.strip()}")
    return result.stdout


def _without_new_facts(summary: str) -> str:
    """The summary as it was before 2026-10-20 (evening): no tests line, no student's-view section."""
    summary = re.sub(r"^  \S+ tests: .*\n", "", summary, flags=re.M)
    summary = re.sub(r"\nWhat the student sees before answering.*?(?=\nDraft XML:)", "", summary, flags=re.S)
    return summary.replace("check each node's test against the plan, and each score against",
                           "check each against")


def _without_read_back(summary: str) -> str:
    """The summary as it was before 2026-11-05 (late night): no read-back of the draft as a plan, no tests compared."""
    summary = re.sub(r"^  (Named by the plan, used by no node|Used by a node, not named by the plan): .*\n", "",
                     summary, flags=re.M)
    # The block runs to the blank line before the summary's next one.
    return re.sub(r"\n\nThe draft read back as a plan, by code.*?(?=\n\n|\Z)", "", summary, flags=re.S)


def case_xml(case: dict, bank_root: str) -> str:
    name = case["path"].rsplit("/", 1)[-1]
    return _git_show(bank_root, case["commit"], f"questions/{case['path']}/{name}.xml")


def students_on_case(case: dict, bank_root: str) -> dict:
    """The students' findings on one case's draft (billed), and what they cost."""
    with use_session(new_session(write_log_file=False)):
        backends = {name: build_backend(agent_name=name) for name in STUDENTS}
        # Three values since the silent students' lines (agents/students.py); this read two and crashed.
        findings, responses, _silent = run_students(case_xml(case, bank_root), StackApiClient(), backends)
    return {"findings": as_records(findings), "cost_usd": round(sum(response_cost_usd(r) for r in responses), 6)}


def _finding(record: dict) -> StudentFinding:
    fields = set(StudentFinding.__dataclass_fields__)
    return StudentFinding(**{k: v for k, v in record.items() if k in fields})


def build_review_turn(case: dict, bank_root: str, without_new_facts: bool = False, findings: list = (),
                      without_read_back: bool = False) -> tuple:
    """(system prompt tail, review message, draft XML) for one case, as the pipeline would send them."""
    name = case["path"].rsplit("/", 1)[-1]
    folder = f"questions/{case['path']}"
    xml = _git_show(bank_root, case["commit"], f"{folder}/{name}.xml")
    metadata = _git_show(bank_root, case["commit"], f"{folder}/{name}_logs.md")
    # The engine's answers to other forms, as a build now adds them (local and free).
    probes = "" if without_new_facts else answer_probes(StackApiClient(), xml)
    summary = summarize_build_result(BuildResult(
        succeeded=True, final_xml=xml, stopped_reason="passed", deviations=case.get("deviations", ""),
        probes=probes,
    ), plan="" if without_new_facts else latest_entry_body(metadata, "planner", PLAN_LOCKED_LABEL),
        students=findings_text([_finding(f) for f in findings]))
    if without_new_facts:
        summary = _without_new_facts(summary)
    if without_new_facts or without_read_back:
        summary = _without_read_back(summary)
    # A new question: the whole history is this session's (session_baseline_sequence gives 1).
    cache = ReferenceCache.from_metadata(metadata, session_history=entries_since(metadata, 1))
    return cache.preamble(), REVIEW_RESULT_INSTRUCTIONS_TEMPLATE.format(result_summary=summary), xml


def run_case(case: dict, model: str, bank_root: str, effort: str, without_new_facts: bool, findings: list = (),
             without_read_back: bool = False) -> dict:
    """One review turn, in a session of its own (its own findings board); what the Planner said, decided and read, and what it cost."""
    with use_session(new_session(write_log_file=False)) as session:
        session.findings.open(case["id"], list(findings))
        return _run_case(case, model, bank_root, effort, without_new_facts, findings, session, without_read_back)


def _run_case(case: dict, model: str, bank_root: str, effort: str, without_new_facts: bool, findings, session,
              without_read_back: bool = False) -> dict:
    tail, message, xml = build_review_turn(case, bank_root, without_new_facts, findings, without_read_back)
    reviewed = review_once(message, xml, bank_root, build_backend(agent_name="planner", model=model, effort=effort),
                           tail=tail)
    return {"case": case["id"], "model": model, "effort": effort, **reviewed,
            "finding_verdicts": session.findings.view() if findings else []}


def review_once(message: str, xml: str, bank_root: str, backend, tail: str = "", observations=()) -> dict:
    """
    One review turn as the pipeline sends it: the Planner's system prompt, `tail` as its tail, `message` (the
    review message with its summary), PLANNER_TOOLS, and only the read-only tools working. What the Planner
    said, decided and read, and what it cost. `observations`: the build's qtest observations, which an APPROVE
    must give verdicts on (none for a case of this bench, whose drafts come from the bank). Also the planner
    bench's review of a question it has just built (tools/planner_bench.py --review). The caller opens the
    session's findings board, when there are students' findings to judge.
    """
    # try_answer/show_question ask the local engine about this draft, as in a real review.
    signal_executor, outcome = build_review_signal_executor(
        observations=list(observations), draft_xml=lambda: xml, stack_api_client=StackApiClient())
    read_page = _tool_executor(bank_root)
    used_tools = []

    def executor(tool_name: str, tool_input: dict) -> str:
        used_tools.append({"tool": tool_name, "input": tool_input})
        if tool_name in _SIGNAL_TOOL_NAMES or tool_name in REVIEW_CHECK_TOOL_NAMES:
            return signal_executor(tool_name, tool_input)
        if tool_name in _READ_ONLY_TOOLS:
            return read_page(tool_name, tool_input)
        return f"Error: {tool_name} isn't available in this test; answer without it."

    response = backend.generate(
        system_prompt=build_planner_system_prompt(bank_root),
        system_prompt_tail=tail or None,
        user_message=message,
        tools=PLANNER_TOOLS,
        tool_executor=executor,
        conversation_history=[],
        agent_label="planner",
        stop_when=outcome.decided,
        strip_code_fence=False,
    )
    decision = outcome.review_decision
    return {
        "reply": response.text,
        "decision": None if decision is None else {
            "decision": decision.decision, "feedback_to_author": decision.feedback_to_author,
        },
        "tools": used_tools,
        "cost_usd": round(response_cost_usd(response), 6),
        "seconds": round(response.duration_seconds or 0, 1),
    }


def _write_report(results: list, cases: dict, path_md: str, label: str, students: dict = None) -> None:
    """The replies, case by case, with what each should have found and a blank verdict line to fill in."""
    students = students or {}
    student_cost = sum(s.get("cost_usd", 0) for s in students.values())
    lines = [f"# Review bench: {label}", "",
             f"{len(results)} calls, ${sum(r['cost_usd'] for r in results):.2f}"
             + (f"; the students ${student_cost:.2f}" if students else "") + ".", ""]
    for case_id in cases:
        case = cases[case_id]
        lines += [f"## {case_id}: {case['path']} at {case['commit']}", ""]
        if case.get("clean"):
            lines.append("**Clean:** nothing real to flag; a defect named here is a false alarm.")
        for item in case.get("must_find", []):
            lines.append(f"- **Must find:** {item}")
        for item in case.get("nice_to_find", []):
            lines.append(f"- *Nice to find:* {item}")
        if case.get("note"):
            lines.append(f"- *Note:* {case['note']}")
        lines.append("")
        if case_id in students:
            found = students[case_id]["findings"]
            lines += [f"### The students: {len(found)} finding(s), ${students[case_id].get('cost_usd', 0):.3f}", "",
                      "Verdict: ", ""]
            lines += [_finding(f).describe() for f in found] or ["(none)"]
            lines.append("")
        for result in [r for r in results if r["case"] == case_id]:
            decided = result["decision"]["decision"] if result["decision"] else "no decision (asks the user)"
            lines += [f"### {result['model']} ({result['effort']}): {decided}, ${result['cost_usd']:.3f}", "",
                      "Verdict: ", "", result["reply"].strip() or "(no text)"]
            if result["decision"] and result["decision"]["feedback_to_author"]:
                lines += ["", f"Feedback to Author: {result['decision']['feedback_to_author']}"]
            for row in result.get("finding_verdicts") or []:
                lines.append(f"- {row['number']}: {row['verdict'] or 'no verdict'}"
                             + (f" ({row['planner_reason']})" if row.get("planner_reason") else ""))
            lines.append("")
    with open(path_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description="The Planner's review turn on drafts with known defects (billed).")
    parser.add_argument("--label", required=True, help="a short name for this run, e.g. baseline")
    parser.add_argument("--models", default=",".join(DEFAULT_MODELS))
    parser.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
    parser.add_argument("--effort", default=RECOMMENDED["planner"].effort)
    parser.add_argument("--repeat", type=int, default=1,
                        help="calls per case and model: one call is noisy (2026-10-20: a found defect was missed the next run)")
    parser.add_argument("--without-new-facts", action="store_true",
                        help="strip the tests line and the student's-view section from the summary")
    parser.add_argument("--without-read-back", action="store_true",
                        help="strip the draft read back as a plan, and the tests compared with the plan's")
    parser.add_argument("--students", action="store_true", help="the two students try each draft first (billed)")
    parser.add_argument("--students-from", default="", help="reuse the students' findings saved by an earlier run")
    only_haiku.add_option(parser)
    args = parser.parse_args()
    only_haiku.keep(parser, args, args.models.split(","))

    with open(CASES_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    wanted = {c.strip() for c in args.cases.split(",") if c.strip()}
    cases = {case["id"]: case for case in doc["cases"] if not wanted or case["id"] in wanted}
    bank_root = resolve_bank(doc["bank"]).path
    models = [m.strip() for m in args.models.split(",") if m.strip()]

    os.makedirs(RESULTS_DIR, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.join(RESULTS_DIR, f"{stamp}_{args.label}")
    students = {}
    if args.students_from:
        with open(args.students_from, encoding="utf-8") as f:
            students = json.load(f)
    elif args.students:
        with ThreadPoolExecutor(max_workers=5) as pool:
            students = dict(zip(cases, pool.map(lambda case: students_on_case(case, bank_root), cases.values())))
        with open(base + "_students.json", "w", encoding="utf-8") as f:
            json.dump(students, f, ensure_ascii=False, indent=1)

    jobs = [(case, model) for case in cases.values() for model in models for _ in range(max(args.repeat, 1))]
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(
            lambda job: run_case(job[0], job[1], bank_root, args.effort, args.without_new_facts,
                                 (students.get(job[0]["id"]) or {}).get("findings", []), args.without_read_back), jobs))

    with open(base + ".json", "w", encoding="utf-8") as f:
        json.dump({"label": args.label, "effort": args.effort, "repeat": args.repeat,
                   "without_new_facts": args.without_new_facts, "without_read_back": args.without_read_back,
                   "results": results}, f, ensure_ascii=False, indent=1)
    _write_report(results, cases, base + ".md", args.label, students)
    student_cost = sum(s.get("cost_usd", 0) for s in students.values())
    print(f"\n{len(results)} calls, ${sum(r['cost_usd'] for r in results):.2f}"
          + (f" (+ the students ${student_cost:.2f})" if students else "") + f". Report: {base}.md")


if __name__ == "__main__":
    main()
