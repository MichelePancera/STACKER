"""
A batch: one request that asks for several questions, run together, one
Planner for each question (batch work plan, session 5; issue #15; the design
is Michele's, log 2026-10-22 "near midnight", point 3, with Claude's points he
approved).

THE AGENT TALKS, THE CODE RUNS (standing principle #2: orchestration in its own
module). The orchestrator agent (agents/orchestrator.py) agrees the list of
questions and the shared brief with the person, steers the Planners and answers
"how is it going". Everything else is here, in code: which Planners run, the
limits, the order, the approvals, the status, the closing.

WHAT A BATCH IS: a request (a GitHub issue of the bank) and its questions, one
sub-issue each. The list comes from the request's sub-issues, or the
orchestrator proposes it and the sub-issues are made when the person says yes
(start(): starting the batch is asking for them, and for their drafts). Each
question gets its own draft (a branch and its pull request, "Closes #sub") and
its own Planner conversation, a sitting like any other.

KEPT ON DISK, one JSON file per batch (BATCHES_DIR, experiments/batches by
default; the desktop app's data folder): a restart loses the Planners'
conversations (they live in the server's process) but not the batch, nor any
draft. After a restart the batch is paused ("restart") until the person
resumes it; each unfinished question's Planner then starts again on its draft,
where its plan file left off.

THE RULES THE CODE KEEPS (Michele's decisions, 2026-10-22):
- At most max_runs() Planners at once (6 by default, BATCH_MAX_RUNS, Settings).
- A question that follows another waits until that one's plan is locked, then
  starts with that plan in its first message.
- Every plan waits for the person's approval (decision 9): approve(), from the
  batch's page, one, several or all. Never adding to the bank: that stays the
  person's, in the question's own conversation.
- Unless the person said the batch may go on by itself (go_on, chosen when it starts or on its page;
  Michele, 2026-12-28: one approval may start every build). Then each plan builds as soon as it is ready,
  and a build whose students found real problems is fixed and built again, at most
  AUTO_FIXES_PER_QUESTION times; what is left then waits for the person. The first build still goes alone.
- Adding to the bank is always the person's: in the question's own conversation, or for every question
  that passed at once (add_passed), one after the other. A question with anything left to decide stays.
- An approval is for the plan the person saw: the page sends each plan's
  version (how many times its conversation saved a plan) and approve()
  refuses one that changed since (fix session of 2026-10-22, A13).
- In a batch of more than SMALL_BATCH questions, or one whose plans the person
  approves, the first approved plan builds alone. The others wait until its build
  reaches its review having passed STACK's checks; if it didn't pass, they wait
  for the person (release()). The trial-run lesson of 2026-10-13. A first
  build that never ran (its Planner answered Build it without locking the
  plan, or a restart lost it) is no trial: the next approved plan builds alone
  instead (A1).
- No spending cap (Michele, 2026-11-01: "let's not have caps in general for
  money or tokens, but cap automatic loops"). The euro cap of 2026-10-23
  (decision 4) and its pause are gone; the loops that run with nobody in them
  are capped where they run (agents/planning_session.py's MAX_ROUNDS_ALONE).
- The person's word wins: once the person writes to a Planner, the
  orchestrator can't message it until the person hands it back (hand_back()).
  A Planner started again (Resume) starts with nobody's word on it (A2).
- The list's sub-issues are the request's own: a number that isn't an open
  sub-issue of the request is refused, and a question without one takes the
  open sub-issue of the same title before start() files a new one (R2).
- The request closes when every question is in the bank. A discarded one is
  not done, so the request then stays open.
- The person can abandon the batch (abandon(); the orchestrator's
  abandon_batch, Michele, 2026-10-23: "abandon this run, delete the
  branches"): every Planner stops at once; each draft not in the bank is
  closed and its branch deleted, and the sub-issues and the request closed as
  not planned, each only if the person asked for it. The scheduler does the
  GitHub part once that question's Planner has stopped, so a Planner still
  finishing its step never pushes to a branch just deleted.

STATUS COMES FROM THE CODE, never the agent's memory: each question's stage,
how long it has been in it, and while its Planner works, what it is doing now
(agents/run_status.py's activity line). The page and the orchestrator read the
same view(). No cost per question and no running total (Michele, 2026-10-23:
not on the page, not in the orchestrator's words).

THE CROSS-CHECK (Michele, 2026-10-22: "the orchestrator should review all of
the final comments of the planners and see if they fit the overall plan").
Each question's final review comments are kept on it in the batch's file,
read from its sitting's records (note_review): what its Planner said at the
review, the round, whether the build passed, the marks to confirm and the
students' findings with their verdicts, and where it stands (ready for the
person's review, in the bank, ...). A later round's review replaces it. Once
every question not discarded has its final review, the code gives the
orchestrator one turn with them all, the shared brief and each locked plan
(review_material), in its chat; a new round on any question makes it due
again once all are final again. Only when its chat is open and waiting
(talk_opened(); the host's tell_orchestrator()): until then the page says it
waits. The person can ask for the same material at any time (read_reviews).

ONE ROAD (issue #46, docs/one_road.md): a question started on its own (New
question, an issue's Start working on this, Carry on with the AI) is an item of
one here too (`single`), started by agents/work.py and followed by the same
scheduler. The batch pages, the batch list and for_issue() see only batches.

WHERE THE PLANNERS RUN: behind PlannerHost, an interface; the web app's
server implements it over its run host (webapp/server/batch_routes.py), so
nothing here imports the web app.

THE SCHEDULER'S THREAD (BatchRunner) makes the drafts and starts the Planners,
never a request: Start returns at once, and its first step runs there (A5). A
step that fails is kept on the batch (scheduler_problem) for the page (A7); a
draft is saved before its Planner starts, so a failure there never makes a
second draft (A6).
"""

import datetime
import json
import os
import re
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from typing import Callable, Optional

from agents import planner_verdict
from agents.pipeline_usage_log import journal_totals_since
from agents.progress_log import emit
from agents.whole_files import replace_whole

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BATCHES_DIR_ENV = "BATCHES_DIR"
DEFAULT_BATCHES_DIR = os.path.join(_PROJECT_ROOT, "experiments", "batches")
MAX_RUNS_ENV, DEFAULT_MAX_RUNS = "BATCH_MAX_RUNS", 6

# --- A batch's states ----------------------------------------------------------------------
DRAFT = "draft"          # the list is being agreed: nothing made yet
RUNNING = "running"
DONE = "done"            # every question in the bank; the request closed
ENDED = "ended"          # every question's conversation is over, not all in the bank: the request stays open
DISCARDED = "discarded"  # the person abandoned it (abandon()): its Planners stopped, its drafts and issues as they asked
BATCH_STATES = (DRAFT, RUNNING, DONE, ENDED, DISCARDED)

# --- A question's stages, in plain words for the page and the orchestrator --------------------
WAITING, QUEUED, PROBLEM = "waiting", "queued", "problem"
PLANNING, PLAN_READY, APPROVED = "planning", "plan_ready", "approved"
# Its Planner asked the person something before saving any plan, and waits: without this stage the row
# said "Planning" as if it worked, and the plan never came (Michele, 2026-12-03).
YOUR_REPLY = "your_reply"
BUILDING, REVIEW = "building", "review"
ADDED, KEPT, ABANDONED, STOPPED, CRASHED, INTERRUPTED = "added", "kept", "abandoned", "stopped", "crashed", "interrupted"
OUTCOMES = (ADDED, KEPT, ABANDONED, STOPPED, CRASHED)
STAGE_WORDS = {
    WAITING: "Waiting for the plan it follows",
    QUEUED: "Not started yet",
    PROBLEM: "Couldn't start",
    PLANNING: "Planning",
    YOUR_REPLY: "Waiting for your reply",
    PLAN_READY: "Plan ready for you",
    APPROVED: "Builds after the first one",
    BUILDING: "Building",
    REVIEW: "Ready for your review",
    ADDED: "In the bank",
    KEPT: "Kept as a draft",
    ABANDONED: "Discarded",
    STOPPED: "Stopped",
    CRASHED: "Stopped on an error",
    INTERRUPTED: "Interrupted: the app restarted",
}

# The shared brief, kept in the request's own text between these lines, so every
# Planner reads it there (agents/issue_context.py gives each question's Planner
# its issue and the issue's parent) and the person can edit it like any request.
BRIEF_START = "<!-- batch brief: start -->"
BRIEF_END = "<!-- batch brief: end -->"
BRIEF_HEADING = "### Shared brief for every question of this request"

# The batch plan (Michele, 2026-11-26: "a plan for batches, that the planners for the questions then read",
# editable like a question's plan, approved by the person): kept in the batch's file, where the page reads it,
# and in the request's own text between these lines, where colleagues and every Planner read it. It replaces
# the shared brief (BRIEF_START), which an older batch may still have. Its shape, for the code to find each
# question's part: what every question shares first, then one row per question headed "Q1 ...", "Q2 ...".
PLAN_START = "<!-- batch plan: start -->"
PLAN_END = "<!-- batch plan: end -->"
PLAN_HEADING = "### Batch plan for every question of this request"
_PLAN_ROW = re.compile(r"^[ \t]*(?:#+[ \t]*)?(?:\*\*)?Q(\d+)\b", re.MULTILINE)
# A row's documents: "Source: shared/unit8.pdf, pages 12-14" (one line, any number of them).
_SOURCE_LINE = re.compile(r"^[ \t]*[-*]?[ \t]*sources?[ \t]*:[ \t]*(.+)$", re.IGNORECASE | re.MULTILINE)
PLAN_LINES = (
    "\n\nThe batch plan, as the person approved it: what every question shares:\n{shared}"
    "\n\nThis question's row:\n{row}"
)
SOURCES_LINE = ("\n\nThe batch works from these documents: {names}. Read this question's pages with read_material, "
                "as its row names them.")

# The Coordinator's check of the plans while they are made (Michele, 2026-11-26: "the coordination should be
# automated unless the user intervenes"), capped as every loop with nobody in it is (2026-11-01).
AUTO_CHANGES_PER_QUESTION = 2   # the Coordinator's changes sent to one Planner by itself; then they wait for the person
PLAN_CHECKS_PER_QUESTION = 2    # the batch's automatic checks, at most this many times its questions
SMALL_BATCH = 6                 # that goes on by itself: every plan builds as soon as it is ready, none waits for the first
MAX_BUILDS_ALONE = 4            # and never more builds than this without the person: the students always find something
AUTO_ANSWERS_PER_QUESTION = 1   # one that goes on by itself: "you decide" to a Planner that asks all the same, then it waits
YOU_DECIDE = "You decide what is still open, say what you assumed, and write the plan."  # BatchPage.tsx's You decide too
# A question that has cost this much isn't sent back by itself again: it waits in its review, for the person to say.
# Never a stop: the dearest of the 47 questions on record had cost $1.23, the usual one $0.45 (Michele, 2026-12-29).
ASK_ABOVE_USD = 3.0
AUTO_FIXES_PER_QUESTION = 2     # a batch that goes on by itself: fixes of what the students found, then the person decides
COORDINATION_KEPT = 30          # the Coordinator's notes kept on the batch for its page

# What a Planner of the batch reads first (from the orchestrator, marked as such).
FIRST_MESSAGE = (
    "Issue #{issue}: {title}{body}\n\n"
    "This question is one of {count} in the batch for issue #{parent} ({parent_title}); "
    "the request's shared brief applies to every one of them."
)
FOLLOWS_LINE = "It follows #{issue} ({title}), whose plan is locked:\n{plan}"


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


def max_runs() -> int:
    """How many questions' Planners may run at once (BATCH_MAX_RUNS; Settings > Assistants)."""
    try:
        return max(1, int(os.environ.get(MAX_RUNS_ENV) or DEFAULT_MAX_RUNS))
    except ValueError:
        return DEFAULT_MAX_RUNS


@dataclass
class BatchQuestion:
    """One question of a batch, as kept on disk. Its stage is never stored: view() reads it from its sitting."""

    title: str
    issue: int = 0                 # its sub-issue; 0 until start() makes it
    body: str = ""                 # what the sub-issue says (for one not made yet: what it will say)
    mode: str = "NEW"              # NEW: a new question; EDIT: one already in the bank, at `path`
    path: str = ""                 # the question's path (for a NEW one, once its draft is made)
    follows: list = field(default_factory=list)  # the positions (1, 2, ...) of the questions it follows
    branch: str = ""               # its draft
    pr_url: str = ""
    sitting: str = ""              # its Planner conversation
    run_id: str = ""               # its calls in the cost journal (agents/run_context.py)
    started_at: str = ""
    approved: bool = False         # the person approved its plan (decision 9)
    approved_drafts: int = 0       # how many plan saves its conversation had when approved: a later one undoes it
    build_sent: bool = False       # Build it was sent to its Planner
    locked_plan: str = ""          # its plan once locked: what a question that follows it starts with
    outcome: str = ""              # once its conversation is over: one of OUTCOMES
    ended_at: str = ""
    person_mark: int = 0           # the person's commands to its Planner when it was last handed back
    problem: str = ""              # why its draft or its Planner couldn't start
    review: dict = field(default_factory=dict)  # its final review comments, from its sitting (note_review)
    add_failed: bool = False       # the person pressed Add to bank and its conversation crashed before the merge
    approved_by: str = ""          # "orchestrator" when it pressed Build it (press_build_it), else the person
    discarded: bool = False        # the batch was abandoned and this question's draft and sub-issue dealt with as asked
    # The orchestrator's cross-check: what it suggests changing in this question (suggest_changes), and
    # when the person (or the orchestrator, on the person's word) sent it to the Planner (issue #45).
    suggested: str = ""
    suggested_at: str = ""
    suggestion_sent_at: str = ""
    # Changes the person sent before its Planner had started (send_suggestion): its first message ends with them.
    asked_before_start: str = ""
    # When this computer last set the draft's mark on GitHub (agents/draft_mark.py), "" while it holds none.
    mark_at: str = ""
    # Why its conversation stopped on an error, in the words the person reads (a colleague's save first, ...).
    ended_why: str = ""
    named: bool = False            # one on its own: `title` is the name its Planner gave it, not the start of the request
    # How many changes the Coordinator sent this question's Planner by itself, checking the plans (send_changes).
    auto_changes: int = 0
    # A batch that goes on by itself: how many times what the students found was sent to be fixed (_fix_found).
    auto_fixes: int = 0
    auto_answers: int = 0          # and how many times its Planner's question was answered "you decide" (_step)
    # Add all that passed (add_passed): "" | "asked" (its turn comes) | "sent" (its merge is under way), and why
    # it didn't go in, when it was refused.
    adding: str = ""
    add_refused: str = ""


