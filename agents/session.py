"""
Whose run is this, and where does its state live?

WHY THIS FILE EXISTS:
Three things this project needs per run — an API key, a progress log to write
to, and the per-agent model/effort settings — were each stored once per
*process*: one `ANTHROPIC_API_KEY` in the environment, one hardcoded
`experiments/progress_log.jsonl`, one `LIVE_SETTINGS` dict. That is exactly
right for how the pipeline runs today (one person, one machine, one run at a
time), and completely wrong the moment this becomes a web service where
several people use one running process at the same time: one user moving the
Author effort slider would move it for everyone, and two users' conversations
would interleave into the same log file — each seeing fragments of the
other's chat. See PROJECT_LOG.md, "Session-scoping the three process
globals," for the full reasoning and what was considered instead.

A Session is those three things, held together, for one person's one run.

HOW A SESSION REACHES THE CODE THAT NEEDS IT — TWO WAYS, ON PURPOSE:
1. Code that can simply be handed a Session uses it directly
   (`session.settings.set_effort(...)`, `session.log_path`). Prefer this: it
   is ordinary, obvious Python with nothing hidden.
2. Code buried too deep to hand anything to reads the *current* session
   instead (see current_session() below). agents/progress_log.py's emit() is
   the clearest case: it is called from a dozen files, dozens of times, from
   inside a model call three layers down. Threading a session argument
   through every one of those call sites would push session-awareness into
   every agent and orchestration file — the exact opposite of keeping the
   orchestration layer separately swappable (see README.md, design principle
   2). So those callers don't change at all: they ask this module who is
   running right now.

WHY A CONTEXT VARIABLE RATHER THAN A PLAIN GLOBAL:
A plain global would be the same bug we are fixing, just moved. A
ContextVar's value is local to whoever is asking: two threads (or, later,
two web requests) each see their own, with no locking and no coordination.
That is precisely the property a web service needs, and it is what Python's
own web frameworks use for exactly this.

NOTHING ABOUT A SINGLE-USER RUN CHANGES:
An entry point that never mentions sessions (run_planned_experiment.py, and
every other terminal script) gets the process-default session — the same log
file and the same starting settings as before. The default is not a fallback
for a broken case; it *is* the normal case today.
"""

import contextlib
import contextvars
import datetime
import os
import threading
import uuid
from dataclasses import dataclass, field
from typing import Iterator, Optional

from agents.event_stream import EventStream
from agents.finding_board import FindingBoard
from agents.modes import Way
from agents.own_tests import ReviewTests

_EXPERIMENTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "experiments")

# The shared progress log every terminal run writes to, unless a caller asks
# for somewhere else.
#
# WHY TERMINAL RUNS STILL SHARE ONE FILE: it is this machine's running
# record of its terminal runs (local and untracked since 2026-10-01), one
# run at a time. Only a run inside an interface needs a file of its own,
# because there the log IS the transcript the page reads back: see
# session_log_path() below.
DEFAULT_LOG_PATH = os.path.join(_EXPERIMENTS_DIR, "progress_log.jsonl")

# Where each interface session's own log goes (gitignored).
SESSION_LOGS_DIR = os.path.join(_EXPERIMENTS_DIR, "ui_sessions")


def session_log_path(session_id: str, logs_dir: str = SESSION_LOGS_DIR) -> str:
    """
    A fresh log file for one interface session: `<logs_dir>/<when>_<id>.jsonl`.

    WHY EACH BROWSER TAB HAS ITS OWN (cleanup review D1, 2026-10-02): the
    page shows whatever its log holds, the transcript and the newest
    question in the preview alike. With one shared file, a second tab, or a
    throwaway test server, put its questions in the first tab's preview:
    on 2026-09-30 another session's test copy of the UI replaced the
    question Michele was working on, three times in five minutes. The time
    goes first so the folder lists in order; the id keeps two tabs opened
    in the same second apart.
    """
    started = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(logs_dir, f"{started}_{session_id}.jsonl")


