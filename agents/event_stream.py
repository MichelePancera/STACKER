"""
One session's live events, in memory: what a front end shows, or pushes
to a browser, while the agents work.

WHY (cleanup review D5, 2026-10-02): the agents reached the UI only by
appending lines to a log file, and the page re-read that file from the top
of the sitting several times a second, once per panel. The thinking an
agent was producing mid-call lived in a second file beside it
(agents/live_thinking.py). And what the log never held (the run waiting
for the user, what each call cost, a crash, the end of the run) the UI had
to piece together from flags on its own thread. A web app needs all of it
as one stream it can push to the browser.

So each session (agents/session.py) now carries an EventStream:
- emit() (agents/progress_log.py) adds every record to it, as well as to
  the log file. These are the TRANSCRIPT events: message, thinking,
  tool_call, status. `records_from()` gives them back exactly as reading
  the log file would have (see add_record).
- The run itself adds the RUN events, which go to the stream only: waiting
  (agents/ui_bridge.py), cost (agents/backend_router.py), error and
  finished (the thread that runs the agents for a front end).
- The thinking in flight is a slot that each new piece overwrites, not an
  event: the one durable thinking record arrives through emit() when the
  call ends. See agents/live_thinking.py.

TWO WAYS TO READ IT. A front end that can be pushed to (a web server)
sits in wait_for_news() and sends what is new. The Streamlit page can't be
pushed to, so it still looks once a second (ui/session_watch.py), but at
counters in memory instead of a file on disk.

THE LOG FILE STAYS, as the record of the session (a session can also do
without one: see agents/session.py's new_session). Nothing reads it back
any more except people, and tests.
"""

import json
import threading
from dataclasses import dataclass
from typing import Optional

# --- What an event can be ----------------------------------------------------
# The transcript: what the log file holds too.
MESSAGE = "message"      # a complete reply from an agent, or the user's own line
THINKING = "thinking"    # an agent's complete thinking for one call
TOOL_CALL = "tool_call"  # an agent used one of its tools
STATUS = "status"        # any other progress line: a build round starting, a STACK check, a question to preview...
TRANSCRIPT_KINDS = (MESSAGE, THINKING, TOOL_CALL, STATUS)

# The run itself: in the stream only, never in the log.
WAITING = "waiting"      # the run is waiting for the user's reply (waiting=True), or has it (waiting=False)
COST = "cost"            # one model call is done: agent, model, cost_usd, seconds
ERROR = "error"          # the run crashed: error (its type and text; a front end phrases it), traceback
FINISHED = "finished"    # the run is over: outcome "finished", "stopped" or "crashed"
RUN_KINDS = (WAITING, COST, ERROR, FINISHED)


@dataclass(frozen=True)
class Event:
    """One event. `seq` is its place in the stream, from 1; `data` is a transcript event's log record, or a run event's own fields."""

    seq: int
    kind: str
    data: dict


def kind_of_record(record: dict) -> str:
    """Which transcript kind a log record is: its `event` tag when that is one of the three, otherwise status."""
    event = record.get("event")
    return event if event in (MESSAGE, THINKING, TOOL_CALL) else STATUS


class EventStream:
    """
    Append-only and thread-safe: the agents' thread adds, the front end's
    thread reads. Lives as long as its session, which is one browser tab
    or one terminal run.
    """

    def __init__(self):
        # One lock for everything, with a condition on it for wait_for_news().
        self._changed = threading.Condition()
        self._events = []   # every Event, in order
        self._records = []  # the transcript's records, in order: the log file's content
        self._live = None   # (agent, thinking so far) while a call streams its thinking
        self._draft = []    # the question being written, part by part: [{"label", "text", "done"}] (agents/draft_parts.py)
        self._live_version = 0

    # --- adding ---------------------------------------------------------------

    def add_record(self, record: dict) -> Event:
        """
        Add one transcript record, as emit() writes it to the log file.

        Stored as reading the file back would give it (a JSON round trip):
        a tuple comes back a list, a number key a string. So the page sees
        exactly what it saw when it read the file, and a caller that
        changes its own dict after emit() can't change the record.
        """
        stored = json.loads(json.dumps(record))
        with self._changed:
            event = Event(seq=len(self._events) + 1, kind=kind_of_record(stored), data=stored)
            self._events.append(event)
            self._records.append(stored)
            self._changed.notify_all()
        return event

    def add(self, kind: str, **data) -> Event:
        """Add one run event (RUN_KINDS); a transcript line goes through emit() instead, so it reaches the log file too."""
        if kind not in RUN_KINDS:
            raise ValueError(f"not a run event: {kind!r} (transcript lines go through emit())")
        with self._changed:
            event = Event(seq=len(self._events) + 1, kind=kind, data=dict(data))
            self._events.append(event)
            self._changed.notify_all()
        return event

    # --- reading --------------------------------------------------------------

    def record_count(self) -> int:
        """How many transcript records there are: where a new sitting's own records will start."""
        with self._changed:
            return len(self._records)

    def records_from(self, index: int = 0) -> list:
        """The transcript records from `index` on (a new list; don't change the dicts in it)."""
        with self._changed:
            return self._records[index:]

    def last_seq(self) -> int:
        """The newest event's seq, 0 while there is none."""
        with self._changed:
            return len(self._events)

    def events_after(self, seq: int = 0) -> list:
        """Every event newer than `seq`, oldest first."""
        with self._changed:
            return self._events[seq:]

    # --- the thinking in flight ----------------------------------------------

    def set_live_thinking(self, agent: str, thinking_so_far: str) -> None:
        """Everything `agent` has thought so far in the call it is making now (replaces the last piece)."""
        with self._changed:
            self._live = (agent, thinking_so_far)
            self._live_version += 1
            self._changed.notify_all()

    def clear_live_thinking(self) -> None:
        """The call is over, or was cut short: nothing is in flight."""
        with self._changed:
            if self._live is None:
                return
            self._live = None
            self._live_version += 1
            self._changed.notify_all()

    def live_thinking(self) -> Optional[tuple]:
        """(agent, thinking so far) while a call streams thinking; None otherwise, or while it has no text yet."""
        with self._changed:
            live = self._live
        if live is None or not live[1].strip():
            return None
        return live

    @property
    def live_version(self) -> int:
        """Goes up each time the thinking in flight changes: enough for a watcher to notice."""
        with self._changed:
            return self._live_version

    # --- the question being written ------------------------------------------

    def set_live_draft(self, parts: list) -> None:
        """The parts of the question written so far in the call under way (replaces the last look); [] when none is."""
        with self._changed:
            if parts == self._draft:
                return
            self._draft = parts
            self._live_version += 1
            self._changed.notify_all()

    def live_draft(self) -> list:
        with self._changed:
            return self._draft

    # --- waiting for news -----------------------------------------------------

    def wait_for_news(self, after_seq: int, live_version: int, timeout: float) -> bool:
        """
        Block until there is an event newer than `after_seq`, or the
        thinking in flight changed from `live_version`, or `timeout` seconds
        pass. True when there is news. For a front end that pushes: a web
        server's loop sits here between sends instead of asking every second.
        """
        with self._changed:
            return self._changed.wait_for(
                lambda: len(self._events) > after_seq or self._live_version != live_version,
                timeout=timeout,
            )
