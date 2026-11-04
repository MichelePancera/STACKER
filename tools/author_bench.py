"""
The Author bench: the build phase alone (Retriever, Author, the checks and
the local STACK-API), on plans that stay the same (2026-10-21; PROJECT_LOG.md
of that day).

WHY. To know whether a change to what the Author reads or to the checks
around it (an instruction, a sheet, qtests written by the code) makes it
right first time more often, a live test is the wrong measure: every run is a
new plan with new mistakes. Here the plans stay the same, so "how many
builds pass at round 1, how many rounds, what failed" before and after a
change is a fair comparison. Michele asked for it with the qtest work, so
each step can be measured instead of guessed.

WHAT A CASE IS (tools/author_bench/cases.json): a plan as the Planner locked
it, read from its bank's "Planner: plan finalized" commit together with the
session's history there, exactly what the build phase gets in a real sitting.

WHAT RUNS: agents/retrieved_authoring.py's build_question, in memory: it
never touches git or the bank. Two differences, on purpose: the check log
(experiments/api_check_log.csv) is not written, so the bench doesn't skew
the record of real builds; and every finished draft is saved next to the
report for a look.

    python tools/author_bench.py --dry-run           # free: a scripted Author, the real checks and engine
    python tools/author_bench.py --label baseline    # billed: the recommended Author on every case
    python tools/author_bench.py --label trial --cases A4 --models claude-sonnet-5-5

Billed: each case is one Retriever call and one Author call per attempt
(a free retry inside a round counts too), for each model.
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agents.authoring_loop as authoring_loop  # noqa: E402
from agents.agent_settings import RECOMMENDED  # noqa: E402
from agents.author_fields import FIELDS_FORMAT_EXAMPLE  # noqa: E402
from agents.backend import AgentResponse  # noqa: E402
from agents.backend_router import build_backend  # noqa: E402
from agents.pricing import response_cost_usd  # noqa: E402
from agents.question_banks import resolve_bank  # noqa: E402
from agents.question_metadata import _FENCED_BODY, _split_entries, entries_since, latest_entry_body  # noqa: E402
from agents.reference_cache import ReferenceCache  # noqa: E402
from agents.retrieved_authoring import build_question  # noqa: E402
from agents.stack_api_client import StackApiClient  # noqa: E402

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CASES_PATH = os.path.join(PROJECT_ROOT, "tools", "author_bench", "cases.json")
RESULTS_DIR = os.path.join(PROJECT_ROOT, "experiments", "author_bench")


def _git_show(bank_root: str, commit: str, path: str) -> str:
    """A file's text at a commit of the bank clone (read-only)."""
    result = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=bank_root, capture_output=True,
                            text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
    if result.returncode != 0:
        raise RuntimeError(f"git show {commit}:{path} failed: {result.stderr.strip()}")
    return result.stdout


def load_case(case: dict, bank_root: str) -> tuple:
    """(plan, the reference cache the build starts from, question title) of a case."""
    name = case["path"].rsplit("/", 1)[-1]
    metadata = _git_show(bank_root, case["commit"], f"questions/{case['path']}/{name}_logs.md")
    plan = latest_entry_body(metadata, "planner", "plan locked")
    if not plan.strip():
        # Before the "plan locked" label (2026-10): the plan is the last planner entry's body.
        planner_entries = [e for e in _split_entries(metadata) if "— planner (" in e.split("\n", 1)[0]]
        match = _FENCED_BODY.search(planner_entries[-1]) if planner_entries else None
        plan = match.group(2) if match else ""
    if not plan.strip():
        raise RuntimeError(f"{case['id']}: no locked plan in {case['path']} at {case['commit']}")
    # A new question: the whole history is this session's (session_baseline_sequence gives 1).
    cache = ReferenceCache.from_metadata(metadata, session_history=entries_since(metadata, 1))
    return plan, cache, name


class _ScriptedAuthor:
    """--dry-run's stand-in for both agents: picks no sheet, writes the worked example. Free."""

    def generate(self, **kwargs):
        text = "" if kwargs.get("agent_label") == "retriever" else FIELDS_FORMAT_EXAMPLE
        # A priced model name with no tokens, so the cost accounting runs and adds nothing.
        return AgentResponse(text=text, model="claude-haiku-4-5", input_tokens=0, output_tokens=0)


class _Counting:
    """Passes every call through to `backend`, counting them: the Author's calls, re-asks included."""

    def __init__(self, backend):
        self.backend, self.calls = backend, 0

    def generate(self, **kwargs):
        self.calls += 1
        return self.backend.generate(**kwargs)