@dataclass(frozen=True)
class Session:
    """
    One person's one run: who is paying for it, where its transcript goes,
    and what its agents are set to.

    Frozen (immutable) deliberately — the fields are decided when the session
    starts and must not be swapped underneath a run already in flight. That
    does NOT freeze the settings: `settings` is a live object whose values
    change (that's what the effort sliders do). What's frozen is *which*
    settings object this session uses, which is the thing that must not
    change.
    """

    # Identifies this session in logs and (later) in a web service's own
    # records. Nothing in the pipeline branches on it — it exists so that a
    # session can be named when something goes wrong with one of many.
    session_id: str
    # The Anthropic key this session's calls are billed to. None means "use
    # whatever the environment/.env provides", which is how every terminal
    # run works today and why nothing has to change for them.
    api_key: Optional[str]
    # Where this session's progress events are appended, as its record.
    # None: no log file, the events stay in memory only (see new_session).
    log_path: Optional[str]
    # This session's per-agent model/effort settings — see
    # agents/agent_settings.py.
    settings: "object"
    # This session's live events, in memory: what a front end shows and
    # pushes (cleanup review D5, 2026-10-02; agents/event_stream.py). Every
    # emit() lands here as well as in the log file.
    events: EventStream = field(default_factory=EventStream, compare=False, repr=False)
    # The verdicts on the students' findings in the open review, shared by
    # the Planner's thread and the server's (agents/finding_board.py).
    findings: FindingBoard = field(default_factory=FindingBoard, compare=False, repr=False)
    # The open review's draft, so Add to bank can run its own tests on the
    # version that would go in (agents/own_tests.py), shared the same way.
    review_tests: ReviewTests = field(default_factory=ReviewTests, compare=False, repr=False)
    # The way of working the person picked for what they last asked (agents/modes.py); none: the pipeline in use.
    way: Way = field(default_factory=Way, compare=False, repr=False)

    def __post_init__(self):
        # The settings follow the way of working: a pipeline can have its own models (agents/agent_settings.py).
        if hasattr(self.settings, "way"):
            self.settings.way = self.way


def new_session(
    api_key: Optional[str] = None,
    log_path: Optional[str] = None,
    session_id: Optional[str] = None,
    write_log_file: bool = True,
) -> Session:
    """
    Build a fresh session, with fresh settings of its own.

    Every argument is optional, and each omission means "same as today":
    no api_key means the key comes from .env as it always has, no log_path
    means the shared progress log, no session_id means a generated one.
    `write_log_file=False` keeps no log file at all: the events then live
    only in the session's stream (agents/event_stream.py), which is all a
    front end reads.

    A WEB SERVICE WOULD PASS ALL THREE — that is what this is for: that
    user's own key, that user's own log file, that user's own id. The
    settings are always fresh rather than shared, which is the point: one
    person's slider cannot reach another person's agents, because they are
    not looking at the same object.
    """
    # Imported here rather than at the top of the file, deliberately:
    # agents/agent_settings.py logs a settings change through
    # agents/progress_log.py, which asks THIS module which session to log
    # to. Importing it at the top would therefore be a circular import
    # (session -> agent_settings -> progress_log -> session). Importing it
    # at the moment it is actually needed breaks that cycle, since by then
    # every module has finished loading.
    from agents.agent_settings import LiveSettings, recommended_for_keys

    return Session(
        session_id=session_id or uuid.uuid4().hex[:8],
        api_key=api_key,
        log_path=(log_path or DEFAULT_LOG_PATH) if write_log_file else None,
        settings=LiveSettings(recommended_for_keys()),
    )


# Who the code running right now is working for. "Context" here means the
# current thread (and, in a web service, the current request): each one reads
# and writes its own value, so two of them can never see each other's.
#
# None means "nobody set one" — which is the normal case for every terminal
# entry point, and is what current_session() turns into the process default.
_CURRENT_SESSION: contextvars.ContextVar = contextvars.ContextVar(
    "current_session", default=None
)

# The process-default session, built once on first use. This is what every
# terminal run uses, and why none of them had to change.
_default_session: Optional[Session] = None
_default_session_lock = threading.Lock()


def current_session() -> Session:
    """
    The session the code calling this is working for.

    Returns whatever use_session() put in place for this thread, or — if
    nothing did — the one process-default session, which is the normal answer
    for a terminal run.
    """
    session = _CURRENT_SESSION.get()
    if session is not None:
        return session

    global _default_session
    # Locked because two threads could reach this at the same moment and
    # both build a default — leaving two "the" default sessions with
    # separate settings, i.e. the exact confusion this file exists to
    # prevent. Checked twice: once cheaply outside the lock (the answer
    # almost always already exists), once inside it, where the answer can't
    # change underneath us.
    if _default_session is None:
        with _default_session_lock:
            if _default_session is None:
                _default_session = new_session(session_id="default")
    return _default_session


@contextlib.contextmanager
def use_session(session: Session) -> Iterator[Session]:
    """
    Work as `session` for as long as this block runs.

    Everything called inside the block — however deep, including emit() and
    the model backend — sees this session rather than the process default.
    Outside the block, nothing changed.

    THIS MUST BE ENTERED ON THE THREAD THAT DOES THE WORK, not on the one
    that starts it: a new thread does not inherit the session of whoever
    started it (that is exactly what makes two threads independent). So
    ui/app.py enters it at the top of its pipeline thread rather than
    before launching it. Getting this wrong is not silently broken — the
    thread would simply see the process default, which is what it saw
    before this file existed.
    """
    token = _CURRENT_SESSION.set(session)
    try:
        yield session
    finally:
        # Restores whatever was in place before, rather than clearing it —
        # so a session used inside another session's block puts the outer
        # one back, instead of quietly dropping everyone back to the default.
        _CURRENT_SESSION.reset(token)