@dataclass
class Batch:
    id: str
    bank_name: str
    issue: int
    title: str
    created_at: str
    state: str = DRAFT
    category: str = ""             # where new questions go in the bank ("" = its top)
    paused: str = ""               # "" | "restart"
    trial: int = 0                 # the position of the first approved plan, built alone
    trial_released: bool = False
    started_at: str = ""
    orchestrator_run: str = ""     # the orchestrator's own calls in the journal
    closed_request: bool = False
    # The orchestrator's cross-check (see THE CROSS-CHECK below): which set of final reviews waits
    # for it, which one it was last given, and when.
    cross_check_due: str = ""
    cross_check_done: str = ""
    cross_check_at: str = ""
    # The scheduler's last step that failed, in words, and when; "" once a step goes through (A7).
    scheduler_problem: str = ""
    scheduler_problem_at: str = ""
    # When GitHub was last asked whether the drafts of questions not in the bank were merged
    # elsewhere since (notice_merges).
    merges_checked_at: str = ""
    # Abandoned (abandon()): when, and what the person asked to go with it on GitHub.
    abandoned_at: str = ""
    delete_drafts: bool = False
    close_issues: bool = False
    # One question started on its own (agents/work.py, the one road, issue #46): the scheduler follows it
    # like any batch's, with no orchestrator, trial, cross-check or request to close, and no page.
    single: bool = False
    # The way of working picked for it (agents/modes.py): a pipeline's name; "": the pipeline in use.
    pipeline: str = ""
    # The batch plan (PLAN_START): its text, how many times it was saved, by whom last, and the version the
    # person approved (0: none). An approval holds only for the version the person saw, as for plans (A13).
    plan_text: str = ""
    plan_version: int = 0
    plan_by: str = ""
    plan_approved: int = 0
    # An approval the Coordinator's open chat was busy for (tell_plan_approved): the version still to tell it
    # at a tick (0: nothing waits). Kept only while that chat is open; the next talk reads the plan anyway.
    plan_approval_untold: int = 0
    # The documents the batch works from (agents/materials.py names: "shared/...", "private/..."), if any.
    sources: list = field(default_factory=list)
    # The Coordinator's check of the plans while they are made: on unless the person switched it off; which
    # set of plans waits for it, which one it last checked, how many times it ran, and what it did.
    auto_coordinate: bool = True
    # The person let it go on by itself: each plan builds once ready, what the students find is fixed (module docstring).
    go_on: bool = False
    plan_check_due: str = ""
    plan_check_done: str = ""
    plan_checks: int = 0
    coordination: list = field(default_factory=list)   # [{"at", "text"}], newest last
    questions: list = field(default_factory=list)

    def question(self, position: int) -> BatchQuestion:
        """The question at `position` (1, 2, ...); ValueError for none."""
        if not 1 <= position <= len(self.questions):
            raise ValueError(f"The batch has no question {position}: it has {len(self.questions)}.")
        return self.questions[position - 1]


def _from_dict(data: dict) -> Batch:
    questions = [BatchQuestion(**{k: v for k, v in q.items() if k in BatchQuestion.__dataclass_fields__})
                 for q in data.get("questions") or []]
    fields = {k: v for k, v in data.items() if k in Batch.__dataclass_fields__ and k != "questions"}
    return Batch(**fields, questions=questions)


# --- On disk -----------------------------------------------------------------------------------

_SAFE_ID = re.compile(r"[a-f0-9]{12}")


class BatchStore:
    """
    Every batch, one JSON file each in `folder`. One lock for every change
    (`lock`): the scheduler's thread, the routes, the orchestrator's tools and
    the runs' threads all write here, and a change is load,
    change, save. Every read and write of a file also takes a short lock of its
    own (`_files`): on Windows a file can't be replaced while another thread
    has it open, nor opened in the instant it is replaced (found by the full
    suite, 2026-10-22), so the two never overlap in this process. Reading
    doesn't wait for a change in progress (the scheduler may hold `lock` while
    it makes a draft on GitHub); it reads the batch as last saved.
    """

    def __init__(self, folder: str):
        self.folder = folder
        self.lock = threading.RLock()
        self._files = threading.Lock()
        # Each file as last read, by its size and time: the scheduler lists every item every few
        # seconds, and since the one road (issue #46) every question started is one, so an unchanged
        # file is not parsed again. A copy is handed out each time: callers change what they load.
        self._read: dict = {}

    def _path(self, batch_id: str) -> str:
        if not _SAFE_ID.fullmatch(batch_id or ""):
            raise KeyError(batch_id)
        return os.path.join(self.folder, f"{batch_id}.json")

    def load(self, batch_id: str) -> Batch:
        """The batch; KeyError when there is none."""
        path = self._path(batch_id)
        try:
            with self._files:
                stamp = os.stat(path)
                key = (stamp.st_mtime_ns, stamp.st_size)
                kept = self._read.get(path)
                if kept is None or kept[0] != key:
                    with open(path, encoding="utf-8") as f:
                        kept = (key, json.load(f))
                    self._read[path] = kept
                data = kept[1]
        except FileNotFoundError:
            raise KeyError(batch_id) from None
        return _from_dict(json.loads(json.dumps(data)))

    def save(self, batch: Batch) -> None:
        with self.lock:
            os.makedirs(self.folder, exist_ok=True)
            path = self._path(batch.id)
            text = json.dumps(asdict(batch), indent=2, ensure_ascii=False)
            with self._files:
                with open(path + ".new", "w", encoding="utf-8") as f:
                    f.write(text)
                replace_whole(path + ".new", path)
                # Read again even when size and time look the same: Windows' clock moves every 16 ms, and two saves of one
                # length within them looked like one, so the later change was lost (0 -> 1, on GitHub's computers, 2026-12-31).
                self._read.pop(path, None)

    def update(self, batch_id: str, change: Callable[[Batch], object]):
        """Load the batch, change it, save it, under the one lock; answers what `change` answered."""
        with self.lock:
            batch = self.load(batch_id)
            answer = change(batch)
            self.save(batch)
            return answer

    def all(self) -> list:
        """Every batch, newest first."""
        if not os.path.isdir(self.folder):
            return []
        batches = []
        for name in os.listdir(self.folder):
            if name.endswith(".json"):
                try:
                    batches.append(self.load(name[:-5]))
                except (KeyError, ValueError, TypeError):
                    continue  # not one of ours, or half written by a crash: left alone
        return sorted(batches, key=lambda b: b.created_at, reverse=True)

    def batches(self) -> list:
        """Every batch, newest first, without the questions started on their own (`single`)."""
        return [b for b in self.all() if not b.single]

    def remove(self, batch_id: str) -> None:
        """Forget an item (a question started on its own that a batch took over: agents/work.py)."""
        with self.lock, self._files:
            path = self._path(batch_id)
            self._read.pop(path, None)
            try:
                os.remove(path)
            except FileNotFoundError:
                pass

    def for_issue(self, bank_name: str, issue: int) -> Optional[Batch]:
        """The batch of this request, the newest one still going (or the newest of all)."""
        mine = [b for b in self.batches() if b.bank_name == bank_name and b.issue == issue]
        going = [b for b in mine if b.state in (DRAFT, RUNNING)]
        return (going or mine or [None])[0]


_stores: dict = {}
_stores_lock = threading.Lock()


def store() -> BatchStore:
    """The store in BATCHES_DIR (read each time: tests and the desktop app point it elsewhere)."""
    folder = os.environ.get(BATCHES_DIR_ENV) or DEFAULT_BATCHES_DIR
    with _stores_lock:
        if folder not in _stores:
            _stores[folder] = BatchStore(folder)
        return _stores[folder]


# --- Where the Planners run ----------------------------------------------------------------------


@dataclass
class PlannerStart:
    """What starting a question's Planner takes, from any road (a batch's scheduler, or agents/work.py)."""

    bank_name: str
    path: str                      # the question (a new one: where it will be saved)
    branch: str                    # its draft; "" for a new question, whose Planner's first step makes it
    first_message: str
    run_id: str                    # its calls in the cost journal (agents/run_context.py)
    sender: str = "orchestrator"   # who the first message is from: "orchestrator", "person", or "guide" (its hand-over)
    change: bool = False           # Change with the AI: a fresh draft on a question already in the bank
    owner: tuple = ()              # (account id, workspace id) of the person; () for the app's own
    before_start: Optional[Callable[[str], None]] = None  # given the sitting's id before its first message
    pipeline: str = ""             # the way of working picked for it (agents/modes.py); "": the pipeline in use


class PlannerHost:
    """
    What a batch needs from wherever Planner conversations run. The web app's
    server implements it over its run host (webapp/server/batch_routes.py);
    tests pass a stand-in. A Planner is a sitting, named by its id.
    """

    def start_planner(self, start: PlannerStart) -> str:
        """Start a Planner as `start` says. Answers the sitting's id."""
        raise NotImplementedError

    def planner(self, sitting_id: str) -> Optional[dict]:
        """
        The sitting as the batch reads it, None when the host has no such
        sitting (the app restarted): {"state" (the run host's), "prompt_kind",
        "conversation" (webapp/server/run_host.py's conversation_state),
        "records", "person_commands" (how many commands the person sent it),
        "activity" (what it is doing, in the chat's words, while it works)}.
        """
        raise NotImplementedError

    def send(self, sitting_id: str, text: str) -> str:
        """The orchestrator's words to the Planner: a message when it waits for one, else a note it reads
        at its next step. Answers "message" or "note"; ValueError when the sitting can take neither."""
        raise NotImplementedError

    def approve_plan(self, sitting_id: str, by: str = "person") -> bool:
        """Build it, for a Planner waiting while it plans; False when it isn't waiting right now. `by`: who pressed it."""
        raise NotImplementedError

    def fix_found(self, sitting_id: str, text: str) -> bool:
        """What the students found, to its Planner at the review, sent by the batch; False when it isn't waiting there."""
        raise NotImplementedError

    def answer_alone(self, sitting_id: str, text: str) -> bool:
        """The code's answer to a Planner that asked something in a question that goes on by itself; False when it isn't waiting."""
        return False

    def add_to_bank(self, sitting_id: str) -> str:
        """The person's Add to bank for the review open now: "" when it is on its way, else why it can't."""
        raise NotImplementedError

    def stop_planner(self, sitting_id: str) -> None:
        """Stop the Planner, as the person's Stop does: it ends after the step it is in. Harmless when it is over."""
        raise NotImplementedError

    def tell_as_person(self, sitting_id: str, text: str) -> bool:
        """The person's own message to a Planner waiting for them (a click on the batch's page sent it);
        False when it isn't waiting for the person right now."""
        return False

    def tell_orchestrator(self, batch_id: str, text: str, event: str = "batch_cross_check", line: str = "") -> bool:
        """The code's words to the batch's orchestrator, as a turn in its chat (the cross-check, an approval);
        the chat shows `line` as `event`. False when its chat isn't open and waiting for the person right now
        (then it is tried again later)."""
        return False


_host: Optional[PlannerHost] = None


def use_planner_host(host: Optional[PlannerHost]) -> None:
    """Where this process runs its Planners (the web app's server sets it when it starts)."""
    global _host
    _host = host


def planner_host() -> Optional[PlannerHost]:
    """None outside the web app: there, a batch can be planned but its Planners can't be started."""
    return _host


# The orchestrator's talk about each batch, while it is open: batch id -> its session
# (agents/orchestrator.py's run_orchestrator_session). The host finds its chat from it.
_talks: dict = {}
_talks_lock = threading.Lock()


def talk_opened(batch_id: str, session: object) -> None:
    """The orchestrator's chat about this batch is open: a cross-check waiting for it goes out at the next tick."""
    with _talks_lock:
        _talks[batch_id] = session
    try:
        due = bool(store().load(batch_id).cross_check_due)
    except KeyError:
        due = False
    if due:
        runner().ensure_running()


def talk_closed(batch_id: str, session: object) -> None:
    with _talks_lock:
        if _talks.get(batch_id) is session:
            del _talks[batch_id]


def talk_session(batch_id: str) -> Optional[object]:
    """The session of the orchestrator's open talk about this batch, None when none is open."""
    with _talks_lock:
        return _talks.get(batch_id)


# --- Reading a question's sitting ------------------------------------------------------------------

_ENDED_HOST_STATES = ("finished", "stopped", "crashed")


def _plans(records: list) -> list:
    """Every plan_saved record of the sitting, oldest first: (plan, locked, when). Their number tells one save from the next."""
    return [(str(r.get("plan") or ""), bool(r.get("locked")), r.get("timestamp") or "")
            for r in records if r.get("event") == "plan_saved"]


def plan_version(view: Optional[dict]) -> int:
    """Which plan the sitting shows now: how many times it saved one (0: none yet). The page sends it with an approval."""
    return len(_plans((view or {}).get("records") or []))


def locked_plan_in(records: list) -> str:
    """The sitting's newest locked plan, "" while none is locked."""
    locked = [plan for plan, is_locked, _ in _plans(records) if is_locked and plan.strip()]
    return locked[-1] if locked else ""


def _last_time(records: list, *events: str) -> str:
    for record in reversed(records):
        if record.get("event") in events:
            return record.get("timestamp") or ""
    return ""


def _outcome(view: dict) -> str:
    """How an ended sitting ended, as one of OUTCOMES."""
    conversation = view.get("conversation") or {}
    if conversation.get("added"):
        return ADDED
    if view.get("state") == "crashed":
        return CRASHED
    reason = str(conversation.get("outcome") or "")
    if reason.startswith("abandoned"):
        return ABANDONED
    if view.get("state") == "stopped" or not reason:
        return STOPPED
    return KEPT


def taken_over(question: BatchQuestion, view: Optional[dict]) -> bool:
    """The person has written to this Planner since the batch last had it: the person's word wins."""
    return bool(view) and int(view.get("person_commands") or 0) > question.person_mark


def stage_of(batch: Batch, position: int, view: Optional[dict]) -> tuple:
    """(stage, since): where the question is now and since when, from its sitting (see the module docstring)."""
    q = batch.question(position)
    if q.outcome:
        return q.outcome, q.ended_at
    if not q.sitting:
        if q.problem:
            return PROBLEM, ""
        if any(not batch.question(p).locked_plan for p in q.follows if 1 <= p <= len(batch.questions)):
            return WAITING, batch.started_at
        return QUEUED, batch.started_at
    if view is None:
        return INTERRUPTED, q.started_at
    records = view.get("records") or []
    if view.get("state") in _ENDED_HOST_STATES:
        return _outcome(view), _last_time(records, "question_session_ended") or q.started_at
    phase = (view.get("conversation") or {}).get("phase")
    if phase == "building":
        return BUILDING, _last_time(records, "round_start")
    if phase in ("review", "finishing"):
        return REVIEW, _last_time(records, "review_ready")
    drafted = _plans(records)
    waiting = view.get("state") == "waiting_for_user" and view.get("prompt_kind") == "chat"
    if q.build_sent:
        if not waiting:
            return BUILDING, _last_time(records, "plan_saved") or q.started_at
        # Build it was sent but the Planner is back, still planning: it didn't lock the plan
        # (it answered instead): the plan waits for the person again (tick() clears the approval).
        return PLAN_READY, (drafted[-1][2] if drafted else q.started_at)
    if drafted and waiting:
        # Approved holds only for the plan the person approved: a later save asks again.
        still_approved = q.approved and q.approved_drafts == len(drafted)
        return (APPROVED if still_approved else PLAN_READY), drafted[-1][2]
    if waiting and _planner_spoke_last(records):
        return YOUR_REPLY, _last_time(records, "message")
    return PLANNING, q.started_at


def _planner_spoke_last(records: list) -> bool:
    """
    The conversation's newest turn is the Planner's own message: it asked the
    person something and waits. A sitting just started also waits at a chat
    prompt, but its newest turn is the batch's first message (the orchestrator's),
    so it stays "Planning" until its Planner has spoken.
    """
    for record in reversed(records):
        if record.get("event") == "message" and record.get("agent") == "planner":
            return True
        event = str(record.get("event") or "")
        # The person's reply ("user"), or a message sent for someone (app_service.say_from: "<sender>_message").
        if (event == "message" and record.get("agent") == "user") or event.endswith("_message"):
            return False
    return False


# --- Each question's final review, and the cross-check --------------------------------------------------

# How much of what a Planner said at its review the batch keeps (the orchestrator reads it all at once).
_SAID_LIMIT = 4000


def _last_review_at(records: list) -> int:
    """Where the sitting's newest build review begins in its records, -1 for none (a translation's review isn't one)."""
    for index in range(len(records) - 1, -1, -1):
        record = records[index]
        if record.get("event") == "review_ready" and not record.get("translation"):
            return index
    return -1


def _review_key(q: BatchQuestion, at: int) -> str:
    """Which review this is: its sitting and its record's place there (a restarted sitting is another)."""
    return f"{q.sitting}:{at}"


def _review_settled(records: list, at: int, view: dict) -> bool:
    """The review at `at` is the question's last: no new build round after it (the person's Add to bank ends them)."""
    if (view.get("conversation") or {}).get("phase") in ("review", "finishing", "ended") \
            or view.get("state") in _ENDED_HOST_STATES:
        return True
    return any(r.get("event") == "done" for r in records[at + 1:])  # approved: a translation round may follow


