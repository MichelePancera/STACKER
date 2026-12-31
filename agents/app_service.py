"""
What a front end does with the agents, apart from drawing: start and stop
them, pass on the user's replies, know who the user is talking to. The dev
UI (ui/app.py) is this module's first user; the web app (cleanup review
D6) is meant to be the second. Nothing here imports Streamlit.

WHY (cleanup review D4, 2026-10-02): all of this lived inside the
Streamlit file, among its widgets, partly worked out by re-reading the log.
A second front end could only have copied it, and copies drift. Here it is
plain Python with a narrow surface, and testable without a browser.

WHAT'S HERE:
- new_user_session(): a session (agents/session.py) for one person in a
  front end, with its own settings, events and log.
- AgentRun: one sitting of the agents. start(), stop(), reply(),
  continue_build(), send_navigation(), post_note(); its state (awaiting, finished,
  stopped, error...); its records and the thinking in flight, from the
  session's event stream (agents/event_stream.py).
- current_agent() and build_running(): who the user is talking to, and
  whether a build round is under way, read off a sitting's records.
- BankBrowser: the banks' questions, open sessions and versions, each bank
  downloaded once and then read locally; preview_version() puts one
  version on a sitting's transcript. selection_note() is what the agent
  is told about a question the user is only looking at.
- Saving a hand edit: save_blocked() (only while the pipeline waits),
  save_targets() (where it can go), save_needs_a_choice(), and
  commit_hand_edit() (the commit, and its record on the transcript). The
  editing itself is agents/human_edit.py; the editor's boxes are the
  front end's.

HOW A FRONT END FOLLOWS A RUN: the run's own thread writes everything to
the session's event stream: every transcript line through emit(), and the
run events (waiting, cost, error, finished). A front end that can be
pushed to waits on the stream (EventStream.wait_for_news); the Streamlit
page looks at it once a second (ui/session_watch.py). The flags on AgentRun
(awaiting, finished...) say the same as the run events, for a front end
that asks instead.
"""

import contextlib
import os
import queue
import subprocess
import threading
import time
import traceback
import uuid
from typing import Callable, Optional

from agents import backend_router, checked_marks, pipeline_runner
from agents.agent_notes import NoteBox, listening_for_notes
from agents.event_stream import ERROR, FINISHED
from agents.human_edit import (
    SaveTarget,
    based_on_current,
    branch_identity,
    commit_human_edit,
    describe_fields_change,
    editing_session_from_record,
    is_new_question,
    open_session_for_save,
    save_targets_for_question,
)
from agents.interface_decision import DECISION_MARKER, InterfaceDecision, format_interface_decision
from agents.live_thinking import clear_live_thinking
from agents.navigation_request import NAVIGATION_MARKER, NavigationRequest, format_navigation_request
from agents.progress_log import emit, emit_run_event
from agents.preview_service import question_title
from agents.question_review import mark_path, mark_text, new_mark, read_mark, status as review_status
from agents.question_bank import (
    _layout_for,
    commit_review_mark,
    EditingSession,
    at_once,
    fetch_bank,
    remote_heads,
    list_question_files,
    list_question_versions,
    merge_pr,
    is_ahead,
    open_pull_request_branches,
    push_if_ahead,
    remote_branch_commits,
    reserved_new_question_path,
    stored_form,
    questions_changed_on_branch,
    read_all_question_files,
    read_all_review_marks,
    read_question_file,
    read_version_xml,
    read_session_files,
    worktree_of_branch,
    write_repo_files_bytes,
)
from agents.question_banks import list_known_banks, resolve_bank
from agents.question_model import question_identity
from agents.run_control import RunStopped, stoppable
from agents.seed_choice import variants_of
from agents.session import Session, new_session, session_log_path, use_session
from agents.ui_bridge import ui_input, wake

# The agents the user talks to. Author and Retriever work inside a
# Planner session (the build); the user doesn't talk to them. The
# orchestrator (session 5, 2026-10-22) talks with the person about a batch;
# its words to a Planner are another record ("orchestrator_message").
CONVERSATIONAL_AGENTS = ("concierge", "planner", "orchestrator")
# How a message from someone other than the person reaches an agent: marked, so
# the agent never takes it for the person's own word (log 2026-10-22, session 5).
# Never the person's approval of a plan: the person approves on the batch's page (review of 2026-10-22).
MESSAGE_FROM = "Message from the {sender} (not the person, and never their approval):\n{text}"


def new_user_session() -> Session:
    """
    A session for one person in a front end: its own settings, its own
    event stream, and its own log file under experiments/ui_sessions/ as
    the record (cleanup review D1: with one shared file, one tab's
    questions showed in another's preview).
    """
    session_id = uuid.uuid4().hex[:8]
    return new_session(session_id=session_id, log_path=session_log_path(session_id))


def run_the_agents():
    """
    The real pipeline: all four agents, each built for the agent it is so
    that it reads its model and effort from the session's settings on every
    turn (agents/backend_router.py), run until the user ends the sitting.
    Looked up through the modules at call time, so a test (or the UI
    harness) can stand a fake in.
    """
    return pipeline_runner.run_and_report(
        author_backend=backend_router.build_backend(agent_name="author"),
        retriever_backend=backend_router.build_backend(agent_name="retriever"),
        planner_backend=backend_router.build_backend(agent_name="planner"),
        concierge_backend=backend_router.build_backend(agent_name="concierge"),
    )


# --- Who the user is talking to, and whether a build is running -----------


def current_agent(records: list) -> str:
    """
    Who the user is talking to right now — "concierge" or "planner" —
    read off the transcript rather than tracked separately: the last
    chat message from either of the two conversational agents. Author and
    Retriever messages don't count (they're the build phase inside a
    Planner session, and the user isn't talking to them); before anything
    is logged it's the Concierge, which is where every sitting starts.
    A question session always opens with a real Planner message and every
    return to the Concierge with a real Concierge one (the outcome-note
    call), so this is accurate at every prompt the user can answer.
    """
    for record in reversed(records):
        if record.get("event") == "message" and record.get("agent") in CONVERSATIONAL_AGENTS:
            return record["agent"]
    return "concierge"


def build_running(records: list, awaiting: bool, finished: bool) -> bool:
    """
    True while a build round is running — the Author (and the STACK API
    checks) at work — as opposed to the user's turn or a Planner/Concierge
    turn. The editor is read-only then (Michele, 2026-09-30): the round is
    about to put its own draft on the branch, and edits typed meanwhile
    would be made against a version it replaces.

    Read off the records like current_agent: every build round opens with a
    "round_start" record (agents/planned_authoring.py, authoring_loop.py,
    multilingual_pass.py) and ends with a Planner message (its review), so
    a round_start later than the last Concierge/Planner message means a
    build is under way. Waiting for the user, or a finished sitting, is
    never a build — whatever the log's last lines say.
    """
    if awaiting or finished:
        return False
    for record in reversed(records):
        if record.get("event") == "round_start":
            return True
        if record.get("event") == "message" and record.get("agent") in CONVERSATIONAL_AGENTS:
            return False
    return False


# --- One sitting of the agents ----------------------------------------------


class ReplyRefused(ValueError):
    """A reply the sitting won't pass on, with the reason in words for the person."""



