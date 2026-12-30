"""
Sittings as jobs, and where they run (web-app tech plan sections 2.3-2.5;
plan section 5.1 point 3).

A SITTING IS A JOB: it has an id, a workspace, a state, and its event
stream. A browser tab attaches to it by opening its events (and can give
the last event it saw, to resume), and detaches by closing them; closing
never stops the job. "My conversations" lists the jobs a tab can attach to
again. A batch later is "start many jobs plus one review screen".

ROUTES TALK ONLY TO A RunHost. InProcessRunHost (phases 0-1) runs each
sitting's agents on a thread of this process, wrapping agents/app_service.py's
AgentRun and its session's EventStream almost one to one. A DbRunHost
(phase 2) will keep sittings in Postgres and run them in separate
runners; the routes and the pages won't change.

STATES (tech plan section 2.4): created (nothing billed) -> working <->
waiting_for_user (with its prompt_kind: chat, build_pause, yes_no) ->
finished | stopped | crashed; Stop from any live state -> stopping ->
stopped. ("interrupted" arrives with runners that can die apart from the
web process: phase 2.)

COMMANDS ARE TYPED (tech plan section 2.2 item 1): reply, continue,
navigate, stop, each accepted only where it fits, refused in plain words
otherwise. Each carries a client_id, unique per sitting, so a POST the
browser retries is applied once. Since phase 1 step 3 (2026-10-07), the AI
author's road adds three: build (Build it, while planning), mark (confirm
or reject one of the review's marks) and decide (Add to bank, Keep as
draft, Discard: the review's clear-cut decisions, checked here, then acted
on by the pipeline with no Planner call: agents/interface_decision.py).
Session 2 of the batch work plan (2026-10-22) adds note: a note to the
Author or the Planner while a build runs. It answers no prompt: it goes in
the run's note box (agents/agent_notes.py), a queue apart from the replies,
and the agent reads it at its next step. post_note() is the same without the
person's checks, for the orchestrator to message a busy Planner (session 5).
Session 5 (2026-10-22) adds message_from(): the orchestrator's words to a
Planner, a message marked as its own when the Planner waits, a note when it
works; and each sitting counts the person's own commands (person_commands),
so a batch knows when the person has taken a Planner over (agents/batch.py).

THE CONVERSATION'S PHASE (planning, building, review, finishing, ended) is
read from the sitting's records (conversation_state below), so a page that
reconnects, or a second tab, sees the same thing; the marks a person has
confirmed are kept on the sitting, per review round.
"""

import datetime
import threading
import uuid
from dataclasses import dataclass, field
from typing import Callable, Optional

from agents import batch as batches, own_tests, planner_verdict
from agents.agent_notes import NOTE_RECIPIENTS
from agents.app_service import AgentRun, ReplyRefused, new_user_session, selection_note
from agents.display_projection import live_thinking_for_browser
from agents.event_stream import FINISHED, TRANSCRIPT_KINDS
from agents.interface_decision import BUTTON_DECISIONS, InterfaceDecision, check_decision
from agents.navigation_request import NavigationRequest
from agents.run_status import activity_line, describe_crash
from agents.stack_api_client import QtestObservation
from agents.ui_bridge import BUILD_PAUSE_PROMPT, CHAT_PROMPT, YES_NO_PROMPT

# --- States ---------------------------------------------------------------------
CREATED = "created"
WORKING = "working"
WAITING_FOR_USER = "waiting_for_user"
STOPPING = "stopping"
FINISHED_STATE = "finished"
# A Planner's first message when the Guide handed it the question (agents/work.py): the app's words.
HANDED_BY_THE_GUIDE = "guide_hand_over"
HANDED_OVER_LINE = "The Guide handed the question to the Planner."
STOPPED = "stopped"
CRASHED = "crashed"
ENDED_STATES = (FINISHED_STATE, STOPPED, CRASHED)

# --- Who is on a draft, when it is edited by hand (issue #63) ----------------------
# The editor saves through its own idle sitting, so its save_blocked (agents/app_service.py) never
# sees the conversation working on the draft. These look at that conversation instead: while it
# works (a build round, a Planner turn, stopping), a hand save could cross its commits; while it
# waits for you, a save is safe and the Planner hears of it with your next message (BRANCH UPDATE,
# agents/planning_session.py). The editor's Add to bank waits until no conversation is on the
# draft at all: added behind a Planner's back, its closing commit would land on a merged draft.
DRAFT_BUSY = ("The AI is working on this draft right now. You can save once it's your turn to reply. "
              "Nothing was saved.")
DRAFT_HELD = ("The Planner is still on this draft. Add it to your bank from its review, or end that "
              "conversation first. Nothing was changed.")


def assistants_on(states: list, branch: Optional[str], but: str = "") -> list:
    """The sittings among `states` (RunHost.list's) started, not ended, other than `but`, whose question is on `branch`."""
    if not branch:
        return []
    return [s for s in states if s["id"] != but and s["state"] not in ENDED_STATES + (CREATED,)
            and (s["conversation"].get("question") or {}).get("branch_name") == branch]


