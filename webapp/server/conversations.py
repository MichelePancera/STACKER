"""
Conversations: what the person sees as one chat in the web app's chat
panel (issue #6 part A, 2026-10-13; the design in PROJECT_LOG.md, "Issue
#6 and the plan editor").

A CONVERSATION IS A LIST OF SITTINGS (webapp/server/run_host.py's jobs), in
order, of which at most the last one is live. A message typed when none is
live (none yet, the last one ended, or the server restarted) starts a new
sitting in the same conversation: the host's default pipeline, the
Concierge. Write it with the AI author (/api/new-question) and Start working
on this on a request (/plan in requests_routes.py) add their sitting to the
conversation when the page names one.

WHY ON DISK, AND WHERE: a sitting dies with the process, but the person's
chat must not. Every sitting's events are written to the app's own data
folder as they arrive, one file per sitting, so after a restart the
transcript is still there: readable, never live ("restored"). The folder is
per workspace, never a bank (Michele's decision 2, 2026-10-13): a
conversation crosses banks and holds private messages and photos, while
banks are shared with colleagues and Moodle.

    <conversations_dir>/<workspace_id>/<conversation_id>/conversation.json
    <conversations_dir>/<workspace_id>/<conversation_id>/<sitting_id>.jsonl

Each line of a sitting's file is exactly what the events route sends the
browser for that event (agents/display_projection.py's project_event), so
the page draws history and the live stream with the same code.

WHAT IS ON SCREEN: the page tells the server what it shows (PUT .../screen:
free, nothing is sent to an agent). The server adds one note in front of
the person's next message, only when it changed since the agent last
heard (agents/app_service.py's screen_note; its "Sees:" line for the
person is screen_seen).
"""

import contextlib
import datetime
import json
import os
import re
import threading
import uuid
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from agents import modes
from agents.ai_account import empty_accounts
from agents.app_service import earlier_messages_note, screen_note, screen_seen
from agents.display_projection import project_event
from agents.event_stream import ERROR, FINISHED
from agents.interface_decision import DECISION_MARKER
from agents.navigation_request import NAVIGATION_MARKER
from agents.ui_bridge import CHAT_PROMPT
from agents.whole_files import replace_whole
from webapp.server import foundations
from webapp.server.foundations import Thing
from webapp.server.run_host import ENDED_STATES, REPLY, STOP, STOPPING, WAITING_FOR_USER, CommandRefused, _why_not

# Michele's decision 3 (2026-10-13), ON TRIAL: a new sitting in a conversation
# that already has messages starts with the conversation's last messages (the
# agent remembers nothing of earlier sittings). False undoes it in one line.
EARLIER_MESSAGES_ON = True

# A conversation's title: its first message, cut to this many characters.
TITLE_CHARS = 60
# The pages a Screen can name (the contract's list); anything else is refused.
SCREEN_PAGES = ("home", "overview", "bank", "question", "editor", "plan", "ai", "new", "requests", "request", "drafts",
                "materials", "document", "set", "rules", "agents", "pipeline", "settings", "quizzes", "quiz", "batch", "analysis", "other")
NO_KEY = "No AI key is set up. Add one in Settings → AI keys."

# Ids that may become a folder name: ours are 12 hex characters; this only keeps "..\" and the like out.
_SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _now() -> str:
    # Microseconds: two made one after the other still sort newest first (a Mac makes two in a millisecond, 2026-12-31).
    return datetime.datetime.now().isoformat(timespec="microseconds")


# --- The store: conversations on disk ---------------------------------------------------