class AgentRun:
    """
    One sitting of the agents for one person (one browser tab).

    Nothing runs until start(): before that the person can pick, preview
    and edit questions, and nothing is billed (Michele, 2026-09-30: "I
    don't want to spend money just to start a conversation that I then do
    not use"). start() runs the pipeline on a thread of its own, which
    always opens with the Concierge; the pipeline then asks for the user's
    replies through input(), which this object answers (agents/ui_bridge.py).

    A sitting's records are its session's records from the moment the
    sitting was created: a question picked before any agent starts is
    already part of it. A new sitting in the same tab starts where the last
    one ended, as the chat does.
    """

    def __init__(self, session: Session, pipeline: Optional[Callable] = None):
        self.session = session
        # Where this sitting's records begin in the session's stream.
        self.first_record = session.events.record_count()
        self._pipeline = pipeline or run_the_agents
        # The run's input channel: the user's replies, and "waiting for one".
        self._replies: "queue.Queue[str]" = queue.Queue()
        self._waiting = threading.Event()
        # {"kind": ...}: which kind of prompt is open, written by the input bridge (agents/ui_bridge.py).
        self._open_prompt: dict = {}
        # Held while a reply is checked against the open prompt and handed over (_hand_over).
        self._hand_over_lock = threading.Lock()
        # Set by whoever starts the run with a first message to send at its first chat prompt (webapp/server/
        # run_host.py), cleared once it is sent: the pipeline reads it (agents/ui_bridge.py's first_message_on_its_way).
        self.first_message_coming = threading.Event()
        # Set by stop(); the run checks it and unwinds itself (agents/run_control.py).
        self._stop = threading.Event()
        # Notes to an agent while it works: a queue of their own, apart from the
        # replies above, read at the agent's next step (agents/agent_notes.py).
        self.notes = NoteBox()
        self._thread: Optional[threading.Thread] = None
        # A request to hand over once the first prompt is open (start(then=...)).
        self._queued_navigation: Optional[NavigationRequest] = None
        # The outcome, written by the run's own thread.
        self.result = None
        self.error: Optional[BaseException] = None
        self.traceback: Optional[str] = None
        self.stopped = False
        self.finished = False

    # --- its state ------------------------------------------------------------

    @property
    def started(self) -> bool:
        return self._thread is not None

    @property
    def awaiting(self) -> bool:
        """True exactly while the run waits for the user's reply."""
        return self._waiting.is_set()

    @property
    def prompt_kind(self) -> Optional[str]:
        """Which kind of prompt is open ("chat", "build_pause", "yes_no": agents/ui_bridge.py), None when none is."""
        return self._open_prompt.get("kind") if self.awaiting else None

    @property
    def stopping(self) -> bool:
        """Stop was pressed; the run may still be unwinding (a STACK check or a git step finishes first)."""
        return self._stop.is_set()

    @property
    def working(self) -> bool:
        """An agent or a build step is busy: started, not waiting for the user, not over."""
        return self.started and self.error is None and not self.finished and not self.awaiting

    def records(self) -> list:
        """This sitting's transcript so far (the same records the log file holds)."""
        return self.session.events.records_from(self.first_record)

    def live_thinking(self) -> Optional[tuple]:
        """
        (agent, thinking so far) while an agent is mid-call. Only then: a
        run that crashed mid-call can leave thinking behind, and it must
        never render as if someone were still thinking.
        """
        return self.session.events.live_thinking() if self.working else None

    def current_agent(self, records: Optional[list] = None) -> str:
        """Who the user is talking to (see current_agent()); pass `records` if already read."""
        return current_agent(self.records() if records is None else records)

    def build_running(self, records: Optional[list] = None) -> bool:
        """Whether a build round is under way (see build_running()); pass `records` if already read."""
        return build_running(self.records() if records is None else records, self.awaiting, self.finished)

    # --- what the front end does ----------------------------------------------

    def start(self, then: Optional[NavigationRequest] = None) -> None:
        """
        Start the agents: the pipeline's thread, which always opens with the
        Concierge. Nothing is billed until the user's first message — unless
        `then` is a request to go to the Planner, which take_queued_navigation()
        hands over as soon as the Concierge's first prompt is open (the same
        route as the "Switch to Planner" button — agents/planned_authoring.py's
        resolve_navigation), and the Planner's opening turn is a real call.
        A run started with a first message on its way (first_message_coming)
        has no opening call: the Planner's opening rides on that message.
        """
        if self.started:
            raise RuntimeError("this sitting's agents are already running")
        self._queued_navigation = then
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """
        The Stop button (cleanup review D2): set the run's Stop, which it
        checks before each model call, between the pieces of a streamed reply
        and while it waits (agents/run_control.py), then unwinds itself like
        Ctrl+C. wake() makes a run that is waiting for a reply notice it at
        once (agents/ui_bridge.py).
        """
        self._stop.set()
        wake(self._replies)

    def _hand_over(self, message: str, *log_lines: tuple) -> bool:
        """
        Give the open prompt its answer: log `log_lines` ((agent, event,
        message) each), then put `message` on the run's queue. Only when a
        prompt is open: False otherwise, and nothing is logged or sent.

        WHY (found by reading, session 7, 2026-10-03; fixed 2026-10-07): a
        reply sent while no prompt was open sat on the queue and was taken
        by whatever prompt came next, which might be the build-round pause
        or a yes/no question it was never meant for. And a double submit
        (both clicks seeing the prompt open) queued the second for the next
        prompt. So the check and the hand-over happen under one lock, and
        the hand-over marks the prompt answered at once; the waiting
        input() clears it again anyway when it returns (agents/ui_bridge.py).
        """
        with self._hand_over_lock:
            if not self.awaiting:
                return False
            for agent, event, text, *details in log_lines:
                self.log(agent, event, text, **(details[0] if details else {}))
            self._waiting.clear()
            self._replies.put(message)
            return True

    def reply(self, text: str, note: str = "", note_lines: Optional[list] = None) -> bool:
        """
        The user's reply, to the open prompt; False, and nothing logged or
        sent, when none is open (see _hand_over). It goes on the transcript
        first (the user's own text never otherwise reaches the log), then to
        the run. `note`, when given, is a line the interface adds in front
        of it (what the user is looking at — see the UI's selection note);
        it is logged apart, so the transcript shows what the user typed and,
        as a status line, what the agent was told with it.

        `note_lines`: how the note goes on the transcript, when one status
        line holding all of it would be wrong: (agent, event, message) or
        (agent, event, message, details) each. The web app's chat uses it
        for the "earlier messages" block (issue #6), which is long: the
        transcript shows a short line, and the block itself in its details.

        ReplyRefused for typed text that starts with the navigation marker
        (tech plan section 2.2 item 1, fixed 2026-10-07): the pipeline would
        read it as the interface's own Switch request, not as words. A
        navigation goes through send_navigation(), never through a reply.
        """
        if text.strip().startswith(NAVIGATION_MARKER):
            raise ReplyRefused(
                f"A message can't start with {NAVIGATION_MARKER}: that marks the interface's own "
                f"navigation requests. Use the Switch control to change agent or question."
            )
        if text.strip().startswith(DECISION_MARKER):
            raise ReplyRefused(
                f"A message can't start with {DECISION_MARKER}: that marks the review's own buttons "
                f"(Add to bank, Keep as draft, Discard). Use the buttons."
            )
        lines = list(note_lines) if note_lines is not None else (
            [("interface", "selection_note", note)] if note else [])
        lines.append(("user", "message", text))
        return self._hand_over(f"{note}\n\n{text}" if note else text, *lines)

    def continue_build(self) -> bool:
        """The Continue button at a build-round pause: an empty reply, which the pause takes as "go on". False when no prompt is open."""
        return self._hand_over("", ("user", "message", "Continue"))

    def build_it(self, by: str = "person") -> bool:
        """
        The Build it button while planning: the planning loop's own "start"
        (agents/planning_session.py's START_PHRASES), which asks the Planner
        to lock in the plan as it stands, and the build follows. The
        transcript says what was pressed, and by whom when it was the
        orchestrator (2026-10-23: it can press it). False when no prompt is open.
        """
        if by == "batch":  # a batch the person let go on by itself (agents/batch.py's go_on)
            return self._hand_over("start", ("pipeline", "batch_went_on",
                                             "The plan is ready: it builds now, as you asked."))
        if by == "orchestrator":
            return self._hand_over("start", ("orchestrator", "message", "Build it (pressed by the orchestrator)."))
        return self._hand_over("start", ("user", "message", "Build it."))

    def send_decision(self, decision: InterfaceDecision, said: str) -> bool:
        """
        A review button (Add to bank, Keep as draft, Discard), to the review's
        prompt, which acts on it with no Planner call (agents/
        interface_decision.py). `said`: what the transcript shows the person
        pressed. False when no prompt is open.
        """
        return self._hand_over(format_interface_decision(decision), ("user", "message", said))

    def answer(self, text: str, said: str) -> bool:
        """A fixed answer to the open prompt (a yes/no the interface already asked), shown as `said`."""
        return self._hand_over(text, ("user", "message", said))

    def send_navigation(self, request: NavigationRequest) -> bool:
        """
        Hand a navigation request (the interface's Switch button, or a start
        straight to the Planner) to the pipeline, exactly as a typed reply is
        handed over. Only when a prompt is open: False otherwise, and nothing
        is sent. A request queued blind would be consumed by whatever prompt
        came next, which might be the build-round pause.
        """
        return self._hand_over(
            format_navigation_request(request),
            ("interface", "navigation", f"Selected in the interface: {request.describe_target()}."),
        )

    def say_from(self, sender: str, text: str) -> bool:
        """
        A message to the open chat prompt from `sender` (the orchestrator),
        not the person: the agent reads it marked as such (MESSAGE_FROM) and
        the transcript shows it as theirs ("orchestrator_message"). False
        when no prompt is open.
        """
        return self._hand_over(MESSAGE_FROM.format(sender=sender, text=text),
                               (sender, f"{sender}_message", text))

    def tell_from_the_code(self, text: str, event: str, line: str) -> bool:
        """
        The code's own words to the open chat prompt (a batch's cross-check
        for the orchestrator, agents/batch.py): the agent reads `text`, which
        says itself that it is from the system; the transcript shows `line`
        as a status line (`event`, from "pipeline"). False when no prompt is open.
        """
        return self._hand_over(text, ("pipeline", event, line))

    def post_note(self, to: str, text: str, sender: str = "person"):
        """
        A note for agent `to` while the agents work (agents/agent_notes.py):
        never an answer to a prompt, so it doesn't go through _hand_over and
        can't be taken by one. It goes on the transcript ("note", with `to`
        and its number), then waits in the box until that agent's next step.
        Whether a note fits the sitting right now is the caller's check
        (webapp/server/run_host.py). Returns the Note.
        """
        note = self.notes.post(to, text, sender)
        self.log("user" if sender == "person" else sender, "note", text, to=to, number=note.number)
        return note

    def take_queued_navigation(self) -> Optional[NavigationRequest]:
        """
        The request start(then=...) is holding, handed over once — as soon
        as the run's first prompt is open; None before then, and after.
        The front end sends it with send_navigation().
        """
        if self._queued_navigation is None or not self.awaiting:
            return None
        request, self._queued_navigation = self._queued_navigation, None
        return request

    def log(self, agent: str, event: str, message: str, **details) -> None:
        """
        A record on this sitting's transcript, written from the front end's
        own thread. use_session is what makes that work: without it, emit()
        would ask who is running, get "nobody" (the front end's thread isn't
        the run's), and write to the process-default session instead — the
        user's own lines would vanish from their transcript.
        """
        with use_session(self.session):
            emit(agent, event, message, console=False, **details)

    # --- the run's own thread -------------------------------------------------

    def _run(self) -> None:
        """
        The pipeline thread.

        WHY use_session(), ui_input(), stoppable() AND listening_for_notes()
        ARE ENTERED HERE AND NOT IN start(): a new thread does not inherit the
        session of whoever started it (see agents/session.py), and the same
        holds for its input channel (agents/ui_bridge.py), its Stop
        (agents/run_control.py) and its notes (agents/agent_notes.py).
        Entering them as the first thing this thread does is what makes every
        agent, and every emit() and input() underneath them, use this
        person's log, settings, replies and Stop — without any of them being
        passed anything, or knowing a front end exists. Two tabs each have
        their own thread, so they can't reach each other's (cleanup review D1).
        """
        with use_session(self.session), \
                ui_input(self._replies, self._waiting, self._open_prompt, self.first_message_coming), \
                stoppable(self._stop), listening_for_notes(self.notes):
            try:
                self.result = self._pipeline()
            except RunStopped:
                # Not an error: the run unwound itself on purpose, like Ctrl+C.
                self.stopped = True
                # A reply cut off mid-stream never reached the line that clears
                # its thinking in flight (agents/live_thinking.py).
                clear_live_thinking()
            except Exception as exc:  # a real crash: tell the front end instead of hanging forever
                self.error = exc
                # Kept for the "Technical details" under the plain-language
                # message: the exception alone doesn't say where.
                self.traceback = traceback.format_exc()
                emit_run_event(ERROR, error=f"{type(exc).__name__}: {exc}", traceback=self.traceback)
                # And in the session's log, which outlives the server: the live batch test's
                # git failure (2026-10-22) left no trace of its command anywhere. The browser
                # never gets these two fields (agents/display_projection.py's SERVER_ONLY_FIELDS).
                emit("pipeline", "crashed", "The run stopped on an error.", console=False,
                     error=f"{type(exc).__name__}: {exc}", traceback=self.traceback)
            finally:
                self.finished = True
                outcome = "crashed" if self.error is not None else "stopped" if self.stopped else "finished"
                emit_run_event(FINISHED, outcome=outcome)