def hand_edit_refused(states: list, branch: Optional[str], but: str = "", adding: bool = False) -> str:
    """Why a hand edit onto `branch` can't be saved (or, `adding`, added to the bank) now: "" when it can."""
    on = assistants_on(states, branch, but)
    if any(s["state"] != WAITING_FOR_USER for s in on):
        return DRAFT_BUSY
    return DRAFT_HELD if adding and on else ""

# --- Commands, and the prompts each one answers ------------------------------------
REPLY, CONTINUE, NAVIGATE, STOP = "reply", "continue", "navigate", "stop"
BUILD, MARK, DECIDE = "build", "mark", "decide"
NOTE = "note"
COMMAND_KINDS = (REPLY, CONTINUE, NAVIGATE, STOP, BUILD, MARK, DECIDE, NOTE)
# A navigation lands on a chat turn, or on the build-round pause (agents/planned_authoring.py reads it there).
# Build it and the review's decisions answer the chat prompt of their phase. (A mark answers no prompt.)
_ANSWERS = {
    REPLY: (CHAT_PROMPT, YES_NO_PROMPT),
    CONTINUE: (BUILD_PAUSE_PROMPT,),
    NAVIGATE: (CHAT_PROMPT, BUILD_PAUSE_PROMPT),
    BUILD: (CHAT_PROMPT,),
    DECIDE: (CHAT_PROMPT,),
}
# The commands that are the person's own word to the sitting's agents: once the person sends one to a
# batch's Planner, the orchestrator only proposes to it until it is handed back (agents/batch.py).
_PERSONS_WORD = (REPLY, CONTINUE, BUILD, MARK, DECIDE, NOTE)
# What the transcript shows the person pressed, per review button.
_DECISION_SAID = {"add": "Add to bank.", "keep": "Keep it as a draft for later.", "discard": "Discard this draft."}

# --- The conversation's phases (the AI author's road) -------------------------------
PLANNING, BUILDING, REVIEW, FINISHING, ENDED = "planning", "building", "review", "finishing", "ended"


def conversation_state(records: list) -> dict:
    """
    Where a question's conversation is, from its records: `phase` (""
    before the Planner, then planning, building, review, finishing after a
    review button, ended), `round`, the `question` it is about (bank,
    path, branch), the open `review` (its round, whether the draft passed
    STACK's checks, its marks to confirm), `outcome` (the question
    session's stopped_reason once it ended) and `added` (it went into the
    bank). `batch`: the batch the orchestrator last talked about here (its
    bank and issue), so the run pill can open its page (Michele, 2026-10-28).
    `name`: what the Planner calls a new question. `goes_on`: the person asked for
    the finished question; `on_its_own`: while it plans, what it waits for is the
    app's own next step (agents/batch.py's scheduler builds the plan, or answers one
    question), not the person, until they write to it; at its review, the fix the
    scheduler is about to send.
    """
    name, goes_on, person_said, answered, fixes = "", False, 0, 0, 0
    phase, round_number, question, review, outcome, added = "", 0, {}, None, None, False
    works = False  # a version of it passed STACK's checks: it stays usable while a better one is written
    ready_to_build = False  # the Planner's newest plan is agreed and ready (save_plan_draft's ready_to_build)
    origin, newest_plan = None, None  # the found question the plan started from (title, plan), the newest plan saved
    batch = None
    for index, record in enumerate(records):
        event, agent = record.get("event"), record.get("agent")
        if event == "batch_talk":
            batch = {"bank_name": record.get("bank_name"), "number": record.get("number")}
        elif event == "new_question":
            phase = PLANNING
            question = {"bank_name": record.get("bank_name"), "relative_path": record.get("save_path"),
                        "branch_name": None}
        elif event == "draft_question":
            # A question planned on a draft already made: every batch question, and Start working on this
            # on an issue (agents/new_question.py). Without this the conversation never knew its bank, so
            # Add to bank asked nothing: no Community or Private choice, no "it closes #N" (tester, 2026-12-04).
            phase = PLANNING
            question = {"bank_name": record.get("bank_name"), "relative_path": record.get("save_path"),
                        "branch_name": record.get("branch_name")}
        elif event == "change_question":
            # Change with the AI (agents/new_question.py, 2026-10-30): a question already in the
            # bank; `change` lets the page say "Changing: …" instead of "New: …".
            phase = PLANNING
            question = {"bank_name": record.get("bank_name"), "relative_path": record.get("relative_path"),
                        "branch_name": None, "change": True}
        elif event == "question_preview" and agent == "planner":
            phase = PLANNING
            question.update(relative_path=record.get("relative_path"), branch_name=record.get("branch_name"))
        elif event == "goes_on":
            goes_on, person_said, answered, fixes = True, 0, 0, 0
        elif event == "batch_went_on":
            answered, fixes = answered + (phase == PLANNING), fixes + (phase == REVIEW)
        elif event == "message" and agent == "user":
            person_said += 1
        elif event == "plan_saved":
            name = record.get("name") or name
            # A later save (the person's own, or a draft with questions left) undoes it.
            ready_to_build = bool(record.get("ready_to_build")) and not record.get("locked")
            newest_plan = record.get("plan") or ""
        elif event == "plan_origin":
            origin = (record.get("title") or "", record.get("plan") or "")
        elif event == "round_start" and record.get("max_rounds") is None:
            # A build round. The Author's attempts inside one log round_start too, with
            # their max_rounds (agents/authoring_loop.py): those are not rounds.
            phase, round_number, review = BUILDING, record.get("round") or round_number + 1, None
        elif event == "review_ready":
            phase = REVIEW
            works = works or bool(record.get("build_passed"))
            # `id`: which review this is (its record's place in the transcript), so a mark or a
            # decision can never land on another one, even one with the same round number.
            review = {"id": index, "round": record.get("round"), "translation": bool(record.get("translation")),
                      "build_passed": bool(record.get("build_passed")),
                      "observations": [dict(o) for o in record.get("observations") or []],
                      "findings": [dict(f) for f in record.get("findings") or []],
                      # What its Planner says of adding it, from its newest words here ("" before it spoke).
                      "planner_says": ""}
        elif event == "message" and agent == "planner" and review is not None and phase == REVIEW:
            review["planner_says"] = planner_verdict.says(str(record.get("message") or ""))
        elif event == "review_decision" and agent == "interface":
            phase = FINISHING
        elif event == "pr_merged":
            added, review = True, None
        elif event in ("paused", "abandoned", "left", "session_crashed"):
            review = None  # the question's session is over: no review stays open
        elif event == "question_session_ended":
            phase, outcome, review = ENDED, record.get("stopped_reason"), None
    return {"phase": phase, "round": round_number, "question": question, "review": review,
            "outcome": outcome, "added": added, "ready_to_build": ready_to_build and phase == PLANNING,
            "name": name, "goes_on": goes_on, "works": works,
            # The first message is the request itself.
            "on_its_own": goes_on and person_said <= 1 and (
                (newest_plan is not None or not answered) if phase == PLANNING else
                phase == REVIEW and fixes < batches.AUTO_FIXES_PER_QUESTION and review is not None
                and int(review.get("round") or 1) < batches.MAX_BUILDS_ALONE and batches.something_to_fix(review)),
            "batch": batch, "as_is_from": _as_is_from(origin, newest_plan) if phase == PLANNING else ""}


