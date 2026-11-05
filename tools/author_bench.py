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

ANOTHER PIPELINE (2026-11-02): --pipeline builds with that pipeline's block
(agents/build_blocks.py), e.g. Small steps, to compare it with ours on the
same plans. There --models sets every step agent's model, one build per
model (the ladder), and --step-models sets one agent's model and keeps the
others' recommended ones, to find one step's floor:

    python tools/author_bench.py --pipeline small_steps --dry-run
    python tools/author_bench.py --pipeline small_steps --label ladder --models claude-sonnet-5-5,claude-haiku-5-5
    python tools/author_bench.py --pipeline small_steps --label writer-floor --step-models writer=qwen3.8-27b

Billed: each case is one Retriever call and one Author call per attempt
(a free retry inside a round counts too), for each model; in Small steps,
every step agent's calls.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import agents.authoring_loop as authoring_loop  # noqa: E402
from agents.agent_settings import RECOMMENDED  # noqa: E402
from agents.author_fields import FIELDS_FORMAT_EXAMPLE  # noqa: E402
from agents.backend import AgentResponse  # noqa: E402
from agents.backend_router import build_backend  # noqa: E402
from agents.build_blocks import _author_tools, build as build_with_block  # noqa: E402
from agents.pipelines import get as get_pipeline  # noqa: E402
from agents.small_steps import AGENTS as STEP_AGENTS  # noqa: E402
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


class _ScriptedSteps:
    """--dry-run's stand-in for the Small steps agents: the worked example's question, step by step. Free."""

    CORE = ("QUESTIONVARIABLES:\na | rand_with_prohib(-5, 5, [0]) | the leading coefficient\nb | rand(10)+1 | the linear one\n"
            "fx | a*x^2+b*x | the function\nta1 | 2*a*x+b | its derivative\nm1_1 | a*x+b | the exponent not brought down\n"
            "ANSWERS:\nans1 | algebraic | ta1 | the derivative of fx\n"
            "MISTAKES:\nm1_1 | ans1 | 0 | forgot to bring the exponent down")
    TEXT = ("QUESTIONTEXT:\n<p>Differentiate \\(f(x) = {@fx@}\\) with respect to \\(x\\).</p>\n"
            "[[input:ans1]] [[validation:ans1]] [[feedback:prt_ans1]]")
    # The sheet (2026-11-03 night: one reply), the same question.
    SHEET = ("PARAMETERS:\na | integer -5..5, not 0 | the leading coefficient\nb | integer 1..10 | the linear one\n"
             "CONDITIONS:\n(none)\nVALUES:\nfx | a*x^2+b*x | the function\n"
             "ANSWERS:\nans1 | algebraic | 2*a*x+b | the derivative of fx\n"
             "MISTAKES:\nm1_1 | ans1 | 0 | a*x+b | forgot to bring the exponent down")

    def generate(self, **kwargs):
        message, label = kwargs.get("user_message", ""), kwargs.get("agent_label")
        if label == "maxima":
            text = ("CHECK: AlgEquiv\nALSO RIGHT:\nb+2*a*x" if message.startswith("How is")
                    else self.SHEET if message.startswith("Write the question's sheet")
                    else self.CORE)
        elif label == "writer":
            if message.startswith("Read"):
                text = "OK:"
            elif message.startswith("Write the feedback"):
                text = ("FEEDBACK m1_1: <p>The power rule brings the exponent down as a coefficient.</p>\n"
                        "FEEDBACK wrong: <p>Differentiate each term separately.</p>")
            elif message.startswith("Write the worked solution"):
                text = "GENERALFEEDBACK:\n<p>By the power rule, \\(f'(x) = {@ta1@}\\).</p>"
            else:
                text = self.TEXT
        else:
            text = ""
        return AgentResponse(text=text, model="claude-haiku-4-5", input_tokens=0, output_tokens=0, agent_label=label)


class _Counting:
    """Passes every call through to `backend`, counting them: the Author's calls, re-asks included."""

    def __init__(self, backend):
        self.backend, self.calls = backend, 0

    def generate(self, **kwargs):
        self.calls += 1
        return self.backend.generate(**kwargs)