# --- Browsing the banks -------------------------------------------------------


def _no_wait_note(message: str):
    """show_wait for a front end with nothing to show during a wait."""
    return contextlib.nullcontext()


class BankBrowser:
    """
    The banks as a front end lists them: their questions (with idnumber and
    tags), the open sessions on them, and each question's versions. One per
    person (one browser tab), kept across sittings.

    SPEED (2026-09-29): every read used to download from the bank's remote
    first (~1.7s each, measured), and every pick paid at least one. Now a
    bank is downloaded the first time it is asked about, and every read
    after that comes from the local copy (~0.05s).

    FRESH (issue #42, 2026-11-01): downloaded once and never again, a
    colleague's work never showed: the blind team's reviewer saw an
    unchanged bank and empty drafts for four rounds while three questions
    were added. So a read finding its copy older than FRESH_FOR seconds
    downloads again (at most one ~1.7s download a minute per bank), and
    when that changed anything, the bank's lists are read afresh. forget()
    (the refresh button) still downloads at the next read.

    `show_wait(message)` is how the front end shows a wait: a context
    manager around the download (the Streamlit page passes st.spinner).

    Every bank is resolved by name with resolve_bank(), which gives its
    path AND its layout, never a path baked in (CLAUDE.md).
    """

    FRESH_FOR = 60  # seconds a downloaded copy is read before the next read downloads again
    KEPT_COMPARISONS = 5000  # branch-against-main answers kept (see _questions_on_branch); past it, all forgotten

    def __init__(self, show_wait: Callable = _no_wait_note):
        self._show_wait = show_wait
        self._fetched: dict = {}  # bank name -> when it was last downloaded (time.monotonic())
        # bank name -> the remote's branches and commits as this copy saw them at its last download: what
        # its lists were read from (see _ensure_fetched).
        self._heads: dict = {}
        self._download = threading.Lock()  # one download at a time: two git fetches in one clone clash
        # One listing of the open drafts at a time (open_session_branches): a second page asking
        # meanwhile waits for it and reads it kept, instead of running the same git calls beside it.
        self._listing = threading.Lock()
        # (bank path, layout, branch, main's commit, the branch's commit) -> the questions the branch changes.
        self._changed_by_commits: dict = {}
        self._questions: dict = {}
        self._identities: dict = {}
        self._details: dict = {}
        self._histories: dict = {}
        self._open_sessions: dict = {}
        self._reviews: dict = {}  # bank name -> {question path: its review status} (#28)
        self._marks_of: dict = {}  # bank name -> {question path: what its check's mark is kept under} (agents/checked_marks.py)

    def bank_names(self) -> list:
        """The configured banks' names. RuntimeError when none is configured."""
        return [bank.name for bank in list_known_banks()]

    def _ensure_fetched(self, bank_name: str) -> None:
        """
        The bank, downloaded from its remote when this copy has never been or
        is older than FRESH_FOR (see SPEED and FRESH above). A download that
        changed something drops the bank's lists, so the reads after it list
        afresh. A first download that fails raises, as before; a later one
        keeps the copy there is and tries again after FRESH_FOR.
        """
        with self._download:
            last = self._fetched.get(bank_name)
            if last is not None and time.monotonic() - last < self.FRESH_FOR:
                return
            bank = resolve_bank(bank_name)
            try:
                with self._show_wait(f"Downloading '{bank_name}'…"):
                    changed = fetch_bank(bank_root=bank.path)
            except RuntimeError:
                if last is None:
                    raise
                changed = False  # offline for now: the copy there is still answers
            self._fetched[bank_name] = time.monotonic()
            # Compared with what the lists were read from, not only with the moment before this download:
            # another download in the same clone (an Add to bank's merge fetches, so does a batch) brings
            # the change in first, this one then sees nothing new, and the bank's list stayed without the
            # questions just added until the app restarted (Michele's batch, 2026-12-03: an empty bank,
            # and Download all for Moodle refused a question it had just added).
            try:
                heads = remote_heads(bank_root=bank.path)
            except (RuntimeError, OSError):
                heads = None  # not readable: the download's own answer stands
            if heads is not None:
                seen = self._heads.get(bank_name)
                changed = changed or (seen is not None and heads != seen)
                self._heads[bank_name] = heads
            if changed and last is not None:
                for listing in (self._questions, self._identities, self._details, self._histories, self._open_sessions,
                                self._reviews, self._marks_of):
                    listing.pop(bank_name, None)

    def questions(self, bank_name: str) -> list:
        """The bank's question paths on main."""
        self._ensure_fetched(bank_name)
        if bank_name not in self._questions:
            bank = resolve_bank(bank_name)
            self._questions[bank_name] = list_question_files(bank_root=bank.path, layout=bank.layout, fetch=False)
        return self._questions[bank_name]

    def identities(self, bank_name: str) -> dict:
        """
        {question path: (idnumber, tags)}: what a question list shows beside
        each path (Michele, 2026-09-30: see them while choosing, not only in
        the preview's small print). Read once per bank; if the read fails,
        an empty dict, and the list just shows plain paths.
        """
        self._ensure_fetched(bank_name)
        if bank_name not in self._identities:
            self._read_bank(bank_name)
        return self._identities[bank_name]

    def details(self, bank_name: str) -> dict:
        """
        {question path: {"title": ..., "category": ..., "variants": ...}}: what the web app's
        question list shows and groups by (2026-10-07). The title is the
        question's <name>, "" when it has none; the category comes from the
        question's folder (question_category). Read in the same one pass
        as identities(), so asking for both costs one read of the bank.
        """
        self._ensure_fetched(bank_name)
        if bank_name not in self._details:
            self._read_bank(bank_name)
        return self._details[bank_name]

    def reviews(self, bank_name: str) -> dict:
        """
        {question path: {"state": "reviewed" | "changed" | "never", "by", "when"}}: whether each
        question's exact version on main was approved (agents/question_review.py, issue #28).
        Worked out in the same one pass as identities() and details(), with the marks read in two
        more git calls; a failed read leaves every question "never".
        """
        self._ensure_fetched(bank_name)
        if bank_name not in self._reviews:
            self._read_bank(bank_name)
        return self._reviews[bank_name]

    def _read_bank(self, bank_name: str) -> None:
        """Every question's XML read once (two git calls in all), kept as identities, details and reviews. A failed read keeps them empty."""
        self._ensure_fetched(bank_name)
        bank = resolve_bank(bank_name)
        identities, details, reviews, marks_of = {}, {}, {}, {}
        try:
            marks = read_all_review_marks(bank_root=bank.path)
        except (RuntimeError, ValueError, UnicodeDecodeError, OSError):
            marks = {}  # no marks to read (or a folder that isn't there): every question "never", the list still shows
        try:
            for path, xml in read_all_question_files(bank_root=bank.path, layout=bank.layout).items():
                identities[path] = question_identity(xml)
                details[path] = {"title": question_title(xml), "category": question_category(path, bank.layout), "variants": variants_of(xml)}
                reviews[path] = review_status(xml, read_mark(marks.get(path)))
                marks_of[path] = checked_marks.key(xml)
        except (RuntimeError, ValueError, UnicodeDecodeError):
            pass
        self._identities[bank_name] = identities
        self._details[bank_name] = details
        self._reviews[bank_name] = reviews
        self._marks_of[bank_name] = marks_of

    def marks_of(self, bank_name: str) -> dict:
        """{question path: what its check's mark is kept under} (agents/checked_marks.py), read in identities()'s one pass."""
        self._ensure_fetched(bank_name)
        if bank_name not in self._marks_of:
            self._read_bank(bank_name)
        return self._marks_of[bank_name]

    def checked(self, bank_name: str) -> dict:
        """
        {question path: its mark}, for the questions of the bank STACK has checked as they stand (agents/checked_marks.py).
        The marks are read at each call: they come while the list is on screen.
        """
        keys = self.marks_of(bank_name)
        found = checked_marks.of(keys.values())
        return {path: found[key] for path, key in keys.items() if key in found}

    def histories(self, bank_name: str) -> dict:
        """
        {question path: (how many commits on main changed it, the date of
        the newest)}: the web app's list shows a question's version count
        and when it last changed. One git call for the whole bank
        (question_histories), read from the local copy; kept until forget().
        Counts main only: a question's open session branch adds versions
        that /versions lists and this doesn't. Empty when the read fails.
        """
        self._ensure_fetched(bank_name)
        if bank_name not in self._histories:
            bank = resolve_bank(bank_name)
            try:
                self._histories[bank_name] = question_histories(bank.path, bank.layout)
            except (RuntimeError, OSError):
                self._histories[bank_name] = {}
        return self._histories[bank_name]

    def layout(self, bank_name: str) -> str:
        """The bank's layout, "native" or "gitsync" (agents/question_banks.py)."""
        return resolve_bank(bank_name).layout

    def open_session_branches(self, bank_name: str) -> dict:
        """
        {question path: [branch names with an open session on it]} for one
        bank: the same lookup the router uses.

        SPEED (2026-11-10, Michele: a question's preview took 70 s): on a bank
        with 30 open drafts this listing ran 89 git calls, 13 s, and again
        after every download that changed anything, while several pages asked
        for it at once and each ran its own. Now one listing runs at a time
        (a page asking meanwhile waits and reads it kept), and each branch's
        answer is kept under its own commit and main's (_questions_on_branch),
        so a relisting redoes only the drafts that moved: one GitHub call for
        the open pull requests, one local git call for the commits.
        """
        self._ensure_fetched(bank_name)
        with self._listing:
            if bank_name not in self._open_sessions:
                bank = resolve_bank(bank_name)
                by_question: dict = {}
                # The open-PR list still asks the host (one call per bank); the rest is local.
                branches = open_pull_request_branches(bank_root=bank.path)
                commits = remote_branch_commits(bank_root=bank.path) if branches else {}
                changed = at_once(lambda branch: self._questions_on_branch(bank, branch, commits), branches)
                for branch, paths in zip(branches, changed):
                    for path in paths:
                        by_question.setdefault(path, []).append(branch)
                self._open_sessions[bank_name] = by_question
            return self._open_sessions[bank_name]

    def _questions_on_branch(self, bank, branch: str, commits: dict) -> list:
        """
        The questions `branch` changes against main (questions_changed_on_branch),
        kept under the two commits it compares: the answer can't change unless
        one of them does. A branch this copy hasn't downloaded yet (no commit)
        is asked every time, as before, and never kept.
        """
        main, head = commits.get("main"), commits.get(branch)
        if not main or not head:
            return questions_changed_on_branch(branch, bank_root=bank.path, layout=bank.layout, fetch=False)
        key = (bank.path, bank.layout, branch, main, head)
        if key not in self._changed_by_commits:
            if len(self._changed_by_commits) >= self.KEPT_COMPARISONS:
                self._changed_by_commits.clear()
            self._changed_by_commits[key] = questions_changed_on_branch(
                branch, bank_root=bank.path, layout=bank.layout, fetch=False)
        return list(self._changed_by_commits[key])

    def versions(self, bank_name: str, relative_path: str) -> list:
        """
        The question's commits, newest first, the open session branch's on
        top when there is exactly one (see list_question_versions). Not
        cached: read locally it costs ~0.05s, and re-reading on every pick
        means a commit made from this machine (a push updates the local copy
        of the remote too) shows up without a refresh. A cache could keep
        showing a version older than the one just pushed.
        """
        branches = self.open_session_branches(bank_name).get(relative_path, [])
        bank = resolve_bank(bank_name)
        return list_question_versions(
            relative_path, bank_root=bank.path, layout=bank.layout,
            branch_name=branches[0] if len(branches) == 1 else None, fetch=False,
        )

    def preview_version(self, agents: AgentRun, bank_name: str, relative_path: str, versions: list, index: int) -> None:
        """
        Put one committed version of the question where a preview looks: an
        XML-carrying record on the sitting's transcript. No branch identity
        on purpose: this is a look, not a version to commit against as it
        stands (a save finds or makes the branch: agents/human_edit.py's
        save_targets_for_question).

        The record says which version it is, `version_number` (v1 = oldest)
        and `version_count`, so a preview can badge it latest or not.
        `versions` is newest first; `index` picks one. ValueError when the
        question isn't in that commit.
        """
        version = versions[index]
        bank = resolve_bank(bank_name)
        xml = read_version_xml(version, relative_path, bank_root=bank.path, layout=bank.layout)
        agents.log(
            "interface", "question_preview",
            f"Preview: {relative_path} as of {version.date[:10]} on {version.ref_label} ({version.subject})",
            relative_path=relative_path, xml=xml, bank_name=bank_name,
            version_number=len(versions) - index, version_count=len(versions),
        )

    def latest_xml(self, bank_name: str, relative_path: str) -> str:
        """
        The question as a page opens it by default: the bank's newest version
        (on main, never a draft), the same bytes preview_version() records, so
        a preview prepared from either has the same id. ValueError when the
        question has no version on main.
        """
        return self.opened_first(bank_name, relative_path)[2]

    def opened_first(self, bank_name: str, relative_path: str) -> tuple:
        """
        (the question's versions as versions() gives them, the one a page
        opens first, its XML), for a question got ready before it is opened
        (the web app's /ready). The version is the bank's newest, as in
        latest_xml(). ValueError when the question has no version on main.
        """
        versions = self.versions(bank_name, relative_path)
        in_bank = [v for v in versions if v.ref_label == "main"]
        if not in_bank:
            raise ValueError(f"{relative_path} has no version in the bank yet.")
        bank = resolve_bank(bank_name)
        return versions, in_bank[0], read_version_xml(in_bank[0], relative_path, bank_root=bank.path, layout=bank.layout)

    def forget(self) -> None:
        """Forget everything listed so far: the next read downloads each bank again (the refresh button)."""
        for listing in (self._fetched, self._heads, self._questions, self._identities, self._details, self._histories,
                        self._open_sessions, self._reviews, self._marks_of):
            listing.clear()

    def merged(self, bank_name: str, branch: str) -> None:
        """
        `branch` just went into the bank from this computer. This copy has the new main already (the push that merged it left
        it here), so what was listed is dropped and nothing is downloaded or asked of GitHub again: the page that opens on the
        question waited on both, seconds in which it still showed the question as it was (tester T58, 2026-12-31). When this copy
        doesn't show main moved on, everything is forgotten, as before.
        """
        with self._download:
            try:
                heads = remote_heads(bank_root=resolve_bank(bank_name).path)
            except (RuntimeError, OSError, ValueError):
                heads = None
            here = heads is not None and bank_name in self._heads and heads != self._heads[bank_name]
            if here:
                self._heads[bank_name] = heads
                for listing in (self._questions, self._identities, self._details, self._histories, self._reviews, self._marks_of):
                    listing.pop(bank_name, None)
                kept = self._open_sessions.get(bank_name)
                if kept is not None:
                    left = {path: [b for b in branches if b != branch] for path, branches in kept.items()}
                    self._open_sessions[bank_name] = {path: branches for path, branches in left.items() if branches}
        if not here:
            self.forget()

    def forget_open_sessions(self, bank_name: str) -> None:
        """A branch was just made (or pushed to) in this bank: list its open sessions again, from the local copy."""
        self._open_sessions.pop(bank_name, None)