def note_review(batch: Batch, position: int, view: Optional[dict]) -> None:
    """
    Keep the question's final review comments in the batch, from its sitting's
    records (never the agent's memory): once its Planner has finished its
    review turn (the sitting waits for the person, or has ended), what it said
    since the review began, the round, whether the build passed, the marks to
    confirm with their verdicts and the students' findings with theirs, and
    where the question stands. A later round's review replaces it.
    """
    q = batch.question(position)
    if not view:
        return
    records = view.get("records") or []
    at = _last_review_at(records)
    if at < 0 or not _review_settled(records, at, view):
        return
    waiting = view.get("state") == "waiting_for_user" and view.get("prompt_kind") == "chat"
    if not waiting and view.get("state") not in _ENDED_HOST_STATES:
        return  # its Planner is still writing (or a translation round runs): kept once it is done
    key = _review_key(q, at)
    started = records[at]
    said = "\n\n".join(str(r.get("message") or "").strip() for r in records[at + 1:]
                       if r.get("event") == "message" and r.get("agent") == "planner" and str(r.get("message") or "").strip())
    if len(said) > _SAID_LIMIT:
        said = said[:_SAID_LIMIT] + " (…)"
    open_review = (view.get("conversation") or {}).get("review")
    kept = q.review if q.review.get("key") == key else {}
    stage = stage_of(batch, position, view)[0]
    q.review = {
        "key": key, "round": started.get("round"), "build_passed": bool(started.get("build_passed")),
        "said": said or kept.get("said", ""),
        # The marks and findings with their verdicts as the open review shows them (the person's
        # marks, the Planner's verdicts and the person's overrules); kept from before once it closed.
        "observations": [dict(o) for o in (open_review or {}).get("observations") or []] if open_review
        else kept.get("observations", [dict(o) for o in started.get("observations") or []]),
        "findings": [dict(f) for f in (open_review or {}).get("findings") or []] if open_review
        else kept.get("findings", [dict(f) for f in started.get("findings") or []]),
        "status": STAGE_WORDS.get(stage, stage),
        "at": kept.get("at") or _now(),
    }


def _final(batch: Batch, q: BatchQuestion, view: Optional[dict]) -> Optional[bool]:
    """
    Whether the question has its final review: True, False (not yet), or None
    when it is left out of the cross-check (discarded, ended without a review,
    or couldn't start).
    """
    if q.outcome == ABANDONED:
        return None
    if q.outcome:
        return True if q.review else None
    if not q.sitting:
        return None if q.problem else False
    if not view:
        return False
    records = view.get("records") or []
    at = _last_review_at(records)
    return at >= 0 and q.review.get("key") == _review_key(q, at) and _review_settled(records, at, view)


def reviews_signature(batch: Batch, views: dict) -> str:
    """Which final reviews the cross-check is about ("2:s1:40|3:s4:12"), "" while any question isn't final yet."""
    keys = []
    for position, q in enumerate(batch.questions, start=1):
        final = _final(batch, q, views.get(q.sitting) if q.sitting else None)
        if final is False:
            return ""
        if final:
            keys.append(f"{position}:{q.review.get('key')}")
    return "|".join(keys)


def _cut(text: str, limit: int) -> str:
    text = str(text or "").strip()
    return text if len(text) <= limit else text[:limit] + " (…)"


def _review_lines(q: BatchQuestion) -> list:
    r = q.review
    lines = [f"Final review, round {r.get('round') or '?'}: the build "
             f"{'passed' if r.get('build_passed') else 'did not pass'} STACK's checks; now: {r.get('status')}."]
    lines.append("The Planner said:\n" + (r.get("said") or "(nothing)"))
    marks = r.get("observations") or []
    if marks:
        lines.append("Marks to confirm: " + "; ".join(
            f"test case {o.get('testcase')}, PRT {o.get('prt_name')} (entered {o.get('entered') or '?'}): "
            f"expected score {o.get('expected_score')}, got {o.get('observed_score')}"
            f" [{o.get('verdict') or 'not confirmed yet'}]" for o in marks))
    findings = r.get("findings") or []
    if findings:
        rows = []
        for f in findings:
            verdict = f.get("verdict") or f.get("planner_verdict") or "no verdict yet"
            reason = f" ({_cut(f.get('planner_reason'), 300)})" if f.get("planner_reason") else ""
            person = " (the person's word)" if f.get("person_verdict") else ""
            rows.append(f"{f.get('number')} ({f.get('student_title') or f.get('student') or 'a student'}): "
                        f"{_cut(f.get('what_happened'), 300)}; {_cut(f.get('why_wrong'), 300)} [{verdict}{person}]{reason}")
        lines.append("Students' findings:\n" + "\n".join(rows))
    return lines


def review_material(batch_id: str, host: Optional[PlannerHost] = None, brief: Optional[str] = None) -> str:
    """
    What the cross-check reads (and read_reviews answers): the shared brief,
    then each question with its locked plan and its final review comments, or
    why it has none. `brief`: the request's brief when already read (None:
    read from the request now).
    """
    host = host or planner_host()
    batch = store().load(batch_id)
    if brief is None and batch.plan_text.strip():
        brief = batch.plan_text  # the batch plan, where there is one (2026-11-26); else an older batch's brief
    if brief is None:
        try:
            brief = brief_of(_read_request(_bank(batch.bank_name), batch.issue).get("body") or "")
        except Exception as problem:  # GitHub didn't answer: said, the rest still goes
            brief = f"(The request couldn't be read just now: {problem})"
    shared = "The batch plan:" if batch.plan_text.strip() else "The shared brief:"
    parts = [f"Issue #{batch.issue}: {batch.title}", f"{shared}\n" + (brief.strip() or "(none written)")]
    for position, q in enumerate(batch.questions, start=1):
        view = _view(host, q)
        stage = stage_of(batch, position, view)[0]
        head = f"Q{position} #{q.issue} {q.title} [{q.mode}{' ' + q.path if q.path else ''}]" + \
            (f", follows {', '.join(f'Q{p}' for p in q.follows)}" if q.follows else "")
        if q.outcome == ABANDONED:
            parts.append(f"{head}: discarded, left out.")
            continue
        lines = [head]
        lines.append("Locked plan:\n" + (q.locked_plan.strip() or "(none locked)"))
        if q.review and _final(batch, q, view):
            lines += _review_lines(q)
        elif q.review:
            lines.append(f"Now: {STAGE_WORDS[stage]}: a new round is under way. Its last review, not final:")
            lines += _review_lines(q)
        else:
            lines.append(f"No final review yet: {STAGE_WORDS[stage]}.")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


CROSS_CHECK_TEMPLATE = """\
[REVIEWS]
From the system, not the person: every question of the batch still going has its final review. \
Check them against the batch's plan.

{material}
[END OF REVIEWS]"""
# The line the orchestrator's chat shows when the code gives it the reviews.
CROSS_CHECK_LINE = "Every question's final review is in: the Coordinator checks them against the batch's plan."


def _deliver_cross_check(batch_id: str, host: Optional[PlannerHost]) -> None:
    """The cross-check that is due, given to the orchestrator in its chat when it is open and waiting."""
    if host is None:
        return
    try:
        batch = store().load(batch_id)
    except KeyError:
        return
    due = batch.cross_check_due
    if not due or talk_session(batch_id) is None:
        return
    message = CROSS_CHECK_TEMPLATE.format(material=review_material(batch_id, host))
    if not host.tell_orchestrator(batch_id, message):
        return  # its chat is busy or closed: tried again at the next tick

    def change(b: Batch) -> None:
        if b.cross_check_due == due:
            b.cross_check_due, b.cross_check_done, b.cross_check_at = "", due, _now()
    store().update(batch_id, change)


def read_reviews(batch_id: str, host: Optional[PlannerHost] = None) -> str:
    """The cross-check's material, asked for by the person (the orchestrator's read_reviews). Once every review
    is final, reading them is the cross-check: the code doesn't give them again."""
    host = host or planner_host()

    def change(b: Batch) -> None:
        views = {q.sitting: _view(host, q) for q in b.questions if q.sitting and not q.outcome}
        for position, q in enumerate(b.questions, start=1):
            if q.sitting in views:
                note_review(b, position, views[q.sitting])  # as of now, not of the scheduler's last step
        signature = reviews_signature(b, views)
        if signature:
            b.cross_check_due, b.cross_check_done, b.cross_check_at = "", signature, _now()
    store().update(batch_id, change)
    return review_material(batch_id, host)


def cross_check_state(batch: Batch, views: dict) -> dict:
    """The cross-check as the page shows it: {"state": "" | "waiting" | "due" | "done" | "again", "at", "text"}."""
    signature = reviews_signature(batch, views)
    talk = talk_session(batch.id) is not None
    at = batch.cross_check_at[11:16] if batch.cross_check_at else ""
    if batch.cross_check_due:
        if talk:
            return {"state": "due", "at": "", "text": "Every question's final review is in: the Coordinator "
                    "checks them against the batch's plan next, in its chat."}
        return {"state": "waiting", "at": "", "text": "Every question's final review is in. The Coordinator checks "
                "them against the batch's plan once its chat is open: Talk to the Coordinator."}
    if batch.cross_check_done and signature == batch.cross_check_done:
        return {"state": "done", "at": batch.cross_check_at, "text": f"The Coordinator checked every question's "
                f"final review against the batch's plan at {at}: what it found is in its chat."}
    if batch.cross_check_done:
        return {"state": "again", "at": batch.cross_check_at, "text": f"The Coordinator checked the final reviews "
                f"at {at}; a question has changed since, so it checks again once every review is final."}
    return {"state": "", "at": "", "text": ""}


# --- Making, starting and changing a batch ------------------------------------------------------------


def _bank(bank_name: str):
    from agents.question_banks import resolve_bank
    return resolve_bank(bank_name)


def _read_request(bank, number: int) -> dict:
    from agents.bank_requests import read_request
    return read_request(bank, number, [])


def create(bank_name: str, issue: int, pipeline: str = "") -> Batch:
    """
    The batch of request `issue`, read from GitHub: its questions are its open
    sub-issues, in order. Nothing is written on GitHub. The one already going
    for this request, if there is one. `pipeline`: the way of working picked for it (agents/modes.py).
    """
    batches = store()
    existing = batches.for_issue(bank_name, issue)
    if existing is not None and existing.state in (DRAFT, RUNNING):
        return existing
    bank = _bank(bank_name)
    request = _read_request(bank, issue)
    questions = [BatchQuestion(title=s["title"], issue=int(s["number"]))
                 for s in request.get("sub_requests") or [] if s.get("state") != "CLOSED"]
    batch = Batch(id=uuid.uuid4().hex[:12], bank_name=bank.name, issue=issue, title=request.get("title") or "",
                  created_at=_now(), questions=questions, orchestrator_run=uuid.uuid4().hex[:12], pipeline=pipeline)
    batches.save(batch)
    return batch


def set_questions(batch_id: str, questions: list, category: Optional[str] = None) -> Batch:
    """
    The list, as the orchestrator proposes it (or the person changes it),
    before the batch starts: each {"title", "body", "issue" (a sub-issue it
    already has), "mode" NEW|EDIT, "path" (EDIT: the question), "follows"
    [positions]}. Checked whole; ValueError with every problem in words. A
    sub-issue named must be an open one of this request; a question with none
    takes the open sub-issue of its title, if there is one (R2). Reads the
    request's sub-issues; nothing is written on GitHub until start().
    """
    batch = store().load(batch_id)
    if batch.state != DRAFT:
        raise ValueError("The batch has started: its list can't change now.")
    problems, made = [], []
    bank = _bank(batch.bank_name) if any((q or {}).get("mode") == "EDIT" for q in questions) else None
    for position, raw in enumerate(questions, start=1):
        raw = raw or {}
        title = str(raw.get("title") or "").strip()
        mode = str(raw.get("mode") or "NEW").upper()
        path = str(raw.get("path") or "").strip()
        follows = []
        for p in raw.get("follows") or []:
            digits = str(p).strip().lstrip("Qq")
            if digits.isdigit():
                follows.append(int(digits))
            else:
                problems.append(f"Question {position} follows {p!r}: name it by its number, e.g. 1.")
        if not title:
            problems.append(f"Question {position} needs a title.")
        if mode not in ("NEW", "EDIT"):
            problems.append(f"Question {position}: a question is NEW or EDIT, not {mode!r}.")
        if mode == "EDIT":
            from agents.question_bank import path_as_the_bank_has_it, question_file_exists
            path = path_as_the_bank_has_it(path, bank_root=bank.path, layout=bank.layout)
            if not path:
                problems.append(f"Question {position}: an EDIT names the question's path.")
            elif not question_file_exists(path, bank_root=bank.path, layout=bank.layout):
                problems.append(f"Question {position}: the bank has no question at '{path}'.")
        for p in follows:
            if p == position or not 1 <= p <= len(questions):
                problems.append(f"Question {position} can't follow question {p}.")
        made.append(BatchQuestion(title=title, issue=int(raw.get("issue") or 0), body=str(raw.get("body") or ""),
                                  mode=mode, path=path if mode == "EDIT" else "", follows=sorted(set(follows))))
    if _has_cycle(made):
        problems.append("Some questions follow each other in a circle: one of them has to come first.")
    if not made:
        problems.append("A batch needs at least one question.")
    if made:
        # The sub-issues named must be the request's own, open ones (R2): a wrong number would file a
        # duplicate, and the request's own number a draft whose merge closes the whole request.
        subs = _open_sub_issues(batch)
        problems += _issue_problems(batch, made, subs)
        _fill_issues_by_title(made, subs)
    if problems:
        raise ValueError(" ".join(problems))
    _check_category(category)

    def change(b: Batch) -> None:
        if b.state != DRAFT:  # checked again under the lock: a start may have come in meanwhile
            raise ValueError("The batch has started: its list can't change now.")
        b.questions = made
        if category is not None:
            b.category = category.strip().strip("/")
    store().update(batch_id, change)
    return store().load(batch_id)


def _open_sub_issues(batch: Batch) -> list:
    """The request's open sub-issues, from GitHub: [{"number", "title", "state"}]."""
    request = _read_request(_bank(batch.bank_name), batch.issue)
    return [s for s in request.get("sub_requests") or [] if str(s.get("state") or "").upper() != "CLOSED"]


def _issue_problems(batch: Batch, questions: list, subs: list) -> list:
    """Every sub-issue number in the list that isn't an open sub-issue of this request, or is named twice."""
    open_numbers = {int(s["number"]) for s in subs}
    listed = ", ".join(f"#{s['number']} {s.get('title', '')}" for s in subs) or "none"
    problems, claimed = [], {}
    for position, q in enumerate(questions, start=1):
        if not q.issue:
            continue
        if q.issue == batch.issue:
            problems.append(f"Question {position}: #{q.issue} is the request itself, not a sub-issue; leave its "
                            f"issue out and one is filed.")
        elif q.issue not in open_numbers:
            problems.append(f"Question {position}: #{q.issue} isn't an open sub-issue of issue #{batch.issue} "
                            f"(its open sub-issues: {listed}); leave its issue out and one is filed.")
        elif q.issue in claimed:
            problems.append(f"Questions {claimed[q.issue]} and {position} both name #{q.issue}.")
        else:
            claimed[q.issue] = position
    return problems


def _same_title(a: str, b: str) -> bool:
    return " ".join(str(a or "").split()).casefold() == " ".join(str(b or "").split()).casefold()


def _fill_issues_by_title(questions: list, subs: list) -> None:
    """A question with no sub-issue takes the open sub-issue of the same title not already taken (R2)."""
    taken = {q.issue for q in questions if q.issue}
    for q in questions:
        if q.issue:
            continue
        match = next((int(s["number"]) for s in subs
                      if int(s["number"]) not in taken and _same_title(s.get("title"), q.title)), 0)
        if match:
            q.issue = match
            taken.add(match)


def _has_cycle(questions: list) -> bool:
    state = {}

    def visit(p: int) -> bool:
        if state.get(p) == 1:
            return True
        if state.get(p) == 2:
            return False
        state[p] = 1
        if any(visit(d) for d in questions[p - 1].follows if 1 <= d <= len(questions)):
            return True
        state[p] = 2
        return False

    return any(visit(p) for p in range(1, len(questions) + 1))


