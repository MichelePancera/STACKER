"""
Batches in the web app (batch work plan, session 5; agents/batch.py has the
why): where a batch's Planners run, and the routes of the batch's page.

WHERE THE PLANNERS RUN: RunHostPlanners is agents/batch.py's PlannerHost over
this server's run host, for every question's Planner since the one road (issue
#46: agents/work.py starts the ones started on their own through it). Each is
a sitting like any other (app.state.new_question_pipeline), its first message
from the orchestrator, the person or the Guide, its calls under the question's
run id (agents/run_context.py), entered on the sitting's own thread. Its
owner is the person who started it, else this machine's one account and
workspace (webapp/server/foundations.py).
tell_orchestrator() gives the orchestrator's open chat the batch's cross-check
(agents/batch.py's THE CROSS-CHECK) as a turn, with a status line, only while
that chat waits for the person.

THE ROUTES, all under /api/banks/{bank}/requests/{number}/batch (one batch
going per request), all through guard():
  GET   ""            the batch as its page shows it (agents/batch.py's view); 404 when there is none
  POST  ""            make it from the request and its sub-requests (writes nothing on GitHub)
  POST  /start        start it: the sub-issues still missing; the drafts and Planners follow on the
                      scheduler's thread, so the request returns at once (A5). {go_on}: whether each
                      question builds as soon as its plan is ready (agents/batch.py's go_on)
  POST  /go-on        {on}: the same choice, while it runs
  POST  /answer       {position, text}: the person answers a question's Planner from the batch's page
  POST  /add-passed   every question that passed goes into the bank, one merge at a time
  POST  /approve      {positions} or {all: true}, with {versions}: the person approves plans
                      (decision 9), each only if it is still the version the page showed (A13)
  POST  /release      the approved plans build although the first build didn't pass
  POST  /resume       after a restart
  POST  /hand-back    {position}: the person hands a Planner back to the orchestrator
  POST  /send-suggestions {positions}: the cross-check's suggested changes, each to its Planner as the
                      person's request (issue #45); none named: every one that can go now
  POST  /stop-waiting {position}: a question waiting for the plan it follows starts without it
  POST  /abandon      {delete_drafts, close_issues}: the person abandons the batch: every Planner
                      stops; the drafts and issues go as asked, on the scheduler's thread
  POST  /talk         {conversation_id}: a sitting with the orchestrator, in the chat
  GET   /api/banks/{bank}/batches   the bank's batches, for the requests' list, and `here`: where each draft
                                    with a conversation on this computer stands, for In progress

WHETHER THE ORCHESTRATOR IS ON (orchestrator_switched_on): in the desktop app the
person's Assistants choices are saved in assistants.json and applied to each new
sitting's session, never to the server's own, so these routes read the saved
choice itself (A3); elsewhere, the session's setting.
"""

import uuid
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import batch as batches
from agents.guide_work import drafts_being_changed
from agents import modes, orchestrator
from agents.run_context import use_run
from webapp.server import foundations
from webapp.server.conversations import add_sitting, joining_conversation
from webapp.server.run_host import (CHAT_PROMPT, DECIDE, HANDED_BY_THE_GUIDE, PLANNING, REPLY, STOP, WAITING_FOR_USER,
                                    CommandRefused, conversation_state)