def _as_is_from(origin, newest_plan) -> str:
    """
    The found question's title while the newest plan is still the one start_from saved from it: Build it then
    uses that question as it is, writing nothing (Michele, 2026-12-03: "it should be more clear that build it in
    this case doesn't build anything"). "" otherwise. Compared as the build compares (plan_origin.unchanged).
    """
    from agents.plan_origin import _sections
    if not origin or newest_plan is None or not origin[1].strip():
        return ""
    return origin[0] if _sections(origin[1]) == _sections(newest_plan) else ""


def working_since(records: list, created_at: str) -> str:
    """
    When the agent's current stretch of work began: the newest record's time
    (the person's message, a tool call, a reply), or the sitting's start before
    there is any. The page counts the waiting time from it, so the count stays
    right after a reload; some models send no thinking to show meanwhile.
    """
    for record in reversed(records):
        if record.get("timestamp"):
            return record["timestamp"]
    return created_at


def _observations(review: dict) -> list:
    """The review's marks to confirm as QtestObservations (the pipeline's own checks take those)."""
    fields = set(QtestObservation.__dataclass_fields__)
    return [QtestObservation(**{k: v for k, v in o.items() if k in fields}) for o in review.get("observations") or []]


class CommandRefused(Exception):
    """
    A command that doesn't fit the sitting's state, with the reason in words for the person. `status`: the
    HTTP status. `data`: what the page needs beside the words (the tests that fail, and that Add anyway is
    offered: {"problems": [...], "anyway": True}).
    """

    def __init__(self, message: str, status: int = 409, data: Optional[dict] = None):
        super().__init__(message)
        self.status = status
        self.data = data