def run_case(case: dict, model: str, bank_root: str, effort: str, dry_run: bool, out_dir: str) -> dict:
    """One build of one plan; what came out, why rounds failed, and what it cost."""
    plan, cache, name = load_case(case, bank_root)
    if dry_run:
        author = retriever = _ScriptedAuthor()
    else:
        author = build_backend(agent_name="author", model=model, effort=effort)
        retriever_setting = RECOMMENDED["retriever"]
        retriever = build_backend(agent_name="retriever", model=retriever_setting.model,
                                  effort=retriever_setting.effort)
    author = _Counting(author)
    started = time.time()
    result = build_question(author, plan, question_title=name, retriever_backend=retriever,
                            stack_api_client=StackApiClient(), reference_cache=cache, bank_root=bank_root)
    seconds = round(time.time() - started, 1)
    if result.final_xml:
        with open(os.path.join(out_dir, f"{case['id']}_{model}.xml"), "w", encoding="utf-8") as f:
            f.write(result.final_xml)
    failures = [{"round": f.round_number, "text": f.text} for f in result.round_failures]
    return {
        "case": case["id"], "model": model, "succeeded": result.succeeded,
        "stopped_reason": result.stopped_reason, "rounds": result.rounds_used,
        # Right first time: passed in round 1 with no local re-ask either.
        "first_time": result.succeeded and result.rounds_used == 1 and not failures,
        "local_reasks": sum("Recovered without spending a round" in f["text"] for f in failures),
        "failures": failures,
        "author_calls": author.calls,
        "cost_usd": round(sum(response_cost_usd(r) for r in result.responses if r is not None), 4),
        "seconds": seconds,
        "deviations": result.deviations,
    }


def _run_case_safely(job: tuple, bank_root: str, args, out_dir: str) -> dict:
    """
    run_case, with a crash recorded as that build's result (its traceback in
    <case>_<model>.error.txt) instead of losing every other build's: on
    2026-10-21 one API error in one case left a whole run without a report.
    """
    case, model = job
    try:
        return run_case(case, model, bank_root, args.effort, args.dry_run, out_dir)
    except Exception as error:  # noqa: BLE001 - the bench reports it; the other builds go on
        with open(os.path.join(out_dir, f"{case['id']}_{model}.error.txt"), "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        return {"case": case["id"], "model": model, "succeeded": False,
                "stopped_reason": f"crashed: {type(error).__name__}", "rounds": 0, "first_time": False,
                "local_reasks": 0, "failures": [{"round": 0, "text": str(error)[:600]}],
                "author_calls": 0, "cost_usd": 0.0, "seconds": 0.0, "deviations": ""}


def _write_report(results: list, cases: dict, path_md: str, label: str) -> None:
    """A table per run, then each failure in the engine's or the checks' own words."""
    first = sum(r["first_time"] for r in results)
    passed = sum(r["succeeded"] for r in results)
    lines = [f"# Author bench: {label}", "",
             f"{len(results)} builds: {first} right first time, {passed} passed, "
             f"${sum(r['cost_usd'] for r in results):.2f}.", "",
             "| Case | Model | Passed | Rounds | Re-asks | Author calls | Cost | Time |",
             "|---|---|---|---|---|---|---|---|"]
    for r in results:
        lines.append(f"| {r['case']} | {r['model']} | {'yes' if r['succeeded'] else r['stopped_reason']} | "
                     f"{r['rounds']} | {r['local_reasks']} | {r['author_calls']} | ${r['cost_usd']:.3f} | {r['seconds']}s |")
    for r in results:
        if r["failures"]:
            lines += ["", f"## {r['case']} ({cases[r['case']]['covers']}), {r['model']}", ""]
            lines += [f"- Round {f['round']}: {f['text'][:600]}" for f in r["failures"]]
    with open(path_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description="The build phase alone, on plans that stay the same (billed unless --dry-run).")
    parser.add_argument("--label", default="", help="a short name for this run, e.g. baseline")
    parser.add_argument("--models", default=RECOMMENDED["author"].model)
    parser.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
    parser.add_argument("--effort", default=RECOMMENDED["author"].effort)
    parser.add_argument("--dry-run", action="store_true", help="a scripted Author: checks the bench itself, costs nothing")
    args = parser.parse_args()

    with open(CASES_PATH, encoding="utf-8") as f:
        doc = json.load(f)
    wanted = {c.strip() for c in args.cases.split(",") if c.strip()}
    cases = {case["id"]: case for case in doc["cases"] if not wanted or case["id"] in wanted}
    bank_root = resolve_bank(doc["bank"]).path
    models = ["scripted"] if args.dry_run else [m.strip() for m in args.models.split(",") if m.strip()]
    label = args.label or ("dry-run" if args.dry_run else "run")

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(RESULTS_DIR, f"{stamp}_{label}")
    os.makedirs(out_dir, exist_ok=True)
    # The record of real builds stays the record of real builds.
    authoring_loop.log_check = lambda *args, **kwargs: None
    jobs = [(case, model) for case in cases.values() for model in models]
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda job: _run_case_safely(job, bank_root, args, out_dir), jobs))

    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"label": label, "dry_run": args.dry_run, "results": results}, f, ensure_ascii=False, indent=1)
    _write_report(results, cases, os.path.join(out_dir, "report.md"), label)
    print(f"{len(results)} builds, {sum(r['first_time'] for r in results)} right first time, "
          f"${sum(r['cost_usd'] for r in results):.2f}. Report: {os.path.join(out_dir, 'report.md')}")


if __name__ == "__main__":
    main()