class RunHostPlanners(batches.PlannerHost):
    """agents/batch.py's PlannerHost over this server's run host (app.state)."""

    def __init__(self, state):
        self.state = state

    def start_planner(self, start: batches.PlannerStart) -> str:
        # Only the options a start uses are passed: the factories tests pass take (bank, path) alone.
        options = {"resume_branch": start.branch} if start.branch else {}
        if start.change:
            options["change"] = True
        inner = self.state.new_question_pipeline(start.bank_name, start.path, **options)

        def pipeline():
            # On the sitting's own thread: its run id holds for every call it makes (the cost journal).
            with use_run(start.path, run_id=start.run_id):
                return inner()

        host = self.state.host
        account, workspace = start.owner or (foundations.LOCAL_ACCOUNT_ID, foundations.LOCAL_WORKSPACE_ID)
        sitting_id = host.create(account, workspace, pipeline=pipeline)
        if start.pipeline:
            host.sitting(sitting_id).run.session.way.mode = start.pipeline
        if start.before_start is not None:
            start.before_start(sitting_id)
        sender = {"orchestrator": orchestrator.AGENT, "guide": HANDED_BY_THE_GUIDE}.get(start.sender)
        host.start(sitting_id, first_reply=start.first_message, **({"first_sender": sender} if sender else {}))
        return sitting_id

    def planner(self, sitting_id: str) -> Optional[dict]:
        host = self.state.host
        try:
            state = host.state(sitting_id)
            records = host.sitting(sitting_id).run.records()
        except KeyError:
            return None
        return {"state": state["state"], "prompt_kind": state["prompt_kind"], "conversation": state["conversation"],
                "records": records, "person_commands": state.get("person_commands", 0),
                "activity": state.get("activity") or "", "crash": state.get("crash") or ""}

    def send(self, sitting_id: str, text: str) -> str:
        try:
            return self.state.host.message_from(sitting_id, orchestrator.AGENT, text)
        except (CommandRefused, KeyError) as refused:
            raise ValueError(str(refused) or "That Planner isn't running.") from None

    def approve_plan(self, sitting_id: str, by: str = "person") -> bool:
        """Build it, sent from the batch's page (or pressed by the orchestrator): only while the Planner waits, planning."""
        host = self.state.host
        try:
            sitting = host.sitting(sitting_id)
        except KeyError:
            return False
        with sitting.lock:
            run = sitting.run
            if host.state(sitting_id)["state"] != WAITING_FOR_USER or run.prompt_kind != CHAT_PROMPT:
                return False
            if sitting.first_reply is not None or conversation_state(run.records())["phase"] != PLANNING:
                return False
            return run.build_it(by)

    def answer_alone(self, sitting_id: str, text: str) -> bool:
        return self._tell_alone(sitting_id, text, PLANNING, "It settles that itself, as you asked for the finished question.")

    def fix_found(self, sitting_id: str, text: str) -> bool:
        return self._tell_alone(sitting_id, text, "review",
                                "What the students found goes back to be fixed, as you asked for the finished question.")

    def _tell_alone(self, sitting_id: str, text: str, phase: str, line: str) -> bool:
        """The code's words to a Planner waiting in `phase`, where nobody is asked (go_on); the chat shows `line`."""
        host = self.state.host
        try:
            sitting = host.sitting(sitting_id)
        except KeyError:
            return False
        with sitting.lock:
            run = sitting.run
            if host.state(sitting_id)["state"] != WAITING_FOR_USER or run.prompt_kind != CHAT_PROMPT:
                return False
            if sitting.first_reply is not None or conversation_state(run.records())["phase"] != phase:
                return False
            return run.tell_from_the_code(text, "batch_went_on", line)

    def add_to_bank(self, sitting_id: str) -> str:
        """The review's own Add to bank, with every check it makes (run_host's _decide)."""
        host = self.state.host
        try:
            review = conversation_state(host.sitting(sitting_id).run.records())["review"]
            if review is None:
                return "Its review isn't open now."
            host.command(sitting_id, DECIDE, {"review": review["id"], "decision": "add"}, f"add-{uuid.uuid4().hex}")
        except KeyError:
            return "Its conversation isn't running any more."
        except CommandRefused as refused:
            return str(refused)
        return ""

    def stop_planner(self, sitting_id: str) -> None:
        """The person's Stop, sent for them when they abandon the batch."""
        try:
            self.state.host.command(sitting_id, STOP, {}, f"abandon-{sitting_id}")
        except KeyError:
            pass  # gone with a restart: nothing to stop

    def tell_as_person(self, sitting_id: str, text: str) -> bool:
        """The person's own message (Send on the batch's page, issue #45): only while the Planner waits for them."""
        host = self.state.host
        try:
            state = host.state(sitting_id)
        except KeyError:
            return False
        if state["state"] != WAITING_FOR_USER or state["prompt_kind"] != CHAT_PROMPT:
            return False
        try:
            host.command(sitting_id, REPLY, {"text": text}, f"suggestion-{uuid.uuid4().hex}")
        except CommandRefused:
            return False
        return True

    def tell_orchestrator(self, batch_id: str, text: str, event: str = "batch_cross_check", line: str = "") -> bool:
        """The code's words (the cross-check, an approval), as a turn in the orchestrator's chat: only while
        that chat waits for the person. The chat shows `line` (the cross-check's when none is given)."""
        session = batches.talk_session(batch_id)
        if session is None:
            return False
        host = self.state.host
        for listed in host.list(foundations.LOCAL_WORKSPACE_ID):
            sitting = host.sitting(listed["id"])
            if sitting.run.session is not session:
                continue
            with sitting.lock:
                run = sitting.run
                if host.state(sitting.id)["state"] != WAITING_FOR_USER or run.prompt_kind != CHAT_PROMPT:
                    return False
                if sitting.first_reply is not None or run.current_agent() != orchestrator.AGENT:
                    return False
                return run.tell_from_the_code(text, event, line or batches.CROSS_CHECK_LINE)
        return False