def question_category(relative_path: str, layout: str = "native") -> str:
    """
    The category a question sits in, from its folder, as Moodle shows a
    category path: "algebra / linear". The folders between the bank's
    root folder and the file; in a native bank the question's own folder
    (questions/<category>/<name>/<name>.xml) is not a category, so it is
    left out, while an older flat file (<category>/<name>.xml) has none.
    A gitsync bank keeps one file per question in its category's folder
    (top/<category>/<name>.xml). "" for a question at the top.
    """
    folders = relative_path.replace("\\", "/").strip("/").split("/")[:-1]
    stem = os.path.splitext(os.path.basename(relative_path.replace("\\", "/")))[0]
    if layout == "native" and folders and folders[-1] == stem:
        folders = folders[:-1]
    return " / ".join(folders)


def question_histories(bank_root: str, layout: str = "native") -> dict:
    """
    {question path: (number of commits on main that changed it, ISO date
    of the newest)}, for every question in the bank, from ONE `git log`
    over the local copy of main (call fetch_bank() first for a current
    one). Built for the web app's question list (2026-10-07), which shows
    each question's version count and last change without one git call
    per question. A moved question counts its commits before the move
    too, under its new name, as list_question_versions does (issue #32:
    `--name-status`, renames carried across, newest first). A draft added
    to the bank counts once, as list_question_versions counts it: main's
    first parents only (git 2.31+ then shows a merge's changes against its
    first parent). RuntimeError when git fails.
    """
    root_folder = _layout_for(layout).root_folder
    result = subprocess.run(
        # -M100%: exact renames only (a move), as list_question_versions follows them; never a copy or a look-alike.
        ["git", "-c", "core.quotepath=off", "log", "--first-parent", "-M100%", "--format=%x1e%cI", "--name-status",
         "origin/main", "--", root_folder],
        cwd=bank_root, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
    )
    if result.returncode != 0:
        raise RuntimeError(f"git log failed: {result.stderr.strip()}")
    prefix = root_folder + "/"
    histories: dict = {}
    # A path older commits used, to the name the question has now: filled at each rename,
    # which newest first comes before the commits it renames.
    now_called: dict = {}
    # Newest commit first: the first date seen for a file is its last change.
    for record in result.stdout.split("\x1e")[1:]:
        lines = [line.strip() for line in record.splitlines() if line.strip()]
        if not lines:
            continue
        date, changes = lines[0], lines[1:]
        for change in changes:
            fields = change.split("\t")
            path = fields[-1]
            if not (path.startswith(prefix) and path.endswith(".xml")):
                continue
            relative = now_called.get(path[len(prefix):], path[len(prefix):])
            if fields[0] != "R100":  # a move alone is not a version, as list_question_versions counts
                count, newest = histories.get(relative, (0, date))
                histories[relative] = (count + 1, newest)
            if fields[0].startswith("R") and len(fields) == 3 and fields[1].startswith(prefix):
                now_called[fields[1][len(prefix):]] = relative
    return histories


