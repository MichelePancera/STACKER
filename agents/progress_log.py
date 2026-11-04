"""
Live progress events — one place every agent/orchestration file reports
"what's happening right now", instead of scattering plain print() calls.

WHY THIS EXISTS:
A single agent call can take a minute or more, and a full pipeline run can
involve several of them back to back. Michele wants to watch progress live
while a run is happening, not just see a final result — and wants that same
live progress visible in a future UI, not just a terminal.

Plain print() only reaches whoever is watching a terminal directly. This
module does two things with every event instead:
1. Prints a human-readable line, exactly like before — watching a terminal
   still works the same way.
2. Appends the same event as one structured JSON line to
   experiments/progress_log.jsonl.

Point 2 is what made this UI-ready without any agent or orchestration code
knowing a UI exists. Since 2026-10-02 (cleanup review D5) the same record
also goes to the session's live event stream (agents/event_stream.py),
which is what a front end actually reads: in memory, one stream per
session, with no file to re-read. The file stays as the session's record.

WHICH FILE IT WRITES TO IS NOT FIXED, AND THAT MATTERS:
emit() asks agents/session.py which run is happening right now, and appends
to that run's own log. For every terminal run that is the same shared
experiments/progress_log.jsonl this always used, so nothing changes. It
matters for a front end: each person's session has its own log and its own
stream, so two people's conversations can't interleave, each seeing pieces
of the other's.
Every emit() call site is unchanged and unaware of any of this — see
agents/session.py for why that indirection is deliberate rather than magic.
"""

import datetime
import json
import os

from agents.session import current_session


def emit(agent: str, event: str, message: str, header: bool = False, console: bool = True, **details) -> None:
    """
    Record one live progress event.

    `agent` is who this event is about ("author", "retriever", "stack_api",
    "pipeline"). `event` is a short machine-readable tag (e.g.
    "check_passed", "escalated") — this is what a future UI would switch on
    to decide how to render the event, rather than pattern-matching on the
    human-readable `message`. `header` prints the message as a section
    boundary (blank line before, no agent tag) instead of an indented
    per-agent detail line — matching this project's existing "=== ... ==="
    round/phase markers. `console`, if False, skips the printed line (still
    recorded to the JSONL file) — for content that was already printed live
    some other way (e.g. agents/backend.py streams thinking token-by-token
    as it arrives, then logs the complete text here for the structured
    record, without printing it a second time). Any extra keyword arguments
    are carried into the JSON record as-is (e.g. round=1, max_rounds=3) for
    a future UI to use without having to parse them back out of the message
    text.
    """
    if console:
        if header:
            print(f"\n{message}")
        else:
            print(f"  [{agent}] {message}")

    record = {
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "agent": agent,
        "event": event,
        "message": message,
        **details,
    }
    # Read per call, not once at import: which session is running can differ
    # between two calls to this same function (that's the whole point), and a
    # path captured at import time would send every session's events to
    # whichever one happened to load this module first.
    session = current_session()
    # The session's live stream first: it is what a front end reads (cleanup
    # review D5, agents/event_stream.py). The log file is the record.
    session.events.add_record(record)
    if session.log_path:
        os.makedirs(os.path.dirname(session.log_path), exist_ok=True)
        with open(session.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")


def emit_run_event(kind: str, **data) -> None:
    """
    Record one event about the run itself, not a line of its transcript:
    waiting for the user, a call's cost, a crash, the end (see
    agents/event_stream.py's RUN_KINDS). It goes to the current session's
    live stream only. The log file and the terminal stay as they were,
    and the chat's transcript doesn't show it.
    """
    current_session().events.add(kind, **data)