def _step_backends(model: str, step_models: dict, dry_run: bool) -> dict:
    """The Small steps agents' backends: `model` for each (the recommended one when it is ""), but where --step-models says."""
    if dry_run:
        scripted = _ScriptedSteps()
        return {agent: _Counting(scripted) for agent in STEP_AGENTS}
    backends = {}
    for agent in STEP_AGENTS:
        chosen = step_models.get(agent) or model or RECOMMENDED[agent].model
        effort = RECOMMENDED[agent].effort if chosen == RECOMMENDED[agent].model else None
        backends[agent] = _Counting(build_backend(agent_name=agent, model=chosen, effort=effort))
    return backends


def run_case(case: dict, model: str, bank_root: str, effort: str, dry_run: bool, out_dir: str,
             pipeline=None, step_models: Optional[dict] = None, run: int = 0, no_code_tools: bool = False) -> dict:
    """One build of one plan; what came out, why rounds failed, and what it cost."""
    plan, cache, name = load_case(case, bank_root)
    if dry_run:
        author = retriever = _ScriptedAuthor()
    else:
        author = build_backend(agent_name="author", model=model if pipeline is None or pipeline.block == "author" else None,
                               effort=effort)
        retriever_setting = RECOMMENDED["retriever"]
        retriever = build_backend(agent_name="retriever", model=retriever_setting.model,
                                  effort=retriever_setting.effort)
    author = _Counting(author)
    started = time.time()
    block = pipeline.block if pipeline is not None else "author"
    steps = {}
    if block == "author":
        # Ours with its code tools, as its file turns them on (--no-code-tools measures it without them).
        tools = () if no_code_tools or pipeline is None else _author_tools(pipeline.settings)
        result = build_question(author, plan, question_title=name, retriever_backend=retriever,
                                stack_api_client=StackApiClient(), reference_cache=cache, bank_root=bank_root,
                                code_tools=tools, docs_backends=_desk_backends(tools, dry_run))
    else:
        steps = _step_backends("" if model == "recommended" else model, step_models or {}, dry_run)
        result = build_with_block(block, author, plan, settings=pipeline.settings, question_title=name,
                                  step_backends=steps, retriever_backend=retriever,
                                  stack_api_client=StackApiClient(), reference_cache=cache, bank_root=bank_root)
    seconds = round(time.time() - started, 1)
    if result.final_xml:
        with open(os.path.join(out_dir, f"{_build_name(case, model, run)}.xml"), "w", encoding="utf-8") as f:
            f.write(result.final_xml)
    failures = [{"round": f.round_number, "text": f.text} for f in result.round_failures]
    cost_by_agent = {}
    for response in result.responses:
        if response is not None:
            label = getattr(response, "agent_label", "") or "?"
            cost_by_agent[label] = round(cost_by_agent.get(label, 0.0) + response_cost_usd(response), 4)
    return {
        "case": case["id"], "model": model, "run": run, "pipeline": pipeline.name if pipeline else "standard",
        "succeeded": result.succeeded,
        "stopped_reason": result.stopped_reason, "rounds": result.rounds_used,
        # Right first time: passed in round 1 with no local re-ask either; in Small steps, with no step failing.
        "first_time": result.succeeded and not failures and (block != "author" or result.rounds_used == 1),
        "local_reasks": sum("Recovered without spending a round" in f["text"] for f in failures),
        "failures": failures,
        "author_calls": author.calls + sum(b.calls for b in steps.values()),
        "calls_by_agent": {"author": author.calls, **{agent: b.calls for agent, b in steps.items()}},
        "cost_usd": round(sum(response_cost_usd(r) for r in result.responses if r is not None), 4),
        "cost_by_agent": cost_by_agent,
        "seconds": seconds,
        "deviations": result.deviations,
        # What the last check left for the review (2026-11-03: a named mistake scoring 0 only by an
        # engine error passed as "passed", and in the bench nobody reviews it).
        "observations": [o.description or f"test case {o.testcase}" for o in (result.observations or [])],
        "left_for_review": sum((o.description or "").startswith("The mistake") for o in (result.observations or [])),
    }