def version_label(version) -> str:
    """One version in full: date, which line of history, commit message."""
    return f"{version.date[:10]} · {version.ref_label} · {version.subject[:70]}"


def version_note_label(versions: list, index: int) -> str:
    """
    One version as the agent is told about it: numbered as Moodle numbers
    them (v1 = the oldest), and saying plainly whether it is the latest
    (Michele, 2026-09-30). `versions` is newest first, so index 0 is the latest.
    """
    number = len(versions) - index
    standing = "the latest" if index == 0 else f"not the latest, which is v{len(versions)}"
    return f"v{number} ({standing}) · {version_label(versions[index])}"


def selection_note(bank_name: str, relative_path: str, version: str) -> str:
    """
    The line added in front of the user's next chat message when what they
    are previewing changed since the agent last heard about it (Michele,
    2026-09-29: picking a question only previews it). Worded as a fact,
    not a request, so no agent takes a look as an instruction to start work
    on the question.
    """
    return (
        f"[Interface note: the user is looking at the question '{relative_path}' in the bank "
        f"'{bank_name}' in the preview (version: {version}). They selected it only to look at it; "
        f"it is what they mean if they refer to \"this question\", but it is not a request to "
        f"start any work on it.]"
    )


# --- What is on screen, for the web app's chat panel (issue #6, 2026-10-13) ----
#
# The page tells the server what it shows (a "Screen": {"page", "bank_name",
# "relative_path", "title", "version", "unsaved", "request_number"}, every key
# but "page" optional). Two texts are made from it, here, so the wording lives
# in one place: screen_seen() for the person ("Sees: ..." above the message
# box) and screen_note() for the agent, added in front of the person's next
# message only when it changed. selection_note() above is the older, narrower
# form of screen_note() (a previewed question only); the Streamlit UI and the
# per-tab sittings still use it.
#
# Agent-facing wording approved by Michele 2026-10-13 ("very compact ones are
# fine"): SCREEN_NOTE, _screen_where's places, earlier_messages_note.