class ConversationStore:
    """
    The conversations of every workspace, in `root` (see the module
    docstring for the layout). Nothing is written until a conversation is
    made, so pointing a server at a folder costs nothing. One lock for the
    conversation files: they are small, and read-change-write must not
    interleave between two requests.
    """

    def __init__(self, root: str):
        self.root = root
        self._lock = threading.RLock()
        # One lock per conversation, held while a message is delivered: two
        # messages sent at once must not both start a new sitting.
        self._delivery_locks: dict = {}
        # (conversation id, client_id) -> the sitting the message went to: a retried POST gets the same, applied once.
        self.applied: dict = {}

    # --- folders ---

    def _folder(self, workspace_id: str, conversation_id: str) -> str:
        if not (_SAFE_ID.fullmatch(workspace_id or "") and _SAFE_ID.fullmatch(conversation_id or "")):
            raise KeyError(conversation_id)
        return os.path.join(self.root, workspace_id, conversation_id)

    def _file(self, workspace_id: str, conversation_id: str) -> str:
        return os.path.join(self._folder(workspace_id, conversation_id), "conversation.json")

    def delivery_lock(self, conversation_id: str) -> threading.Lock:
        with self._lock:
            return self._delivery_locks.setdefault(conversation_id, threading.Lock())

    # --- conversation.json ---

    def create(self, workspace_id: str, account_id: str) -> dict:
        """A new, empty conversation (no sitting, no title): free, nothing runs."""
        now = _now()
        conversation = {"id": uuid.uuid4().hex[:12], "workspace_id": workspace_id, "created_by": account_id,
                        "created_at": now, "updated_at": now, "title": "", "sittings": [],
                        "screen": None, "told": None}
        os.makedirs(self._folder(workspace_id, conversation["id"]), exist_ok=True)
        self.save(conversation)
        return conversation

    def save(self, conversation: dict) -> None:
        """Write conversation.json whole, through a temporary file, so a crash mid-write leaves the old one."""
        path = self._file(conversation["workspace_id"], conversation["id"])
        with self._lock:
            temporary = path + ".tmp"
            with open(temporary, "w", encoding="utf-8") as handle:
                json.dump(conversation, handle, ensure_ascii=False, indent=1)
            replace_whole(temporary, path)

    def read(self, workspace_id: str, conversation_id: str) -> Optional[dict]:
        """The conversation, None when there is none (or its file can't be read)."""
        try:
            path = self._file(workspace_id, conversation_id)
        except KeyError:
            return None
        with self._lock:
            try:
                with open(path, encoding="utf-8") as handle:
                    return json.load(handle)
            except (OSError, ValueError):
                return None

    def find(self, conversation_id: str) -> Optional[dict]:
        """The conversation with this id in any workspace (the permission check then asks whose it is)."""
        if not _SAFE_ID.fullmatch(conversation_id or "") or not os.path.isdir(self.root):
            return None
        for workspace_id in sorted(os.listdir(self.root)):
            if _SAFE_ID.fullmatch(workspace_id):
                found = self.read(workspace_id, conversation_id)
                if found is not None:
                    return found
        return None

    def list(self, workspace_id: str) -> list:
        """The workspace's conversations, newest first (by when they last changed)."""
        folder = os.path.join(self.root, workspace_id)
        if not _SAFE_ID.fullmatch(workspace_id or "") or not os.path.isdir(folder):
            return []
        found = [self.read(workspace_id, name) for name in os.listdir(folder)]
        return sorted((c for c in found if c is not None), key=lambda c: c.get("updated_at") or "", reverse=True)

    def update(self, workspace_id: str, conversation_id: str, change: Callable) -> dict:
        """Read, `change(conversation)` in place, write; under the lock. KeyError when there is no such conversation."""
        with self._lock:
            conversation = self.read(workspace_id, conversation_id)
            if conversation is None:
                raise KeyError(conversation_id)
            change(conversation)
            self.save(conversation)
            return conversation

    # --- a sitting's events ---

    def _events_file(self, workspace_id: str, conversation_id: str, sitting_id: str) -> str:
        if not _SAFE_ID.fullmatch(sitting_id or ""):
            raise KeyError(sitting_id)
        return os.path.join(self._folder(workspace_id, conversation_id), f"{sitting_id}.jsonl")

    def append_events(self, workspace_id: str, conversation_id: str, sitting_id: str, items: list) -> None:
        """Add events at the end of the sitting's file, one JSON line each, flushed at once."""
        path = self._events_file(workspace_id, conversation_id, sitting_id)
        with open(path, "a", encoding="utf-8") as handle:
            for item in items:
                handle.write(json.dumps(item, ensure_ascii=False) + "\n")
            handle.flush()

    def read_events(self, workspace_id: str, conversation_id: str, sitting_id: str) -> list:
        """
        The sitting's events from its file, oldest first. A line that isn't
        whole JSON is skipped: the server stopped in the middle of writing
        it (a torn last line), and the rest of the transcript still counts.
        """
        try:
            path = self._events_file(workspace_id, conversation_id, sitting_id)
            with open(path, encoding="utf-8") as handle:
                lines = handle.read().splitlines()
        except (KeyError, OSError):
            return []
        events = []
        for line in lines:
            try:
                item = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                events.append(item)
        return events