@dataclass
class Sitting:
    """One sitting of the agents, as a job. Its transcript and events are its AgentRun's session's."""

    id: str
    workspace_id: str
    created_by: str
    created_at: str
    run: AgentRun
    # client_id -> what the command got, ("ok", None) or ("refused", (message, status)): a retried POST gets the same.
    commands: dict = field(default_factory=dict)
    # What the person is previewing, (bank, path, version as the agent is told it), and what the agent last heard.
    previewed: Optional[tuple] = None
    told: Optional[tuple] = None
    # How many tabs are attached right now (open event streams).
    attached: int = 0
    # Stop pressed before Start: the sitting ends without its agents ever running.
    ended_unstarted: bool = False
    # The person's first message, handed to the first chat prompt (a New question's description); None once sent.
    first_reply: Optional[str] = None
    # What the interface puts in front of the first message, and how the transcript shows it (AgentRun.reply's
    # note and note_lines): the chat panel's screen note and earlier-messages block (issue #6).
    first_note: str = ""
    first_note_lines: Optional[list] = None
    # The review's marks, per review: {review id: {(testcase, prt): "intended" | "bug"}}.
    marks: dict = field(default_factory=dict)
    # Who the first message is from: the person, or the orchestrator for a batch's Planner (session 5).
    first_sender: str = "user"
    # How many commands the person has sent this sitting (a reply, a note, Build it, a mark, a
    # review button): a batch's Planner the person wrote to is theirs until handed back (agents/batch.py).
    person_commands: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)


class RunHost:
    """
    What the routes may do with sittings (tech plan section 2.3). Every
    method takes the sitting's id; KeyError for one that doesn't exist.
    Whether the person may touch it is the permission check's business,
    asked before any of these (webapp/server/app.py's guard).
    """

    def create(self, account_id: str, workspace_id: str, pipeline: Optional[Callable] = None) -> str: raise NotImplementedError
    def sitting(self, sitting_id: str) -> Sitting: raise NotImplementedError
    def list(self, workspace_id: str) -> list: raise NotImplementedError
    def start(self, sitting_id: str, then: Optional[NavigationRequest] = None,
              first_reply: Optional[str] = None, note: str = "",
              note_lines: Optional[list] = None, first_sender: str = "user") -> None: raise NotImplementedError
    def command(self, sitting_id: str, kind: str, payload: dict, client_id: str) -> None: raise NotImplementedError
    def post_note(self, sitting_id: str, to: str, text: str, sender: str) -> int: raise NotImplementedError
    def message_from(self, sitting_id: str, sender: str, text: str) -> str: raise NotImplementedError
    def events_after(self, sitting_id: str, seq: int) -> list: raise NotImplementedError
    def wait_for_news(self, sitting_id: str, after_seq: int, live_version: int, timeout: float) -> bool: raise NotImplementedError
    def live_thinking(self, sitting_id: str) -> tuple: raise NotImplementedError
    def live_draft(self, sitting_id: str) -> list: raise NotImplementedError
    def state(self, sitting_id: str) -> dict: raise NotImplementedError
    def crash_text(self, sitting_id: str) -> str: raise NotImplementedError
    def open_sessions(self) -> list: return []
    def record(self, sitting_id: str, seq: int) -> Optional[dict]: raise NotImplementedError


