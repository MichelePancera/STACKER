"""
The one road (issue #46, docs/one_road.md): every question's Planner starts
here, whichever way the person came in (New question, Change with the AI, an
issue's Start working on this, Carry on with the AI). The batch's scheduler
(agents/batch.py) starts the Planners of a batch itself, through the same
PlannerHost, and follows both kinds the same way.

THE CONTRACT. start_question(Start) -> Started. In: the bank, the question, its
draft (none yet for a new question: its Planner's first step makes it), its
issue (0: none), the first message and who sends it. Out: the Planner's sitting
and the work item that holds the question. Nothing here knows the web app: the
Planners run behind batch.PlannerHost (the web app's run host).

WHO HOLDS A QUESTION. On every computer: the draft's mark on GitHub
(agents/draft_mark.py), a colleague's assistant writing it. On this one: the
work item with a question on the same draft, else a running batch with a
question on the same sub-issue. A question held by an item
whose Planner is working is refused (AlreadyWorking), and so is one a batch
hasn't started yet (the batch starts it). One whose Planner ended (kept,
stopped, crashed, lost to a restart) starts again in the same item, on the same
draft. Anything else becomes an item of one (`single`): no orchestrator, trial,
cross-check or request closing, and Build it is pressed in its own
conversation, as before (docs/one_road.md, the three conditions).
"""

import threading
import uuid
from dataclasses import dataclass
from typing import Callable, Optional

from agents import batch as batches
from agents import draft_mark
from agents.progress_log import emit


class AlreadyWorking(ValueError):
    """The question is someone's already: its Planner works on it, or its batch will start it. In words."""


@dataclass
class Start:
    bank_name: str
    path: str                      # the question (a new one: where it will be saved)
    first_message: str
    branch: str = ""               # its draft; "" when its Planner's first step makes it
    mode: str = "NEW"              # NEW, or EDIT for a question already in the bank
    issue: int = 0                 # the issue it answers; 0 for none (condition 2: none required)
    title: str = ""                # what to call it until its question has a name
    sender: str = "person"         # who the first message is from: "person", or "orchestrator"
    change: bool = False           # Change with the AI: a fresh draft on a question already in the bank
    owner: tuple = ()              # (account id, workspace id); () for the app's own
    go_on: bool = False            # the person asked for the finished question: no stop at the plan (batch.go_on)
    replacing: str = ""            # the sitting this one replaces in its conversation (stopped by joining it)
    before_start: Optional[Callable[[str], None]] = None  # given the sitting's id before its first message
    pipeline: str = ""             # the way of working picked for it (agents/modes.py); "": the pipeline in use


@dataclass
class Started:
    sitting: str
    batch_id: str
    position: int


_ENDED = ("finished", "stopped", "crashed")


def holder(bank_name: str, branch: str = "", issue: int = 0) -> Optional[tuple]:
    """(item, position) holding the question: by its draft, else a running batch by its sub-issue; None for none."""
    items = [b for b in batches.store().all() if b.bank_name == bank_name and b.state != batches.DISCARDED]
    if branch:
        for item in items:
            for position, q in enumerate(item.questions, start=1):
                if q.branch == branch and not q.discarded and q.outcome != batches.ADDED:
                    return item, position
    if issue:
        for item in items:
            if item.single or item.state != batches.RUNNING:
                continue
            for position, q in enumerate(item.questions, start=1):
                if q.issue == issue and not q.discarded and q.outcome != batches.ADDED:
                    return item, position
    return None


def _busy(item, position: int, host, replacing: str = "") -> str:
    """Why the question can't be started here now, in words; "" when it can."""
    q = item.question(position)
    if q.sitting and q.sitting != replacing and not q.outcome:
        view = host.planner(q.sitting) if host is not None else None
        if view is not None and view.get("state") not in _ENDED:
            if item.single:
                return ("An assistant is already working on this draft in another conversation. "
                        "Carry on there, or stop it first. Nothing was started.")
            return (f"This is question {position} of the batch for issue #{item.issue}, and its Planner is "
                    f"working on it. Open it from the batch's page. Nothing was started.")
    if not item.single and not q.sitting and not q.outcome and item.state in (batches.DRAFT, batches.RUNNING):
        return (f"This is question {position} of the batch for issue #{item.issue}, which starts it. "
                f"Open the batch's page. Nothing was started.")
    return ""


def check(bank_name: str, branch: str = "", issue: int = 0, host=None) -> Optional[dict]:
    """
    Before making a draft (an issue's Start working on this): AlreadyWorking when
    the question is held and busy; the draft to carry on when it is held and
    free ({"branch", "path"}), so no second one is made (issue #44); None when
    nobody holds it.
    """
    host = host or batches.planner_host()
    held = holder(bank_name, branch, issue)
    if held is None:
        return None
    item, position = held
    why = _busy(item, position, host)
    if why:
        raise AlreadyWorking(why)
    q = item.question(position)
    return {"branch": q.branch, "path": q.path} if q.branch else None