# --- Sittings in a conversation ------------------------------------------------------------


def _is_live(host, sitting_id: str) -> bool:
    """Whether the sitting runs in this process and isn't over. One from before a restart isn't in the host: not live."""
    try:
        return host.state(sitting_id)["state"] not in ENDED_STATES
    except KeyError:
        return False


def current_sitting(host, conversation: dict) -> Optional[str]:
    """The conversation's last sitting when it is live in this process; None otherwise."""
    sittings = conversation.get("sittings") or []
    return sittings[-1] if sittings and _is_live(host, sittings[-1]) else None


def _project(host, sitting_id: str, event) -> Optional[dict]:
    """One event as the events route sends it (app.py's _event_stream does the same)."""
    return project_event(event, host.crash_text(sitting_id) if event.kind == ERROR else "")


def _items_of(state, conversation: dict, sitting_id: str) -> list:
    """
    A sitting's events as the browser gets them: from the host while it
    still holds the sitting (its file may be a moment behind, just after
    the sitting ended), from the file otherwise (after a restart).
    """
    host = state.host
    try:
        events = host.events_after(sitting_id, 0)
    except KeyError:
        return state.conversations.read_events(conversation["workspace_id"], conversation["id"], sitting_id)
    return [item for item in (_project(host, sitting_id, event) for event in events) if item is not None]


def _record_sitting(store: ConversationStore, host, workspace_id: str, conversation_id: str, sitting_id: str) -> None:
    """
    Write the sitting's events to its file as they come, until it is over
    and everything is written. Runs on a daemon thread of its own, one per
    live sitting (start_recording).
    """
    after = 0
    while True:
        try:
            events = host.events_after(sitting_id, after)
        except KeyError:
            return
        items, finished = [], False
        for event in events:
            after = event.seq
            item = _project(host, sitting_id, event)
            if item is not None:
                items.append(item)
            finished = finished or event.kind == FINISHED
        if items:
            try:
                store.append_events(workspace_id, conversation_id, sitting_id, items)
            except (KeyError, OSError):
                return  # the folder is gone (a test's temporary folder): nothing left to write to
        if finished:
            return
        # Woken by a new event, or by the thinking in flight changing (which isn't written), or the timeout.
        host.wait_for_news(sitting_id, after, host.live_thinking(sitting_id)[0], 5.0)


def start_recording(state, conversation: dict, sitting_id: str) -> None:
    threading.Thread(target=_record_sitting, daemon=True, name=f"record-{sitting_id}",
                     args=(state.conversations, state.host, conversation["workspace_id"], conversation["id"],
                           sitting_id)).start()


