"""
Which question run the code running right now belongs to (log 2026-10-22, end of day).

WHY: the cost journal (agents/pipeline_usage_log.py) tagged each call only with
its sitting (process + session) since 2026-10-13. A sitting can work on several
questions (the Concierge hub today; the batch orchestrator's parallel runs next,
docs/batch_work_plan.md), and a batch's spending cap and per-question cost need
each call tied to its own question run.

HOW: a context variable, like agents/session.py's current session and
agents/run_control.py's Stop, so each thread has its own. use_run() is entered at
the top of one question's session (agents/planned_authoring.py
_run_one_question_session); a call made outside any run (a Concierge turn) has
run id "" and question "". Like those two, it must be entered ON THE THREAD THAT
DOES THE WORK: a new thread doesn't inherit it.
"""

import contextlib
import contextvars
import uuid
from dataclasses import dataclass
from typing import Iterator, Optional


@dataclass(frozen=True)
class QuestionRun:
    run_id: str
    question: str


_CURRENT_RUN: contextvars.ContextVar = contextvars.ContextVar("current_question_run", default=None)


def current_run() -> Optional[QuestionRun]:
    """The question run the calling code belongs to, or None outside any."""
    return _CURRENT_RUN.get()


@contextlib.contextmanager
def use_run(question: str, run_id: Optional[str] = None) -> Iterator[QuestionRun]:
    """Work as one question run (a new id unless one is given) for as long as this block runs."""
    run = QuestionRun(run_id=run_id or uuid.uuid4().hex[:12], question=question or "")
    token = _CURRENT_RUN.set(run)
    try:
        yield run
    finally:
        _CURRENT_RUN.reset(token)


def set_run_question(question: str) -> None:
    """Name the question once it is known (a new question's path is settled after the run starts)."""
    run = _CURRENT_RUN.get()
    if run is not None and question and run.question != question:
        _CURRENT_RUN.set(QuestionRun(run_id=run.run_id, question=question))