def _safe(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", model)


def _build_name(case: dict, model: str, run: int) -> str:
    """A build's file name: the case and the model, and the run when a case runs more than once."""
    return f"{case['id']}_{_safe(model)}" + (f"_r{run}" if run else "")


def _run_case_safely(job: tuple, args, out_dir: str) -> dict:
    """
    run_case, with a crash recorded as that build's result (its traceback in
    <case>_<model>.error.txt) instead of losing every other build's: on
    2026-10-21 one API error in one case left a whole run without a report.
    """
    case, model, run = job
    try:
        bank_root = resolve_bank(case.get("bank") or args.default_bank).path
        return run_case(case, model, bank_root, args.effort, args.dry_run, out_dir,
                        pipeline=getattr(args, "pipeline_spec", None), step_models=getattr(args, "step_models_map", None),
                        no_code_tools=getattr(args, "no_code_tools", False),
                        run=run)
    except Exception as error:  # noqa: BLE001 - the bench reports it; the other builds go on
        with open(os.path.join(out_dir, f"{_build_name(case, model, run)}.error.txt"), "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        return {"case": case["id"], "model": model, "run": run, "succeeded": False,
                "stopped_reason": f"crashed: {type(error).__name__}", "rounds": 0, "first_time": False,
                "local_reasks": 0, "failures": [{"round": 0, "text": str(error)[:600]}],
                "author_calls": 0, "calls_by_agent": {}, "cost_usd": 0.0, "cost_by_agent": {}, "seconds": 0.0,
                "deviations": "", "observations": [], "left_for_review": 0}


def _write_report(results: list, cases: dict, path_md: str, label: str) -> None:
    """A table per run, then each failure in the engine's or the checks' own words."""
    first = sum(r["first_time"] for r in results)
    passed = sum(r["succeeded"] for r in results)
    clean = sum(r["succeeded"] and not r.get("observations") for r in results)
    review = sum(r["succeeded"] and bool(r.get("left_for_review")) for r in results)
    lines = [f"# Author bench: {label}", "",
             f"{len(results)} builds: {first} right first time, {passed} passed ({clean} with nothing left for "
             f"review, {review} with a named mistake left for review), ${sum(r['cost_usd'] for r in results):.2f}.", ""]
    if any(r.get("run") for r in results):
        lines += _summary_by_case(results)
    else:
        lines += ["| Case | Model | Passed | Rounds | Re-asks | Author calls | Cost | Time |", "|---|---|---|---|---|---|---|---|"]
    for r in results:
        run = f" (run {r['run']})" if r.get("run") else ""
        left = len(r.get("observations") or [])
        verdict = (f"yes, {left} for review" if left else "yes") if r["succeeded"] else r["stopped_reason"]
        lines.append(f"| {r['case']}{run} | {r['model']} | {verdict} | "
                     f"{r['rounds']} | {r['local_reasks']} | {r['author_calls']} | ${r['cost_usd']:.3f} | {r['seconds']}s |")
    for r in results:
        if r["failures"] or r.get("observations"):
            run = f", run {r['run']}" if r.get("run") else ""
            lines += ["", f"## {r['case']} ({cases[r['case']]['covers']}), {r['model']}{run}", ""]
            lines += [f"- Round {f['round']}: {f['text'][:600]}" for f in r["failures"]]
            lines += [f"- Left for review: {o[:300]}" for o in r.get("observations") or []]
    with open(path_md, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def _summary_by_case(results: list) -> list:
    """With several runs a case: how often each case passed, and the whole run's pass rate, before the builds."""
    by_case = {}
    for r in results:
        by_case.setdefault((r["case"], r["model"]), []).append(r)
    passed = sum(r["succeeded"] for r in results)
    lines = [f"Passed {passed} of {len(results)} builds ({100 * passed / max(1, len(results)):.0f}%); "
             f"cases passing every run: {sum(all(r['succeeded'] for r in rs) for rs in by_case.values())} "
             f"of {len(by_case)}.", "",
             "| Case | Model | Passed | Right first time | Mean cost | Mean time |", "|---|---|---|---|---|---|"]
    for (case, model), rs in by_case.items():
        lines.append(f"| {case} | {model} | {sum(r['succeeded'] for r in rs)}/{len(rs)} | "
                     f"{sum(r['first_time'] for r in rs)}/{len(rs)} | ${sum(r['cost_usd'] for r in rs) / len(rs):.3f} | "
                     f"{sum(r['seconds'] for r in rs) / len(rs):.0f}s |")
    return lines + ["", "Each build:", "", "| Case | Model | Passed | Rounds | Re-asks | Author calls | Cost | Time |",
                    "|---|---|---|---|---|---|---|---|"]


def _settings_given(text: str) -> dict:
    """`sheet=true,core_candidates=3` -> {"sheet": True, "core_candidates": 3}; a value that isn't JSON stays a string."""
    settings = {}
    for pair in text.split(","):
        if "=" not in pair:
            continue
        key, value = (part.strip() for part in pair.split("=", 1))
        try:
            settings[key] = json.loads(value)
        except ValueError:
            settings[key] = value
    return settings


DESK_TOOLS = ("docs_reader", "examples_reader")


def _desk_backends(tools, dry_run: bool) -> Optional[dict]:
    """
    The reference desk's two agents when either of its tools is on: scripted in a dry run (free), else on
    their recommended models, as the Retriever is (agents/docs_reader.py). On 2026-11-04 a dry run with
    examples_reader alone got none and billed about a cent: the desk had built real ones itself.
    """
    if not set(tools) & set(DESK_TOOLS):
        return None
    return {agent: _ScriptedAuthor() if dry_run else build_backend(
                agent_name=agent, model=RECOMMENDED[agent].model, effort=RECOMMENDED[agent].effort)
            for agent in ("docs_finder", "docs_reader")}


def _tools_given(current, text: str) -> list:
    """The pipeline's tools with `text` applied: `docs_reader,-golden_examples` adds one and takes one away."""
    tools = list(current)
    for name in (part.strip() for part in text.split(",")):
        if name.startswith("-"):
            tools = [t for t in tools if t != name[1:]]
        elif name and name not in tools:
            tools.append(name)
    return tools


def _models_asked(given, block: str, dry_run: bool) -> str:
    """
    --models as asked; when not given, the recommended Author, or on another pipeline's block each step
    agent's own recommended model ("recommended"). Asked explicitly, a model stays itself: on 2026-11-03 an
    all-Sonnet Small steps run became the recommended mix, `--models claude-sonnet-5-5` being the default's value.
    """
    if given is not None:
        return given
    return "recommended" if block != "author" and not dry_run else RECOMMENDED["author"].model


def main():
    parser = argparse.ArgumentParser(description="The build phase alone, on plans that stay the same (billed unless --dry-run).")
    parser.add_argument("--label", default="", help="a short name for this run, e.g. baseline")
    parser.add_argument("--models", default=None,
                        help="comma-separated models (default: the recommended Author; on Small steps, each step's own)")
    parser.add_argument("--cases", default="", help="comma-separated case ids (default: all)")
    parser.add_argument("--effort", default=RECOMMENDED["author"].effort)
    parser.add_argument("--dry-run", action="store_true", help="a scripted Author: checks the bench itself, costs nothing")
    parser.add_argument("--pipeline", default="standard", help="the pipeline whose block builds (definitions/pipelines/)")
    parser.add_argument("--cases-file", default=CASES_PATH,
                        help="the cases (default: the ten hand-picked ones; tools/bench_cases.py makes one from the banks)")
    parser.add_argument("--set", default="", help="only the cases of this set in the file (simple, choice, other)")
    parser.add_argument("--runs", type=int, default=1, help="builds per case and model, to see past one run's luck")
    parser.add_argument("--workers", type=int, default=5, help="builds at the same time")
    parser.add_argument("--no-code-tools", action="store_true",
                        help="ours without the code tools its file turns on (a before/after measure)")
    parser.add_argument("--step-models", default="",
                        help="Small steps: agent=model,... for some step agents (the others: --models, or recommended)")
    parser.add_argument("--escalate", default="",
                        help="Small steps: model,... a stuck step goes up to, for this run (off unless given: the "
                             "loops are a lens on where the small model gets stuck)")
    parser.add_argument("--settings", default="",
                        help="the block's settings for this run, key=value,... with JSON values (sheet=true)")
    parser.add_argument("--tools", default="",
                        help="the pipeline's code tools for this run: name,... added, -name taken away (docs_reader)")
    args = parser.parse_args()
    args.pipeline_spec = get_pipeline(args.pipeline)
    if args.settings:
        from dataclasses import replace
        args.pipeline_spec = replace(args.pipeline_spec, settings={**args.pipeline_spec.settings,
                                                                   **_settings_given(args.settings)})
    if args.tools:
        from dataclasses import replace
        from agents.code_tools import CODE_TOOLS
        tools = _tools_given(args.pipeline_spec.settings.get("tools", ()), args.tools)
        unknown = [t for t in tools if t not in CODE_TOOLS or args.pipeline_spec.block not in CODE_TOOLS[t].blocks]
        if unknown:
            parser.error(f"--tools: {', '.join(unknown)} isn't a tool the {args.pipeline_spec.block} block calls")
        args.pipeline_spec = replace(args.pipeline_spec, settings={**args.pipeline_spec.settings, "tools": tools})
    if args.escalate:
        from dataclasses import replace
        ladder = [m.strip() for m in args.escalate.split(",") if m.strip()]
        args.pipeline_spec = replace(args.pipeline_spec, settings={**args.pipeline_spec.settings, "escalate": ladder})
    args.step_models_map = dict(pair.split("=", 1) for pair in args.step_models.split(",") if "=" in pair)
    unknown = sorted(set(args.step_models_map) - set(STEP_AGENTS))
    if unknown:
        parser.error(f"--step-models: no Small steps agent called {', '.join(unknown)} (they are {', '.join(STEP_AGENTS)})")
    args.models = _models_asked(args.models, args.pipeline_spec.block, args.dry_run)

    with open(args.cases_file, encoding="utf-8") as f:
        doc = json.load(f)
    wanted = {c.strip() for c in args.cases.split(",") if c.strip()}
    cases = {case["id"]: case for case in doc["cases"]
             if (not wanted or case["id"] in wanted) and (not args.set or case.get("set") == args.set)}
    args.default_bank = doc.get("bank", "")
    models = ["scripted"] if args.dry_run else [m.strip() for m in args.models.split(",") if m.strip()]
    label = args.label or ("dry-run" if args.dry_run else "run")
    if args.pipeline != "standard":
        label = f"{args.pipeline}-{label}"

    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = os.path.join(RESULTS_DIR, f"{stamp}_{label}")
    os.makedirs(out_dir, exist_ok=True)
    # The record of real builds stays the record of real builds.
    authoring_loop.log_check = lambda *args, **kwargs: None
    runs = range(1, args.runs + 1) if args.runs > 1 else [0]
    jobs = [(case, model, run) for run in runs for case in cases.values() for model in models]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(lambda job: _run_case_safely(job, args, out_dir), jobs))

    with open(os.path.join(out_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump({"label": label, "dry_run": args.dry_run, "pipeline": args.pipeline,
                   "step_models": args.step_models_map, "results": results}, f, ensure_ascii=False, indent=1)
    _write_report(results, cases, os.path.join(out_dir, "report.md"), label)
    print(f"{len(results)} builds, {sum(r['first_time'] for r in results)} right first time, "
          f"${sum(r['cost_usd'] for r in results):.2f}. Report: {os.path.join(out_dir, 'report.md')}")


if __name__ == "__main__":
    main()