SCREEN_NOTE = (
    "[Interface note: the user is on {where}; \"this question\"/\"this issue\" means that. "
    "Not a request to start work.]"
)
# The "earlier messages" block: at most this many messages, each at most this many characters.
EARLIER_MESSAGES_COUNT = 20
EARLIER_MESSAGE_CHARS = 600
# Who said it, as the block names them: the person and the two agents that converse.
_SPEAKERS = {"user": "User", "concierge": "Guide", "planner": "Planner", "orchestrator": "Coordinator"}


def _file_name(relative_path: str) -> str:
    """A question's file name, for a person: the last part of its path, without ".xml"."""
    name = (relative_path or "").replace("\\", "/").rsplit("/", 1)[-1]
    return name[:-4] if name.lower().endswith(".xml") else name


# The bar's words (the UI restructure, 2026-10-30, docs/ui_restructure.md §8.4): since then the
# page sends its place in the top bar and its own name with the screen (webapp/web/src/shell/
# pages.json: "Issues", "Issue"), and a page that is a place, or one of a place's tabs, is
# named through these two templates, for the person and for the agent. A later rename in
# pages.json then reaches both with no new text here. A page that is its place's own front page
# ("Questions" on Questions) is named by the place alone: "Questions › Questions" says it twice.
# Agent-facing wording: DRAFT for Michele (applied 2026-10-30 on his yes, reviewed afterwards).
SEES_TEMPLATE = "{name}, {bank}"                      # {name}: "{place} › {label}"
WHERE_TEMPLATE = "the {name} page of bank '{bank}'"
# Outside a bank (the Pipeline area, Settings), the same without the bank.
SEES_TEMPLATE_NO_BANK = "{name}"
WHERE_TEMPLATE_NO_BANK = "the {name} page"
# The pages named by the templates; a page that shows one thing (a question, an issue, a batch, a
# quiz, an assistant's part) keeps its own line, which says which one.
_BAR_PAGES = ("overview", "bank", "new", "requests", "drafts", "materials", "quizzes", "rules", "agents", "pipeline", "settings")
_BAR_PAGES_WITHOUT_BANK = ("agents", "pipeline", "settings")
# What two of those pages hold, after their name in the agent's note only (the "Sees:" line stays
# short): the templates had dropped these two descriptions (Michele's design question 2,
# 2026-10-30). Agent-facing wording: DRAFT for Michele.
_WHERE_ABOUT = {
    "overview": "its description, questions per category, activity and latest changes",
    "drafts": "its drafts, work not in the bank yet",
    "pipeline": "the assistants, who passes work to whom",
}


def _bar_name(screen: dict) -> str:
    """ "{place} › {label}" from what the page sent, the place alone when the two are one; "" when it sent neither."""
    place = str(screen.get("place") or "").strip()
    label = str(screen.get("label") or "").strip()
    if not place or not label:
        return ""
    return place if label.casefold() == place.casefold() else f"{place} › {label}"


def _named_by_the_bar(screen: dict) -> Optional[tuple]:
    """
    (the "Sees:" line, the agent's "where") for a page the templates name,
    from the bar's words the page sent; None for any other page, or when the
    page sent no bar words (a page from before 2026-10-30: today's lines).
    "" for both when a page in a bank didn't say which bank.
    """
    page = screen.get("page") or ""
    name = _bar_name(screen)
    if not name or page not in _BAR_PAGES or (page == "agents" and screen.get("title")):
        return None
    unsaved = bool(screen.get("unsaved")) and page == "rules"
    about = f": {_WHERE_ABOUT[page]}" if page in _WHERE_ABOUT else ""
    if page in _BAR_PAGES_WITHOUT_BANK:
        return SEES_TEMPLATE_NO_BANK.format(name=name), WHERE_TEMPLATE_NO_BANK.format(name=name) + about
    bank = screen.get("bank_name") or ""
    if not bank:
        return "", ""
    return (SEES_TEMPLATE.format(name=name, bank=bank) + (", not saved" if unsaved else ""),
            WHERE_TEMPLATE.format(name=name, bank=bank) + about + (" (unsaved changes)" if unsaved else ""))


def _is_in(version: str) -> str:
    """The person adds a draft to the bank from the page too: the Guide went on saying "it isn't in the bank yet" (two testers, 2026-12-30)."""
    return ", which IS in the bank now, whatever was said before" if version.startswith("v") else ""


def _screen_where(screen: dict) -> str:
    """
    Where the person is, as the agent's note says it ("" for a page that
    needs no note: the AI author's page, whose conversation is already
    about its question, and any page not listed). "" too when the page
    didn't say enough to name the place: a vague note would be worse than
    none. A place or a place's tab is named by the bar's words
    (_named_by_the_bar), when the page sent them.
    """
    named = _named_by_the_bar(screen)
    if named is not None:
        return named[1]
    page = screen.get("page") or ""
    bank = screen.get("bank_name") or ""
    path = screen.get("relative_path") or ""
    version = screen.get("version") or ""
    number = screen.get("request_number")
    if page == "home":
        return "the list of their banks"
    if page == "settings":
        return "the settings"
    if page == "pipeline":
        return "the Assistants page: the assistants, who passes work to whom, each one on or off, its model and effort"
    if page == "agents":
        # The Agents page (2026-10-15, Michele: the assistants are told): the part open, "Planner: Talk".
        # Called by the bar's words since 2026-10-30 ("the Pipeline › Instructions page").
        title = screen.get("title") or ""
        where = f"the {_bar_name(screen)} page" if _bar_name(screen) else "the Assistants › Instructions page"
        return (f"{where}, the part '{title}' of the assistants' own instructions" +
                (" (unsaved changes)" if screen.get("unsaved") else "")) if title else ""
    if not bank:
        return ""  # every other page is in a bank
    if page == "overview":
        return f"the Overview of bank '{bank}': its description, questions per category and activity"
    if page == "bank":
        return f"the question list of bank '{bank}'"
    if page == "question" and path:
        return f"question '{path}' in bank '{bank}'" + (f", {version}" if version else "") + _is_in(version) + ", in the preview"
    if page == "editor" and path:
        return f"question '{path}' in bank '{bank}'{_is_in(version)}, in the hand editor" + \
            (" (unsaved changes)" if screen.get("unsaved") else "")
    if page == "plan" and path:
        # The plan editor (issue #6 part B; wording from its contract, approved compact).
        return f"the plan of question '{path}' in bank '{bank}'" + \
            (" (unsaved changes)" if screen.get("unsaved") else "")
    if page == "new":
        return f"the New question form of bank '{bank}'"
    if page == "requests":
        return f"the issues of bank '{bank}'"
    if page == "request" and number:
        return f"issue #{number} in bank '{bank}'"
    if page == "batch" and number:
        return f"the batch page of issue #{number} in bank '{bank}': its questions, their stages and plans"
    if page == "drafts":
        return f"In progress in bank '{bank}': its drafts, work not in the bank yet"
    if page == "document":
        return f"the questions found in one of the person's documents, for bank '{bank}'"
    if page == "set":
        from agents.question_set import described
        named = described(str(screen.get("run") or ""), bank) if screen.get("run") else ""
        return f"a set of questions being made together in bank '{bank}'" + (f": {named}" if named else "")
    if page == "analysis":
        return f"an analysis of bank '{bank}': what is wrong and missing in its questions"
    if page == "materials":
        return f"the materials of bank '{bank}'"
    if page == "quizzes":
        return f"the quizzes of bank '{bank}'"
    if page == "quiz" and path:
        # A quiz's file name (agents/quiz.py), as list_quizzes gives it.
        return f"the quiz '{path}' in bank '{bank}'"
    if page == "rules":
        return f"the rules page of bank '{bank}'" + (" (unsaved changes)" if screen.get("unsaved") else "")
    return ""


def screen_note(screen: Optional[dict]) -> str:
    """
    The note added in front of the person's next message when what is on
    screen changed since the agent last heard: worded as a fact, not a
    request (Michele, 2026-09-29: looking at something is never a request
    to work on it). "" when the screen needs no note.
    """
    where = _screen_where(screen or {})
    return SCREEN_NOTE.format(where=where) if where else ""