class PositionsBody(BaseModel):
    positions: list = []  # none: every question with suggested changes not sent yet


class StartBody(BaseModel):
    category: Optional[str] = None
    go_on: Optional[bool] = None  # it goes on by itself (agents/batch.py); not given: each plan waits, as set


class AnswerBody(BaseModel):
    position: int
    text: str


class ApproveBody(BaseModel):
    positions: list[int] = []
    all: bool = False
    # {position: plan_version} as the page showed each plan (agents/batch.py's view): an approval holds
    # only for that plan; one not named here, or changed since, is named back as changed (A13).
    versions: dict[int, int] = {}


class PositionBody(BaseModel):
    position: int


class AbandonBody(BaseModel):
    delete_drafts: bool = False
    close_issues: bool = False


class TalkBody(BaseModel):
    conversation_id: Optional[str] = None


class BatchPlanBody(BaseModel):
    text: str
    # The version the person was editing (agents/batch.py's save_batch_plan): refused when it moved since.
    version: Optional[int] = None


class VersionBody(BaseModel):
    version: int


class SourcesBody(BaseModel):
    materials: list[str] = []


class SwitchBody(BaseModel):
    on: bool


def orchestrator_switched_on(state) -> bool:
    """Whether the orchestrator is on, as the person chose (see the module docstring)."""
    desktop = getattr(state, "desktop_settings", None)
    if desktop is None:
        return orchestrator.is_switched_on()
    from webapp.server.settings import enabled_choices
    return bool(enabled_choices(desktop.assistants()).get(orchestrator.AGENT, True))