def start(batch_id: str, category: Optional[str] = None, go_on: Optional[bool] = None) -> Batch:
    """
    Start the batch: the person said yes (decision: starting the batch is
    asking for its sub-issues and drafts; `go_on`: it then goes on by itself, None: as it is set). Makes the sub-issue of every
    question that has none (after taking an open one of the same title),
    under the request. The drafts and the Planners are the scheduler thread's
    (tick(), as the limits allow): the caller wakes it (runner().ensure_running())
    and returns at once, never waiting for GitHub to make the drafts (A5).
    """
    batches = store()
    # The whole start under the lock: the page's Start and the orchestrator's start_batch arriving
    # together must not both make the sub-issues (review of 2026-10-22).
    with batches.lock:
        batch = batches.load(batch_id)
        if batch.state != DRAFT:
            raise ValueError("The batch has already started.")
        if not batch.questions:
            raise ValueError("The batch has no questions yet: add sub-requests to the request, or agree a list first.")
        # A batch with a plan starts once the person approved it as it is (Michele, 2026-11-26); one with none
        # starts as before.
        if batch.plan_version and not plan_approved_now(batch):
            raise ValueError("The batch plan waits for the person's approval (as it is now, version "
                             f"{batch.plan_version}): approve it on the batch's page, then start.")
        _check_category(category if category is not None else batch.category)
        bank = _bank(batch.bank_name)
        from agents.question_bank import create_issue
        if any(not q.issue for q in batch.questions):
            # A sub-issue made since the list was set (or forgotten in it) is taken, not filed again (R2).
            _fill_issues_by_title(batch.questions, _open_sub_issues(batch))
            batches.save(batch)
        for q in batch.questions:
            if not q.issue:
                q.issue = create_issue(q.title, q.body, parent=batch.issue, bank_root=bank.path)
                batches.update(batch_id, lambda b, made=q: _set_issue(b, made))

        def change(b: Batch) -> None:
            b.state, b.started_at = RUNNING, _now()
            if category is not None:
                b.category = category.strip().strip("/")
            if go_on is not None:
                b.go_on = bool(go_on)
        batches.update(batch_id, change)
    emit("pipeline", "batch_started", f"Batch #{batch.issue} started: {len(batch.questions)} questions.",
         console=False, batch_id=batch_id)
    return batches.load(batch_id)


def _check_category(category: Optional[str]) -> None:
    """
    Refuse, in words, a category new questions can't go in, before anything starts (the walk
    round of 2026-10-30: "linear algebra" started the batch, every question then failed to make
    its draft, and the batch ended at once with nothing in the bank). The same rule as each
    question's path (agents/new_question.py's save_path_for). "" is the bank's top.
    """
    if category and category.strip().strip("/"):
        from agents.new_question import save_path_for
        save_path_for(category.strip().strip("/"), "question.xml")


def _set_issue(batch: Batch, made: BatchQuestion) -> None:
    """Keep a sub-issue's number as soon as it exists, so a failure further on never makes it twice."""
    for q in batch.questions:
        if q.title == made.title and not q.issue:
            q.issue = made.issue
            return


def save_brief(batch_id: str, text: str) -> str:
    """
    The shared brief, into the request's own text between BRIEF_START and
    BRIEF_END (replaced if there, added at the end if not). Answers the new
    text of the request. Every Planner reads it there.
    """
    from agents.question_bank import edit_issue
    batch = store().load(batch_id)
    bank = _bank(batch.bank_name)
    body = _read_request(bank, batch.issue).get("body") or ""
    block = f"{BRIEF_START}\n{BRIEF_HEADING}\n\n{text.strip()}\n{BRIEF_END}"
    if BRIEF_START in body and BRIEF_END in body:
        before, rest = body.split(BRIEF_START, 1)
        after = rest.split(BRIEF_END, 1)[1]
        new_body = f"{before}{block}{after}"
    else:
        new_body = f"{body.rstrip()}\n\n{block}\n" if body.strip() else f"{block}\n"
    edit_issue(batch.issue, bank_root=bank.path, body=new_body)
    return new_body


def brief_of(body: str) -> str:
    """The brief in a request's text, "" when it has none."""
    if BRIEF_START not in body or BRIEF_END not in body:
        return ""
    inside = body.split(BRIEF_START, 1)[1].split(BRIEF_END, 1)[0]
    return inside.replace(BRIEF_HEADING, "", 1).strip()


# --- The batch plan (Michele, 2026-11-26) ------------------------------------------------------------


def plan_parts(text: str) -> tuple:
    """(what every question shares, {position: its row}) of a batch plan: rows are headed "Q1 ...", "Q2 ..."."""
    text = text or ""
    found = list(_PLAN_ROW.finditer(text))
    if not found:
        return text.strip(), {}
    rows = {}
    for index, match in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(text)
        rows.setdefault(int(match.group(1)), text[match.start():end].strip())
    return text[:found[0].start()].strip(), rows


def plan_sources(row: str) -> list:
    """The documents a row names ("Source: shared/unit8.pdf, pages 12-14"), as written."""
    return [match.group(1).strip() for match in _SOURCE_LINE.finditer(row or "")]


def plan_approved_now(batch: Batch) -> bool:
    """The person approved the batch plan as it is now (an edit since undoes it, as for a question's plan)."""
    return bool(batch.plan_version) and batch.plan_approved == batch.plan_version


def news_for_the_coordinator(batch: Batch, told: tuple) -> tuple:
    """
    (what to tell the Coordinator before the person's next message, or "", and what it now knows). Start, Pause
    and "go on by itself" are pressed on the page, not in its conversation: it asked "shall I start?" of a batch
    already building, and then for a yes nothing waited for (blind tester, 2026-12-28).
    """
    now = (batch.state, bool(batch.paused), batch.go_on)
    if now == told:
        return "", now
    if batch.state == RUNNING and batch.paused:
        said = "The batch is paused now: nothing new starts until the person presses Resume on its page."
    elif batch.state == RUNNING:
        said = "The batch has started: its questions are being planned and built. " + (
            "It goes on by itself: no plan waits for a yes, so ask for none." if batch.go_on else
            "Each plan waits for the person's Build it.")
    elif batch.state == DRAFT:
        return "", now
    else:
        said = "The batch is over."
    return f"({said} Told by the app, not by the person; read_batch has how each question is going.)", now


def plan_asks_approval(batch: Batch) -> bool:
    """
    Whether the batch plan waits for the person. Not in a batch that goes on by itself: they said yes to
    the whole of it when it started, and its page still asked "Approve the batch plan" with two of the
    three questions already in the bank (2026-12-28). Nor once the batch is over. A batch not started yet
    always asks: start() refuses one whose plan isn't approved.
    """
    if not batch.plan_version or plan_approved_now(batch):
        return False
    return batch.state == DRAFT or (batch.state == RUNNING and not batch.go_on)


def _whose_plan(batch: Batch) -> str:
    """Whose the plan's last version is, in the page's words ("yours", "the Coordinator's"): the refusals said
    "saved by the person" and "by the coordinator" to the person (tester, 2026-12-04)."""
    return "yours" if batch.plan_by == "person" else "the Coordinator's"


def save_batch_plan(batch_id: str, text: str, by: str = "coordinator", seen_version: Optional[int] = None) -> Batch:
    """
    The batch plan, saved: in the request's text between PLAN_START and
    PLAN_END (replacing the plan, or an older batch's shared brief, or added
    at the end), then in the batch's file, one version more. `by`:
    "coordinator" or "person". `seen_version`: the version the person was
    editing; refused when it moved since (someone else saved meanwhile).
    Saving never approves it. Nothing is changed when GitHub refuses.
    """
    from agents.question_bank import edit_issue
    text = (text or "").strip()
    if not text:
        raise ValueError("Write the batch plan first.")
    batch = store().load(batch_id)
    if seen_version is not None and int(seen_version) != batch.plan_version:
        raise ValueError(f"The batch plan changed since you opened it (it is version {batch.plan_version} now, "
                         f"{_whose_plan(batch)}). Look at it again, then save.")
    bank = _bank(batch.bank_name)
    body = _read_request(bank, batch.issue).get("body") or ""
    block = f"{PLAN_START}\n{PLAN_HEADING}\n\n{text}\n{PLAN_END}"
    new_body = None
    for start_line, end_line in ((PLAN_START, PLAN_END), (BRIEF_START, BRIEF_END)):
        if start_line in body and end_line in body:
            before, rest = body.split(start_line, 1)
            new_body = f"{before}{block}{rest.split(end_line, 1)[1]}"
            break
    if new_body is None:
        new_body = f"{body.rstrip()}\n\n{block}\n" if body.strip() else f"{block}\n"
    edit_issue(batch.issue, bank_root=bank.path, body=new_body)

    def change(b: Batch) -> None:
        b.plan_text, b.plan_version, b.plan_by = text, b.plan_version + 1, by
    saved = _updated(batch_id, change)
    emit("pipeline", "batch_plan_saved", f"The batch plan for issue #{batch.issue} was saved (version "
         f"{saved.plan_version}, by the {by}).", console=False, batch_id=batch_id, version=saved.plan_version, by=by)
    return saved


def approve_batch_plan(batch_id: str, version: int) -> Batch:
    """The person approves the batch plan, as the version they saw: refused when it changed since (A13)."""
    batch = store().load(batch_id)
    if not batch.plan_version:
        raise ValueError("There's no batch plan to approve yet.")
    if int(version) != batch.plan_version:
        raise ValueError(f"The batch plan changed since you saw it: it is version {batch.plan_version} now, "
                         f"{_whose_plan(batch)}. Look at it again, then approve.")

    def change(b: Batch) -> None:
        b.plan_approved = int(version)
    approved = _updated(batch_id, change)
    tell_plan_approved(batch_id)
    return approved


# The approval, told to the Coordinator's open chat as a turn of its own (Michele, 2026-12-03: "when i push the
# approve button i dont want to have to tell the chat"). Only the person's button approves; this only says so.
PLAN_APPROVED_TEMPLATE = """[BATCH PLAN APPROVED]
From the system, not the person: the person approved version {version} of the batch plan with its button. This approves the plan only: it is not a yes to start_batch.
[END OF BATCH PLAN APPROVED]"""
# The line the chat shows for it.
PLAN_APPROVED_LINE = "You approved the batch plan (version {version}): the Coordinator was told."


def tell_plan_approved(batch_id: str, host: Optional["PlannerHost"] = None) -> None:
    """
    The approval of the batch plan as it is now, told to the Coordinator's chat when that chat is open:
    at once when it waits for the person, else kept (plan_approval_untold) and told at a tick once it
    waits. Nothing is kept with no chat open: the next talk opens with the plan and its approval (opening,
    read_batch_plan). An edit after the approval undoes it, and drops what was still to tell.
    """
    host = host or planner_host()
    try:
        batch = store().load(batch_id)
    except KeyError:
        return
    version = batch.plan_approved if plan_approved_now(batch) else 0
    told = False
    if version and host is not None and talk_session(batch_id) is not None:
        told = host.tell_orchestrator(batch_id, PLAN_APPROVED_TEMPLATE.format(version=version),
                                      "batch_plan_approved", PLAN_APPROVED_LINE.format(version=version))
    untold = version if version and not told and talk_session(batch_id) is not None else 0
    if untold != batch.plan_approval_untold:
        def change(b: Batch) -> None:
            b.plan_approval_untold = untold
        store().update(batch_id, change)
    if untold:
        runner().ensure_running()  # a batch still being agreed has no scheduler running otherwise


def set_sources(batch_id: str, names: list) -> Batch:
    """The documents the batch works from: materials by name (agents/materials.py), each checked; ValueError naming any not found."""
    from agents.materials import MaterialRefused, find_material
    batch = store().load(batch_id)
    root = _bank(batch.bank_name).path
    kept, problems = [], []
    for name in names or []:
        name = str(name or "").strip()
        if not name:
            continue
        try:
            material = find_material(name, root, fetch=True)
        except MaterialRefused as problem:
            problems.append(str(problem))
            continue
        if material.name not in kept:
            kept.append(material.name)
    if problems:
        raise ValueError(" ".join(problems))

    def change(b: Batch) -> None:
        b.sources = kept
    return _updated(batch_id, change)


def set_auto_coordinate(batch_id: str, on: bool) -> Batch:
    """The person switches the Coordinator's check of the plans (and the changes it sends by itself) on or off."""
    def change(b: Batch) -> None:
        b.auto_coordinate = bool(on)
    return _updated(batch_id, change)


def note_coordination(batch_id: str, text: str) -> None:
    """One line of what the Coordinator did, kept on the batch for its page (the newest COORDINATION_KEPT)."""
    text = str(text or "").strip()
    if not text:
        return

    def change(b: Batch) -> None:
        b.coordination = (b.coordination + [{"at": _now(), "text": text}])[-COORDINATION_KEPT:]
    try:
        store().update(batch_id, change)
    except KeyError:
        pass


AUTO_CHANGES_MESSAGE = ("Checking the batch's plans against the batch plan and each other, please change your plan:\n"
                        "{changes}\nThen save the plan again: the person sees it and approves it.")


def send_changes(batch_id: str, position: int, changes: str, host: Optional[PlannerHost] = None,
                 asked: bool = False) -> str:
    """
    The Coordinator's change to one question's plan, sent to its Planner by
    itself (marked as the Coordinator's): a message when it waits, a note when
    it works. Kept for the person to send instead when the person is talking to
    that Planner, switched the automatic changes off, or the Coordinator already
    sent it AUTO_CHANGES_PER_QUESTION. `asked`: the person just asked for it in the chat, so it goes
    whatever was sent before, and isn't counted: "Not sent: kept for you to send" answered a person who
    had asked twice (blind tester, 2026-12-28). Answers what happened, in words.
    """
    host = host or planner_host()
    changes = str(changes or "").strip()
    if not changes:
        raise ValueError("Say what to change first.")
    batch = store().load(batch_id)
    q = batch.question(position)
    v = _view(host, q)
    why = ""
    if v is None or v.get("state") in _ENDED_HOST_STATES:
        why = "its Planner isn't running"
    elif asked:
        pass
    elif not batch.auto_coordinate:
        why = "the person switched the Coordinator's own changes off"
    elif taken_over(q, v):
        why = "the person is talking to its Planner"
    elif q.auto_changes >= AUTO_CHANGES_PER_QUESTION:
        why = f"it already sent its Planner {AUTO_CHANGES_PER_QUESTION} changes by itself"
    if why:
        suggest_changes(batch_id, position, changes)
        note_coordination(batch_id, f"Q{position}: kept for you to send ({why}): {changes}")
        return f"Not sent ({why}): kept on the batch's page for the person to send."
    how = host.send(q.sitting, AUTO_CHANGES_MESSAGE.format(changes=changes))

    def change(b: Batch) -> None:
        b.question(position).auto_changes += 0 if asked else 1
    store().update(batch_id, change)
    note_coordination(batch_id, f"Q{position}: sent to its Planner: {changes}")
    return ("Sent to its Planner: it changes its plan, and the person sees it." if how == "message"
            else "Sent as a note: its Planner is working and reads it at its next step.")


def plans_signature(batch: Batch, views: dict) -> str:
    """
    Which plans the Coordinator's check is about ("plan2|1:3|2:5": the batch
    plan's version, then each ready plan's), "" while a running Planner is
    still planning or no plan is ready yet: the check reads them side by side.
    """
    ready = []
    for position, q in enumerate(batch.questions, start=1):
        if q.outcome or not q.sitting:
            continue
        view = views.get(q.sitting)
        stage = stage_of(batch, position, view)[0]
        if stage in (PLANNING, YOUR_REPLY):  # a Planner that asked has no plan yet: the check waits for it too
            return ""
        if stage == PLAN_READY:
            ready.append(f"{position}:{plan_version(view)}")
    return f"plan{batch.plan_version}|" + "|".join(ready) if ready else ""


