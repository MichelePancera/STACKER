"""
agents/pipeline_runner.py's end-of-sitting summary reconciliation
(2026-08-13). Everything the summary prints comes from the response lists
completed sessions RETURN — a session that crashes mid-way returns nothing,
so its calls vanish from the summary while remaining real, billed, and
present in the per-call journal. Confirmed live the same day: a $0.52
sitting with three crashed build sessions printed as $0.15, and the wrong
number was almost reported as the sitting's cost.

run_planned_pipeline is stubbed out (same isolation reasoning as
tests/test_session_loop.py); the journal writes go through the real
journal_call() against the tmp path conftest's isolate_logs provides.
"""

from types import SimpleNamespace

from agents import pipeline_runner
from agents.pipeline_usage_log import journal_call
from tests.conftest import FakeResponse


def _run_with_stub(monkeypatch, journalled_responses, returned_responses):
    """
    One run_and_report() call where `journalled_responses` hit the journal
    mid-sitting (as the router does for every real call) but only
    `returned_responses` make it back on the result — the difference IS a
    crashed session's lost calls.
    """
    def fake_pipeline(**kwargs):
        for response in journalled_responses:
            journal_call(response)
        return SimpleNamespace(
            sessions=[],
            concierge_responses=list(returned_responses),
            all_responses=list(returned_responses),
        )

    monkeypatch.setattr(pipeline_runner, "run_planned_pipeline", fake_pipeline)
    return pipeline_runner.run_and_report(author_backend=object())


def test_summary_flags_journal_rows_the_returned_responses_lost(monkeypatch, capsys):
    """
    The live shape: three build sessions crashed, their calls were
    journalled but never returned, and the printed total silently
    understated the sitting. The summary must say so, naming the journal's
    number as the true one. Disabling the reconciliation fails exactly this.
    """
    kept = FakeResponse(text="ok", agent_label="concierge")
    lost = FakeResponse(text="never returned", agent_label="planner")

    _run_with_stub(monkeypatch, journalled_responses=[kept, lost], returned_responses=[kept])

    out = capsys.readouterr().out
    assert "NOTE: the per-call journal recorded 2 call(s)" in out
    assert "the true" in out and "total" in out


def test_a_clean_sitting_prints_no_reconciliation_note(monkeypatch, capsys):
    """When every call came back with its session, the two records agree and the note must not appear — no scary text on ordinary runs."""
    kept = FakeResponse(text="ok", agent_label="concierge")

    _run_with_stub(monkeypatch, journalled_responses=[kept], returned_responses=[kept])

    out = capsys.readouterr().out
    assert "NOTE: the per-call journal" not in out
    assert "Total usage: 1 calls" in out


def test_the_summary_names_the_logs_where_they_are_now(monkeypatch, capsys):
    """
    The desktop app and the stand-in move the logs at run time
    (webapp/server/log_folder.py); the summary used to print the paths
    bound when pipeline_runner was imported, i.e. experiments/ (review,
    2026-10-08). conftest has already moved them to a tmp folder here.
    """
    from agents import pipeline_usage_log

    kept = FakeResponse(text="ok", agent_label="concierge")
    lost = FakeResponse(text="never returned", agent_label="planner")

    _run_with_stub(monkeypatch, journalled_responses=[kept, lost], returned_responses=[kept])

    out = capsys.readouterr().out
    assert f"Logged to: {pipeline_usage_log.LOG_PATH}" in out
    assert f"Per-call detail: {pipeline_usage_log.JOURNAL_PATH}" in out


def test_the_table_by_agent_counts_a_crashed_sessions_calls_with_their_model(monkeypatch, capsys):
    """
    Regression (live test of 2026-10-20, afternoon): a session crashed on a
    git error, and the table by agent left out its Planner and Author calls
    ($0.90 shown of a real $1.71). The table now reads the journal, per
    agent and model.
    """
    kept = FakeResponse(text="ok", agent_label="concierge")
    lost = FakeResponse(text="never returned", agent_label="planner")

    _run_with_stub(monkeypatch, journalled_responses=[kept, lost], returned_responses=[kept])

    out = capsys.readouterr().out
    table = out.split("Usage by agent:", 1)[1].split("Total usage", 1)[0]
    assert f"planner ({lost.model})" in table and f"concierge ({kept.model})" in table


def test_another_sittings_calls_in_the_same_journal_are_not_called_crashes(monkeypatch, capsys):
    """Regression (round of 2026-10-12): eight sittings ran at once on one journal, and every
    one ended with a false 'billed cost from crashed session(s)' note."""
    import csv

    from agents import pipeline_usage_log

    # A journal with today's columns, holding a parallel sitting's call. (A journal
    # with older columns is set aside when the next row is written, 2026-10-22:
    # tests/test_parallel_runs.py.)
    with open(pipeline_usage_log.JOURNAL_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(pipeline_usage_log.JOURNAL_COLUMN_NAMES)
        writer.writerow(["2999-01-01T00:00:00", "planner", "m", 1, 1, 0, 0, "0.500000", "1.0", "99999-other", "", ""])
    kept = FakeResponse(text="ok", agent_label="concierge")

    _run_with_stub(monkeypatch, journalled_responses=[kept], returned_responses=[kept])

    assert "NOTE: the per-call journal" not in capsys.readouterr().out