def _title_from(text: str) -> str:
    # Cut at the last whole word, with an ellipsis, so a long first message never ends
    # mid-word in Past conversations ("...two whole-number r").
    words = " ".join((text or "").split())
    if len(words) <= TITLE_CHARS:
        return words
    cut = words[:TITLE_CHARS - 1]
    return (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(" ,;:.") + "…"


def check_room_for_new_sitting(request: Request, account, conversation_id: str) -> dict:
    """
    Whether a new sitting may join the conversation, changing nothing: 404
    when there is none, 403 when it isn't the person's (the same check
    require() asks), 409 while its live sitting is working (or stopping), so
    no build is cut off by surprise. Answers the conversation.

    Asked on its own BEFORE anything is written elsewhere: a request's
    Start working on this makes its draft on GitHub first (/start), then
    the sitting (/plan); refused only at /plan, the draft was made but the
    page said it wasn't, and pressing again made a second one (review of
    2026-10-13).
    """
    state = request.app.state
    conversation = state.conversations.find(conversation_id)
    if conversation is None:
        raise HTTPException(404, "There is no such conversation.")
    thing = Thing("conversation", conversation["id"], conversation["workspace_id"])
    if not foundations.may(state.directory, account, "sitting.run", thing):
        raise HTTPException(403, "You don't have access to this.")
    current = current_sitting(state.host, conversation)
    if current is not None and state.host.state(current)["state"] != WAITING_FOR_USER:
        raise CommandRefused("The assistant is still working in this conversation. "
                             "Wait until it asks you something, or press Stop first.")
    return conversation


@contextlib.contextmanager
def joining_conversation(request: Request, account, conversation_id: Optional[str]):
    """
    The conversation a New question (or a request's Start working on this)
    adds its sitting to, made ready for it (None when the page names none):
    checked as above, then room made, since at most the last sitting may be
    live. A live sitting that is only waiting for the person is stopped
    (they moved on; nothing is lost: what it did is in the transcript and
    the bank).

    Held under the conversation's delivery lock until the caller has added
    its sitting (the `with` block), the same lock a chat message takes: a
    message and a New question arriving together could otherwise both find
    no live sitting and both start one, leaving the first one live but no
    longer last, so never shown and never stoppable from the chat (review
    of 2026-10-13).
    """
    if not conversation_id:
        yield None
        return
    state = request.app.state
    with state.conversations.delivery_lock(conversation_id):
        conversation = check_room_for_new_sitting(request, account, conversation_id)
        current = current_sitting(state.host, conversation)
        if current is not None:
            state.host.command(current, STOP, {}, f"replaced-{uuid.uuid4().hex}")
            # Remembered, so the chat says "Ended when you started a new question", not "Stopped
            # by you": the person never pressed Stop (the UI restructure's walk, 2026-10-30).
            conversation = state.conversations.update(
                conversation["workspace_id"], conversation["id"],
                lambda c: c.__setitem__("replaced", list(c.get("replaced") or []) + [current]))
        yield conversation


def add_sitting(state, conversation: dict, sitting_id: str, first_message: str = "", told=None) -> dict:
    """
    Put the sitting at the end of the conversation and start writing its
    events to disk. `first_message` gives an untitled conversation its
    title. `told`: the screen the new sitting's agent will hear about with
    its first message (None: nothing yet, so its next message gets the
    screen note: its agent never heard the earlier sittings' notes).
    """

    def change(c: dict) -> None:
        c["sittings"] = list(c.get("sittings") or []) + [sitting_id]
        c["told"] = told
        c["updated_at"] = _now()
        if not c.get("title"):
            c["title"] = _title_from(first_message)

    updated = state.conversations.update(conversation["workspace_id"], conversation["id"], change)
    start_recording(state, updated, sitting_id)
    return updated


def _now_at_work(host, conversation: dict) -> Optional[dict]:
    """
    What a live conversation's sitting is doing, for the top bar's list of
    everything at work (issue #38: several questions with the AI at once, each
    in its own conversation, each reachable and stoppable). None when none is live.
    """
    current = current_sitting(host, conversation)
    if current is None:
        return None
    state = host.state(current)
    question = (state.get("conversation") or {}).get("question") or {}
    return {"sitting": current, "state": state["state"], "talking_to": state.get("talking_to") or "",
            "phase": (state.get("conversation") or {}).get("phase") or "",
            "bank_name": question.get("bank_name") or "", "question": question.get("relative_path") or ""}


# What the Planner reads when the Guide hands it a question (the one road, issue #46); the chat
# shows HANDED_OVER_LINE instead (webapp/server/run_host.py).
GUIDE_HAND_OVER = "[From the app] The Guide handed this question to you, on its draft; the person is waiting for you."
GUIDE_HAND_OVER_NEW = "[From the app] The Guide handed you a new question; the person asked: {request}"


def _picked(host, sitting_id: str, mode: str, state: dict) -> str:
    """
    The way of working picked with a message to a live sitting: the Guide's sitting takes it, and the note tells the
    Guide when it changed. A Planner's or the Coordinator's conversation keeps the way it was started with.
    """
    if not mode or state.get("talking_to") not in ("concierge", None, ""):
        return ""
    way = host.sitting(sitting_id).run.session.way
    if way.mode == mode:
        return ""
    was, way.mode = way.mode, mode
    return modes.note(mode) or (modes.BACK_TO_LIGHTNING if modes.note(was) else "")


def guide_starter(state, conversation_id: str, owner: tuple) -> Callable:
    """
    Where a Guide sitting of this conversation starts the questions it hands
    over (agents/work.py's set_question_starter): a Planner sitting of its own,
    added to the same conversation before its first message, so the chat
    carries on with the Planner; the Guide's sitting then ends. Answers the
    Planner's sitting id; AlreadyWorking when the question is someone's.
    """
    from agents import work
    from agents.planning_session import USER_LANGUAGE_NOTE

    def start(decision) -> str:
        conversation = state.conversations.find(conversation_id)
        path = decision.relative_path or decision.save_path or ""
        language = getattr(decision, "user_language", "") or ""
        request = getattr(decision, "request", "") or ""
        # A new question (start_new_question: no issue, no draft yet) carries the person's request.
        message = (GUIDE_HAND_OVER_NEW.format(request=request) if not decision.resume_branch and request
                   else GUIDE_HAND_OVER) + (USER_LANGUAGE_NOTE.format(language=language) if language else "")
        started = work.start_question(work.Start(
            decision.bank_name, path, message, branch=decision.resume_branch or "", sender="guide", owner=owner,
            mode="EDIT" if decision.resume_branch else "NEW", title=request[:80], pipeline=modes.picked_pipeline(),
            before_start=(lambda sitting_id: add_sitting(state, conversation, sitting_id)) if conversation else None),
            host=state.planners)
        return started.sitting

    return start


def joined_by(request: Request, conversation: Optional[dict], first_message: str = "") -> Optional[Callable]:
    """
    For agents/work.py's Start: the sitting goes into `conversation` (from
    joining_conversation) before its first message, so nothing it says is
    missed; None when the page named no conversation.
    """
    if conversation is None:
        return None
    return lambda sitting_id: add_sitting(request.app.state, conversation, sitting_id, first_message=first_message)


def conversation_view(state, conversation: dict) -> dict:
    """A conversation as the page gets it (the contract's Conversation)."""
    host = state.host
    ids = list(conversation.get("sittings") or [])
    current = current_sitting(host, conversation)
    replaced = set(conversation.get("replaced") or [])
    return {
        "id": conversation["id"], "title": conversation.get("title") or "",
        "created_at": conversation.get("created_at"), "updated_at": conversation.get("updated_at"),
        # Only the last can be live: every earlier one ended, or was stopped when the next began
        # ("replaced": stopped by the app when a new question started here, not by the person).
        "sittings": [{"id": sid, "live": sid == current, **({"replaced": True} if sid in replaced else {})}
                     for sid in ids],
        "current_sitting": current,
        "sees": screen_seen(conversation.get("screen")),
        "ai_ready": bool(state.has_ai_key()),
    }


# --- The routes ------------------------------------------------------------------------------


class ScreenBody(BaseModel):
    """What the page shows (the contract's Screen): the page, and what it knows about where it is."""

    page: str
    bank_name: Optional[str] = None
    relative_path: Optional[str] = None
    title: Optional[str] = None
    version: Optional[str] = None
    unsaved: Optional[bool] = None
    request_number: Optional[int] = None
    # The bar's place and the page's own name (the UI restructure, 2026-10-30: shell/pages.json),
    # so the "Sees:" line and the agent's note use the bar's words (agents/app_service.py).
    place: Optional[str] = None
    label: Optional[str] = None
    run: Optional[str] = None   # a set's page: which one (agents/question_set.py described)


def conversations_routes(guard: Callable, with_riders: Callable, message_body) -> APIRouter:
    """
    `with_riders(request, thing, text, images, materials)`: app.py's, the
    message an agent gets (images as text, materials as pointers), the same
    as a reply command's. `message_body`: the messages route's body model
    (app.py's MessageBody, which shares the reply's ImageText).
    """
    router = APIRouter()

    def mine(request: Request, allowed, conversation_id: str) -> dict:
        conversation = request.app.state.conversations.read(allowed.workspace.id, conversation_id)
        if conversation is None:  # the guard found it; gone since: as good as never there
            raise HTTPException(404, "There is no such conversation.")
        return conversation

    @router.get("/api/ai-account")
    def ai_account_now(allowed=Depends(guard("sitting.list", "workspace"))):
        """The AI accounts known to have no credit left, by name (agents/ai_account.py), for the boxes where one asks."""
        return {"empty": empty_accounts()}

    @router.get("/api/conversations")
    def list_conversations(request: Request, allowed=Depends(guard("sitting.list", "workspace"))):
        """
        The workspace's conversations, newest first; `live` when one has a
        sitting running in this process. `ai_ready` as on one conversation, so
        a tab with no conversation yet knows whether to offer the message box.
        `sittings`: each one's sitting ids, so the page of a question being
        written with the AI, opened in a fresh tab, finds the conversation it
        belongs to, and its chat column follows it (the UI restructure,
        2026-10-30).
        """
        state = request.app.state
        return {"ai_ready": bool(state.has_ai_key()), "conversations": [
            {"id": c["id"], "title": c.get("title") or "", "created_at": c.get("created_at"),
             "updated_at": c.get("updated_at"), "live": current_sitting(state.host, c) is not None,
             "sittings": list(c.get("sittings") or []), "now": _now_at_work(state.host, c)}
            for c in state.conversations.list(allowed.workspace.id)]}

    @router.post("/api/conversations", status_code=201)
    def create_conversation(request: Request, allowed=Depends(guard("sitting.create", "workspace"))):
        """A new, empty conversation. Free: nothing runs until the first message."""
        state = request.app.state
        return conversation_view(state, state.conversations.create(allowed.workspace.id, allowed.account.id))

    @router.get("/api/conversations/{conversation_id}")
    def one_conversation(conversation_id: str, request: Request,
                         allowed=Depends(guard("sitting.read", "conversation"))):
        return conversation_view(request.app.state, mine(request, allowed, conversation_id))

    @router.get("/api/conversations/{conversation_id}/history")
    def history(conversation_id: str, request: Request, allowed=Depends(guard("sitting.read", "conversation"))):
        """
        Every event of the conversation's sittings except the live one,
        oldest first, each saying which sitting it is from (its seq counts
        within its sitting). The live one comes from its own events stream.
        """
        state = request.app.state
        conversation = mine(request, allowed, conversation_id)
        current = current_sitting(state.host, conversation)
        events = []
        for sitting_id in conversation.get("sittings") or []:
            if sitting_id != current:
                events.extend({**item, "sitting": sitting_id} for item in _items_of(state, conversation, sitting_id))
        return {"events": events}

    @router.put("/api/conversations/{conversation_id}/screen")
    def screen(conversation_id: str, body: ScreenBody, request: Request,
               allowed=Depends(guard("sitting.read", "conversation"))):
        """What the page shows now. Free: kept for the next message, nothing is sent to an agent. Answers the "Sees:" line."""
        if body.page not in SCREEN_PAGES:
            raise HTTPException(422, f"Unknown page {body.page!r}: it must be one of {', '.join(SCREEN_PAGES)}.")
        shown = body.model_dump(exclude_none=True)
        mine(request, allowed, conversation_id)

        def change(c: dict) -> None:
            c["screen"] = shown  # not updated_at: looking around doesn't make a conversation newer

        request.app.state.conversations.update(allowed.workspace.id, conversation_id, change)
        return {"sees": screen_seen(shown)}

    @router.post("/api/conversations/{conversation_id}/messages")
    def message(conversation_id: str, body: message_body, request: Request,
                allowed=Depends(guard("sitting.run", "conversation"))):
        """
        The person's message: to the live sitting when it waits for one (with
        the screen note, when the screen changed), or a new sitting when none
        is live (see deliver). 409 in words when the live one isn't waiting
        for a message, or when no AI key is set up. A client_id already
        delivered gets the same answer, and nothing is sent again.

        Unlike a command, a REFUSED message is not remembered: nothing was
        applied, and the panel lets the person type while the agent works
        and sends once it waits ("Send waits"), possibly with the same
        client_id; a remembered refusal would refuse it for ever.
        """
        state = request.app.state
        if not body.client_id:
            raise HTTPException(422, "A message needs a client_id.")
        key = (conversation_id, body.client_id)
        with state.conversations.delivery_lock(conversation_id):
            sitting_id = state.conversations.applied.get(key)
            if sitting_id is None:
                sitting_id = _deliver(request, allowed, mine(request, allowed, conversation_id), body)
                state.conversations.applied[key] = sitting_id
        conversation = mine(request, allowed, conversation_id)
        return {"conversation": conversation_view(state, conversation), "state": state.host.state(sitting_id)}

    def _deliver(request: Request, allowed, conversation: dict, body) -> str:
        """Send the message where it goes; the sitting it went to."""
        state = request.app.state
        host = state.host
        if not state.has_ai_key():
            raise CommandRefused(NO_KEY)
        text = body.text.strip()
        if not text and not body.images and not body.materials:
            raise HTTPException(422, "Write a message first.")
        if text.startswith((NAVIGATION_MARKER, DECISION_MARKER)):
            # Refused here, before a new sitting: its first message would otherwise be dropped silently.
            raise HTTPException(422, "A message can't start with the interface's own markers ([[interface-…]]).")
        mode = getattr(body, "mode", "")
        if not modes.known(mode):
            raise HTTPException(422, f"There's no way of working called {mode!r}.")
        current = current_sitting(host, conversation)
        workspace_id = conversation["workspace_id"]
        thing = Thing("sitting", current, workspace_id) if current else Thing("conversation", conversation["id"], workspace_id)
        message_text = with_riders(request, thing, body.text, body.images, body.materials)
        if not message_text.strip():
            raise HTTPException(422, "Write a message first.")
        screen = conversation.get("screen")
        note = screen_note(screen)

        if current is not None:
            sitting = host.state(current)
            if sitting["state"] == STOPPING:
                raise CommandRefused("The assistant is stopping. Send your message again in a moment.")
            if sitting["state"] != WAITING_FOR_USER or sitting["prompt_kind"] != CHAT_PROMPT:
                raise CommandRefused(_why_not(REPLY, sitting["state"], sitting["prompt_kind"]))
            # The screen note only when it says something new since the agent last heard.
            # What was said then, not what it would be now: a set's questions get written meanwhile, its page being the same.
            told = conversation.get("told") or {}
            told_note = told.get("note") or screen_note(told)
            fresh = note if note and note != told_note else ""
            said = _picked(host, current, mode, sitting)
            # A command id of its own each time: the conversation's own record above is what
            # makes a retry apply once, and the sitting must not remember a refusal under the page's id.
            host.command(current, REPLY, {"text": message_text, "note": "\n\n".join(filter(None, [fresh, said]))}, f"message-{uuid.uuid4().hex}")

            def change(c: dict) -> None:
                if fresh:
                    c["told"] = {**screen, "note": note}
                c["updated_at"] = _now()
                c["title"] = c.get("title") or _title_from(body.text)

            state.conversations.update(workspace_id, conversation["id"], change)
            return current

        # No live sitting: a new one, the Concierge, in the same conversation. Its agent
        # remembers nothing, so it hears the screen whatever was told before, and (on
        # trial) the conversation's last messages.
        parts, lines = [], []
        if EARLIER_MESSAGES_ON:
            earlier = earlier_messages_note(
                [(item.get("agent"), item.get("text")) for sitting_id in conversation.get("sittings") or []
                 for item in _items_of(state, conversation, sitting_id) if item.get("event") == "message"])
            if earlier:
                parts.append(earlier)
                lines.append(("interface", "earlier_messages",
                              "The assistant was given this conversation's earlier messages: it doesn't remember them.",
                              {"told": earlier}))
        if note:
            parts.append(note)
            lines.append(("interface", "selection_note", note))
        if modes.note(mode):
            parts.append(modes.note(mode))
            lines.append(("interface", "selection_note", modes.note(mode)))
        sitting_id = host.create(allowed.account.id, allowed.workspace.id)
        host.sitting(sitting_id).run.session.way.mode = mode
        # The questions it hands over start through the one road, in this conversation (issue #46).
        from agents.work import set_question_starter
        set_question_starter(host.sitting(sitting_id).run.session,
                             guide_starter(state, conversation["id"], (allowed.account.id, allowed.workspace.id)))
        add_sitting(state, conversation, sitting_id, first_message=body.text, told={**screen, "note": note} if note else None)
        host.start(sitting_id, first_reply=message_text, note="\n\n".join(parts), note_lines=lines)
        return sitting_id

    return router