def plan_check_material(batch_id: str, host: Optional[PlannerHost] = None) -> str:
    """What the Coordinator's check of the plans reads: the batch plan, its documents, each question's plan now."""
    host = host or planner_host()
    batch = store().load(batch_id)
    plan = batch.plan_text or "(no batch plan written)"
    approved = ("approved by the person" if plan_approved_now(batch) else
                "not approved by the person yet" if plan_asks_approval(batch) else
                "the batch goes on by itself: no approval is asked")
    parts = [f"Issue #{batch.issue}: {batch.title}", f"The batch plan ({approved}):\n{plan}"]
    if batch.sources:
        parts.append("The documents it works from: " + ", ".join(batch.sources))
    for position, q in enumerate(batch.questions, start=1):
        view = _view(host, q)
        stage = stage_of(batch, position, view)[0]
        head = f"Q{position} #{q.issue} {q.title}: {STAGE_WORDS[stage]}" + \
            (f", follows {', '.join(f'Q{p}' for p in q.follows)}" if q.follows else "")
        if q.outcome == ABANDONED:
            parts.append(f"{head}: discarded, left out.")
            continue
        lines = [head]
        saved = _plans((view or {}).get("records") or [])
        text = saved[-1][0] if saved else q.locked_plan
        lines.append(("Its plan now:\n" + _cut(text, 6000)) if text.strip() else "No plan yet.")
        if taken_over(q, view):
            lines.append("The person is talking to its Planner: a change for it is kept for the person.")
        elif q.auto_changes:
            lines.append(f"Changes you already sent it by yourself: {q.auto_changes} of {AUTO_CHANGES_PER_QUESTION}.")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


PLAN_CHECK_TEMPLATE = """\
[PLANS]
From the system, not the person: the plans ready so far. Check them against the batch plan and each other.

{material}
[END OF PLANS]"""
# The line the Coordinator's chat shows when the code gives it the plans.
PLAN_CHECK_LINE = "The plans ready so far: the Coordinator checks them against the batch plan and each other."

# Whether the code runs the Coordinator's checks by itself (a model call, or a turn in its chat). The tests
# switch it off (tests/conftest.py), as they stub the scheduler's thread, and on where they test it.
AUTOMATIC_CHECKS = True
# What runs a check with no chat open: agents/orchestrator.py's run_plan_check unless a test stands one in.
_check_runner: Optional[Callable] = None
# The context a check made with no chat open runs in (the person's CLI: their model does the call,
# agents/cli_sitting.py), None for none.
_runner_context: Optional[Callable] = None
_checking: set = set()
_checking_lock = threading.Lock()


def use_runner_context(factory: Optional[Callable]) -> None:
    """What the scheduler's own model calls run inside: a context manager factory (the CLI's hub), or None."""
    global _runner_context
    _runner_context = factory


def _coordinate(batch_id: str, host: Optional[PlannerHost]) -> None:
    """
    The Coordinator's check of the plans, when one is due: a turn in its chat
    when the chat is open (as the cross-check), else one call of its own, on a
    thread of its own, never in a request's thread or under the batch's lock.
    """
    if not AUTOMATIC_CHECKS or host is None:
        return
    try:
        batch = store().load(batch_id)
    except KeyError:
        return
    due = batch.plan_check_due
    if not due:
        return
    with _checking_lock:
        if batch_id in _checking:
            return
        _checking.add(batch_id)
    if talk_session(batch_id) is not None:
        try:
            # The chat shows the plan check's own line: without it, it showed the cross-check's ("Every
            # question's final review is in") while the questions only had plans (tester, 2026-12-04).
            if host.tell_orchestrator(batch_id, PLAN_CHECK_TEMPLATE.format(material=plan_check_material(batch_id, host)),
                                      "batch_cross_check", PLAN_CHECK_LINE):
                _checked(batch_id, due, "Checked the plans in its chat.")
        finally:
            with _checking_lock:
                _checking.discard(batch_id)
        return  # a chat that's busy: tried again at the next tick
    threading.Thread(target=_run_check, args=(batch_id, due), daemon=True, name="plan-check").start()


def _run_check(batch_id: str, due: str) -> None:
    import contextlib
    try:
        with (_runner_context() if _runner_context is not None else contextlib.nullcontext()):
            try:
                if _check_runner is not None:
                    said = _check_runner(batch_id)
                else:
                    from agents.orchestrator import run_plan_check
                    said = run_plan_check(batch_id)
            except Exception as problem:  # noqa: BLE001 - said on the page; the batch goes on
                said = f"The check of the plans stopped on an error: {problem}"
        _checked(batch_id, due, said)
    finally:
        with _checking_lock:
            _checking.discard(batch_id)


def _checked(batch_id: str, due: str, said: str) -> None:
    def change(b: Batch) -> None:
        b.plan_check_done, b.plan_checks = due, b.plan_checks + 1
        if b.plan_check_due == due:
            b.plan_check_due = ""
    try:
        store().update(batch_id, change)
    except KeyError:
        return
    note_coordination(batch_id, said)


def approve(batch_id: str, positions: Optional[list] = None, host: Optional[PlannerHost] = None,
            versions: Optional[dict] = None, by: str = "person") -> dict:
    """
    The person approves plans (decision 9): those at `positions`, or every
    plan ready when None ("Approve all"). Only plans: a plan not ready yet is
    named back, never approved ahead. `versions` ({position: plan_version}):
    the plan each one was on the person's screen (the page sends it, A13); a
    plan whose version is different now, or not given, is named back as
    changed, never approved. The builds go out at the next tick, the first one
    alone. Answers {"approved": [...], "not_ready": [...], "changed": [...]}.
    """
    host = host or planner_host()
    batch = store().load(batch_id)
    views = {p: _view(host, batch.question(p)) for p in range(1, len(batch.questions) + 1)}
    ready = [p for p, v in views.items() if stage_of(batch, p, v)[0] == PLAN_READY]
    wanted = ready if positions is None else [int(p) for p in positions]
    approved = [p for p in wanted if p in ready]
    # Which plan each approval is for: the number of plan saves its conversation shows now.
    saves = {p: plan_version(views[p]) for p in approved}
    changed = []
    if versions is not None:
        seen = {int(p): int(v) for p, v in versions.items()}
        changed = [p for p in approved if seen.get(p) != saves[p]]
        approved = [p for p in approved if p not in changed]

    def change(b: Batch) -> None:
        for p in approved:
            b.question(p).approved = True
            b.question(p).approved_drafts = saves[p]
            b.question(p).approved_by = "" if by == "person" else by
    store().update(batch_id, change)
    tick(batch_id, host)
    return {"approved": approved, "not_ready": [p for p in wanted if p not in ready], "changed": changed}


def press_build_it(batch_id: str, position: int, host: Optional[PlannerHost] = None) -> str:
    """
    The orchestrator presses one question's Build it (Michele, 2026-10-23: "if
    it wants or if prompted by the user"; decision 1 of session 5 had kept
    approving to the page). The same road as the page's Approve, for the plan
    as it is now: it builds under the batch's rules (the first alone), and its
    Planner's conversation says the orchestrator pressed it. Words for the
    orchestrator, never raises for a plan that isn't ready.
    """
    host = host or planner_host()
    batch = store().load(batch_id)
    q = batch.question(position)
    view = _view(host, q)
    stage = stage_of(batch, position, view)[0]
    if stage == APPROVED:
        return f"Question {position}'s Build it is already pressed: it builds when the batch's rules allow."
    if stage != PLAN_READY:
        return f"Question {position} has no plan waiting for Build it ({STAGE_WORDS[stage].lower()})."
    done = approve(batch_id, [position], host, versions={position: plan_version(view)}, by="orchestrator")
    if position not in done["approved"]:
        return f"Question {position}'s plan changed in this instant: read it again first."
    after = stage_of(store().load(batch_id), position, _view(host, q))[0]
    return (f"Build it pressed for question {position}: "
            + ("it is building." if after == BUILDING else "it builds once the first build has passed STACK's checks."))


def set_go_on(batch_id: str, on: bool) -> Batch:
    """The person lets the batch go on by itself, or wants each plan first again. A build under way isn't stopped."""
    return _updated(batch_id, lambda b: setattr(b, "go_on", bool(on)))


def answer(batch_id: str, position: int, text: str, host: Optional[PlannerHost] = None) -> Batch:
    """
    The person answers, from the batch's page, what a question's Planner asked before writing its plan. An
    answer is not taking the question over: the Coordinator may go on steering its Planner.
    """
    host = host or planner_host()
    batch = store().load(batch_id)
    q = batch.question(position)
    if not text.strip():
        raise ValueError("Write an answer first.")
    if host is None or stage_of(batch, position, _view(host, q))[0] != YOUR_REPLY:
        raise ValueError(f"Q{position}'s Planner isn't waiting for an answer now.")
    held = taken_over(q, _view(host, q))
    if not host.tell_as_person(q.sitting, text.strip()):
        raise ValueError(f"Q{position}'s Planner isn't waiting for an answer now.")
    if not held:
        hand_back(batch_id, position, host)
    return store().load(batch_id)


def why_not_add(view: Optional[dict]) -> str:
    """
    Why a question isn't one that simply passed, in the person's words; "" when nothing is left to decide: STACK's
    tests, the students' findings, the marks to confirm, and its Planner's own opinion (agents/planner_verdict.py).
    """
    review = ((view or {}).get("conversation") or {}).get("review")
    if not review:
        return "It isn't built yet."
    if not review.get("build_passed"):
        return "It didn't pass STACK's tests."
    marks = [o.get("verdict") for o in review.get("observations") or []]
    found = [f.get("verdict") for f in review.get("findings") or []]
    if "bug" in marks or "defect" in found:
        return "It has something to fix."
    if review.get("planner_says") == planner_verdict.OBJECTS and view.get("state") == "waiting_for_user":
        return "Its Planner would change something first: read its review."
    if view.get("state") != "waiting_for_user" or not all(found):
        return "Its Planner is still reviewing it."
    left = sum(1 for verdict in marks if not verdict)
    if left:
        return f"{left} answer{'s' if left != 1 else ''} to confirm."
    return "" if review.get("planner_says") == planner_verdict.FINE else "Its Planner left the decision to you: read its review."


def add_passed(batch_id: str, host: Optional[PlannerHost] = None) -> Batch:
    """
    Add all that passed: every question at its review with nothing left to decide goes into the bank, one after
    the other (each is a merge into the same bank). The rest stay as they are, for the person.
    """
    host = host or planner_host()
    batch = store().load(batch_id)
    ready = [p for p, q in enumerate(batch.questions, start=1)
             if stage_of(batch, p, _view(host, q))[0] == REVIEW and not why_not_add(_view(host, q))]
    if not ready:
        raise ValueError("No question is ready to go into the bank now.")

    def change(b: Batch) -> None:
        for p in ready:
            if not b.question(p).adding:
                b.question(p).adding, b.question(p).add_refused = "asked", ""
    _updated(batch_id, change)
    _add_next(batch_id, host)
    return store().load(batch_id)


def _add_next(batch_id: str, host: Optional[PlannerHost]) -> None:
    """
    The next question of Add all that passed, once the one before is in (or stopped). Outside the batch's lock:
    its own tests run once more before the merge. A refusal is kept on the question, and the next one goes.
    """
    chosen: list = []

    def choose(b: Batch) -> None:
        for q in b.questions:
            if q.adding == "sent" and (q.outcome or not _adding_now(_view(host, q))):
                q.adding = ""
        if any(q.adding == "sent" for q in b.questions):
            return
        for q in b.questions:
            if q.adding == "asked":
                q.adding = "" if q.outcome else "sent"
                if q.adding:
                    chosen.append((b.questions.index(q) + 1, q.sitting))
                    return
    if host is None:
        return
    try:
        if not any(q.adding for q in store().load(batch_id).questions):
            return
        store().update(batch_id, choose)
    except KeyError:
        return
    for position, sitting in chosen:
        refused = why_not_add(host.planner(sitting)) or host.add_to_bank(sitting)
        if refused:
            def refuse(b: Batch, p=position, why=refused) -> None:
                b.question(p).adding, b.question(p).add_refused = "", why
            store().update(batch_id, refuse)


def _adding_now(view: Optional[dict]) -> bool:
    """Its Add to bank is on its way: working on it, not back at the review waiting for the person."""
    return bool(view) and view.get("state") == "working"


def _fix_message(findings: list) -> str:
    """What the page's Fix these and build again sends (webapp/web/src/chat/ChatPanel.tsx's changesText)."""
    return "\n".join(["Please fix what I marked, and build it again:",
                      *(f"- {f.get('number')} ({f.get('student_title')}): {str(f.get('why_wrong') or '').strip()}"
                        for f in findings),
                      "If you proposed a fix above, send it to the AI author."])


# What the page's Send it back sends when the Planner itself wants a change (ChatPanel.tsx's SEND_IT_BACK).
SEND_IT_BACK = "Yes, send it back with the change you propose, keeping the draft, and build it again."


def something_to_fix(review: dict) -> bool:
    """A passed draft, its findings all judged, whose students found a real problem or whose Planner would change it."""
    findings = review.get("findings") or []
    return (bool(review.get("build_passed")) and all(f.get("verdict") for f in findings)
            and (any(f.get("verdict") == "defect" for f in findings) or review.get("planner_says") == planner_verdict.OBJECTS))


def _fix_found(batch: Batch, position: int, view: Optional[dict], host: PlannerHost) -> bool:
    """
    A batch that goes on by itself: a build that passed, but whose students found real problems (the Planner's
    verdict) or whose Planner would change something first, goes back to be fixed, as the person's button would send it, at most AUTO_FIXES_PER_QUESTION times,
    and never in a question the person is talking about.
    """
    q = batch.question(position)
    review = ((view or {}).get("conversation") or {}).get("review") or {}
    defects = [f for f in review.get("findings") or [] if f.get("verdict") == "defect"]
    if (not batch.go_on or q.outcome or q.adding or not something_to_fix(review) or q.auto_fixes >= AUTO_FIXES_PER_QUESTION
            or int(review.get("round") or 1) >= MAX_BUILDS_ALONE
            or journal_totals_since(q.started_at, run_id=q.run_id)[1] >= ASK_ABOVE_USD
            or view.get("state") != "waiting_for_user" or taken_over(q, view)):
        return False
    if not host.fix_found(q.sitting, _fix_message(defects) if defects else SEND_IT_BACK):
        return False
    q.auto_fixes += 1
    return True


def release(batch_id: str) -> None:
    """The person lets the approved plans build although the first build didn't pass STACK's checks."""
    store().update(batch_id, lambda b: setattr(b, "trial_released", True))


def hand_back(batch_id: str, position: int, host: Optional[PlannerHost] = None) -> None:
    """The person hands a Planner back to the orchestrator: what they sent it so far no longer holds it."""
    host = host or planner_host()
    batch = store().load(batch_id)
    view = _view(host, batch.question(position))
    count = int((view or {}).get("person_commands") or 0)
    store().update(batch_id, lambda b: setattr(b.question(position), "person_mark", count))


def stop_waiting(batch_id: str, position: int) -> Batch:
    """
    The person starts a question that waits for the plan it follows without
    that plan (Michele, 2026-10-23: the questions should run side by side, and
    a chain the orchestrator set made them one by one, with no way out once
    the batch had started). It starts at the next tick, room allowing; a
    question that follows it still waits for its plan.
    """
    def change(b: Batch) -> None:
        q = b.question(position)
        if q.sitting or q.outcome:
            raise ValueError(f"Question {position} has already started.")
        if not q.follows:
            raise ValueError(f"Question {position} doesn't wait for another question's plan.")
        q.follows = []
    return _updated(batch_id, change)


def single_ended_by_restart(batch: Batch) -> None:
    """
    A question started on its own lost its conversation to a restart: it ends, stopped, as the
    person would see it (no page offers a Resume); Carry on with the AI on its draft starts it
    again in the same item (agents/work.py).
    """
    for q in batch.questions:
        if not q.outcome:
            q.outcome, q.ended_at = STOPPED, _now()
    batch.state = ENDED


