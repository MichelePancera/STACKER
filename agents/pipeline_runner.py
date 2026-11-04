"""
Shared "run the full pipeline and report the outcome" logic.

WHY THIS EXISTS:
Both run_planned_experiment.py (a person, typing at a real terminal) and
run_live_test.py (an outside process — e.g. Claude Code — playing the
"You:" role by writing to a file, see agents/turn_bridge.py) need to do the
exact same three things after run_planned_pipeline() itself finishes:
save the draft XML if there is one, print a per-agent cost/token
breakdown, and persist every call to the usage log. Keeping that logic in
one place means the two entry points can't quietly drift apart — they only
differ in HOW the "You:" prompts get answered, never in what happens with
the result.

ONE SITTING, MANY QUESTIONS (2026-07-16):
run_planned_pipeline() used to finish exactly one question, so everything
below was written around "the" result — one draft to save, one plan to
print, one relative_path to tag the whole run's cost with. Now that the
Concierge is a hub the user returns to (see agents/planned_authoring.py),
a sitting can cover several questions, so all three steps loop per
session. The usage log gets one call per session rather than one per run,
so each question's cost is still tagged with the question it belongs to —
that attribution is the entire point of that log's relative_path column,
and lumping a sitting's worth of questions under one path would destroy
it. The Concierge's own hub turns belong to no single question and are
logged with an empty path, which is the honest answer rather than
arbitrarily blaming whichever question came first.
"""

import datetime
import os
import time
from collections import defaultdict
from typing import Optional

from agents.backend import AgentBackend
from agents.backend_router import build_backend
from agents import pipeline_usage_log
from agents.pipeline_usage_log import (
    current_sitting, journal_totals_since, journal_usage_by_agent_since, log_pipeline_run,
)
from agents.planned_authoring import run_planned_pipeline
from agents.pricing import response_cost_usd
from agents.replay_backend import Cassette, RecordingBackend, ReplayBackend

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Where run_and_report() keeps a copy of each finished draft. A module
# setting, read at call time, so the desktop app can move it to the user's
# folder (webapp/server/log_folder.py): inside the installed app, this
# project's own folder may not be writable.
DRAFTS_DIR = os.path.join(PROJECT_ROOT, "experiments")

# The four agents run_and_report() wires up, in the fixed order the pipeline
# uses them. Kept here so make_pipeline_backends() below and every entry point
# name the same set once, rather than repeating the four literals each time.
PIPELINE_AGENTS = ("author", "retriever", "planner", "concierge")


def make_pipeline_backends(record: Optional[str] = None, replay: Optional[str] = None) -> dict:
    """
    Build the four pipeline backends as the exact keyword arguments
    run_and_report() takes ({"author_backend": ..., "retriever_backend": ...}),
    in one of three modes:

    - Normal (neither argument): a real, billed routing backend per agent (see
      agents/backend_router.py) — each agent can run on any provider's model
      (Claude or DeepSeek) and switch live, which is why this builds a router
      rather than naming a concrete backend.
    - record=<path>: the same real backends, each wrapped in a RecordingBackend
      that shares ONE Cassette at <path>, so a whole sitting's model responses
      are saved in global call order (see agents/replay_backend.py). A recording
      run is a normal, billed run that also writes a cassette on the side — it
      adds no new side effects, so it is always safe to turn on.
    - replay=<path>: four ReplayBackends sharing one loaded Cassette, so no
      model is called and nothing is billed.

    IMPORTANT — REPLAY IS A FACTORY, NOT A SAFE FULL-PIPELINE RE-RUN (yet):
    this builds replay BACKENDS, but handing them to run_and_report() would NOT
    reproduce a sitting harmlessly, because the orchestration itself performs
    real git/GitHub side effects (create_issue, push_and_open_pr, merge_pr...,
    see agents/planned_authoring.py) that a model-only cassette does not
    intercept — a full replay would re-fire them against real GitHub. So the
    entry points wire up `record` only; `replay` is here for the safe uses a
    model-only cassette genuinely supports (feeding recorded responses through
    the parsers/orchestration helpers in a test, or a future sandboxed replay
    that stubs git/GitHub). See TODO.md's "Cheaper testing" section.
    """
    if record and replay:
        raise ValueError("Choose at most one of record=/replay= — not both.")

    if replay:
        cassette = Cassette.load(replay)
        # echo=True so an interactive replay is watchable — see ReplayBackend.
        made = {agent: ReplayBackend(cassette, echo=True) for agent in PIPELINE_AGENTS}
    elif record:
        cassette = Cassette(record)
        made = {agent: RecordingBackend(build_backend(agent_name=agent), cassette)
                for agent in PIPELINE_AGENTS}
    else:
        made = {agent: build_backend(agent_name=agent) for agent in PIPELINE_AGENTS}

    return {f"{agent}_backend": backend for agent, backend in made.items()}