class InProcessRunHost(RunHost):
    """
    Each sitting's agents on a thread of this process (phases 0-1, one
    uvicorn worker). The sitting dies with the process; from phase 1 its
    events are also written to the database, so the transcript survives.

    `pipeline`: what a sitting runs (agents/app_service.py's real pipeline
    when None; tests pass a stand-in). `new_session`: makes each sitting's
    session (its own settings, events and log).
    """

    def __init__(self, pipeline: Optional[Callable] = None, new_session: Callable = new_user_session):
        self._pipeline = pipeline
        self._new_session = new_session
        self._sittings: dict = {}
        self._lock = threading.Lock()

    # --- jobs -------------------------------------------------------------------

    def create(self, account_id: str, workspace_id: str, pipeline: Optional[Callable] = None) -> str:
        """
        A new sitting, not started: nothing is billed until Start (or the
        first message). `pipeline`: what this sitting runs, when it isn't
        the host's own (a New question's: agents/new_question.py).
        """
        sitting_id = uuid.uuid4().hex[:12]
        sitting = Sitting(
            id=sitting_id, workspace_id=workspace_id, created_by=account_id,
            created_at=datetime.datetime.now().isoformat(timespec="seconds"),
            run=AgentRun(self._new_session(), pipeline=pipeline or self._pipeline),
        )
        with self._lock:
            self._sittings[sitting_id] = sitting
        return sitting_id

    def sitting(self, sitting_id: str) -> Sitting:
        with self._lock:
            return self._sittings[sitting_id]

    def list(self, workspace_id: str) -> list:
        """The workspace's sittings, newest first, each as state() gives it."""
        with self._lock:
            ids = [s.id for s in self._sittings.values() if s.workspace_id == workspace_id]
        return sorted((self.state(i) for i in ids), key=lambda state: state["created_at"], reverse=True)

    def start(self, sitting_id: str, then: Optional[NavigationRequest] = None,
              first_reply: Optional[str] = None, note: str = "",
              note_lines: Optional[list] = None, first_sender: str = "user") -> None:
        """
        Start the agents. `then`: a request to go straight to the Planner,
        handed over here on the server as soon as the Concierge's first
        prompt opens (tech plan section 2.2 item 5; the dev UI does it in
        its page's redraw). `first_reply`: the person's first message (a New
        question's description), handed to the first chat prompt; until it
        is, a typed reply is refused, so the two can't cross. `note`: what
        the interface puts in front of that first message (the chat panel's
        note on the screen, and the conversation's earlier messages: issue
        #6), logged apart as AgentRun.reply logs its note; `note_lines`:
        how the transcript shows it, when not as one line (see reply()).
        `first_sender`: who the first message is from, "user" or the
        orchestrator (a batch's Planner, session 5): then it reaches the agent
        marked as the orchestrator's (AgentRun.say_from); HANDED_BY_THE_GUIDE:
        the app's own words, shown as HANDED_OVER_LINE (the Guide's hand-over).
        """
        sitting = self.sitting(sitting_id)
        with sitting.lock:
            if sitting.ended_unstarted:
                raise CommandRefused("This sitting was stopped before it started. Start a new one.")
            if sitting.run.started:
                raise CommandRefused("This sitting has already started.")
            sitting.first_reply = first_reply
            sitting.first_note, sitting.first_note_lines = note, note_lines
            sitting.first_sender = first_sender
            if first_reply is not None:
                # Set before the run starts, so its Planner knows at once: no opening call of its own.
                sitting.run.first_message_coming.set()
            sitting.run.start()
        if then is not None:
            threading.Thread(target=self._hand_over_then, args=(sitting, then), daemon=True).start()
        if first_reply is not None:
            threading.Thread(target=self._hand_over_first_reply, args=(sitting,), daemon=True).start()

    @staticmethod
    def _hand_over_first_reply(sitting: Sitting) -> None:
        """Wait for the run's first chat prompt, then send the first message to it: once, and never after the run is over."""
        run, stream = sitting.run, sitting.run.session.events
        try:
            InProcessRunHost._send_first_reply_when_asked(sitting, run, stream)
        finally:
            run.first_message_coming.clear()  # sent, refused or the run over: none on its way any more

    @staticmethod
    def _send_first_reply_when_asked(sitting: Sitting, run, stream) -> None:
        while not run.finished and not run.stopping:
            with sitting.lock:
                if sitting.first_reply is None:
                    return
                if run.prompt_kind == CHAT_PROMPT:
                    try:
                        if sitting.first_sender == HANDED_BY_THE_GUIDE:
                            # The Guide's hand-over (agents/work.py's road): the Planner reads the app's words,
                            # the transcript shows one line, not a message the person never typed.
                            sent = run.tell_from_the_code(sitting.first_reply, "handed_over", HANDED_OVER_LINE)
                        elif sitting.first_sender != "user":
                            sent = run.say_from(sitting.first_sender, sitting.first_reply)
                        else:
                            sent = run.reply(sitting.first_reply, note=sitting.first_note,
                                             note_lines=sitting.first_note_lines)
                    except ReplyRefused:
                        # Never left pending: every later reply would be refused while the Planner waits.
                        sitting.first_reply = None
                        return
                    if sent:
                        sitting.first_reply = None
                        return
            stream.wait_for_news(stream.last_seq(), stream.live_version, timeout=1.0)

    @staticmethod
    def _answer_yes_no(sitting: Sitting, answer: str, said: str) -> None:
        """Wait for the run's next yes/no prompt and answer it (Discard's "delete the branch too?", already asked on the page)."""
        run, stream = sitting.run, sitting.run.session.events
        while not run.finished and not run.stopping:
            if run.prompt_kind == YES_NO_PROMPT and run.answer(answer, said):
                return
            if run.prompt_kind == CHAT_PROMPT:
                return  # the run went back to a conversation instead: nothing to answer
            stream.wait_for_news(stream.last_seq(), stream.live_version, timeout=1.0)

    @staticmethod
    def _hand_over_then(sitting: Sitting, request: NavigationRequest) -> None:
        """Wait for the run's first prompt, then send `request` to it: once, and never after the run is over."""
        run, stream = sitting.run, sitting.run.session.events
        while not run.finished and not run.stopping:
            if run.awaiting and run.send_navigation(request):
                return
            stream.wait_for_news(stream.last_seq(), stream.live_version, timeout=1.0)

    # --- commands ---------------------------------------------------------------

    def command(self, sitting_id: str, kind: str, payload: dict, client_id: str) -> None:
        """
        Apply one typed command; CommandRefused when it doesn't fit. A
        client_id already seen gets what it got the first time, and
        nothing is applied again.
        """
        sitting = self.sitting(sitting_id)
        if not client_id:
            raise CommandRefused("A command needs a client_id.", status=422)
        with sitting.lock:
            if client_id in sitting.commands:
                outcome, refusal = sitting.commands[client_id]
                if outcome == "refused":
                    raise CommandRefused(*refusal)
                return
            try:
                self._apply(sitting, kind, payload or {})
            except CommandRefused as refused:
                sitting.commands[client_id] = ("refused", (str(refused), refused.status, refused.data))
                raise
            sitting.commands[client_id] = ("ok", None)
            if kind in _PERSONS_WORD:
                sitting.person_commands += 1

    def _apply(self, sitting: Sitting, kind: str, payload: dict) -> None:
        run = sitting.run
        if kind == STOP:
            if not run.started:
                if not sitting.ended_unstarted:
                    sitting.ended_unstarted = True
                    run.session.events.add(FINISHED, outcome="stopped")
                return
            run.stop()  # also when it is already over or stopping: harmless, and a Stop always succeeds
            return
        if kind == MARK:
            self._mark(sitting, payload)
            return
        if kind == NOTE:
            self._note(sitting, payload)
            return
        if kind not in _ANSWERS:
            raise CommandRefused(f"Unknown command {kind!r}: it must be one of {', '.join(COMMAND_KINDS)}.", status=422)
        state = self._state_name(sitting)
        if state != WAITING_FOR_USER or run.prompt_kind not in _ANSWERS[kind]:
            raise CommandRefused(_why_not(kind, state, run.prompt_kind))
        if sitting.first_reply is not None:
            # Neutral words: since issue #6 a first message can be a chat message to the Concierge, not a description.
            raise CommandRefused("Your first message is still on its way. Wait a moment, then reply.")
        if kind == BUILD:
            if conversation_state(run.records())["phase"] != PLANNING:
                raise CommandRefused("There's no plan to build: the Planner isn't planning right now.")
            sent = run.build_it()
        elif kind == DECIDE:
            sent = self._decide(sitting, payload)
        elif kind == REPLY:
            text = str(payload.get("text") or "")
            if not text.strip():
                raise CommandRefused("Write a message first.", status=422)
            # Two notes may go in front: the chat panel's note on the screen, which
            # the server puts in the payload (webapp/server/conversations.py; the
            # commands route never passes one from the page), and this sitting's
            # own preview note (the per-tab sitting's previewed question).
            preview_note = ""
            if sitting.previewed and sitting.previewed != sitting.told:
                preview_note = selection_note(*sitting.previewed)
            note = "\n\n".join(part for part in (str(payload.get("note") or ""), preview_note) if part)
            try:
                sent = run.reply(text, note=note)
            except ReplyRefused as refusal:
                raise CommandRefused(str(refusal), status=422) from refusal
            if sent and preview_note:
                sitting.told = sitting.previewed
        elif kind == CONTINUE:
            sent = run.continue_build()
        else:
            try:
                request = NavigationRequest(
                    bank_name=str(payload.get("bank_name") or ""),
                    relative_path=str(payload.get("relative_path") or ""),
                    agent=str(payload.get("agent") or ""),
                )
            except ValueError as exc:
                raise CommandRefused(f"Can't go there: {exc}.", status=422) from exc
            sent = run.send_navigation(request)
        if not sent:  # the prompt closed between the check and the hand-over
            raise CommandRefused("Not sent: the assistant isn't waiting for an answer any more. Send it again when it asks.")

    # --- notes while the agents work ---------------------------------------------------

    def _note(self, sitting: Sitting, payload: dict) -> None:
        """
        The person's note, to the Author or the Planner (Michele's decision 6),
        only while a build runs: then the agents can't take a reply, and the
        note waits for the agent's next step. Any other time, the person
        replies instead.
        """
        state = self._state_name(sitting)
        if state == CREATED:
            raise CommandRefused("The assistant hasn't started yet. Start it first.")
        if state in ENDED_STATES or state == STOPPING:
            raise CommandRefused("This sitting is over. Start a new one to go on.")
        if conversation_state(sitting.run.records())["phase"] != BUILDING:
            raise CommandRefused("A note goes to the AI author or the Planner while a build runs. "
                                 "Right now, send it as a message.")
        to = str(payload.get("agent") or "")
        if to not in NOTE_RECIPIENTS:
            raise CommandRefused("A note goes to the AI author or to the Planner.", status=422)
        text = str(payload.get("text") or "").strip()
        if not text:
            raise CommandRefused("Write the note first.", status=422)
        sitting.run.post_note(to, text)

    def post_note(self, sitting_id: str, to: str, text: str, sender: str) -> int:
        """
        A note from someone other than the person (the orchestrator, session
        5) to one of the sitting's agents, at any time it runs: no phase
        check, since a busy Planner while planning is exactly its case. The
        note's number; CommandRefused when the sitting isn't running.
        """
        sitting = self.sitting(sitting_id)
        with sitting.lock:
            if self._state_name(sitting) in ENDED_STATES + (CREATED, STOPPING):
                raise CommandRefused("That sitting isn't running.")
            return sitting.run.post_note(to, text, sender=sender).number

    def message_from(self, sitting_id: str, sender: str, text: str) -> str:
        """
        `sender`'s words (the orchestrator's, session 5) to the sitting's
        Planner: a message marked as theirs when the Planner waits at a chat
        prompt while it plans (it answers in its conversation), else a note it
        reads at its next step. Never a reply to a review: that conversation
        is the person's, and a reply there can send the draft back for a new,
        billed build (review of 2026-10-22). Answers "message" or "note";
        CommandRefused when the sitting isn't running, or waits for something
        else (a yes/no, the build pause) the sender mustn't answer.
        """
        sitting = self.sitting(sitting_id)
        with sitting.lock:
            state = self._state_name(sitting)
            if state in ENDED_STATES + (CREATED, STOPPING):
                raise CommandRefused("That sitting isn't running.")
            planning = conversation_state(sitting.run.records())["phase"] == PLANNING
            if state == WAITING_FOR_USER and planning:
                if sitting.run.prompt_kind != CHAT_PROMPT or sitting.first_reply is not None:
                    raise CommandRefused("The Planner is waiting for the person to answer something else.")
                if sitting.run.say_from(sender, text):
                    return "message"
            sitting.run.post_note("planner", text, sender=sender)
            return "note"

    # --- the review: marks and decisions ---------------------------------------------

    @staticmethod
    def _open_review(sitting: Sitting, payload: dict) -> dict:
        """The review open now, which must be the one the page is showing (its round); CommandRefused otherwise."""
        conversation = conversation_state(sitting.run.records())
        review = conversation["review"]
        if conversation["phase"] != REVIEW or review is None:
            raise CommandRefused("There's no review open right now.")
        try:
            asked = int(payload.get("review"))
        except (TypeError, ValueError):
            raise CommandRefused("Say which review this is about.", status=422) from None
        if asked != review["id"]:
            raise CommandRefused("That review is out of date: a newer draft is under review now. Look at it first.")
        return review

    def _mark(self, sitting: Sitting, payload: dict) -> None:
        """
        One mark to confirm, answered: "intended" (keep STACK's mark), "bug"
        (No, fix it), or "" (undo). Kept on the sitting for this review's
        round; the decision that follows carries them.

        With `finding` instead: the person's verdict on a student's finding,
        "defect", "not_a_defect" or "" (back to the Planner's), overruling
        the Planner's on the session's board (agents/finding_board.py).
        """
        if self._state_name(sitting) in ENDED_STATES + (STOPPING,):
            raise CommandRefused("This sitting is over. Start a new one to go on.")
        review = self._open_review(sitting, payload)
        if payload.get("finding") is not None:
            try:
                sitting.run.session.findings.overrule(str(payload.get("finding")), str(payload.get("verdict") or ""))
            except ValueError as problem:
                raise CommandRefused(str(problem), status=422) from None
            return
        key = (str(payload.get("testcase") or ""), str(payload.get("prt") or ""))
        if key not in {(o.testcase, o.prt_name) for o in _observations(review)}:
            raise CommandRefused("This review has no such mark to confirm.", status=422)
        verdict = str(payload.get("verdict") or "")
        if verdict not in ("intended", "bug", ""):
            raise CommandRefused("A mark is either kept as STACK gave it, or sent back to be fixed.", status=422)
        marks = sitting.marks.setdefault(review["id"], {})
        if verdict:
            marks[key] = verdict
        else:
            marks.pop(key, None)

    def _decide(self, sitting: Sitting, payload: dict) -> bool:
        """
        A review button: checked here (the open review, its round, a draft
        that passed STACK's checks and every mark confirmed for Add to
        bank), then handed to the pipeline, which checks the marks again.
        """
        review = self._open_review(sitting, payload)
        choice = str(payload.get("decision") or "")
        if choice not in BUTTON_DECISIONS:
            raise CommandRefused("The review's buttons are Add to bank, Keep as draft and Discard.", status=422)
        anyway = choice == "add" and payload.get("anyway") is True
        decision = InterfaceDecision(BUTTON_DECISIONS[choice], dict(sitting.marks.get(review["id"], {})), anyway=anyway)
        if choice == "add":
            if not review["build_passed"]:
                raise CommandRefused("This draft didn't pass STACK's checks, so it can't go into your bank. "
                                     "Ask for changes, or keep it as a draft.")
            problem = check_decision(decision, _observations(review), findings=sitting.run.session.findings)
            if problem:
                raise CommandRefused(problem)
            # Its own tests, on the version that would go in, with the marks just confirmed written into
            # them (agents/own_tests.py); Add anyway is the person's own act, after reading the list.
            failing = [] if anyway else sitting.run.session.review_tests.failing(decision.qtest_verdicts)
            if failing is None:
                raise CommandRefused("STACK isn't answering, so its own tests can't run before it goes in your "
                                     "bank. Nothing was changed.", status=503)
            if failing:
                raise CommandRefused(f"{own_tests.REFUSAL} Ask for changes, or add it anyway if you know why. "
                                     "Nothing was changed.", data={"problems": failing, "anyway": True})
        sent = sitting.run.send_decision(decision, _DECISION_SAID[choice])
        if sent and choice == "discard":
            # The pipeline then asks whether to delete the branch too; the page's
            # "Discard this draft?" already asked, so the answer is yes.
            threading.Thread(target=self._answer_yes_no, args=(sitting, "yes", "Delete the draft."),
                             daemon=True).start()
        return sent

    # --- events -----------------------------------------------------------------

    def events_after(self, sitting_id: str, seq: int) -> list:
        return self.sitting(sitting_id).run.session.events.events_after(seq)

    def wait_for_news(self, sitting_id: str, after_seq: int, live_version: int, timeout: float) -> bool:
        return self.sitting(sitting_id).run.session.events.wait_for_news(after_seq, live_version, timeout)

    def open_sessions(self) -> list:
        """The sessions of the conversations that haven't ended: a model changed in the top bar is theirs too."""
        with self._lock:
            sittings = list(self._sittings.values())
        return [s.run.session for s in sittings if self.state(s.id)["state"] not in ENDED_STATES]

    def live_thinking(self, sitting_id: str) -> tuple:
        """(version, {"agent", "text"} or None): the thinking in flight, and a number that moves when it changes."""
        run = self.sitting(sitting_id).run
        version = run.session.events.live_version
        return version, live_thinking_for_browser(run.live_thinking())

    def live_draft(self, sitting_id: str) -> list:
        """The question being written, part by part (agents/draft_parts.py)."""
        run = self.sitting(sitting_id).run
        return run.session.events.live_draft() if run.working else []

    def record(self, sitting_id: str, seq: int) -> Optional[dict]:
        """The transcript record at event `seq` of the sitting, None when there is none there (or it isn't a record)."""
        if seq < 1:
            return None
        events = self.events_after(sitting_id, seq - 1)[:1]
        return events[0].data if events and events[0].kind in TRANSCRIPT_KINDS else None

    # --- state ------------------------------------------------------------------

    def _state_name(self, sitting: Sitting) -> str:
        run = sitting.run
        if sitting.ended_unstarted:
            return STOPPED
        if not run.started:
            return CREATED
        if run.finished:
            return CRASHED if run.error is not None else STOPPED if run.stopped else FINISHED_STATE
        if run.stopping:
            return STOPPING
        return WAITING_FOR_USER if run.awaiting else WORKING

    def crash_text(self, sitting_id: str) -> str:
        """The crash in plain words (agents/run_status.py), "" when the sitting didn't crash."""
        error = self.sitting(sitting_id).run.error
        return describe_crash(error) if error is not None else ""

    def state(self, sitting_id: str) -> dict:
        sitting = self.sitting(sitting_id)
        run = sitting.run
        records = run.records()
        live = run.live_thinking()
        state = self._state_name(sitting)
        conversation = conversation_state(records)
        if state in ENDED_STATES:
            # Stopped or crashed mid-question: the records never say so, the run does
            # (found by the review of 2026-10-07: the review's buttons stayed up after a Stop).
            conversation["phase"], conversation["review"] = ENDED, None
        if conversation["review"] is not None:
            marks = sitting.marks.get(conversation["review"]["id"], {})
            for observation in conversation["review"]["observations"]:
                observation["verdict"] = marks.get((observation.get("testcase"), observation.get("prt_name")), "")
            # The students' findings with the Planner's verdicts and the person's (agents/finding_board.py).
            if conversation["review"]["findings"]:
                conversation["review"]["findings"] = run.session.findings.view()
        return {
            "id": sitting.id,
            "state": state,
            "prompt_kind": run.prompt_kind if state == WAITING_FOR_USER else None,
            "conversation": conversation,
            "first_reply_pending": sitting.first_reply is not None,
            # The server's clock, so a page can show elapsed time from the records' own timestamps.
            "server_time": datetime.datetime.now().isoformat(timespec="seconds"),
            "created_at": sitting.created_at,
            "talking_to": run.current_agent(records),
            "build_running": run.build_running(records),
            "activity": activity_line(records, live[0] if live else None) if state == WORKING else "",
            "working_since": working_since(records, sitting.created_at) if state == WORKING else None,
            "crash": self.crash_text(sitting_id) if state == CRASHED else "",
            "last_seq": run.session.events.last_seq(),
            "attached": sitting.attached,
            "person_commands": sitting.person_commands,
        }


def _why_not(kind: str, state: str, prompt_kind: Optional[str]) -> str:
    """Why a command doesn't fit right now, in words for the person."""
    if state == CREATED:
        return "The assistant hasn't started yet. Start it first."
    if state in ENDED_STATES or state == STOPPING:
        return "This sitting is over. Start a new one to go on."
    if state == WORKING:
        return "The assistant is working. Wait until it asks you something."
    if kind == CONTINUE:
        return "There is nothing to continue: the assistant is asking you something. Reply instead."
    if kind in (BUILD, DECIDE) and prompt_kind != CHAT_PROMPT:
        return "The assistant is asking you something else first: answer that."
    if prompt_kind == BUILD_PAUSE_PROMPT:
        return "The assistant is paused before a build round: press Continue."
    return "The assistant is asking a yes/no question: reply yes or no."