def resume(batch_id: str) -> Batch:
    """
    After a restart: every unfinished question whose conversation was lost
    starts again on its draft at the next tick (its plan file is still on it;
    an approval is asked again, as the Planner opens again). A question that
    couldn't start is tried again (also from the page's Try again).

    One whose last build had passed is not started again: its draft is made and tested, and a new Planner read
    it as a stranger and asked the person to confirm what it is (five finished questions at once, 2026-12-28).
    It is kept as a draft, to add or to carry on with, and says how its review stood.
    """
    def change(b: Batch) -> None:
        b.paused = ""
        for q in b.questions:
            if q.sitting and not q.outcome and _view(planner_host(), q) is None:
                if q.branch and q.review.get("build_passed"):
                    q.outcome, q.ended_at, q.adding = KEPT, _now(), ""
                    q.ended_why = _how_its_review_stood(q.review)
                    continue
                q.sitting, q.approved, q.build_sent = "", False, False
            q.problem = ""  # tried again
        _drop_a_trial_that_never_built(b)
        if b.state == ENDED and any(not q.outcome for q in b.questions):
            b.state = RUNNING
    return _updated(batch_id, change)


def _how_its_review_stood(review: dict) -> str:
    """For a question the restart found at its review: what is known of it, for its row."""
    if any(f.get("verdict") == "defect" for f in review.get("findings") or []) or \
            any(o.get("verdict") == "bug" for o in review.get("observations") or []):
        return "It passed STACK's tests; its review had found something to fix when the app closed."
    if planner_verdict.says(str(review.get("said") or "")) == planner_verdict.OBJECTS:
        return "It passed STACK's tests; its Planner wanted a change first when the app closed."
    return "It passed STACK's tests, and waited for your review when the app closed."


def _drop_a_trial_that_never_built(batch: Batch) -> None:
    """
    The first build is the trial only while its build was sent: once its
    Build it was undone (the Planner answered instead of locking the plan, or a
    restart lost it), the next approved plan builds alone instead, so the
    other approved plans never wait for a build that isn't coming (A1).
    """
    if batch.trial and not batch.trial_released and not batch.question(batch.trial).build_sent:
        batch.trial = 0


def _updated(batch_id: str, change: Callable) -> Batch:
    store().update(batch_id, change)
    return store().load(batch_id)


def _view(host: Optional[PlannerHost], q: BatchQuestion) -> Optional[dict]:
    if host is None or not q.sitting:
        return None
    return host.planner(q.sitting)


# --- The scheduler ----------------------------------------------------------------------------------


def title_of_draft(branch: str) -> str:
    """
    What the batch calls the question on `branch` ("Vertex of y = x^2 + bx + c"), for the question's own name:
    named from its file it read "Vertex y x 2 bx c" in the bank and in Moodle (the walk of 2026-12-28).
    One on its own has the name its Planner gave it; "" before: its title there is the start of the request.
    """
    if not branch:
        return ""
    for batch in store().all():
        for q in batch.questions:
            if q.branch == branch and not q.discarded and (q.named or not batch.single):
                return " ".join(q.title.split())
    return ""


def goes_on_alone() -> bool:
    """Whether the question run the calling code belongs to (agents/run_context.py) goes on by itself (go_on)."""
    from agents.run_context import current_run
    run = current_run()
    if run is None or not run.run_id:
        return False
    return any(q.run_id == run.run_id and not q.outcome for b in store().all() if b.go_on for q in b.questions)


def _first_message(batch: Batch, q: BatchQuestion, body: str) -> str:
    text = FIRST_MESSAGE.format(issue=q.issue, title=q.title, body=f"\n\n{body.strip()}" if body.strip() else "",
                                count=len(batch.questions), parent=batch.issue, parent_title=batch.title)
    # The batch plan, its shared part and this question's row (a plan with no rows: all of it is shared).
    if batch.plan_text.strip():
        shared, rows = plan_parts(batch.plan_text)
        position = next((i for i, each in enumerate(batch.questions, start=1) if each is q), 0)
        text += PLAN_LINES.format(shared=shared or "(nothing beyond the rows)",
                                  row=rows.get(position) or "(the plan has no row for it: the shared part is all)")
    if batch.sources:
        text += SOURCES_LINE.format(names=", ".join(batch.sources))
    for p in q.follows:
        dep = batch.question(p)
        text += "\n\n" + FOLLOWS_LINE.format(issue=dep.issue, title=dep.title, plan=dep.locked_plan.strip())
    if q.asked_before_start:
        text += ASKED_BEFORE_START.format(changes=q.asked_before_start)
    return text


def _new_question_path(batch: Batch, q: BatchQuestion, bank) -> str:
    from agents.new_question import file_name_for, save_path_for
    from agents.question_bank import list_question_files
    taken = {path.replace("\\", "/").rsplit("/", 1)[-1]
             for path in list_question_files(bank_root=bank.path, layout=bank.layout)}
    return save_path_for(batch.category, file_name_for(q.title, taken))


def _start_question(batch: Batch, position: int, host: PlannerHost) -> None:
    """Make the question's draft if it has none (or take the one its sub-issue already has), then its Planner."""
    from agents.planned_authoring import reserve_branch_for_issue
    from agents.question_bank import questions_changed_on_branch, view_issue
    q = batch.question(position)
    bank = _bank(batch.bank_name)
    body = ""
    try:
        request = _read_request(bank, q.issue)
        body = request.get("body") or ""
        if not q.branch:
            tied = [b for b in view_issue(q.issue, bank_root=bank.path).get("branches") or []]
            if tied:
                q.branch, q.pr_url = tied[0]["branch"], tied[0].get("pr_url", "")
                changed = questions_changed_on_branch(q.branch, bank_root=bank.path, layout=bank.layout)
                q.path = q.path or (changed[0] if changed else "")
            else:
                path = q.path if q.mode == "EDIT" else _new_question_path(batch, q, bank)
                q.branch, q.path = reserve_branch_for_issue(bank, q.issue, q.mode, path, True)
                made = [b for b in view_issue(q.issue, bank_root=bank.path).get("branches") or []
                        if b.get("branch") == q.branch]
                q.pr_url = made[0].get("pr_url", "") if made else ""
        if not q.path:
            raise ValueError(f"the draft {q.branch} changes no question yet")
    except Exception as problem:  # GitHub, git, a path in use: said on the page, the others go on
        q.problem = f"Its draft couldn't be made: {problem}"
        return
    if _take_over_single(batch, q, host):
        if q.asked_before_start:  # that conversation began without them: offered on its row again
            q.asked_before_start = q.suggestion_sent_at = ""
        return
    # A colleague's assistant writing this draft on another computer (agents/draft_mark.py): said on the
    # row, and tried again at Resume (Try again), as any start that couldn't go.
    from agents import draft_mark
    already = bool(draft_mark.kept_line(bank.path, q.branch))
    held_by = draft_mark.claim(bank.path, q.branch)
    if held_by:
        q.problem = held_by
        return
    if not already and draft_mark.kept_line(bank.path, q.branch):
        q.mark_at = _now()
    q.run_id = q.run_id or uuid.uuid4().hex[:12]
    q.started_at, q.problem = _now(), ""
    q.person_mark = 0  # a new conversation: the person hasn't written to it yet, whatever they said to the last (A2)
    store().save(batch)  # the draft is kept before its Planner starts: a failure there never makes a second (A6)
    try:
        q.sitting = host.start_planner(PlannerStart(batch.bank_name, q.path, q.branch, _first_message(batch, q, body),
                                                    q.run_id, pipeline=batch.pipeline))
    except Exception as problem:  # said on its row; Try again starts a Planner on the same draft
        q.sitting, q.started_at = "", ""
        q.problem = f"Its Planner couldn't start: {problem}"


def _take_over_single(batch: Batch, q: BatchQuestion, host: PlannerHost) -> bool:
    """
    Someone already works on this question's draft on their own (an item of one, agents/work.py): the
    batch takes that conversation over instead of starting a second Planner on the same draft (issue
    #44: the batch and the authors it was meant for made duplicate drafts). The person keeps talking
    to it where they were, and their word still wins over the orchestrator's (taken_over()). True
    when taken.
    """
    for item in store().all():
        if not item.single or item.bank_name != batch.bank_name or not item.questions:
            continue
        mine = item.questions[0]
        if mine.branch != q.branch or not mine.sitting or mine.outcome:
            continue
        view = host.planner(mine.sitting)
        if view is None or view.get("state") in _ENDED_HOST_STATES:
            continue
        q.sitting, q.run_id, q.started_at, q.problem = mine.sitting, mine.run_id, mine.started_at or _now(), ""
        q.path = q.path or mine.path
        q.person_mark = 0
        store().save(batch)
        store().remove(item.id)
        emit("pipeline", "batch_took_over", f"Batch #{batch.issue} took over the conversation already on {q.branch}.",
             console=False, batch_id=batch.id)
        return True
    return False


def tick(batch_id: str, host: Optional[PlannerHost] = None) -> None:
    """
    One step of the scheduler, safe to repeat: notes how each question's
    sitting ended, keeps each locked plan and each final review, sends the
    approved builds (the first alone), starts the Planners there is room for,
    and closes the request once every question is in the bank. Then, outside
    the batch's lock (it reads the request on GitHub), gives the orchestrator
    the cross-check when one is due, and the approval of the batch plan its
    chat was busy for. Called every few seconds while a batch runs
    (BatchRunner) and after each action on it.
    """
    host = host or planner_host()
    _step(batch_id, host)
    _keep_marks(batch_id)
    _add_next(batch_id, host)
    _deliver_cross_check(batch_id, host)
    _coordinate(batch_id, host)
    try:
        untold = store().load(batch_id).plan_approval_untold
    except KeyError:
        return
    if untold:
        tell_plan_approved(batch_id, host)  # an approval its chat was busy for


_mark_tried: dict = {}  # (batch id, position) -> when this process last tried to mark the question's draft


def _keep_marks(batch_id: str) -> None:
    """
    The drafts' marks on GitHub (agents/draft_mark.py), outside the batch's lock: a new question's
    draft is marked once its Planner made it, a mark is renewed every RENEW_MINUTES while its Planner
    works, and removed once it stopped. GitHub away: tried again at the next tick.
    """
    from agents import draft_mark
    try:
        batch = store().load(batch_id)
        root = _bank(batch.bank_name).path
    except (KeyError, ValueError):
        return
    now = datetime.datetime.now()
    changed = {}
    for position, q in enumerate(batch.questions, start=1):
        if not q.branch:
            continue
        try:
            if q.outcome and q.mark_at:
                draft_mark.release(root, q.branch)
                changed[position] = ""
            elif q.sitting and not q.outcome and not q.mark_at:
                # At most once a minute: a draft whose pull request isn't open yet is asked again later.
                key = (batch_id, position)
                if time.monotonic() - _mark_tried.get(key, -60.0) < 60:
                    continue
                _mark_tried[key] = time.monotonic()
                if not draft_mark.claim(root, q.branch) and draft_mark.kept_line(root, q.branch):
                    changed[position] = _now()
            elif q.sitting and not q.outcome and q.mark_at:
                age = now - datetime.datetime.fromisoformat(q.mark_at)
                if age >= datetime.timedelta(minutes=draft_mark.RENEW_MINUTES):
                    draft_mark.renew(root, q.branch)
                    changed[position] = _now()
        except (RuntimeError, OSError, ValueError):
            continue
    if changed:
        def change(b: Batch) -> None:
            for position, when in changed.items():
                b.question(position).mark_at = when
        store().update(batch_id, change)


def _step(batch_id: str, host: Optional[PlannerHost]) -> None:
    batches = store()
    with batches.lock:
        try:
            batch = batches.load(batch_id)
        except KeyError:
            return
        if batch.state == DISCARDED:
            _discard_step(batch, host)
            batches.save(batch)
            return
        if batch.state != RUNNING or host is None:
            return
        views = {q.sitting: host.planner(q.sitting) for q in batch.questions if q.sitting and not q.outcome}
        if any(views.get(q.sitting) is None for q in batch.questions if q.sitting and not q.outcome):
            if batch.paused != "restart":
                batch.paused = "restart"
                batches.save(batch)
            return

        for position, q in enumerate(batch.questions, start=1):
            view = views.get(q.sitting)
            if view is None:
                continue
            if not q.branch:
                # A new question's draft is made by its Planner's first step (agents/work.py's road).
                made = (view.get("conversation") or {}).get("question") or {}
                q.branch = made.get("branch_name") or ""
                q.path = made.get("relative_path") or q.path
            q.locked_plan = locked_plan_in(view.get("records") or []) or q.locked_plan
            called = (view.get("conversation") or {}).get("name")
            if batch.single and q.mode == "NEW" and called:
                q.title, q.named = called, True
            note_review(batch, position, view)
            if view.get("state") in _ENDED_HOST_STATES:
                q.outcome, q.ended_at = _outcome(view), _now()
                q.ended_why = str(view.get("crash") or "")[:800]
                q.add_failed = q.outcome == CRASHED and _add_was_pressed(view.get("records") or [])
                note_review(batch, position, view)  # where it stands now: in the bank, kept, ...

        # The first approved plan builds alone (the trial): the others go once its build passed.
        if batch.trial and not batch.trial_released:
            trial = batch.question(batch.trial)
            review = ((views.get(trial.sitting) or {}).get("conversation") or {}).get("review") or {}
            if trial.outcome == ADDED or review.get("build_passed"):
                batch.trial_released = True
        _drop_a_trial_that_never_built(batch)
        for position, q in enumerate(batch.questions, start=1):
            if q.build_sent and not q.outcome and stage_of(batch, position, views.get(q.sitting))[0] == PLAN_READY:
                q.build_sent = q.approved = False  # Build it didn't lock the plan: asked again
                _drop_a_trial_that_never_built(batch)  # if it was the first build, it never ran (A1)
            if batch.go_on and not q.outcome and q.sitting:
                if (q.auto_answers < AUTO_ANSWERS_PER_QUESTION
                        and stage_of(batch, position, views.get(q.sitting))[0] == YOUR_REPLY
                        and not taken_over(q, views.get(q.sitting)) and host.answer_alone(q.sitting, YOU_DECIDE)):
                    q.auto_answers += 1
                    batches.save(batch)
                    continue
                if _fix_found(batch, position, views.get(q.sitting), host):
                    batches.save(batch)  # sent: kept at once
                if not q.build_sent and stage_of(batch, position, views.get(q.sitting))[0] == PLAN_READY \
                        and not (batch.single and taken_over(q, views.get(q.sitting))):  # they talk about it: theirs to build
                    q.approved, q.approved_by = True, "batch"
                    q.approved_drafts = plan_version(views.get(q.sitting))
                    # Settled: nobody is asked about it any more, so what follows it starts now, not after its build.
                    q.locked_plan = q.locked_plan or _plans((views.get(q.sitting) or {}).get("records") or [])[-1][0]
            if not q.approved or q.build_sent or q.outcome:
                continue
            if batch.trial and batch.trial != position and not batch.trial_released:
                continue
            if stage_of(batch, position, views.get(q.sitting))[0] not in (PLAN_READY, APPROVED):
                continue
            if q.approved and q.approved_drafts != len(_plans((views.get(q.sitting) or {}).get("records") or [])):
                q.approved = False  # the plan changed since it was approved: the person approves it again
                continue
            if host.approve_plan(q.sitting, by=q.approved_by or "person"):
                q.build_sent = True
                if not (batch.go_on and len(batch.questions) <= SMALL_BATCH):
                    batch.trial = batch.trial or position
                batches.save(batch)  # sent: kept at once, so a failure further on can't send it twice

        # A follower of a question that ended without a locked plan can't start: said, not waited for forever.
        for q in batch.questions:
            if q.sitting or q.outcome or q.problem:
                continue
            lost = [p for p in q.follows if batch.question(p).outcome and not batch.question(p).locked_plan]
            if lost:
                q.problem = (f"it follows question {lost[0]}, which ended without a locked plan. "
                             f"Resume tries it again once that one has one.")

        # Start the Planners there is room for, in order, a follower once what it follows is locked.
        if not batch.paused and not batch.single:  # one on its own is started by agents/work.py only
            running = sum(1 for q in batch.questions if q.sitting and not q.outcome)
            for position, q in enumerate(batch.questions, start=1):
                if running >= max_runs():
                    break
                if q.sitting or q.outcome or q.problem:
                    continue
                if any(not batch.question(p).locked_plan for p in q.follows):
                    continue
                _start_question(batch, position, host)
                batches.save(batch)  # a draft made on GitHub is kept at once
                if q.sitting:
                    running += 1

        # The cross-check is due once every question not discarded has its final review, and
        # due again after a new round on any of them, once all are final again (THE CROSS-CHECK).
        signature = "" if batch.single else reviews_signature(batch, views)
        batch.cross_check_due = signature if signature and signature != batch.cross_check_done else ""
        # The Coordinator's check of the plans is due once every running Planner has its plan ready and that
        # set of plans wasn't checked yet; capped, and off when the person switched it off.
        plans = "" if batch.single or not batch.auto_coordinate or \
            batch.plan_checks >= PLAN_CHECKS_PER_QUESTION * len(batch.questions) else plans_signature(batch, views)
        batch.plan_check_due = plans if plans and plans != batch.plan_check_done else ""

        # Over when every question ended, or can't start. The request closes only once every
        # question is in the bank, and the batch is done only once it is closed (tried again next tick).
        if batch.questions and all(q.outcome or (q.problem and not q.sitting) for q in batch.questions):
            if all(q.outcome == ADDED for q in batch.questions):
                if not batch.closed_request and not batch.single:  # one on its own: its PR closes its issue
                    _close_request(batch)
                if batch.closed_request or batch.single:
                    batch.state = DONE
            else:
                batch.state = ENDED
        batches.save(batch)