def run_and_report(
    author_backend: AgentBackend,
    retriever_backend: Optional[AgentBackend] = None,
    planner_backend: Optional[AgentBackend] = None,
    concierge_backend: Optional[AgentBackend] = None,
):
    """
    Run a whole Concierge<->Planner<->Retriever<->Author<->STACK-API sitting,
    then save/print/log its outcome. Returns the same SessionLoopResult
    run_planned_pipeline() itself returns, in case a caller wants to inspect
    it further (e.g. a test harness checking a session's stopped_reason).
    """
    start_time = time.time()
    # The journal timestamps its rows with datetime.now() — capturing the
    # sitting's start in the same clock/format is what lets the summary
    # below reconcile against it (see journal_totals_since).
    sitting_started_iso = datetime.datetime.now().isoformat(timespec="seconds")
    result = run_planned_pipeline(
        author_backend=author_backend,
        retriever_backend=retriever_backend,
        planner_backend=planner_backend,
        concierge_backend=concierge_backend,
    )
    duration_seconds = time.time() - start_time

    print(f"\n=== Sitting finished: {len(result.sessions)} question session(s) ===")
    for index, session in enumerate(result.sessions, start=1):
        print(f"  {index}. {session.relative_path}: succeeded={session.succeeded}, "
              f"stopped_reason={session.stopped_reason}, rounds_used={session.rounds_used}")

    # One file per question that actually produced a draft — a sitting can
    # produce several, and the earlier single-file version would have
    # silently kept only whichever came last.
    #
    # The session's index is in the filename because this loop runs after
    # the whole sitting is over, so every file here is written within the
    # same second: a bare "%Y%m%d_%H%M%S" name (what this did when only one
    # draft per run was possible) would give every draft in a multi-question
    # sitting the identical filename, and each would silently overwrite the
    # last. The timestamp still leads, so these keep sorting chronologically
    # alongside every file the single-draft version already wrote.
    experiments_dir = DRAFTS_DIR
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    for index, session in enumerate(result.sessions, start=1):
        if not session.final_xml:
            continue
        os.makedirs(experiments_dir, exist_ok=True)
        filepath = os.path.join(experiments_dir, f"{timestamp}_{index}_planned_pipeline.xml")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(session.final_xml)
        print(f"Saved draft for {session.relative_path} to: {filepath}")
        if session.final_plan:
            print(f"\nFinal plan used for {session.relative_path}:\n{session.final_plan}")

    # By agent AND model, from the durable journal (2026-10-20, afternoon):
    # the sessions' own responses lose every call of a session that crashed
    # or failed to merge, and in a sitting that switches models with /model
    # the model is what the table is read for. The responses are the
    # fallback when the journal can't be read.
    by_agent = {
        f"{agent} ({model})" if model else agent: totals
        for (agent, model), totals in journal_usage_by_agent_since(
            sitting_started_iso, sitting=current_sitting()).items()
    }
    if not by_agent:
        by_agent = defaultdict(lambda: {"calls": 0, "input": 0, "output": 0,
                                         "cache_write": 0, "cache_read": 0, "cost": 0.0, "duration": 0.0})
        for response in result.all_responses:
            row = by_agent[response.agent_label or "(unknown)"]
            row["calls"] += 1
            row["input"] += response.input_tokens
            row["output"] += response.output_tokens
            row["cache_write"] += response.cache_creation_input_tokens
            row["cache_read"] += response.cache_read_input_tokens
            row["duration"] += response.duration_seconds
            row["cost"] += response_cost_usd(response)

    # Real, measured wall-clock per agent (added 2026-07-22, see
    # PROJECT_LOG.md) — every prior speed claim in this project's history
    # was inferred from token counts, since no per-call timing existed
    # before AgentResponse.duration_seconds. avg makes a slow-but-rare call
    # (e.g. one huge Author response) distinguishable from many small
    # ones at a glance, without needing the raw per-call log.
    print("\nUsage by agent:")
    for agent, row in sorted(by_agent.items(), key=lambda item: -item[1]["cost"]):
        avg_seconds = row["duration"] / row["calls"] if row["calls"] else 0.0
        print(
            f"  {agent:<30} calls={row['calls']:<3} "
            f"input={row['input']:<8} output={row['output']:<8} "
            f"cache_write={row['cache_write']:<8} cache_read={row['cache_read']:<8} "
            f"duration={row['duration']:.1f}s (avg {avg_seconds:.1f}s/call) "
            f"cost=${row['cost']:.6f}"
        )

    # One run_id for the whole sitting (so it can still be grouped/summed as
    # one thing), but one log call per question, so each row carries the
    # question its cost actually belongs to. The Concierge's hub turns go in
    # under no path — they're the connective tissue between questions, not
    # part of any one of them.
    run_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    total_cost_usd = log_pipeline_run(run_id, None, result.concierge_responses)
    for session in result.sessions:
        total_cost_usd += log_pipeline_run(run_id, session.relative_path, session.all_responses)
    all_responses = result.all_responses
    print(
        f"\nTotal usage: {len(all_responses)} calls, "
        f"duration_seconds={duration_seconds:.1f}, "
        f"total_cost=${total_cost_usd:.6f}"
    )
    # Read from the module now, not bound at import: the desktop app and the
    # stand-in move the logs (webapp/server/log_folder.py).
    print(f"Logged to: {pipeline_usage_log.LOG_PATH} (run_id={run_id})")

    # RECONCILE AGAINST THE DURABLE JOURNAL (2026-08-13). Everything printed
    # above comes from the response lists completed sessions RETURN — a
    # session that crashed mid-way returns nothing, so its calls vanish from
    # this summary while remaining real, billed, and present in the
    # per-call journal. Confirmed live the same day: a $0.52 sitting with
    # three crashed build sessions printed as $0.15, and the wrong number
    # was almost reported as the sitting's cost. The journal is the ground
    # truth here (it is written the moment each call returns, precisely so
    # crashes cannot lose it) — so when the two disagree, say so, with the
    # journal's number named as the real one.
    journal_calls, journal_cost_usd = journal_totals_since(sitting_started_iso, sitting=current_sitting())
    if journal_calls > len(all_responses) or journal_cost_usd > total_cost_usd + 1e-6:
        print(
            f"NOTE: the per-call journal recorded {journal_calls} call(s) / "
            f"${journal_cost_usd:.6f} during this sitting — more than the Total usage line, "
            f"which only counts calls whose session finished. The difference is real, "
            f"billed cost from crashed session(s); the journal's number (and the table "
            f"by agent above, read from it) is the true total. "
            f"Per-call detail: {pipeline_usage_log.JOURNAL_PATH}"
        )

    return result