def start_question(start: Start, host=None) -> Started:
    """Start the question's Planner, in the item that holds it or in one of its own (see the module docstring)."""
    host = host or batches.planner_host()
    if host is None:
        raise RuntimeError("Planners run only in the app.")
    store = batches.store()
    # This computer first (fast), then every computer: the draft's mark on GitHub (agents/draft_mark.py),
    # taken outside the store's lock, which the scheduler shares; the local check is made again below.
    with store.lock:
        held = holder(start.bank_name, start.branch, start.issue)
        if held is not None:
            why = _busy(*held, host, start.replacing)
            if why:
                raise AlreadyWorking(why)
    root, marked = _claim_mark(start.bank_name, start.branch)
    try:
        return _start(start, host, store, marked)
    except BaseException:
        if marked:
            draft_mark.release(root, start.branch)
        raise


def _claim_mark(bank_name: str, branch: str) -> tuple:
    """(the bank's folder, whether this start took the draft's mark); AlreadyWorking when a colleague's assistant holds it."""
    if not branch:
        return "", False  # a new question: the scheduler marks its draft once the Planner has made it
    try:
        root = batches._bank(bank_name).path
    except (ValueError, KeyError):
        return "", False
    already = bool(draft_mark.kept_line(root, branch))
    words = draft_mark.claim(root, branch, log=lambda text: emit("pipeline", "draft_mark", text, console=False))
    if words:
        raise AlreadyWorking(words)
    return root, not already and bool(draft_mark.kept_line(root, branch))


def _start(start: Start, host, store, marked: bool) -> Started:
    with store.lock:  # two starts on one draft at once: only one finds it free
        held = holder(start.bank_name, start.branch, start.issue)
        if held is not None:
            item, position = held
            why = _busy(item, position, host, start.replacing)
            if why:
                raise AlreadyWorking(why)
            q = item.question(position)
            q.sitting, q.outcome, q.ended_at, q.problem, q.ended_why = "", "", "", "", ""
            q.approved = q.build_sent = q.add_failed = False
            if item.single and item.paused == "restart":
                item.paused = ""  # its only conversation was the one lost
            if item.state == batches.ENDED:
                item.state = batches.RUNNING
            if item.single:
                item.go_on = start.go_on
                item.pipeline = start.pipeline or item.pipeline
        else:
            q = batches.BatchQuestion(title=start.title or _name_of(start.path), issue=start.issue,
                                      mode=start.mode, path=start.path, branch=start.branch)
            item = batches.Batch(id=uuid.uuid4().hex[:12], bank_name=start.bank_name, issue=start.issue,
                                 title=q.title, created_at=batches._now(), state=batches.RUNNING,
                                 started_at=batches._now(), single=True, go_on=start.go_on, pipeline=start.pipeline,
                                 questions=[q])
            position = 1
        q.run_id = q.run_id or uuid.uuid4().hex[:12]
        q.started_at, q.person_mark = batches._now(), 0
        if marked:
            q.mark_at = batches._now()  # the scheduler renews it from here, and removes it when the Planner stops
        store.save(item)
        try:
            sitting = host.start_planner(batches.PlannerStart(
                start.bank_name, start.path or q.path, start.branch or q.branch, start.first_message, q.run_id,
                sender=start.sender, change=start.change, owner=start.owner, before_start=start.before_start,
                pipeline=item.pipeline))
        except Exception as problem:
            if held is None:
                store.remove(item.id)  # nothing started: no item left behind
            else:
                q.started_at, q.problem = "", f"Its Planner couldn't start: {problem}"
                store.save(item)
            raise
        q.sitting = sitting
        store.save(item)
    batches.runner().ensure_running()
    return Started(sitting=sitting, batch_id=item.id, position=position)


# --- The Guide's hand-over (the chat's road) ----------------------------------------------------------
#
# When the Guide hands a question to the Planner (start_work_on_question), the app starts that
# Planner here, in a sitting of its own in the same conversation, and the Guide's sitting ends
# (agents/planned_authoring.py's router asks question_starter()). A session with none (the dev UI,
# the command line) keeps the Planner in its own sitting, as before. Kept per session: each Guide
# sitting has its own conversation to join.
_starters: dict = {}  # session id -> starter, the newest last
_starters_lock = threading.Lock()
_STARTERS_KEPT = 500  # a sitting's starter is dropped after this many newer ones: it ended long before


def set_question_starter(session, starter: Callable) -> None:
    """Where this Guide sitting's questions start: `starter(decision)` answers the Planner's sitting id."""
    with _starters_lock:
        _starters[session.session_id] = starter
        while len(_starters) > _STARTERS_KEPT:
            del _starters[next(iter(_starters))]


def question_starter() -> Optional[Callable]:
    """The current session's starter, None when its questions stay in its own sitting."""
    from agents.session import current_session
    try:
        session = current_session()
    except Exception:  # noqa: BLE001 - no session: no app around it
        return None
    with _starters_lock:
        return _starters.get(getattr(session, "session_id", None))


def _name_of(path: str) -> str:
    """A question's name from its file, until it has one of its own: "algebra/eigen_2x2.xml" -> "Eigen 2x2"."""
    stem = (path or "").replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]
    return " ".join(stem.replace("_", " ").replace("-", " ").split()).capitalize()