def _add_was_pressed(records: list) -> bool:
    """The person's Add to bank was recorded (the interface's APPROVE) and no merge followed it."""
    pressed = False
    for record in records:
        if record.get("event") == "review_decision" and record.get("agent") == "interface":
            pressed = record.get("decision") == "APPROVE"
        elif record.get("event") == "pr_merged":
            pressed = False
    return pressed


# --- Abandoning a batch -------------------------------------------------------------------------


def abandon(batch_id: str, delete_drafts: bool, close_issues: bool, host: Optional[PlannerHost] = None) -> Batch:
    """
    The person abandons the batch (see THE RULES above): every Planner still
    running is stopped now; `delete_drafts`: each draft not in the bank closed
    and its branch deleted; `close_issues`: its sub-issues and the request
    closed as not planned. The GitHub part runs on the scheduler's thread,
    each question once its Planner has stopped. A question already in the bank
    is left as it is. Asked again, it does what wasn't asked the first time
    and tries again whatever was left.
    """
    host = host or planner_host()

    def change(b: Batch) -> None:
        if b.state == DONE:
            raise ValueError("Every question of this batch is in the bank: there is nothing to abandon.")
        if b.state != DISCARDED:
            b.state, b.abandoned_at, b.paused = DISCARDED, _now(), ""
        b.delete_drafts = b.delete_drafts or delete_drafts
        b.close_issues = b.close_issues or close_issues
        for q in b.questions:
            if q.discarded and q.outcome != ADDED and (q.problem or delete_drafts or close_issues):
                q.discarded, q.problem = False, ""
    batch = _updated(batch_id, change)
    if host is not None:
        for q in batch.questions:
            if q.sitting and not q.outcome:
                try:
                    host.stop_planner(q.sitting)
                except Exception:  # noqa: BLE001 - gone already: the scheduler notes how it ended
                    pass
    emit("pipeline", "batch_abandoned", f"The batch of issue #{batch.issue} was abandoned.", console=False,
         batch_id=batch.id)
    runner().ensure_running()
    return batch


def _discard_step(batch: Batch, host: Optional[PlannerHost]) -> None:
    """One step of an abandoned batch: each question whose Planner has stopped, its draft and sub-issue as asked."""
    from agents import question_bank
    root = None
    for q in batch.questions:
        if q.discarded:
            continue
        if q.sitting and not q.outcome:
            view = _view(host, q)
            if view is not None and view.get("state") not in _ENDED_HOST_STATES:
                continue  # still finishing its step: its branch is dealt with once it stops
            q.outcome = ADDED if view is not None and _outcome(view) == ADDED else ABANDONED
            q.ended_at = _now()
        elif not q.outcome:
            q.outcome, q.ended_at = ABANDONED, _now()
        if q.outcome == ADDED:
            q.discarded = True  # in the bank: its draft is merged and its sub-issue closed already
            continue
        left = []
        try:
            root = root or _bank(batch.bank_name).path
            if batch.delete_drafts and q.branch:
                left += question_bank.discard_draft(q.branch, bank_root=root)
            if batch.close_issues and q.issue:
                question_bank.edit_issue(q.issue, bank_root=root, state="CLOSED", close_reason="not planned")
        except Exception as problem:  # noqa: BLE001 - said on its row; abandoning again tries again
            left.append(str(problem) or type(problem).__name__)
        q.problem = ("Left on GitHub: " + "; ".join(left)) if left else ""
        q.discarded = True
    if batch.close_issues and not batch.closed_request and all(q.discarded for q in batch.questions):
        try:
            question_bank.edit_issue(batch.issue, bank_root=root or _bank(batch.bank_name).path, state="CLOSED",
                                     close_reason="not planned")
            batch.closed_request = True
        except Exception:  # noqa: BLE001 - tried again at the next tick
            pass


def _discard_pending(batch: Batch) -> bool:
    """An abandoned batch with GitHub work still to do."""
    return batch.state == DISCARDED and (any(not q.discarded for q in batch.questions)
                                         or (batch.close_issues and not batch.closed_request))


# --- Merges made outside the batch ------------------------------------------------------------
#
# A question's conversation can end without its draft merged (a crash at Add
# to bank, a draft kept), and the draft be merged later from elsewhere: the
# Concierge, GitHub's own page, "Add to bank again" below. The scheduler only
# reads conversations, so before this the batch never knew, and its request
# stayed open (finding 3 of the live batch test, 2026-10-22: #163). Now GitHub
# is asked, at most once a minute, when the batch is read, and at once after
# a merge this app made.

MERGE_CHECK_SECONDS = 60
_LOOKED_FOR = (CRASHED, KEPT, STOPPED)  # ended, not in the bank, draft perhaps still open


def notice_merges(batch_id: str, now: bool = False) -> Batch:
    """
    Every question not in the bank whose draft's pull request has since been
    merged, marked "In the bank"; the request closed once every question is.
    `now`: ask GitHub whatever the time of the last check. Never raises: a
    GitHub that doesn't answer leaves the batch as it was, for the next look.
    """
    batch = store().load(batch_id)
    looked_for = [q for q in batch.questions if q.outcome in _LOOKED_FOR and q.branch]
    if batch.state not in (RUNNING, ENDED) or not looked_for:
        return batch
    if not now and batch.merges_checked_at and _seconds_between(batch.merges_checked_at, _now()) < MERGE_CHECK_SECONDS:
        return batch
    from agents import question_bank
    root = _bank(batch.bank_name).path
    merged = set()
    for q in looked_for:  # outside the batch's lock: GitHub can be slow
        try:
            if question_bank.pr_state(q.branch, bank_root=root) == "MERGED":
                merged.add(q.branch)
        except Exception:  # noqa: BLE001 - asked again at the next look
            pass

    def change(b: Batch) -> None:
        b.merges_checked_at = _now()
        for q in b.questions:
            if q.outcome in _LOOKED_FOR and q.branch in merged:
                q.outcome, q.ended_at, q.add_failed = ADDED, _now(), False
                if q.review:
                    q.review["status"] = STAGE_WORDS[ADDED]
        if b.questions and all(q.outcome == ADDED for q in b.questions):
            if not b.closed_request:
                _close_request(b)
            if b.closed_request:
                b.state = DONE
    return _updated(batch_id, change)


def notice_merge_of(bank_name: str, branch: str) -> None:
    """A draft was merged by this app outside its batch (the Concierge): its batch, if any, notices now."""
    try:
        for batch in store().all():
            if batch.bank_name == bank_name and any(q.branch == branch for q in batch.questions):
                notice_merges(batch.id, now=True)
    except Exception:  # noqa: BLE001 - the page's next look notices it anyway
        pass


def add_again(batch_id: str, position: int) -> Batch:
    """
    The page's "Add to bank again", for a question whose Add to bank crashed
    before the merge (finding 2 of the live batch test, 2026-10-22): its draft's
    pull request, as GitHub has it, merged into the bank, then noticed. What the
    person approved is that draft; a commit the crash left unpushed (the
    decision's own log line) stays on the local branch.
    """
    batch = store().load(batch_id)
    q = batch.question(position)
    if not q.add_failed or not q.branch:
        raise ValueError(f"Question {position}'s Add to bank didn't fail: there is nothing to try again.")
    from agents import question_bank
    root = _bank(batch.bank_name).path
    state = question_bank.pr_state(q.branch, bank_root=root)
    if state == "OPEN":
        question_bank.merge_branch_to_main(q.branch, bank_root=root)
        emit("pipeline", "batch_added_again", f"Question {position}'s draft added to the bank from the batch page.",
             console=False, batch_id=batch.id)
    elif state != "MERGED":  # merged meanwhile: only noticed below
        raise ValueError(f"Question {position}'s draft has no open pull request on GitHub, so there is nothing to merge.")
    return notice_merges(batch_id, now=True)


def _seconds_between(earlier: str, later: str) -> float:
    try:
        return (datetime.datetime.fromisoformat(later) - datetime.datetime.fromisoformat(earlier)).total_seconds()
    except ValueError:
        return float("inf")


def _close_request(batch: Batch) -> None:
    """Every question is in the bank: the request is done (its sub-issues closed with their drafts)."""
    from agents.question_bank import edit_issue
    try:
        edit_issue(batch.issue, bank_root=_bank(batch.bank_name).path, state="CLOSED", close_reason="completed")
        batch.closed_request = True
        emit("pipeline", "batch_done", f"Every question of issue #{batch.issue} is in the bank: it is closed.",
             console=False, batch_id=batch.id)
    except Exception:
        pass  # tried again at the next tick


class BatchRunner:
    """
    The scheduler's thread: tick() for every running batch, every few seconds,
    while there is one. Started (or woken, for a step now) when a batch starts
    or after an action on it; it ends by itself once none is running. One per
    process (runner()); tests stub it (tests/conftest.py) unless they ask for
    the real one, which they stop() at the end.
    """

    def __init__(self, interval: float = 2.0):
        self.interval = interval
        self._thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._wake = threading.Event()      # a step is wanted now (and the thread mustn't end before it)
        self._stopping = threading.Event()  # stop(): this runner is done for good

    def ensure_running(self) -> None:
        """A step soon (at once when the thread waits), the thread started if it isn't running."""
        with self._lock:
            self._wake.set()
            if not self._stopping.is_set() and (self._thread is None or not self._thread.is_alive()):
                self._thread = threading.Thread(target=self._loop, daemon=True, name="batch-runner")
                self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """End the thread for good (a test's teardown): it finishes the step it is in."""
        self._stopping.set()
        self._wake.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)

    def _loop(self) -> None:
        while not self._stopping.is_set():
            self._wake.clear()
            # A batch that ended still gets its cross-check, and one still agreed the approval its chat was
            # busy for, once the orchestrator's chat is open (and waiting).
            running = [b.id for b in store().all() if (b.state == RUNNING and b.paused != "restart")
                       or _discard_pending(b) or ((b.cross_check_due or b.plan_approval_untold)
                                                  and talk_session(b.id) is not None)]
            if not running:
                with self._lock:
                    # Ends only when nobody asked for a step meanwhile: a Start in that instant isn't lost.
                    if not self._wake.is_set():
                        self._thread = None
                        return
                continue
            for batch_id in running:
                if self._stopping.is_set():
                    return
                try:
                    tick(batch_id)
                except Exception as problem:  # never lets the thread die: said on the batch's page (A7)
                    emit("pipeline", "batch_problem", f"The batch's scheduler hit a problem: {problem}", console=False)
                    note_scheduler_problem(batch_id, str(problem) or type(problem).__name__)
                else:
                    note_scheduler_problem(batch_id, "")
            self._wake.wait(self.interval)


def note_scheduler_problem(batch_id: str, problem: str) -> None:
    """Keep the scheduler's last problem on the batch ("" once a step goes through), for its page (A7)."""
    try:
        if store().load(batch_id).scheduler_problem == problem:
            return

        def change(b: Batch) -> None:
            b.scheduler_problem, b.scheduler_problem_at = problem, (_now() if problem else "")
        store().update(batch_id, change)
    except Exception:  # the batch's file itself can't be read or written: the log above has it
        pass


_runner = BatchRunner()


def runner() -> BatchRunner:
    return _runner


# --- What the page and the orchestrator read -----------------------------------------------------------