def screen_seen(screen: Optional[dict]) -> str:
    """
    The "Sees:" line for the person: what the agent will be told about the
    screen, in a few plain words ("" for nothing). A place or a place's tab
    in the bar's words (_named_by_the_bar), when the page sent them.
    """
    screen = screen or {}
    named = _named_by_the_bar(screen)
    if named is not None:
        return named[0]
    page = screen.get("page") or ""
    bank = screen.get("bank_name") or ""
    name = screen.get("title") or _file_name(screen.get("relative_path") or "")
    version = screen.get("version") or ""
    number = screen.get("request_number")
    if page == "home":
        return "Your banks"
    if page == "settings":
        return "Settings"
    if not _screen_where(screen):
        return ""  # nothing the agent would be told, so nothing to show
    if page == "overview":
        return f"{bank}, its Overview"
    if page == "bank":
        return f"Questions in {bank}"
    if page == "question":
        return f"{name}, {version}" if version else name
    if page == "editor":
        return f"{name}, open in the editor" + (", not saved" if screen.get("unsaved") else "")
    if page == "plan":
        return f"{name}, its plan" + (", not saved" if screen.get("unsaved") else "")
    if page == "new":
        return f"New question in {bank}"
    if page == "requests":
        return f"Issues in {bank}"
    if page == "request":
        return f"Issue #{number}"
    if page == "drafts":
        return f"Drafts in {bank}"
    if page == "document":
        return f"Questions from a document, for {bank}"
    if page == "set":
        return f"A set of questions in {bank}"
    if page == "analysis":
        return f"Analysis of {bank}"
    if page == "materials":
        return f"Materials in {bank}"
    if page == "quizzes":
        return f"Quizzes in {bank}"
    if page == "quiz":
        return f"Quiz {screen.get('title') or screen.get('relative_path')}"
    if page == "rules":
        return f"Rules in {bank}"
    if page == "agents":
        return f"{_bar_name(screen) or 'Agents'}: {screen.get('title')}"
    if page == "pipeline":
        return "Assistants"
    return ""


def earlier_messages_note(messages: list) -> str:
    """
    The block that starts a new sitting in a conversation that already has
    messages (Michele's decision 3, 2026-10-13, on trial): the agent of the
    new sitting remembers nothing, so it is given the conversation's last
    messages. `messages`: (agent, text) pairs, oldest first; only the
    person's and the Concierge's and Planner's count. Each is cut to a
    length and put on one line, so the block stays a block. "" when there
    are none.
    """
    lines = []
    for agent, text in messages:
        if agent not in _SPEAKERS:
            continue
        flat = " ".join(str(text or "").split())
        if not flat:
            continue
        if len(flat) > EARLIER_MESSAGE_CHARS:
            flat = flat[:EARLIER_MESSAGE_CHARS] + "…"
        lines.append(f"{_SPEAKERS[agent]}: {flat}")
    lines = lines[-EARLIER_MESSAGES_COUNT:]
    if not lines:
        return ""
    return (
        "[Interface note: the conversation so far, which you don't remember, oldest first:\n"
        + "\n".join(lines) + "\nNot a new request.]"
    )


# --- Saving a hand edit -------------------------------------------------------


class ReviewChanged(Exception):
    """The question changed since the person opened it: Mark as reviewed would mark a version they didn't see."""


def mark_reviewed(bank_name: str, relative_path: str, seen_versions: Optional[int]) -> dict:
    """
    Mark as reviewed (issue #28, the follow-up of 2026-11-11): a person approves the bank's current
    version of a question that is already in the bank, with no draft and no Add to bank. Its mark
    (agents/question_review.py) is ONE commit to main, as the person, like the bank's description.
    `seen_versions` is the version count the page showed: when main has another one now, the person
    would mark a version they didn't look at, so ReviewChanged and nothing is written. ValueError when
    the question can't be read; RuntimeError when git fails (no access, no connection). Returns the
    question's review status as it is now.
    """
    bank = resolve_bank(bank_name)
    fetch_bank(bank_root=bank.path)
    count = question_histories(bank.path, bank.layout).get(relative_path, (None, None))[0]
    if count is None:
        raise ValueError("This question isn't in the bank, so it can't be marked. Nothing was changed.")
    if seen_versions is not None and count != seen_versions:
        raise ReviewChanged("This question changed since you opened it: look at its new version, then mark "
                            "it. Nothing was changed.")
    xml = read_question_file(relative_path, bank_root=bank.path, layout=bank.layout)
    mark = new_mark(xml, ["person"])
    if mark is None:
        raise ValueError("This question can't be read as a STACK question, so it can't be marked. Nothing was changed.")
    write_repo_files_bytes({mark_path(relative_path): mark_text(mark).encode("utf-8")},
                           f"Reviewed by hand: {relative_path}", bank_root=bank.path)
    return review_status(xml, mark)


class SaveError(Exception):
    """Why a hand edit couldn't be saved, in words for the person."""


class MergeFailed(SaveError):
    """
    Add to bank's merge into main failed (a conflict, a refused push). The
    draft is still on its branch: `committed` says whether this call's edit
    was committed there first, `technical` is git's own text.
    """

    def __init__(self, message: str, committed: bool, technical: str):
        super().__init__(message)
        self.committed = committed
        self.technical = technical


def save_blocked(agents: AgentRun) -> str:
    """
    Why a hand edit can't be saved right now: "" when it can.

    ONLY WHILE THE PIPELINE IS WAITING FOR THE USER'S REPLY (or before any
    agent runs): that is the one moment nothing on the pipeline thread can
    be touching the branch — an agent turn reads it, a build round commits
    to it — and the pipeline is genuinely blocked then (agents/ui_bridge.py),
    so a commit made then can't interleave with one of its own. The Planner
    picks the edit up at the user's next message (agents/planning_session.py's
    per-turn resync) and the Author at the next build round
    (agents/session_draft.py's read_current_draft). One narrow race is
    accepted rather than engineered away: saving and sending a chat message
    within the same second could let the Planner's resync read the branch
    mid-commit and miss the change for one turn; the following turn's
    resync catches it.
    """
    if not agents.started:
        return ""  # no agent running yet: nothing can be touching the branch
    if agents.finished:
        return "This sitting is over — there's no conversation left to pick the edit up."
    if not agents.awaiting:
        return (
            "The pipeline is busy (an agent is thinking, or a build round is running). "
            "Wait until it's your turn to reply, then save — that's when the branch is free."
        )
    return ""