def batch_routes(guard: Callable) -> APIRouter:
    router = APIRouter()
    read, write = guard("bank.read", "bank"), guard("bank.write", "bank")

    def found(bank_name: str, number: int) -> batches.Batch:
        batch = batches.store().for_issue(bank_name, number)
        if batch is None:
            raise HTTPException(404, f"Issue #{number} isn't run as a batch.")
        return batch

    def shown(request: Request, batch_id: str) -> dict:
        return {**batches.view(batch_id), "orchestrator_on": orchestrator_switched_on(request.app.state)}

    def acted(request: Request, batch_id: str) -> dict:
        """After a change: one step of the scheduler now, its thread kept going, and the batch as it is."""
        batches.tick(batch_id)
        batches.runner().ensure_running()
        return shown(request, batch_id)

    def words(problem: Exception) -> HTTPException:
        if isinstance(problem, ValueError):
            return HTTPException(422, str(problem))
        return HTTPException(502, f"GitHub didn't answer or refused: {problem}")

    base = "/api/banks/{bank_name}/requests/{number}/batch"

    @router.get("/api/banks/{bank_name}/batches")
    def bank_batches(bank_name: str, allowed=Depends(read)):
        listed = [b for b in batches.store().batches() if b.bank_name == bank_name]
        # `branches`: its questions' drafts, so To do can say a draft is the batch's (and leave its
        # Planner to the batch) instead of offering to start a second one on it (the walk round of 2026-10-30).
        return {"batches": [{"id": b.id, "issue": b.issue, "title": b.title, "state": b.state, "paused": b.paused,
                             "questions": len(b.questions), "branches": [q.branch for q in b.questions if q.branch],
                             # Its questions' conversations: a question's page knows its batch before its draft is made.
                             "sittings": [q.sitting for q in b.questions if q.sitting]}
                            for b in listed],
                # The drafts with a conversation going on here, in a batch or on its own, for In progress.
                "here": batches.at_work_here(bank_name), "changing": drafts_being_changed(bank_name)}

    @router.get(base)
    def batch_view(bank_name: str, number: int, request: Request, allowed=Depends(read)):
        return shown(request, found(bank_name, number).id)

    @router.post(base, status_code=201)
    def make_batch(bank_name: str, number: int, request: Request, mode: str = "", allowed=Depends(write)):
        """Run this request as a batch: read from GitHub, nothing written there. `mode`: agents/modes.py."""
        try:
            batch = batches.create(bank_name, number, pipeline=mode if modes.known(mode) and mode != modes.LIGHTNING else "")
        except (ValueError, RuntimeError) as problem:
            raise words(problem) from problem
        return shown(request, batch.id)

    @router.post(base + "/start")
    def start_batch(bank_name: str, number: int, body: StartBody, request: Request, allowed=Depends(write)):
        """
        Start it: the person pressed Start. The sub-issues still missing are made
        now; the drafts (each a branch and a pull request on GitHub, seconds
        apiece) and the Planners are the scheduler thread's, woken here: this
        request never waits for them (A5).
        """
        batch = found(bank_name, number)
        try:
            batches.start(batch.id, category=body.category, go_on=body.go_on)
        except (ValueError, RuntimeError) as problem:
            raise words(problem) from problem
        batches.runner().ensure_running()
        return shown(request, batch.id)

    @router.post(base + "/approve")
    def approve_plans(bank_name: str, number: int, body: ApproveBody, request: Request, allowed=Depends(write)):
        """
        Approve plans: the ticked ones, or every plan ready, each only as the
        version the page showed (`versions`; A13). Plans only: adding to the
        bank stays in each conversation.
        """
        batch = found(bank_name, number)
        if not body.all and not body.positions:
            raise HTTPException(422, "Tick the plans to approve, or approve all of them.")
        done = batches.approve(batch.id, None if body.all else body.positions, versions=body.versions)
        return {**acted(request, batch.id), "approved": done["approved"], "not_ready": done["not_ready"],
                "changed": done["changed"]}

    @router.post(base + "/go-on")
    def go_on(bank_name: str, number: int, body: SwitchBody, request: Request, allowed=Depends(write)):
        """Each plan builds as soon as it is ready, or waits for the person again."""
        batch = found(bank_name, number)
        batches.set_go_on(batch.id, body.on)
        return acted(request, batch.id)

    @router.post(base + "/answer")
    def answer(bank_name: str, number: int, body: AnswerBody, request: Request, allowed=Depends(write)):
        """The person's answer to what a question's Planner asked, from the batch's page."""
        batch = found(bank_name, number)
        try:
            batches.answer(batch.id, body.position, body.text)
        except ValueError as problem:
            raise words(problem) from problem
        return acted(request, batch.id)

    @router.post(base + "/add-passed")
    def add_passed(bank_name: str, number: int, request: Request, allowed=Depends(write)):
        """Add all that passed: every question with nothing left to decide, one after the other."""
        batch = found(bank_name, number)
        try:
            batches.add_passed(batch.id)
        except (ValueError, RuntimeError) as problem:
            raise words(problem) from problem
        return acted(request, batch.id)

    @router.post(base + "/release")
    def release(bank_name: str, number: int, request: Request, allowed=Depends(write)):
        batch = found(bank_name, number)
        batches.release(batch.id)
        return acted(request, batch.id)

    @router.post(base + "/resume")
    def resume(bank_name: str, number: int, request: Request, allowed=Depends(write)):
        batch = found(bank_name, number)
        batches.resume(batch.id)
        return acted(request, batch.id)

    @router.post(base + "/add-again")
    def add_again(bank_name: str, number: int, body: PositionBody, request: Request, allowed=Depends(write)):
        """A question whose Add to bank crashed before the merge: its draft merged now (agents/batch.py's add_again)."""
        batch = found(bank_name, number)
        try:
            batches.add_again(batch.id, body.position)
        except (ValueError, RuntimeError) as problem:
            raise words(problem) from problem
        return shown(request, batch.id)

    @router.post(base + "/hand-back")
    def hand_back(bank_name: str, number: int, body: PositionBody, request: Request, allowed=Depends(write)):
        batch = found(bank_name, number)
        try:
            batches.hand_back(batch.id, body.position)
        except ValueError as problem:
            raise words(problem) from problem
        return shown(request, batch.id)

    @router.post(base + "/send-suggestions")
    def send_suggestions(bank_name: str, number: int, body: PositionsBody, request: Request, allowed=Depends(write)):
        """
        The person sends the cross-check's suggested changes to each question's Planner
        (issue #45): one, or every one that can go now. Each goes as their own request,
        and its Planner builds again. Refused in words when none could go.
        """
        batch = found(bank_name, number)
        positions = body.positions or [p for p, q in enumerate(batch.questions, start=1)
                                       if q.suggested and not q.suggestion_sent_at]
        problems, sent = [], 0
        for position in positions:
            try:
                batches.send_suggestion(batch.id, position)
                sent += 1
            except ValueError as problem:
                problems.append(str(problem))
        if not sent:
            raise HTTPException(422, " ".join(problems) or "Nothing to send.")
        return shown(request, batch.id)

    @router.post(base + "/stop-waiting")
    def stop_waiting(bank_name: str, number: int, body: PositionBody, request: Request, allowed=Depends(write)):
        batch = found(bank_name, number)
        try:
            batches.stop_waiting(batch.id, body.position)
        except ValueError as problem:
            raise words(problem) from problem
        return acted(request, batch.id)

    @router.post(base + "/abandon")
    def abandon(bank_name: str, number: int, body: AbandonBody, request: Request, allowed=Depends(write)):
        batch = found(bank_name, number)
        try:
            batches.abandon(batch.id, delete_drafts=body.delete_drafts, close_issues=body.close_issues)
        except ValueError as problem:
            raise words(problem) from problem
        return shown(request, batch.id)

    @router.post(base + "/plan")
    def save_plan(bank_name: str, number: int, body: BatchPlanBody, request: Request, allowed=Depends(write)):
        """The person's own edit of the batch plan, onto the version they opened (it goes into the request too)."""
        batch = found(bank_name, number)
        try:
            batches.save_batch_plan(batch.id, body.text, by="person", seen_version=body.version)
        except (ValueError, RuntimeError) as problem:
            raise words(problem) from problem
        return shown(request, batch.id)

    @router.post(base + "/plan/approve")
    def approve_plan(bank_name: str, number: int, body: VersionBody, request: Request, allowed=Depends(write)):
        """The person approves the batch plan as the version the page showed (A13)."""
        batch = found(bank_name, number)
        try:
            batches.approve_batch_plan(batch.id, body.version)
        except ValueError as problem:
            raise words(problem) from problem
        return shown(request, batch.id)

    @router.post(base + "/sources")
    def set_sources(bank_name: str, number: int, body: SourcesBody, request: Request, allowed=Depends(write)):
        """The documents the batch works from: materials by name."""
        batch = found(bank_name, number)
        try:
            batches.set_sources(batch.id, body.materials)
        except ValueError as problem:
            raise words(problem) from problem
        return shown(request, batch.id)

    @router.post(base + "/coordination")
    def coordination(bank_name: str, number: int, body: SwitchBody, request: Request, allowed=Depends(write)):
        """The Coordinator's check of the plans, and the changes it sends by itself: on or off for this batch."""
        batch = found(bank_name, number)
        batches.set_auto_coordinate(batch.id, body.on)
        return acted(request, batch.id)

    @router.post(base + "/talk", status_code=201)
    def talk(bank_name: str, number: int, body: TalkBody, request: Request, allowed=Depends(write)):
        """A conversation with the orchestrator about this batch, in the chat panel's conversation."""
        batch = found(bank_name, number)
        if not orchestrator_switched_on(request.app.state):
            raise HTTPException(409, "The orchestrator is switched off in Settings > Assistants. "
                                     "The batch still runs from this page.")
        host = request.app.state.host
        with joining_conversation(request, allowed.account, body.conversation_id) as conversation:
            pipeline = request.app.state.orchestrator_pipeline(batch.id)
            sitting_id = host.create(allowed.account.id, allowed.workspace.id, pipeline=pipeline)
            if batch.pipeline:
                host.sitting(sitting_id).run.session.way.mode = batch.pipeline
            if conversation is not None:
                add_sitting(request.app.state, conversation, sitting_id, first_message=f"Batch #{number}: {batch.title}")
            host.start(sitting_id)
        return host.state(sitting_id)

    return router


def notice_batches_after_a_restart() -> None:
    """
    At start-up: a batch that was running lost its Planners' conversations with
    the old process, so it is paused until the person resumes it. Never a tick
    here: one would start Planners (drafts, billed calls) with nobody there.
    """
    store = batches.store()
    for batch in store.all():
        if batch.state == batches.RUNNING and any(not q.outcome for q in batch.questions):
            try:
                store.update(batch.id, batches.single_ended_by_restart if batch.single
                             else lambda b: setattr(b, "paused", "restart"))
            except (KeyError, OSError):
                continue  # its page says what is wrong when it is opened
