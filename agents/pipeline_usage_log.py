"""
Per-call usage log for the multi-agent pipeline (Concierge/Planner/
Retriever/Author) — same purpose as agents/usage_log.py, extended to a
run that makes many real calls instead of just one.

WHY ITS OWN FILE, NOT A REUSE OF agents/usage_log.py:
usage_log.py's log_run() writes one row for a SINGLE call, called once by
scripts/run_experiment.py's single-Author harness — the only kind of run that
existed when it was written. A full run_planned_experiment.py session
makes many real calls (Concierge turns, Planner turns, Author rounds,
build rounds, escalations...), and until now none of them were logged
anywhere: run_planned_experiment.py only summed and printed a total once,
at the very end, in the terminal — closing the terminal or scrolling past
it lost that number for good (confirmed directly: this happened in the
first live run, see PROJECT_LOG.md). This module fixes that by logging
every call that happened, to a plain CSV, the same "openable in Excel"
design as usage_log.py.

WHY ONE ROW PER CALL, NOT ONE ROW PER RUN:
Individual calls vary widely in cost within a single run (a short
Concierge turn vs. an Author write with several reference-file
round-trips) — collapsing them into one row per run would hide exactly
the granularity Michele asked for (which agent/step actually costs
money). Each AgentResponse already carries its own agent_label (see
agents/backend.py) and full token breakdown, so per-call is also the
natural unit here, not an arbitrary choice.

`duration_seconds` (added 2026-07-22, see PROJECT_LOG.md) is the real
wall-clock time AgentResponse.duration_seconds already carries per call
(set by agents/backend_router.py's RoutingBackend, the one place every
real call passes through) — before this, every claim about which
agent/call was "slow" in this project was inferred from token counts,
never actually measured. Appended as the LAST column rather than inserted
near the other per-call fields, so existing rows (written before this
field existed) and any code reading this CSV by column position don't
shift.
"""

import csv
import datetime
import os
import threading
from typing import Optional

from agents.pricing import estimate_cost_usd, response_cost_usd

LOG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "experiments",
    "pipeline_usage_log.csv",
)

COLUMN_NAMES = [
    "timestamp", "run_id", "relative_path", "agent",
    "model", "input_tokens", "output_tokens",
    "cache_creation_input_tokens", "cache_read_input_tokens",
    "tool_calls", "hit_tool_round_limit", "cost_usd", "duration_seconds",
]


JOURNAL_PATH = os.path.join(os.path.dirname(LOG_PATH), "pipeline_usage_journal.csv")

JOURNAL_COLUMN_NAMES = [
    "timestamp", "agent", "model", "input_tokens", "output_tokens",
    "cache_creation_input_tokens", "cache_read_input_tokens",
    "cost_usd", "duration_seconds", "sitting", "run_id", "question",
]


def current_sitting() -> str:
    """
    Which sitting a call belongs to: this process and its current session
    (agents/session.py). Written on every journal row since 2026-10-13: the
    2026-10-12 round ran eight sittings at once on one journal, and every
    one of them read the others' calls as its own crashed sessions.
    """
    try:
        from agents.session import current_session
        return f"{os.getpid()}-{current_session().session_id}"
    except Exception:
        return str(os.getpid())


_journal_lock = threading.Lock()


def _start_new_journal_if_header_changed() -> None:
    """
    A journal whose header isn't today's columns is renamed aside
    (pipeline_usage_journal_until_<date>.csv) and a new one begins, so every row
    of the live file has the same columns. Michele's call (2026-10-22), when
    run_id and question were added: the readers used to find a newer column by
    its position past an older header, which more columns would make fragile.
    """
    if not os.path.exists(JOURNAL_PATH):
        return
    with open(JOURNAL_PATH, encoding="utf-8") as f:
        header = f.readline().strip()
    if header == ",".join(JOURNAL_COLUMN_NAMES):
        return
    stem, extension = os.path.splitext(JOURNAL_PATH)
    stamp = datetime.date.today().isoformat()
    target, number = f"{stem}_until_{stamp}{extension}", 2
    while os.path.exists(target):
        target, number = f"{stem}_until_{stamp}_{number}{extension}", number + 1
    os.replace(JOURNAL_PATH, target)


