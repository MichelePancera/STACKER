"""
Stopping a run from outside it: the UI's Stop button (cleanup review D2,
2026-10-02).

WHY THE RUN STOPS ITSELF: Python can't kill a thread from outside. So the
run checks, at the moments a stop is safe and useful, whether one was asked
for, and if so unwinds itself by raising RunStopped:
- before each model call, and between the pieces of a streamed reply
  (agents/backend.py, agents/openai_backend.py). A long Author reply stops
  within a moment, and the rest of it is never generated or billed;
- while waiting out a retry delay (agents/backend.py's retry_with_backoff);
- while waiting for the user's reply (agents/ui_bridge.py).

WHY RunStopped IS A BaseException, LIKE KeyboardInterrupt: the pipeline
catches `Exception` in many places on purpose (a crashed question session
goes back to the Concierge, a failed check becomes a message to the
Author). A Stop must not be caught and turned into one of those. It has to
reach the top of the run, the way Ctrl+C does in a terminal; every
`finally` on the way still runs.

WHAT A STOP LEAVES BEHIND is what Ctrl+C leaves: everything already
committed stays on the question's branch, with its PR open, and the
Concierge offers it as an unfinished session next time. The call that was
cut short is billed for what it had generated so far; since 2026-10-22
(session 5) the journal has a row for it too, "<agent> (stopped)", with the
input the provider reported and the output estimated from what had streamed
in (agents/backend.py's stopped_usage).

WHOSE STOP: a context variable, like agents/session.py's current session,
so each run (each browser tab) has its own. A run that never set one, which
is every terminal run, can't be stopped this way, and check_stop() costs
nothing there.
"""

import contextlib
import contextvars
import threading
import time
from typing import Iterator, Optional

_STOPPED_MESSAGE = "Stopped by the user."


class RunStopped(BaseException):
    """Raised inside a run whose Stop was pressed. Only the top of the run catches it (ui/app.py)."""


# The Stop of the run the code calling this belongs to; None for a run that has none.
_STOP_EVENT: contextvars.ContextVar = contextvars.ContextVar("run_stop_event", default=None)


@contextlib.contextmanager
def stoppable(stop_event: threading.Event) -> Iterator[None]:
    """
    Make everything run inside this block stop once `stop_event` is set.
    Like agents/session.py's use_session, enter it ON THE RUN'S OWN THREAD:
    a new thread doesn't inherit it.
    """
    token = _STOP_EVENT.set(stop_event)
    try:
        yield
    finally:
        _STOP_EVENT.reset(token)


def stop_requested() -> bool:
    """Whether this run's Stop has been pressed."""
    event = _STOP_EVENT.get()
    return event is not None and event.is_set()


def current_stop_event() -> Optional[threading.Event]:
    """This run's Stop itself, for a helper thread that must notice it (a call's watcher); None for none."""
    return _STOP_EVENT.get()


def check_stop() -> None:
    """Raise RunStopped if this run's Stop has been pressed; otherwise do nothing."""
    if stop_requested():
        raise RunStopped(_STOPPED_MESSAGE)


def sleep_unless_stopped(seconds: float) -> None:
    """
    time.sleep(seconds), except that a Stop ends the wait at once by raising
    RunStopped. A retry can wait up to a minute (agents/backend.py), and a
    Stop shouldn't have to wait it out.
    """
    event = _STOP_EVENT.get()
    if event is None:
        time.sleep(seconds)
        return
    if event.wait(seconds):
        raise RunStopped(_STOPPED_MESSAGE)