def view(batch_id: str, host: Optional[PlannerHost] = None) -> dict:
    """
    The batch as the page shows it and the orchestrator reads it, all from the
    code: each question's stage and since when, what its Planner is doing now,
    what can be approved, who has it; what waits for the person.
    """
    host = host or planner_host()
    batch = notice_merges(batch_id)  # a draft merged elsewhere since (at most once a minute)
    questions, needs, views = [], [], {}
    for position, q in enumerate(batch.questions, start=1):
        v = _view(host, q)
        if q.sitting and not q.outcome:
            views[q.sitting] = v
        stage, at = stage_of(batch, position, v)
        if stage == PLAN_READY and batch.go_on and not batch.paused and batch.state == RUNNING:
            stage = APPROVED  # nobody is asked: the scheduler's next step takes it (_step)
        questions.append({
            "position": position, "issue": q.issue, "title": q.title, "mode": q.mode, "path": q.path,
            "branch": q.branch, "pr_url": q.pr_url, "sitting": q.sitting if v is not None else "",
            "stage": stage, "stage_words": STAGE_WORDS[stage], "since": at,
            **_doing(v),
            **_for_the_page(batch, position, v, stage),
            "follows": list(q.follows), "approved": q.approved, "can_approve": stage == PLAN_READY,
            # The plan the page shows: sent back with an approval, which holds only for that one (A13).
            "plan_version": plan_version(v),
            # Only while its conversation goes on: a question that ended (in the bank, kept, stopped) has no
            # Planner left to steer, so no "You're talking to its Planner" and Hand back on its row (tester, 2026-12-04).
            "taken_over": taken_over(q, v) and stage not in OUTCOMES, "problem": q.problem,
            "add_failed": q.add_failed and stage == CRASHED,
            # Why it stopped on an error, for its row's Carry on (a colleague's save first: their version).
            "ended_why": q.ended_why if stage in (CRASHED, KEPT) else "",
            # The cross-check's suggested changes and whether they can go to its Planner now (issue #45).
            # Not once the question is in the bank: the person added it after reading the review, so a
            # "Do not approve yet" from before showed under "In the bank" with a dead Send (tester D, 2026-12-04).
            "suggested": q.suggested if stage != ADDED else "", "suggestion_sent_at": q.suggestion_sent_at,
            "starts_with_suggestion": bool(q.asked_before_start) and _not_started(q),
            "why_not_send": why_not_send(q, v) if q.suggested and not q.suggestion_sent_at and stage != ADDED else "",
        })
        if q.problem and q.discarded:
            needs.append(f"Question {position}: {q.problem}. Abandoning the batch again tries again.")
        elif q.problem:
            needs.append(f"Question {position} couldn't start: {q.problem}")
        if q.add_failed and stage == CRASHED:
            needs.append(f"Question {position}'s Add to bank stopped on an error before the merge. "
                         "Its draft is safe: add it again from its row.")
    trial_held = bool(batch.trial) and not batch.trial_released and batch.question(batch.trial).build_sent and \
        questions[batch.trial - 1]["stage"] in (REVIEW,) + OUTCOMES
    if batch.paused == "restart":
        needs.append("The app restarted: the batch is paused until you resume it.")
    if trial_held:
        trial_stage = questions[batch.trial - 1]["stage"]
        needs.append("The first build didn't pass STACK's checks, so the other approved plans wait."
                     if trial_stage == REVIEW else
                     f"The first approved question ended before a passing build ({STAGE_WORDS[trial_stage].lower()}), "
                     f"so the other approved plans wait.")
    if plan_asks_approval(batch) and batch.state == DRAFT:
        needs.append("The batch plan waits for your approval before the batch starts.")
    asking = [str(q["position"]) for q in questions if q["stage"] == YOUR_REPLY]
    if asking:
        needs.append(f"Question{'s' if len(asking) != 1 else ''} {', '.join(asking)}: "
                     f"{'their Planners ask' if len(asking) != 1 else 'its Planner asks'} you something "
                     "before writing the plan. Open the conversation to reply.")
    ready = sum(1 for q in questions if q["can_approve"])
    if ready:
        needs.append(f"{ready} plan{'s' if ready != 1 else ''} ready for your approval.")
    reviews = sum(1 for q in questions if q["stage"] == REVIEW and not q["doing"])
    if reviews:
        needs.append(f"{reviews} question{'s' if reviews != 1 else ''} ready for your review.")
    if batch.state == DISCARDED:
        asked = [what for what, yes in (("its drafts deleted", batch.delete_drafts),
                                        ("its issues closed", batch.close_issues)) if yes]
        stopping = sum(1 for q in batch.questions if not q.discarded and q.sitting and not q.outcome)
        needs.append("You abandoned this batch: its Planners stop" + "".join(f", {a}" for a in asked) + "."
                     + (f" Waiting for {stopping} Planner{'s' if stopping != 1 else ''} to finish the step "
                        f"{'they are' if stopping != 1 else 'it is'} in." if stopping else "")
                     + (" Under way on GitHub." if _discard_pending(batch) and not stopping else ""))
    if batch.state == ENDED:
        # Shown on the batch's page too: the issue, the page's word for it (docs/ui_restructure.md 2.6).
        needs.append("Every question's conversation is over, but not all are in the bank: the issue stays open.")
    return {
        "id": batch.id, "bank_name": batch.bank_name, "issue": batch.issue, "title": batch.title,
        "state": batch.state, "paused": batch.paused, "category": batch.category,
        "created_at": batch.created_at, "started_at": batch.started_at,
        "max_runs": max_runs(),
        "running": sum(1 for q in questions if q["stage"] in (PLANNING, YOUR_REPLY, PLAN_READY, APPROVED, BUILDING, REVIEW)),
        "trial": batch.trial, "trial_held": trial_held, "closed_request": batch.closed_request,
        "abandoned_at": batch.abandoned_at, "delete_drafts": batch.delete_drafts, "close_issues": batch.close_issues,
        "discard_pending": _discard_pending(batch),
        "questions": questions, "needs": needs, "server_time": _now(),
        "cross_check": cross_check_state(batch, views),
        # The batch plan, its documents and the Coordinator's check of the plans (Michele, 2026-11-26).
        "batch_plan": {"text": batch.plan_text, "version": batch.plan_version, "by": batch.plan_by,
                       "approved": plan_approved_now(batch), "approved_version": batch.plan_approved,
                       "asks_approval": plan_asks_approval(batch)},
        "sources": list(batch.sources),
        "auto_coordinate": batch.auto_coordinate,
        "go_on": batch.go_on,
        "coordination": list(batch.coordination[-10:]),
        "plan_check": {"due": bool(batch.plan_check_due), "checks": batch.plan_checks,
                       "most": PLAN_CHECKS_PER_QUESTION * len(batch.questions)},
        # The scheduler's last step that failed (A7): it tries again every few seconds.
        "scheduler_problem": {"text": batch.scheduler_problem, "at": batch.scheduler_problem_at},
    }


def _for_the_page(batch: Batch, position: int, view: Optional[dict], stage: str) -> dict:
    """
    What the person can settle from the batch's page without opening the question: what its Planner asks
    (`asks`), whether it can go into the bank and what is left to decide (`can_add`, `why_not_add`).
    """
    q = batch.question(position)
    asks = ""
    if stage == YOUR_REPLY:
        asks = next((str(r.get("message") or "") for r in reversed(view.get("records") or [])
                     if r.get("event") == "message" and r.get("agent") == "planner"), "")
    why = why_not_add(view) if stage == REVIEW else ""
    words = {}
    if stage == REVIEW and view.get("state") == "working":
        words = {"stage_words": "Going into the bank" if q.adding == "sent" else "The Planner is reviewing it"}
    elif stage == REVIEW and ("to fix" in why or "would change" in why):
        words = {"stage_words": "Something to fix"}
    return {**words, "asks": asks[:_SAID_LIMIT], "can_add": stage == REVIEW and not why and not q.adding,
            "why_not_add": why, "adding": q.adding, "add_refused": q.add_refused if stage == REVIEW else "",
            "auto_fixes": q.auto_fixes}


def at_work_here(bank_name: str, host: Optional[PlannerHost] = None) -> dict:
    """
    {draft branch: its conversation on this computer}: which sitting, its stage in the batch page's words and
    what it is doing now, for each question whose conversation goes on, in a batch or on its own. In progress
    said "Your assistant is writing it" of every draft, also one waiting at its review (2026-12-28).
    """
    host = host or planner_host()
    found = {}
    for batch in store().all():
        if batch.bank_name != bank_name or batch.state == DISCARDED:
            continue
        for position, q in enumerate(batch.questions, start=1):
            v = _view(host, q) if q.branch and not q.outcome else None
            if v is None:
                continue
            stage, _since = stage_of(batch, position, v)
            if stage in OUTCOMES:
                continue
            if stage == PLAN_READY and batch.go_on and not batch.paused and batch.state == RUNNING:
                stage = APPROVED  # as view() says it
            found[q.branch] = {"sitting": q.sitting, "stage": stage, "stage_words": STAGE_WORDS[stage],
                               "doing": _doing(v)["doing"]}
    return found


def _doing(view: Optional[dict]) -> dict:
    """
    What a question's Planner sitting is doing now, for its row (Michele,
    2026-10-23: live updates in the table): the chat's own status line
    (agents/run_status.py's activity_line, the host's "activity") while it
    works, with when its newest record was logged; ""
    while it waits or before it starts. The page reads it every few seconds.
    """
    if not view or view.get("state") != "working" or not view.get("activity"):
        return {"doing": "", "doing_since": ""}
    records = view.get("records") or []
    return {"doing": str(view["activity"]).rstrip("…").strip(),
            "doing_since": (records[-1].get("timestamp") or "") if records else ""}


def _minutes_since(since: str, now: str) -> int:
    try:
        delta = datetime.datetime.fromisoformat(now) - datetime.datetime.fromisoformat(since)
    except ValueError:
        return 0
    return max(0, round(delta.total_seconds() / 60))


def describe(batch_view: dict) -> str:
    """The view in words, for the orchestrator (read_batch)."""
    lines = [f"Batch for issue #{batch_view['issue']} ({batch_view['title']}), {batch_view['state']}"
             + (f", paused ({batch_view['paused']})" if batch_view["paused"] else "")
             + f": {batch_view['running']} running, at most {batch_view['max_runs']} at once."]
    if batch_view["category"]:
        lines.append(f"New questions go in: {batch_view['category']}")
    plan = batch_view.get("batch_plan") or {}
    if plan.get("version"):
        lines.append(f"The batch plan: version {plan['version']}, saved by the {plan.get('by') or 'Coordinator'}, "
                     + ("approved by the person." if plan.get("approved") else "not approved by the person yet."))
    else:
        lines.append("No batch plan yet.")
    if batch_view.get("sources"):
        lines.append("It works from: " + ", ".join(batch_view["sources"]))
    if not batch_view.get("auto_coordinate", True):
        lines.append("The person switched off your own changes to the plans: keep them for the person (suggest_changes).")
    for q in batch_view["questions"]:
        issue = f"#{q['issue']}" if q["issue"] else "(no sub-issue yet)"
        since = f", for {_minutes_since(q['since'], batch_view['server_time'])} min" if q["since"] else ""
        follows = f", follows {', '.join(f'Q{p}' for p in q['follows'])}" if q["follows"] else ""
        held = ", the person is talking to its Planner" if q["taken_over"] else ""
        doing = f"; now: {q['doing']}" if q["doing"] else ""
        lines.append(f"Q{q['position']} {issue} {q['title']} [{q['mode']}{' ' + q['path'] if q['path'] else ''}]: "
                     f"{q['stage_words']}{since}{doing}{follows}{held}")
    if batch_view["needs"]:
        lines.append("Waiting for the person: " + " ".join(batch_view["needs"]))
    problem = (batch_view.get("scheduler_problem") or {}).get("text")
    if problem:
        lines.append(f"The scheduler's last step failed (it tries again every few seconds): {problem}")
    if (batch_view.get("cross_check") or {}).get("text"):
        lines.append(batch_view["cross_check"]["text"])
    return "\n".join(lines)


# How much of a Planner's whole conversation the Coordinator reads (planner_summary's whole): each message, then all.
_WHOLE_MESSAGE, _WHOLE_LIMIT = 2000, 16000


def planner_summary(batch_id: str, position: int, host: Optional[PlannerHost] = None, whole: bool = False) -> str:
    """
    One question's Planner, summed up for the orchestrator: its stage, its
    latest plan, its last message. `whole`: its conversation too, every message
    of the Planner, the person and the Coordinator in order (Michele,
    2026-11-26: the Coordinator "should look at the single conversations it
    holds with the planners"), cut to _WHOLE_LIMIT from its start.
    """
    host = host or planner_host()
    batch = store().load(batch_id)
    q = batch.question(position)
    v = _view(host, q)
    stage, at = stage_of(batch, position, v)
    lines = [f"Q{position} #{q.issue} {q.title}: {STAGE_WORDS[stage]}"
             + (f", for {_minutes_since(at, _now())} min" if at else "")]
    if v is None:
        return "\n".join(lines + ["(No conversation to read.)"] + ([f"Locked plan:\n{q.locked_plan}"] if q.locked_plan else []))
    records = v.get("records") or []
    plans = _plans(records)
    if plans:
        plan, locked, _ = plans[-1]
        lines.append(f"{'Locked plan' if locked else 'Plan draft'}:\n{plan.strip()}")
    said = [r for r in records if r.get("event") == "message" and r.get("agent") == "planner"]
    if said:
        last = str(said[-1].get("message") or "")
        lines.append("The Planner's last message:\n" + (last if len(last) <= 1500 else last[:1500] + " (…)"))
    review = (v.get("conversation") or {}).get("review")
    if review:
        lines.append(f"Review: the build {'passed' if review.get('build_passed') else 'did not pass'} STACK's checks; "
                     f"{len(review.get('observations') or [])} marks to confirm, "
                     f"{len(review.get('findings') or [])} student findings.")
    if taken_over(q, v):
        lines.append("The person is talking to this Planner.")
    if whole:
        talk = []
        for r in records:
            if r.get("event") == "message" and r.get("agent") in ("planner", "user"):
                who = "The Planner" if r.get("agent") == "planner" else "The person"
            elif r.get("event") == "orchestrator_message":
                who = "You (the Coordinator)"
            else:
                continue
            talk.append(f"{who}: {_cut(r.get('message'), _WHOLE_MESSAGE)}")
        lines.append("The conversation:\n" + (_cut("\n\n".join(talk), _WHOLE_LIMIT) if talk else "(nothing said yet)"))
    return "\n".join(lines)


def assign_question(batch_id: str, position: int, people: list) -> str:
    """
    Put people on a question of the batch (issue #39: the coordinator split the work in the chat,
    and every row still said she was on it): its sub-issue and its draft, when it has one yet.
    """
    if not people:
        raise ValueError("Name who to put on it.")
    batch = store().load(batch_id)
    q = batch.question(position)
    if not q.issue:
        raise ValueError(f"Question {position} has no sub-issue yet: start the batch first.")
    from agents.bank_requests import assign_draft, assign_request
    bank = _bank(batch.bank_name)
    assign_request(bank, q.issue, add=people)
    if q.branch:
        assign_draft(bank, q.branch, add=people)
    return f"Question {position} (#{q.issue}) is now {', '.join(people)}'s."


ASKED_BEFORE_START = ("\n\nBefore you started, the person asked for this change; where it differs from the above, "
                      "it holds:\n{changes}")

SUGGESTION_MESSAGE = "Please make these changes, found by the batch's cross-check, and build it again:\n{changes}"


def suggest_changes(batch_id: str, position: int, changes: str) -> Batch:
    """
    Keep what the orchestrator's cross-check suggests changing in one question
    (issue #45: its findings went nowhere, and the person typed them again into
    each question). Nothing is sent: the person sends it from the batch's page
    (send_suggestion), or tells the orchestrator to. A new one replaces it.
    """
    if not changes.strip():
        raise ValueError("Say what to change first.")

    def change(b: Batch) -> None:
        q = b.question(position)
        q.suggested, q.suggested_at, q.suggestion_sent_at = changes.strip(), _now(), ""
    return _updated(batch_id, change)


def _not_started(q: BatchQuestion) -> bool:
    """Its Planner hasn't begun: it waits for a plan it follows, or for its turn."""
    return not q.sitting and not q.outcome


def why_not_send(q: BatchQuestion, view: Optional[dict]) -> str:
    """Why the suggestion can't go to its Planner now, in words; "" when it can."""
    if not q.suggested:
        return "Nothing is suggested for it."
    if q.suggestion_sent_at:
        return "Sent already."
    if _not_started(q):
        return ""
    if view is None or view.get("state") in _ENDED_HOST_STATES:
        return "Its conversation is over: carry on with the AI on its draft, then ask for these changes."
    if view.get("state") != "waiting_for_user":
        return "Its Planner is working: send these when it waits for you."
    return ""


def send_suggestion(batch_id: str, position: int, host: Optional[PlannerHost] = None) -> str:
    """
    Send a question's suggested changes to its Planner as the person's own
    request (they pressed Send, or asked the orchestrator to): a new build round
    with them. For a question that hasn't started, they are kept for its Planner's
    first message (a tester's Q4, waiting for Q1's plan, was refused with "its
    conversation is over", 2026-12-28). ValueError in words when it can't go now.
    """
    host = host or planner_host()
    q = store().load(batch_id).question(position)
    why = why_not_send(q, _view(host, q))
    if why:
        raise ValueError(f"Question {position}: {why}")
    if _not_started(q):
        def keep(b: Batch) -> None:
            waiting = b.question(position)
            if not _not_started(waiting):
                raise ValueError(f"Question {position}: its Planner started just now; try again when it waits.")
            waiting.asked_before_start, waiting.suggestion_sent_at = waiting.suggested, _now()
        _updated(batch_id, keep)
        return f"Question {position}'s Planner starts with these changes."
    if not host.tell_as_person(q.sitting, SUGGESTION_MESSAGE.format(changes=q.suggested)):
        raise ValueError(f"Question {position}: its Planner stopped waiting just now; try again when it waits.")

    def change(b: Batch) -> None:
        b.question(position).suggestion_sent_at = _now()
    store().update(batch_id, change)
    return f"Sent to question {position}'s Planner: it builds again with these changes."


def message_planner(batch_id: str, position: int, text: str, host: Optional[PlannerHost] = None) -> str:
    """
    The orchestrator's words to a question's Planner, marked as its own: a
    message when the Planner waits, a note it reads at its next step when it
    works. Refused (ValueError) once the person is talking to that Planner:
    the person's word wins.
    """
    host = host or planner_host()
    batch = store().load(batch_id)
    q = batch.question(position)
    v = _view(host, q)
    if v is None or v.get("state") in _ENDED_HOST_STATES:
        raise ValueError(f"Question {position}'s Planner isn't running.")
    if taken_over(q, v):
        raise ValueError(f"The person is talking to question {position}'s Planner, so their word holds: "
                         f"say it to the person instead.")
    if not text.strip():
        raise ValueError("Write the message first.")
    return host.send(q.sitting, text.strip())