def _same_folder(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def _verified_session(record: dict) -> Optional[EditingSession]:
    """
    The branch a record says its question is on (agents/human_edit.py's
    editing_session_from_record), with its folders checked, never taken on
    trust: None for a record without a branch, SaveError when a check fails.

    WHY (found by reading 2026-10-03, fixed 2026-10-07; a blocker before
    hosting): the record comes back from the page, and its `bank_root` and
    `worktree_path` are the folders a save commits in and pushes from.
    Trusted, a record edited in the browser could commit into any git folder
    on the server. So the bank must be a configured one (the same one by
    name, when the record names it), the worktree must be the folder git
    itself has that branch checked out in, in that bank, and the layout is
    the bank's own.
    """
    session = editing_session_from_record(record)
    if session is None:
        return None
    name = (record.get("bank_name") or "").strip().lower()
    try:
        banks = list_known_banks()
    except RuntimeError as exc:
        raise SaveError(f"Couldn't look up the configured banks: {exc}") from exc
    bank = next((b for b in banks if _same_folder(b.path, session.bank_root)
                 and (not name or b.name.strip().lower() == name)), None)
    if bank is None:
        raise SaveError("This question's bank isn't one of the configured banks, so it can't be saved from here.")
    try:
        worktree = worktree_of_branch(bank.path, session.branch_name)
    except RuntimeError as exc:
        raise SaveError(f"Couldn't look up the question's branch: {exc}") from exc
    if worktree is None or not _same_folder(worktree, session.worktree_path):
        raise SaveError(
            "This question's branch isn't open where the page says it is, so it can't be saved from here. "
            "Pick the question again from the bank and save from there."
        )
    session.bank_root, session.worktree_path, session.layout = bank.path, worktree, bank.layout
    return session


def save_targets(record: dict, relative_path: str, base_xml: str, show_wait: Callable = _no_wait_note) -> tuple:
    """
    Where a hand edit of the question on `record` (the record the editor
    was loaded from) can be saved: (options, from_record), each option a
    SaveTarget. SaveError when it can't be worked out.

    WHERE (since 2026-09-29, Michele: any previewed question can be
    edited): a record that carries a branch (a Planner session's draft)
    saves on that branch, as before (from_record True). A record without
    one (a dropdown pick, a Concierge preview) names its bank, and the
    branch is found or made at save time: the question's one open session,
    a new branch off main when there is none, the person's choice when
    there are several (agents/human_edit.py's save_targets_for_question).
    The record's branch folders are checked first (_verified_session).
    """
    session = _verified_session(record)
    if session is not None:
        try:
            current_xml = read_session_files(session, relative_path)[0]
        except RuntimeError:
            current_xml = base_xml  # can't tell — don't invent a conflict
        return [SaveTarget(branch_name=session.branch_name, current_xml=current_xml)], True
    bank_name = record.get("bank_name")
    if not bank_name:
        raise SaveError("This preview doesn't say which bank the question is in, so it can't be saved from here.")
    try:
        bank = resolve_bank(bank_name)
        with show_wait("Looking for this question's open session…"):
            options = save_targets_for_question(relative_path, bank_root=bank.path, layout=bank.layout)
    except (RuntimeError, ValueError) as exc:
        raise SaveError(f"Couldn't look up where to save: {exc}") from exc
    return options, False


def save_needs_a_choice(options: list, base_xml: str) -> bool:
    """
    Whether the person must choose before the save: there are several
    places it could go, or the one place holds a different version than
    the one they started from (saving would replace it). Otherwise the save
    goes straight through.
    """
    return not (len(options) == 1 and based_on_current(base_xml, options[0].current_xml))


def commit_hand_edit(
    agents: AgentRun, record: dict, target: SaveTarget, from_record: bool, relative_path: str,
    xml: str, base_fields_text: str, new_fields_text: str, show_wait: Callable = _no_wait_note,
    log: bool = True, push: bool = True,
) -> EditingSession:
    """
    Commit the edit on `target` (agents/human_edit.py's commit_human_edit)
    and put it on the sitting's transcript, so a preview and an editor
    follow it: the record carries the branch (and the PR the commit may
    just have opened), so the next save goes straight there. Returns the
    branch's session. SaveError when the branch or the commit fails.
    `log`: also add an entry to the question's log file in the bank; the
    web app passes False (plan section 3.5: no log file in banks it writes).

    A NEW QUESTION RESERVES ITS PATH, as the AI road's does (C5 of the
    review of 2026-10-22): the blank form's question is checked against the
    drafts in progress under the bank's lock, held until its commit has
    pushed the branch and opened the PR, and a taken name gets "_2". The
    returned session's relative_path is the path it was saved at.

    `push=False` (Add to bank): committed only on a branch that has its PR,
    for one push with the review mark before the merge; a new question's
    branch is pushed here still, inside its reservation.
    """
    change = describe_fields_change(base_fields_text, new_fields_text) or "(a change outside the fields view)"
    if from_record:
        # Checked again here, not only in save_targets: this is the call that writes.
        session = _verified_session(record)
        if session is None:
            raise SaveError("This question's record doesn't say which branch it is on, so it can't be saved there.")
    requested_path = relative_path
    try:
        if from_record:
            with show_wait("Committing and pushing…"):
                commit_human_edit(session, relative_path, xml, change, log=log, push=push)
        else:
            bank = resolve_bank(record["bank_name"])
            reserving = is_new_question(target)
            reservation = (reserved_new_question_path(relative_path, bank_root=bank.path, layout=bank.layout)
                           if reserving else contextlib.nullcontext(relative_path))
            with reservation as relative_path:
                with show_wait("Opening the branch…" if target.branch_name else "Creating a branch for your edit…"):
                    session = open_session_for_save(target, relative_path, bank_root=bank.path, layout=bank.layout)
                with show_wait("Committing and pushing…"):
                    commit_human_edit(session, relative_path, xml, change, log=log, push=push)
    except (RuntimeError, ValueError, OSError) as exc:
        raise SaveError(f"Couldn't commit the edit: {exc}") from exc
    if relative_path != requested_path:
        agents.log("pipeline", "path_renamed",
                   f"'{requested_path}' is already being written in another draft, so this question is saved as "
                   f"'{relative_path}'.", requested=requested_path, path=relative_path)
    # The record carries the question AS THE BRANCH NOW HOLDS IT: the commit
    # stores the import-safe form (agents/question_bank.py's commit_progress),
    # so a record with the compact form made the next save or Add to bank
    # from it see "a different version" on its own branch (found 2026-10-07,
    # the web app's first save-then-add on the stand-in).
    agents.log(
        "user", "human_edit", f"Human edit committed on the branch: {relative_path}",
        relative_path=relative_path, xml=stored_form(xml, session.bank_root), bank_name=record.get("bank_name"),
        **branch_identity(session),
    )
    return session


def add_to_bank(
    agents: AgentRun, record: dict, target: SaveTarget, from_record: bool, relative_path: str,
    xml: str, edit: Optional[tuple] = None, show_wait: Callable = _no_wait_note, log: bool = True,
) -> EditingSession:
    """
    Make the question's version on `target` the bank's current one ("Add to
    bank", plan section 3.3): commit the edit there first when there is one
    (`edit`: (base_fields_text, new_fields_text), with `xml` the edited
    question), then merge the branch into main and delete it (agents/
    question_bank.py's merge_pr, the same merge an approved build makes).
    With no edit, `target` must be a branch (a draft saved earlier): main
    already holds the version otherwise. Puts the added version on the
    sitting's transcript (event "added_to_bank", no branch: it's on main
    now), so the editor reloads from it. SaveError when anything fails;
    a failed merge (MergeFailed) leaves the commit on its branch, nothing
    lost; its worktree is gone (merge_pr removes it first), so the page
    reopens the draft from the bank rather than saving from this record.

    Checking the question with STACK first is the CALLER's job (the web
    app's /edits/add does it on the server, never trusting the page).
    """
    if edit is not None:
        # Committed only, when its branch has a PR: pushed below with the review mark, in one go.
        session = commit_hand_edit(agents, record, target, from_record, relative_path, xml, *edit,
                                   show_wait=show_wait, log=log, push=False)
        relative_path = session.relative_path or relative_path  # a new question's may have become "_2"
    elif target.branch_name is None:
        raise SaveError("Nothing to add: this is already the current version in your bank.")
    elif from_record:
        session = _verified_session(record)
        if session is None:
            raise SaveError("This question's record doesn't say which branch it is on, so it can't be added from here.")
    else:
        try:
            bank = resolve_bank(record["bank_name"])
            with show_wait("Opening the draft…"):
                session = open_session_for_save(target, relative_path, bank_root=bank.path, layout=bank.layout)
        except (RuntimeError, ValueError, OSError) as exc:
            raise SaveError(f"Couldn't open the draft: {exc}") from exc
    edit_waiting = edit is not None and is_ahead(session)  # committed above, not pushed yet
    # Add to bank is the person's approval of this exact question: its review mark goes in with the
    # PR (agents/question_review.py, issue #28). A mark that can't be written never stops the merge.
    try:
        commit_review_mark(session, relative_path, ["person"], push=False)
    except (RuntimeError, ValueError, OSError) as exc:
        agents.log("pipeline", "review_mark_skipped", f"The review mark wasn't written: {exc}")
    # The edit and the mark go up in the merge's one push (agents/question_bank.py's merge_pr, since
    # 2026-11-30), which also brings this copy's main up to date: no fetch after it.
    try:
        with show_wait("Adding it to your bank…"):
            left = merge_pr(session)
        if left:
            agents.log("pipeline", "tidy_up_left", "Merged; part of the draft's tidy-up is left for later.",
                       tidy_up_errors=left)
    except (RuntimeError, ValueError, OSError) as exc:
        # Not merged: the edit goes to its draft on GitHub, so "still saved" is true there. If that
        # fails too, it is a failed save, as when the edit's own commit pushed.
        if edit_waiting:
            try:
                push_if_ahead(session)
            except (RuntimeError, ValueError, OSError) as push_exc:
                raise SaveError(f"Couldn't commit the edit: {push_exc}") from push_exc
        raise MergeFailed("Couldn't add it to your bank: its draft couldn't be merged into the bank's current "
                          "version. Your draft is still saved.", committed=edit is not None, technical=str(exc)) from exc
    agents.log(
        "user", "added_to_bank", f"Added to the bank: {relative_path}",
        relative_path=relative_path, xml=stored_form(xml, session.bank_root), bank_name=record.get("bank_name"),
    )
    return session