def _append_journal_row(agent_label, model, input_tokens, output_tokens,
                        cache_creation_input_tokens, cache_read_input_tokens,
                        cost_usd, duration_seconds) -> None:
    """The one place a journal row is physically written — shared by the success and the failed-call paths so their rows can never drift in shape."""
    from agents.run_context import current_run
    run = current_run()
    # Locked: rows from parallel runs' threads must not interleave mid-line.
    with _journal_lock:
        _write_journal_row([
            datetime.datetime.now().isoformat(timespec="seconds"),
            agent_label or "(unknown)",
            model,
            input_tokens,
            output_tokens,
            cache_creation_input_tokens,
            cache_read_input_tokens,
            f"{cost_usd:.6f}",
            f"{duration_seconds:.1f}",
            current_sitting(),
            run.run_id if run else "",
            run.question if run else "",
        ])


def _write_journal_row(values: list) -> None:
    os.makedirs(os.path.dirname(JOURNAL_PATH), exist_ok=True)
    _start_new_journal_if_header_changed()
    file_already_exists = os.path.exists(JOURNAL_PATH)
    with open(JOURNAL_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_already_exists:
            writer.writerow(JOURNAL_COLUMN_NAMES)
        writer.writerow(values)


def journal_call(response):
    """
    Append ONE row for a call that just happened, at the moment it happens.

    WHY THIS EXISTS ALONGSIDE log_pipeline_run():
    log_pipeline_run() is called by run_and_report() only once the whole
    sitting is over. That is fine for the question-tagged record (a call's
    question isn't known until the session ends) but it means a crash
    anywhere in the sitting loses EVERY row. That happened twice on
    2026-08-01 — once from a bad branch name, once from a GitHub 503 on
    push — and both sittings' costs were unrecoverable, because the
    responses only exist as locals inside run_planned_pipeline.

    So this is the durable record and LOG_PATH stays the analysable one:
    it was written before the sitting's run_id and relative_path were known,
    which is exactly why it can be written immediately. (Since 2026-10-22 each
    row does carry its question run's own id and question, from
    agents/run_context.py, when the call was made inside one.) On a completed run
    the two agree and this is redundant; on a crashed run this is all there
    is.

    Never raises: a failure to record a call must not take down the call
    itself. Losing a journal row costs a line in a report; propagating the
    error here would cost the whole run — the very thing this exists to
    prevent.

    Returns the cost it recorded (None when recording failed), so the
    caller can report the same number elsewhere without pricing it again.
    """
    try:
        cost_usd = response_cost_usd(response)
        _append_journal_row(
            response.agent_label, response.model,
            response.input_tokens, response.output_tokens,
            response.cache_creation_input_tokens, response.cache_read_input_tokens,
            cost_usd,
            response.duration_seconds,
        )
        return cost_usd
    except Exception:
        return None


def record_cost(response, cost_usd: float) -> None:
    """One row for a billed call that isn't an assistant's own turn (a web search: agents/web_access.py)."""
    _append_journal_row(response.agent_label, response.model, response.input_tokens, response.output_tokens, 0, 0,
                        cost_usd, response.duration_seconds)


def journal_failed_call(error, duration_seconds: float):
    """
    Append one row for a call that RAISED after being billed — an
    EmptyFinalReplyError or a ResponseCutOffError (see agents/backend.py)
    carries the usage its attempts accumulated before the failure. Without
    this, the exact calls that trigger crashes were the ones whose tokens no
    log ever recorded (confirmed live 2026-08-13: three identical Retriever
    crashes, each a real billed call, all invisible in every cost record;
    again 2026-09-01: an Author call cut off at the max_tokens ceiling after
    a five-minute, full-output-budget generation — the priciest call of its
    sitting, and the only one no record saw).

    Reads the billed_* attributes defensively and does nothing if they are
    absent or unpriceable — same never-raises contract as journal_call(),
    for the same reason.
    """
    try:
        usage = dict(getattr(error, "billed_usage", None) or {})
        model = getattr(error, "billed_model", "") or ""
        if not model or not usage:
            return None
        input_tokens = int(usage.get("input_tokens", 0) or 0)
        output_tokens = int(usage.get("output_tokens", 0) or 0)
        cache_write = int(usage.get("cache_creation_input_tokens", 0) or 0)
        cache_read = int(usage.get("cache_read_input_tokens", 0) or 0)
        cost_usd = estimate_cost_usd(
            model, input_tokens, output_tokens, cache_write, cache_read,
            getattr(error, "billed_cache_ttl", None),
            int(usage.get("cache_creation_5m_input_tokens", 0) or 0),
        )
        _append_journal_row(
            getattr(error, "agent_label", "") or "(unknown)", model,
            input_tokens, output_tokens, cache_write, cache_read,
            cost_usd,
            duration_seconds,
        )
        return cost_usd
    except Exception:
        return None


def _row_matches(row: dict, start_iso_timestamp: str, sitting: Optional[str], run_id: Optional[str]) -> bool:
    """A row at or after the start, of that sitting and that run when given. An older journal had no "sitting" header: its tag is then DictReader's overflow (key None)."""
    if (row.get("timestamp") or "") < start_iso_timestamp:
        return False
    row_sitting = row.get("sitting") or (row.get(None) or [""])[0]
    if sitting is not None and row_sitting != sitting:
        return False
    return run_id is None or (row.get("run_id") or "") == run_id


def journal_totals_since(start_iso_timestamp: str, sitting: Optional[str] = None,
                         run_id: Optional[str] = None) -> tuple:
    """
    (calls, cost_usd) summed over journal rows stamped at or after
    `start_iso_timestamp` — the reconciliation source for
    agents/pipeline_runner.py's end-of-sitting summary. The summary's own
    numbers come from the response lists completed sessions RETURN, so a
    session that crashed mid-way contributes nothing there while its calls
    are all here — comparing the two is what stops a crash from silently
    understating a sitting's real cost (confirmed live 2026-08-13: a
    $0.52 sitting printed as $0.15).

    Timestamps are same-machine datetime.now() ISO strings, so plain string
    comparison orders them correctly. Returns (0, 0.0) when the journal
    doesn't exist or can't be read — reconciliation is a report nicety and
    must never take down the report.

    `sitting` counts only that sitting's rows (current_sitting()). A journal
    begun before the column existed has no "sitting" header, so a newer
    row's tag arrives as DictReader's overflow (key None). `run_id` counts
    only one question run's rows (agents/run_context.py): what a batch's
    spending cap and per-question cost read.
    """
    try:
        calls = 0
        total_cost = 0.0
        with open(JOURNAL_PATH, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if _row_matches(row, start_iso_timestamp, sitting, run_id):
                    calls += 1
                    total_cost += float(row.get("cost_usd") or 0.0)
        return calls, total_cost
    except Exception:
        return 0, 0.0


_days: dict = {"path": "", "read": 0, "header": None, "by_day": {}}
_days_lock = threading.Lock()


def spent_by_day() -> dict:
    """
    {"2026-12-30": dollars} for every day of the journal: what the app's top bar shows, asked for every few seconds, so
    only the lines added since the last time are read. {} when there is no journal, or it can't be read.
    """
    with _days_lock:
        try:
            size = os.path.getsize(JOURNAL_PATH)
            if _days["path"] != JOURNAL_PATH or size < _days["read"]:   # another journal, or begun again
                _days.update(path=JOURNAL_PATH, read=0, header=None, by_day={})
            if size > _days["read"]:
                with open(JOURNAL_PATH, "rb") as f:
                    f.seek(_days["read"])
                    new = f.read()
                new = new[:new.rfind(b"\n") + 1]   # a line half written is read the next time
                rows = csv.reader(new.decode("utf-8", errors="replace").splitlines())
                if _days["header"] is None:
                    _days["header"] = next(rows, None)
                when, cost = _days["header"].index("timestamp"), _days["header"].index("cost_usd")
                for row in rows:
                    if len(row) > cost:
                        day = row[when][:10]
                        _days["by_day"][day] = _days["by_day"].get(day, 0.0) + float(row[cost] or 0.0)
                _days["read"] += len(new)
            return dict(_days["by_day"])
        except (OSError, ValueError, AttributeError):
            return {}


def journal_totals_by_run(start_iso_timestamp: str, run_ids) -> dict:
    """
    {run_id: (calls, cost_usd)} for each of `run_ids`, in one read of the
    journal: journal_totals_since(run_id=...) for several runs at once, which
    a batch's spending cap reads before every model call of its questions
    (agents/batch.py). A run with no row is (0, 0.0). Same never-raises
    contract: on any trouble every run reads (0, 0.0).
    """
    wanted = {run_id for run_id in run_ids if run_id}
    totals = {run_id: (0, 0.0) for run_id in wanted}
    try:
        with open(JOURNAL_PATH, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                run_id = row.get("run_id") or ""
                if run_id in wanted and _row_matches(row, start_iso_timestamp, None, None):
                    try:
                        row_cost = float(row.get("cost_usd") or 0.0)
                    except ValueError:
                        continue  # one unreadable row is skipped: the cap must not read $0 because of it
                    calls, cost = totals[run_id]
                    totals[run_id] = (calls + 1, cost + row_cost)
    except Exception:
        return {run_id: (0, 0.0) for run_id in wanted}
    return totals


def journal_usage_by_agent_since(start_iso_timestamp: str, sitting: Optional[str] = None,
                                 run_id: Optional[str] = None) -> dict:
    """
    This sitting's journal rows summed per (agent, model): calls, tokens,
    cost and duration, in the same keys as agents/pipeline_runner.py's usage
    table. The table reads this since 2026-10-20 (afternoon): built from the
    sessions' own responses, it dropped every call of a session that crashed
    or failed to merge (Opus Q2 that day showed $0.90 of a real $1.71), and
    the per-agent cost had to be dug out of the CSV by hand. Same filters
    and same never-raises contract as journal_totals_since ({} on any
    trouble, and the caller falls back to the responses).
    """
    try:
        usage = {}
        with open(JOURNAL_PATH, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if not _row_matches(row, start_iso_timestamp, sitting, run_id):
                    continue
                key = (row.get("agent") or "(unknown)", row.get("model") or "")
                totals = usage.setdefault(key, {"calls": 0, "input": 0, "output": 0, "cache_write": 0,
                                                "cache_read": 0, "cost": 0.0, "duration": 0.0})
                totals["calls"] += 1
                totals["input"] += int(row.get("input_tokens") or 0)
                totals["output"] += int(row.get("output_tokens") or 0)
                totals["cache_write"] += int(row.get("cache_creation_input_tokens") or 0)
                totals["cache_read"] += int(row.get("cache_read_input_tokens") or 0)
                totals["cost"] += float(row.get("cost_usd") or 0.0)
                totals["duration"] += float(row.get("duration_seconds") or 0.0)
        return usage
    except Exception:
        return {}


def log_pipeline_run(run_id: str, relative_path: Optional[str], responses: list) -> float:
    """
    Append one row per AgentResponse in `responses` to the pipeline usage
    log. `run_id` is shared across every row from the same
    run_planned_experiment.py invocation (a timestamp is enough — see that
    script), so every call belonging to one session can be grouped/summed
    afterwards even though they're interleaved with other sessions in the
    same file. `relative_path` is the question the session worked on
    (agents/planned_authoring.py's PlannedPipelineResult.relative_path) —
    None if the run was abandoned before Concierge ever decided one.

    Returns the total cost across every response, so the caller can print
    it immediately without re-deriving it separately (same pattern as
    agents/usage_log.py's log_run()).
    """
    file_already_exists = os.path.exists(LOG_PATH)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)

    total_cost_usd = 0.0
    with open(LOG_PATH, "a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_already_exists:
            writer.writerow(COLUMN_NAMES)
        for response in responses:
            cost_usd = response_cost_usd(response)
            total_cost_usd += cost_usd
            writer.writerow([
                datetime.datetime.now().isoformat(timespec="seconds"),
                run_id,
                relative_path or "",
                response.agent_label or "(unknown)",
                response.model,
                response.input_tokens,
                response.output_tokens,
                response.cache_creation_input_tokens,
                response.cache_read_input_tokens,
                "; ".join(response.tool_calls or []),
                response.hit_tool_round_limit,
                f"{cost_usd:.6f}",
                f"{response.duration_seconds:.1f}",
            ])

    return total_cost_usd
