"""
The web app's API: FastAPI over agents/app_service.py and
agents/event_stream.py (docs/webapp_plan.md section 0, phase 0 part 2,
built 2026-10-07). Run it with the command in README.md ("The web app's
server"). Streamlit (ui/app.py) keeps working beside it, unchanged.

EVERY ROUTE ASKS THE ONE PERMISSION CHECK through guard() (plan section
5.1 point 2): it finds who is asking (the local account, on this machine)
and the thing they ask about (their workspace, a sitting, a bank), then
asks foundations.may(). No handler decides access itself; a handler that
meets a second thing in the request body (a bank named in a preview) asks
through require(), the same check. tests/test_webapp_server.py fails any
route without guard().

THE ROUTES (all JSON unless said):
- /api/me: who you are, your workspace, your linked identities and connections.
- /api/sittings: create, list. /api/sittings/{id}: its state; /start;
  /commands (typed: reply, continue, navigate, stop, and the AI author's
  build, mark and decide, each with a client_id); /events (server-sent
  events, resumable).
- /api/conversations: the chat panel's conversations, each a list of
  sittings (webapp/server/conversations.py): list, create, read, /history,
  /screen (what the page shows), /messages (to the live sitting, or a new
  one).
- /api/new-question: + New question with the AI author: a sitting of its
  own, straight to the Planner (agents/new_question.py); added to a
  conversation when the page names one. With `change_path`, Change with
  the AI on a question already in the bank. Refused with no AI key.
  /api/sittings/{id}/blank: + New question by hand: a blank question on
  the sitting, for the editor.
- /api/sittings/{id}/records/{seq}/xml and /fields: a question a record
  carries, as XML and as the editor's sections.
- /api/sittings/{id}/preview: put a bank question's version on the
  sitting (preview only: no issue, branch, PR or worktree).
- /api/sittings/{id}/edits/build, /validate, /save, /add, /export: a hand
  edit of the question on record `seq`, looked up here, never sent by the
  page. /save commits it as a draft (a branch, no log file: plan section
  3.5); /add makes it the bank's current version, after its own STACK
  check; /export answers with the file as a download.
- /api/banks (each with its layout), /api/banks/{bank}/questions (each with
  its title and category), /versions (drafts marked), /refresh.
- /api/preview/prepare, /render, /validate, /grade, /plots/{name}: the
  STACK preview, in webapp/server/preview.py (tech plan section 8.1);
  /stackjs/...: what its interactive parts (JSXGraph, Parsons) load.
- /api/forms/prt, /api/forms/keyed: the editor's PRT and INPUT/QTEST forms,
  from the agents' own parsers (webapp/server/editor.py).
- /api/banks/{bank}/plan: a question's plan, read (GET) and saved by hand
  (PUT), on its draft's branch or main (webapp/server/plan_routes.py).
- /api/banks/{bank}/requests, /drafts (with /drafts/continue and
  /drafts/merge): the bank's issues and drafts (webapp/server/requests_routes.py).
- /api/moodle, /api/banks/{bank}/moodle-export: the import page, and
  questions downloaded for Moodle in one file (webapp/server/moodle_routes.py).
  Every download for Moodle carries the bank's settings (agents/bank_settings.py).
- /api/banks/{bank}/overview, /description, /settings: a bank's Overview, its
  description and its settings (webapp/server/overview_routes.py).

NOT HERE YET (later in phase 0, or phase 1): settings, the models
catalogue, the crash's technical details (waiting for the scrubber, tech
plan section 2.2 item 2), and the preview's own "not yet" list (preview.py).
"""

import base64
import binascii
import json
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

import anyio
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.sse import format_sse_event
from pydantic import BaseModel, Field

from agents import (agent_registry, agent_settings, attachments, bank_settings, definitions, editor_store, materials, new_question,
                    own_tests, question_banks, reference_files, reporting, rules)
from agents import batch as batches
from agents import bring_in, checked_already, guide_work, live_prices, modes, work
from agents import description_keeper
from agents.api_keys import missing_key_message
from agents import pipelines
from agents import orchestrator
from agents import question_details
from agents import quiz as quizzes
from agents.app_service import (
    BankBrowser,
    MergeFailed,
    ReviewChanged,
    SaveError,
    add_to_bank,
    commit_hand_edit,
    mark_reviewed,
    save_blocked,
    save_needs_a_choice,
    save_targets,
    version_label,
    version_note_label,
)
from agents.display_projection import project_event
from agents.editor_store import built_edit, edited_xml, new_editor, preview_edit
from agents.event_stream import ERROR, FINISHED
from agents.tests_tried import passing, tests_tried
from agents.human_edit import EditableSection, based_on_current, fields_text_from_xml, sections_for_new_tags
from agents.moodle_export import import_safe_file
from agents.interface_decision import DECISION_MARKER
from agents.navigation_request import NAVIGATION_MARKER, NavigationRequest
from agents.question_banks import resolve_bank
from agents.session import new_session, use_session
from agents.unknown_functions import unknown_functions_in
from webapp.server import foundations
from webapp.server import model_list
from webapp.server.conversations import (
    ConversationStore,
    joined_by,
    joining_conversation,
    conversations_routes,
)
from webapp.server.editor import form_routes, question_settings
from webapp.server.foundations import LOCAL_ACCOUNT_ID, Account, Directory, Thing, Workspace
from webapp.server.plan_routes import plan_routes
from webapp.server.description_routes import description_checks, description_routes
from webapp.server.bank_admin_routes import bank_admin_routes
from webapp.server.bring_in_routes import bring_in_routes
from webapp.server.moodle_routes import moodle_routes
from webapp.server.sheet_routes import sheet_routes
from webapp.server.overview_routes import overview_routes
from webapp.server.sharing_routes import sharing_routes
from webapp.server.requests_routes import requests_routes
from webapp.server.settings import AGENT_ROLES, APP_VERSION
from webapp.server.preview import (READY_AT_ONCE, PreviewStore, StackApiUpstream, WidgetPages, from_this_machine, make_ready,
                                   open_for_preview, preview_routes, stack_is_local, stackjs_routes)
from webapp.server.run_host import (ENDED_STATES, CommandRefused, InProcessRunHost, RunHost, conversation_state,
                                    hand_edit_refused)
from webapp.server.analysis_routes import analysis_routes
from webapp.server.document_routes import document_routes
from webapp.server.set_routes import set_routes
from webapp.server.pipeline_routes import pipeline_routes
from webapp.server.batch_routes import RunHostPlanners, batch_routes, notice_batches_after_a_restart

# The plain dev server's conversations (create_app's conversations_dir): under
# experiments/, this machine's own records, never committed (.gitignore).
DEFAULT_CONVERSATIONS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "experiments", "webapp_conversations")

# The app's documentation as tools/build_docs.py builds it (issue #47): served under /help/, where the
# "Documentation" link in About STACKER (?) opens it (webapp/web/src/shell/Overview.tsx).
HELP_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "documentation", "site")
HELP_NOT_BUILT = ("<!DOCTYPE html><meta charset=utf-8><title>Help</title><p>The help pages aren't built yet. "
                  "Run <code>python tools/build_docs.py</code>, then reload this page.</p>")


class _Help(StaticFiles):
    """The built documentation, read as it is now: built after the server started, it shows without a restart."""

    async def get_response(self, path: str, scope):
        if not os.path.isfile(os.path.join(self.directory, "index.html")):
            return HTMLResponse(HELP_NOT_BUILT, status_code=404)
        return await super().get_response(path, scope)


# How soon a browser reopens an events connection the server closed (the SSE
# `retry:` field). The page waits longer before it says "Reconnecting".
RECONNECT_MILLISECONDS = 1000

# A page served from this machine: http://localhost, 127.0.0.1 or [::1], any port.
_LOCAL_ORIGIN = re.compile(r"^http://(localhost|127\.0\.0\.1|\[::1\])(:\d{1,5})?$")


# --- Asking the permission check ---------------------------------------------------


@dataclass(frozen=True)
class Allowed:
    """What guard() hands a route once the check said yes: who asks, in which workspace, about what."""

    account: Account
    workspace: Workspace
    thing: Thing


def current_account(request: Request) -> Account:
    """Who is asking. On this machine, always the local account; hosting puts real sign-in here."""
    account = request.app.state.directory.account(LOCAL_ACCOUNT_ID)
    if account is None:
        raise HTTPException(401, "Not signed in.")
    return account


def _home_workspace(request: Request, account: Account) -> Workspace:
    """The account's workspace (one each, for now)."""
    workspaces = request.app.state.directory.workspaces_of(account)
    if not workspaces:
        raise HTTPException(403, "You aren't in any workspace.")
    return workspaces[0]


def _browser(request: Request, workspace: Workspace):
    """The workspace's bank browser: each bank downloaded once, then read locally (agents/app_service.py's BankBrowser)."""
    browsers = request.app.state.browsers
    if workspace.id not in browsers:
        browsers[workspace.id] = request.app.state.new_browser()
    return browsers[workspace.id]


def _bank_names(request: Request, workspace: Workspace) -> list:
    try:
        return _browser(request, workspace).bank_names()
    except RuntimeError:
        return []


def require(request: Request, account: Account, action: str, thing: Thing) -> None:
    """The one permission check, asked: 403 unless foundations.may() says yes."""
    if not foundations.may(request.app.state.directory, account, action, thing):
        raise HTTPException(403, "You don't have access to this.")


def _thing(request: Request, account: Account, kind: str) -> Thing:
    """The thing a route is about, found from its path; 404 when there is none."""
    if kind == "workspace":
        workspace = _home_workspace(request, account)
        return Thing("workspace", workspace.id, workspace.id)
    if kind == "sitting":
        sitting_id = request.path_params["sitting_id"]
        try:
            sitting = request.app.state.host.sitting(sitting_id)
        except KeyError:
            raise HTTPException(404, "There is no such sitting.") from None
        return Thing("sitting", sitting_id, sitting.workspace_id)
    if kind == "conversation":
        # A conversation belongs to a workspace as a sitting does; it is found on disk
        # (webapp/server/conversations.py), so one from before a restart is found too.
        conversation = request.app.state.conversations.find(request.path_params["conversation_id"])
        if conversation is None:
            raise HTTPException(404, "There is no such conversation.")
        return Thing("conversation", conversation["id"], conversation["workspace_id"])
    if kind == "bank":
        return _bank_thing(request, account, request.path_params["bank_name"])
    raise ValueError(f"unknown kind of thing: {kind!r}")


def _bank_thing(request: Request, account: Account, bank_name: str) -> Thing:
    """A bank, as a thing of the account's workspace (on this machine every configured bank is); 404 for an unknown one."""
    workspace = _home_workspace(request, account)
    if bank_name not in _bank_names(request, workspace):
        raise HTTPException(404, f"There is no bank called '{bank_name}'.")
    return Thing("bank", bank_name, workspace.id)


def guard(action: str, kind: str) -> Callable:
    """
    The dependency every route declares: who asks, the thing (`kind`:
    "workspace", "sitting", "conversation" or "bank") found from the path, and the
    permission check asked for `action`. Marked, so a test can tell that
    a route has it.
    """

    def check(request: Request) -> Allowed:
        account = current_account(request)
        thing = _thing(request, account, kind)
        require(request, account, action, thing)
        workspace = request.app.state.directory.workspace(thing.workspace_id)
        return Allowed(account=account, workspace=workspace, thing=thing)

    check.permission_check = (action, kind)
    return check


# --- Request bodies ----------------------------------------------------------------


class ReviewBody(BaseModel):
    """Mark as reviewed (#28): the question, and the version count the page showed."""
    path: str
    seen_versions: Optional[int] = None


class RestoreBody(BaseModel):
    """Restore this version: the question, and the version's number as its page shows it (1 is the first)."""
    path: str
    version: int


class NavigationBody(BaseModel):
    agent: str
    bank_name: str = ""
    relative_path: str = ""


class StartBody(BaseModel):
    then: Optional[NavigationBody] = None


class ImageText(BaseModel):
    """
    An attached image as a message carries it: its file name and its text,
    the reader's transcription as the person left it (they can correct it
    before sending). The image itself never travels with a message: plan
    decision 41, every agent reads text only (agents/attachments.py).
    """

    name: str
    text: str


# At most this many images on one message, each text at most this long: a
# photographed exercise sheet is a few thousand characters.
MAX_IMAGES_PER_MESSAGE = 10
MAX_IMAGE_TEXT_CHARS = 20_000


class TranscribeBody(BaseModel):
    """An image to read: its file name and its bytes as base64 (JSON, so the server needs no multipart parser)."""

    filename: str = "image"
    data: str


class PipelineChoice(BaseModel):
    name: str


class RulesBody(BaseModel):
    """A layer of rules as the person saves it; for a bank's, also the text they opened (agents/rules.py)."""

    text: str
    # The text the person opened (the Rules page always sends it): a save over a change
    # made since, by an assistant or a teammate, is refused rather than wiping it.
    opened_as: Optional[str] = None
    # My rules only: the bank whose rules of the person's own these are; none for every bank.
    for_bank: Optional[str] = None


class CheckListBody(BaseModel):
    """A list a check knows, as the person saves it (agents/check_lists.py, issue #66): its value, in its shape."""

    value: Any


class StepCodeBody(BaseModel):
    """A check's code as the person saves it (agents/my_code.py, issue #66 part 4)."""

    source: str


class InstructionsUndoBody(BaseModel):
    """One edit_instructions to undo (agents/instructions_tool.py), from the chat's notice."""

    target: str
    path: str
    before: str
    after: str


class RulesOrderBody(BaseModel):
    """The person's order of the layers of rules, first to last (agents/rules.py LAYERS)."""

    order: list[str]


class BlankReportBody(BaseModel):
    """What a report by hand starts from: which piece stopped working and the error's words, both "" from the ? window."""

    about: str = Field("", max_length=200)
    details: str = Field("", max_length=6000)


class ReportBody(BaseModel):
    """A drafted report the person files from the chat, or a filed one they close (agents/reporting.py)."""

    repo: str
    title: str = ""
    body: str = ""
    number: int = 0


class RuleUndoBody(BaseModel):
    """One remember_rule to undo: the layer's text before it and after it, from the chat's notice."""

    before: str
    after: str
    # My rules for one bank: that bank's name (the notice's bank_name); none for My rules in every bank.
    bank_name: Optional[str] = None


class MaterialBody(BaseModel):
    """A material to add: its file name, its bytes as base64, and whether it is shared with the bank or private."""

    filename: str
    data: str
    scope: str = "private"
    keep: bool = False   # another file of the same name stays, and this one takes a number


class CommandBody(BaseModel):
    type: str
    client_id: str
    text: str = ""
    agent: str = ""
    bank_name: str = ""
    relative_path: str = ""
    # The review's commands: which review (its id in the sitting's state), a mark (testcase, prt, verdict), a decision.
    review: Optional[int] = None
    testcase: str = ""
    prt: str = ""
    # Or a student's finding (its number, F1...), overruling the Planner's verdict (agents/finding_board.py).
    finding: Optional[str] = None
    verdict: str = ""
    decision: str = ""
    # Add anyway: Add to bank again after the question's own tests were listed as failing (agents/own_tests.py).
    anyway: bool = False
    # A reply's attached images, as text (ImageText), and the materials it points to, by name.
    images: list[ImageText] = []
    materials: list[str] = []


class MessageBody(BaseModel):
    """A message in the chat panel's conversation (webapp/server/conversations.py): a reply command's text and riders."""

    client_id: str
    text: str = ""
    images: list[ImageText] = []
    materials: list[str] = []
    # The way of working picked beside the box (agents/modes.py): "lightning" or a pipeline's name; "": as before.
    mode: str = ""


class NewQuestionBody(BaseModel):
    """
    + New question with the AI author: the bank, the category it goes in,
    and what the person wants. `conversation_id`: the chat panel's
    conversation the sitting joins, when the page names one.
    `change_path`: Change with the AI (2026-10-30): the question already in
    the bank to change, instead of a new one (`category` is then unused, and
    the description says what to change).
    """

    bank_name: str
    category: str = ""
    description: str
    # Images attached to the description, as text (ImageText), and the materials it points to, by name.
    images: list[ImageText] = []
    materials: list[str] = []
    conversation_id: Optional[str] = None
    change_path: Optional[str] = None
    # Make the question / Make the change: straight to the finished draft (agents/batch.py's go_on); not given,
    # the plan is agreed first.
    go_on: bool = False
    # The way of working picked for it (agents/modes.py): a pipeline's name; "": the pipeline in use.
    mode: str = ""


class BlankBody(BaseModel):
    """
    + New question written by hand: the bank, the category, and a name for it.
    `draft_path`: the empty question of a draft already made for it (Start
    working on this on a request), which the first save fills in. `copy_path`:
    a question of the bank to start from (Make a copy), as it was at `copy_commit`; the name is then its own.
    """

    bank_name: str
    category: str = ""
    name: str = ""
    draft_path: str = ""
    copy_path: str = ""
    copy_commit: str = Field("", pattern=r"^[0-9a-f]{0,40}$")


class PreviewBody(BaseModel):
    bank_name: str
    relative_path: str
    index: int = 0
    # The version's own name, when the page knows it: its place moves when a draft is made or discarded meanwhile.
    commit: str = ""
    # Also prepare it and render its first variant, in this same call (webapp/server/preview.py's open_for_preview).
    prepare: bool = False
    language: Optional[str] = None   # the preview language chosen in Settings, if any


class ReadyBody(BaseModel):
    paths: list[str] = []            # none: only whether STACK runs on this machine
    language: Optional[str] = None   # the preview language chosen in Settings, if any


class Section(BaseModel):
    label: str
    body: str


class EditBody(BaseModel):
    """A hand edit: which record's question it edits (`seq`), and the editor's sections as they stand."""

    seq: int
    sections: list[Section]
    extra: str = ""


class SaveChoice(BaseModel):
    """Where to save when there was a choice: an offered branch (None: a new one), and yes to replacing a different version there."""

    branch_name: Optional[str] = None
    replace: bool = False


class SaveBody(EditBody):
    choice: Optional[SaveChoice] = None


class AddBody(SaveBody):
    # Add anyway: added although its own tests were listed as failing (agents/own_tests.py).
    anyway: bool = False


def _with_images(text: str, images: list) -> str:
    """
    The message an agent gets: the person's text, then each attached image's
    block (agents/attachments.py builds it, so the format lives in one place).
    422 for too many images or a text too long to be one exercise.
    """
    if not images:
        return text
    if len(images) > MAX_IMAGES_PER_MESSAGE:
        raise HTTPException(422, f"At most {MAX_IMAGES_PER_MESSAGE} images on one message.")
    blocks = []
    for image in images:
        if image.name.lower().endswith(".xml"):  # a Moodle file: held here, a line about it goes (agents/bring_in.py)
            try:
                blocks.append(bring_in.keep(attachments.display_name(image.name), image.text))
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from exc
            continue
        if len(image.text) > MAX_IMAGE_TEXT_CHARS:
            raise HTTPException(422, f"The text of {attachments.display_name(image.name)} is too long for one message.")
        if image.text.strip():
            blocks.append(attachments.image_block(image.name, image.text))
    return attachments.with_images(text, blocks)


def _with_riders(request: Request, thing: Thing, text: str, images: list, material_names: list) -> str:
    """
    _with_images(), then a line for each material the message points to
    (the app's From materials; agents/materials.py's material_pointer). 422
    for a name that isn't one of the bank's or the person's materials. A
    sitting's bank is the one its conversation is on; with none yet (the
    Concierge, before a bank is picked) any configured bank's shared
    materials and the private ones count.
    """
    message = _with_images(text, images)
    if not material_names:
        return message
    known = set()
    for bank_name in _material_banks(request, thing):
        known |= {m.name for m in materials.list_materials(request.app.state.bank_root(bank_name), fetch=False)}
    if not known:
        known = {m.name for m in materials.list_materials(None, fetch=False)}
    pointers = []
    for name in material_names:
        if name not in known:
            raise HTTPException(422, f"There is no material called '{name}'. Choose it again from your materials.")
        pointers.append(materials.material_pointer(name))
    return "\n\n".join(part for part in [message.strip()] + pointers if part)


def _material_banks(request: Request, thing: Thing) -> list:
    """The banks whose materials a message may point to: the bank itself, or a sitting's bank, or every configured one."""
    if thing.kind == "bank":
        return [thing.id]
    if thing.kind == "sitting":
        question = conversation_state(request.app.state.host.sitting(thing.id).run.records()).get("question") or {}
        if question.get("bank_name"):
            return [question["bank_name"]]
    workspace = request.app.state.directory.workspace(thing.workspace_id)
    return _bank_names(request, workspace)


# --- The app -----------------------------------------------------------------------


def create_app(
    host: Optional[RunHost] = None,
    directory: Optional[Directory] = None,
    new_browser: Callable = BankBrowser,
    stream_seconds: float = 300.0,
    keepalive_seconds: float = 10.0,
    stack_api=None,
    preview_loopback_only: bool = True,
    new_question_pipeline: Optional[Callable] = None,
    transcribe: Optional[Callable] = None,
    bank_root: Optional[Callable] = None,
    conversations_dir: Optional[str] = None,
    has_ai_key: Optional[Callable] = None,
    orchestrator_pipeline: Optional[Callable] = None,
    preview_store_dir: Optional[str] = None,
    describe_check: Optional[Callable] = None,
) -> FastAPI:
    """
    The API. `host`: where sittings run (InProcessRunHost with the real
    pipeline by default). `directory`: accounts and workspaces (the one
    local account by default). `new_browser`: makes a workspace's bank
    browser. `stream_seconds`: how long one events connection stays open
    before the server closes it and the browser reconnects from its
    Last-Event-ID (so a proxy's idle cut-off is routine, not an error).
    `keepalive_seconds`: the longest silence on an open connection.
    `stack_api`: the STACK-API the preview asks (the one at STACK_API_URL
    by default; tests and the stand-in pass a stand-in).
    `preview_loopback_only`: the preview answers only a browser on this
    machine (webapp/server/preview.py); False lets a test client through.
    `new_question_pipeline`: (bank_name, save_path, resume_branch="",
    change=False) -> what a New question's sitting runs (agents/new_question.py's
    real pipeline by default; tests and the stand-in pass one driven by recorded
    responses). With `resume_branch`, the Planner works on a draft that already
    exists (Start working on this on an issue, Carry on with the AI:
    webapp/server/requests_routes.py); with `change`, on a fresh draft of a
    question already in the bank (Change with the AI). Each is passed only
    when used, so a factory that takes neither still serves + New question.
    `transcribe`: (bytes, file name) -> an image's text (agents/attachments.py's
    reader by default, one billed call; tests and the stand-in pass a fake).
    `bank_root`: bank name -> its local clone's folder, for the materials
    (agents/question_banks.py's resolve_bank by default).
    `conversations_dir`: where the chat panel's conversations are kept
    (webapp/server/conversations.py); experiments/webapp_conversations for
    the plain dev server, the person's data folder in the desktop app, a
    temporary folder in tests and the stand-in. Nothing is written there
    until a conversation is made.
    `has_ai_key`: () -> whether an AI key is set up, asked before a chat
    message starts an agent (agents/agent_settings.py's has_any_key by
    default; the stand-in, whose agents need none, says yes).
    `orchestrator_pipeline`: batch id -> what a sitting with the orchestrator
    runs, from a batch's page (agents/orchestrator.py's by default; the
    stand-in passes a scripted one). The batches' Planners run on this
    server's host (webapp/server/batch_routes.py's RunHostPlanners).
    `preview_store_dir`: where the preview keeps STACK's renders on disk, so
    they outlive a restart (webapp/server/preview.py's PreviewStore): the
    person's data folder in the desktop app; None, nothing on disk.
    `describe_check`: (description, change) -> the description keeper's
    answer, after a hand edit is added to the bank (agents/description_keeper.py's
    ask_model by default, one billed call; tests and the stand-in pass a fake).
    """
    app = FastAPI(title="STACK question authoring", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.state.host = host or InProcessRunHost()
    # A change the Guide makes itself (agents/guide_work.py) waits for a conversation at work on that draft; a
    # conversation with the Guide holds no draft, it only looks at them.
    guide_work.use_draft_guard(lambda branch: hand_edit_refused(
        [s for s in app.state.host.list(foundations.LOCAL_WORKSPACE_ID) if s["talking_to"] != "concierge"], branch),
        saved_in=lambda bank: [browser.forget_open_sessions(bank) for browser in list(app.state.browsers.values())
                               if hasattr(browser, "forget_open_sessions")])
    app.state.directory = directory or foundations.local_directory()
    app.state.new_browser = new_browser
    app.state.browsers = {}
    app.state.stack_api = stack_api or StackApiUpstream()
    app.state.preview_loopback_only = preview_loopback_only
    app.state.preview_memories = {}
    app.state.preview_lock = threading.Lock()
    app.state.preview_widgets = WidgetPages()
    app.state.preview_store = PreviewStore(preview_store_dir) if preview_store_dir else None
    app.state.new_question_pipeline = new_question_pipeline or new_question.new_question_pipeline
    app.state.transcribe = transcribe or attachments.transcribe_image
    app.state.describe_check = describe_check or description_keeper.ask_model
    app.state.bank_root = bank_root or (lambda name: resolve_bank(name).path)
    app.state.conversations = ConversationStore(conversations_dir or DEFAULT_CONVERSATIONS_DIR)
    app.state.has_ai_key = has_ai_key or agent_settings.has_any_key
    app.state.orchestrator_pipeline = orchestrator_pipeline or orchestrator.orchestrator_pipeline
    # Every question's Planner runs here (agents/batch.py, agents/work.py: the one road); a batch left
    # running by the last process is paused. The routes pass app.state.planners themselves: the
    # process-wide one is the last app made, which in the tests is not always this one.
    app.state.planners = RunHostPlanners(app.state)
    batches.use_planner_host(app.state.planners)
    notice_batches_after_a_restart()

    @app.middleware("http")
    async def _only_pages_on_this_machine(request: Request, call_next):
        """
        Refuse a request a web page sends from anywhere but this machine. A browser
        sends some requests without asking the server first (a POST with no body,
        like making a sitting), so any website open in the same browser, or the
        teacher-written HTML in the sandboxed preview (whose origin is "null"),
        could otherwise fire them at the API. Requests with no Origin (curl, the
        tests, an <img> loading a plot) pass. Hosting replaces this with real
        sign-in (tech plan section 4).

        Only /api: everything else this server may serve is public files (the
        desktop app's pages and MathJax, webapp/server/desktop.py), and the
        preview frame fetches MathJax's fonts with that "null" origin, which a
        check on every path refused (review, 2026-10-08).
        """
        path = request.url.path
        origin = request.headers.get("origin")
        if (path == "/api" or path.startswith("/api/")) and origin is not None and not _LOCAL_ORIGIN.match(origin):
            return JSONResponse(status_code=403, content={"detail": "Only the app's own pages on this machine may call it."})
        return await call_next(request)

    @app.exception_handler(CommandRefused)
    async def _refused(request: Request, refused: CommandRefused):
        detail = {"message": str(refused), **refused.data} if refused.data else str(refused)
        return JSONResponse(status_code=refused.status, content={"detail": detail})

    @app.exception_handler(work.AlreadyWorking)
    async def _held(request: Request, held: work.AlreadyWorking):
        # Someone's Planner, or a batch, already has the question (agents/work.py): nothing was made.
        return JSONResponse(status_code=409, content={"detail": str(held)})

    # --- who you are ---

    @app.get("/api/me")
    def me(request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        account = allowed.account
        return {
            # The desktop app's server (webapp/server/desktop.py) also has Settings and the first run.
            "desktop": getattr(request.app.state, "desktop_settings", None) is not None,
            "account": {
                "id": account.id, "name": account.name,
                "identities": [{"provider": i.provider, "subject": i.subject} for i in account.identities],
                "connections": [{"kind": c.kind, "source": c.source} for c in account.connections],
            },
            "workspace": {"id": allowed.workspace.id, "name": allowed.workspace.name},
        }

    # --- sittings ---

    @app.post("/api/sittings", status_code=201)
    def create_sitting(request: Request, allowed: Allowed = Depends(guard("sitting.create", "workspace"))):
        host = request.app.state.host
        return host.state(host.create(allowed.account.id, allowed.workspace.id))

    @app.get("/api/sittings")
    def list_sittings(request: Request, allowed: Allowed = Depends(guard("sitting.list", "workspace"))):
        return {"sittings": request.app.state.host.list(allowed.workspace.id)}

    @app.get("/api/sittings/{sitting_id}")
    def sitting_state(sitting_id: str, request: Request, allowed: Allowed = Depends(guard("sitting.read", "sitting"))):
        return request.app.state.host.state(sitting_id)

    @app.post("/api/sittings/{sitting_id}/start")
    def start_sitting(sitting_id: str, request: Request, body: Optional[StartBody] = None,
                      allowed: Allowed = Depends(guard("sitting.run", "sitting"))):
        then = None
        if body is not None and body.then is not None:
            try:
                then = NavigationRequest(bank_name=body.then.bank_name, relative_path=body.then.relative_path,
                                         agent=body.then.agent)
            except ValueError as exc:
                raise HTTPException(422, f"Can't go there: {exc}.") from exc
        request.app.state.host.start(sitting_id, then=then)
        return request.app.state.host.state(sitting_id)

    @app.post("/api/sittings/{sitting_id}/commands")
    def command(sitting_id: str, body: CommandBody, request: Request,
                allowed: Allowed = Depends(guard("sitting.run", "sitting"))):
        payload = {"text": _with_riders(request, allowed.thing, body.text, body.images, body.materials), "agent": body.agent, "bank_name": body.bank_name,
                   "relative_path": body.relative_path, "review": body.review, "testcase": body.testcase,
                   "prt": body.prt, "finding": body.finding, "verdict": body.verdict, "decision": body.decision,
                   "anyway": body.anyway}
        request.app.state.host.command(sitting_id, body.type, payload, body.client_id)
        return {"accepted": True, "state": request.app.state.host.state(sitting_id)}

    # --- An attached image, read once (plan decision 41) ---

    @app.post("/api/transcribe")
    def transcribe(body: TranscribeBody, request: Request,
                   allowed: Allowed = Depends(guard("sitting.create", "workspace"))):
        """
        An image's text, read by the image-reading model (agents/attachments.py):
        one billed call, before anything is sent to an agent. The page shows the
        text for the person to check, then sends it with their message
        (CommandBody.images). The reader runs in a session of its own with no
        log file: nothing appears in any chat; the call's cost goes to the call
        journal like every other (agents/backend_router.py).
        """
        if len(body.data) > attachments.MAX_IMAGE_BYTES * 4 // 3 + 8:
            raise HTTPException(413, "The image is too big. Send a smaller copy.")
        try:
            data = base64.b64decode(body.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "The image didn't arrive whole. Attach it again.") from None
        try:
            attachments.media_type_of(data)  # refuse before building a session or a backend
            with use_session(new_session(write_log_file=False)):
                text = request.app.state.transcribe(data, body.filename)
        except attachments.ImageRefused as refusal:
            raise HTTPException(422, str(refusal)) from None
        except Exception as error:  # the AI service: a refused key, a timeout, an outage
            raise HTTPException(
                502, "The image couldn't be read: the AI service didn't answer. Nothing was sent. Try again, or type the exercise in.",
            ) from error
        return {"name": attachments.display_name(body.filename), "text": text}

    # --- The person's materials (agents/materials.py) ---

    def _material_problem(error: Exception) -> HTTPException:
        """A materials route's failure in plain words: the refusal's own, or what to do when git or the AI service failed."""
        if isinstance(error, materials.MaterialRefused):
            return HTTPException(422, str(error))
        if isinstance(error, RuntimeError):  # a git command: no network, or GitHub refused the push
            return HTTPException(502, "GitHub didn't accept the change, so nothing changed in the bank. "
                                      "Check your connection and that you can write to this bank, then try again.")
        return HTTPException(502, "The image couldn't be read: the AI service didn't answer. Nothing was added. Try again.")

    @app.get("/api/banks/{bank_name}/materials")
    def list_bank_materials(bank_name: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """The bank's shared materials and the person's private ones, each with its page count and whether any text was found."""
        root = request.app.state.bank_root(bank_name)
        listed = []
        for material in materials.list_materials(root, fetch=True):
            try:
                pages = materials.pages_of(material, root)
                state = "ready" if any(page.strip() for page in pages) else "no_text"
            except Exception:  # a broken file: listed, so it can be removed
                pages, state = [], "unreadable"
            listed.append({"name": material.name, "scope": material.scope, "filename": material.filename,
                           "size": material.size, "pages": len(pages), "state": state})
        return {"materials": listed}

    @app.post("/api/banks/{bank_name}/materials", status_code=201)
    def add_bank_material(bank_name: str, body: MaterialBody, request: Request,
                          allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        Add a material: private (this computer only), or shared with the bank,
        which is a commit pushed to its main at once (the person chose Share).
        An image is read into text first: one billed call, in a session of its
        own like /api/transcribe.
        """
        if body.scope == materials.SHARED:
            require(request, allowed.account, "bank.write", allowed.thing)
        if len(body.data) > materials.MAX_MATERIAL_BYTES * 4 // 3 + 8:
            raise HTTPException(413, f"The file is too big (at most {materials.MAX_MATERIAL_BYTES // 1_000_000} MB).")
        try:
            data = base64.b64decode(body.data, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "The file didn't arrive whole. Add it again.") from None
        root = request.app.state.bank_root(bank_name)
        try:
            with use_session(new_session(write_log_file=False)):
                material = materials.add_material(data, body.filename, body.scope, root, transcribe=request.app.state.transcribe, keep=body.keep)
        except Exception as error:
            raise _material_problem(error) from error
        return {"name": material.name, "scope": material.scope, "filename": material.filename, "size": material.size}

    @app.delete("/api/banks/{bank_name}/materials")
    def remove_bank_material(bank_name: str, name: str, request: Request,
                             allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """Remove a material; a shared one in one commit to the bank's main (the person confirmed it)."""
        if name.startswith(materials.SHARED + "/"):
            require(request, allowed.account, "bank.write", allowed.thing)
        try:
            materials.remove_material(name, request.app.state.bank_root(bank_name))
        except Exception as error:
            raise _material_problem(error) from error
        return {"removed": name}

    @app.get("/api/banks/{bank_name}/materials/text")
    def material_text(bank_name: str, name: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """A material's text, page by page: exactly what the assistants read from it."""
        root = request.app.state.bank_root(bank_name)
        try:
            return {"name": name, "pages": materials.pages_of(materials.find_material(name, root), root)}
        except Exception as error:
            raise _material_problem(error) from error

    @app.get("/api/banks/{bank_name}/materials/search")
    def search_bank_materials(bank_name: str, q: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """The same keyword search the assistants use (words, not meaning), for the person."""
        hits, total = materials.search_hits(q, request.app.state.bank_root(bank_name), limit=50)
        return {"total": total, "hits": [{"name": h.name, "page": h.page, "excerpt": h.excerpt,
                                          "words_found": h.words_found, "words_asked": h.words_asked} for h in hits]}

    # --- The rules the assistants follow, in layers (agents/rules.py, issue #13) ---

    def rules_view(bank_name: str, root: str) -> dict:
        """
        The layers as the Rules page shows them (agents/rules.py): My rules in
        every bank and in each bank; this bank's as on main, freshly fetched,
        with the person's open proposal (or why GitHub couldn't be asked); and
        the person's order of the layers.
        """
        try:
            proposal, problem = rules.bank_rules_proposal(root), ""
        except (RuntimeError, ValueError) as error:  # gh not signed in, no network
            proposal, problem = None, str(error)[:300]
        banks = list(dict.fromkeys(([b.name for b in question_banks.list_known_banks()] if question_banks_configured() else []) + [bank_name]))
        return {
            "mine": rules.read_my_rules(),
            "mine_by_bank": {name: rules.read_my_rules(name) for name in banks},
            "bank": rules.read_bank_rules(root, fetch=True),
            "proposal": {key: proposal[key] for key in ("number", "url", "text")} if proposal else None,
            "proposal_problem": problem,
            "order": rules.read_rules_order(),
        }

    def question_banks_configured() -> bool:
        try:
            return bool(question_banks.list_known_banks())
        except (RuntimeError, OSError, ValueError):
            return False

    @app.get("/api/banks/{bank_name}/rules")
    def bank_rules_layers(bank_name: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """The layers of rules on top of the assistants' own instructions (those are on /api/agents)."""
        return rules_view(bank_name, request.app.state.bank_root(bank_name))

    @app.put("/api/banks/{bank_name}/rules/mine")
    def save_my_rules(bank_name: str, body: RulesBody, request: Request,
                      allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        Replace the person's own rules, kept on this computer: in every bank, or
        (`for_bank`) in that bank only. Refused, with nothing written, when they
        changed since the page opened them (an assistant saved one meanwhile).
        """
        own = body.for_bank or ""
        if own and own not in rules_view(bank_name, request.app.state.bank_root(bank_name))["mine_by_bank"]:
            raise HTTPException(404, f"There's no bank called {own!r} in the app.")
        try:
            rules.write_my_rules(body.text, opened_as=body.opened_as, bank_name=own)
        except rules.RulesChanged:
            raise HTTPException(409, "Your rules changed since you opened them (an assistant may have saved one from the chat), "
                                     "so yours weren't saved. Copy your text, reload the page to see the change, then add yours again.") from None
        return rules_view(bank_name, request.app.state.bank_root(bank_name))

    _GITHUB_REFUSED = ("GitHub didn't accept the change, so the bank's rules are as they were. "
                       "Check your connection and that you're signed in to GitHub, then try again.")

    @app.put("/api/banks/{bank_name}/rules/bank")
    def save_bank_rules(bank_name: str, body: RulesBody, request: Request,
                        allowed: Allowed = Depends(guard("bank.write", "bank"))):
        """
        Propose a change to this bank's rules: a pull request on the person's own
        branch (later saves add to it), applied once someone with write access
        merges it. Refused, with nothing written, when the rules changed since
        the person opened the page.
        """
        root = request.app.state.bank_root(bank_name)
        try:
            rules.propose_bank_rules(body.text, root, body.opened_as or "")
        except rules.RulesChanged:
            raise HTTPException(409, "This bank's rules changed since you opened them, so yours weren't proposed. "
                                     "Copy your text, reload the page to see the change, then add yours again.") from None
        except RuntimeError as error:
            raise HTTPException(502, _GITHUB_REFUSED) from error
        return rules_view(bank_name, root)

    @app.post("/api/banks/{bank_name}/rules/bank/merge")
    def merge_bank_rules(bank_name: str, request: Request, allowed: Allowed = Depends(guard("bank.write", "bank"))):
        """Merge the person's proposal into main: GitHub refuses unless they may write to the bank."""
        root = request.app.state.bank_root(bank_name)
        try:
            rules.merge_bank_rules(root)
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
        except RuntimeError as error:
            raise HTTPException(403, "GitHub didn't merge it: only someone with write access to the bank can. "
                                     "The pull request stays open for them.") from error
        return rules_view(bank_name, root)

    @app.post("/api/banks/{bank_name}/rules/bank/withdraw")
    def withdraw_bank_rules(bank_name: str, request: Request, allowed: Allowed = Depends(guard("bank.write", "bank"))):
        """Close the person's proposal without merging it."""
        root = request.app.state.bank_root(bank_name)
        try:
            rules.withdraw_bank_rules(root)
        except RuntimeError as error:
            raise HTTPException(502, "GitHub didn't close it. Check your connection, then try again.") from error
        return rules_view(bank_name, root)

    @app.put("/api/rules/order")
    def save_rules_order(body: RulesOrderBody, request: Request,
                         allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """The person's order of the layers (the last one wins where two disagree)."""
        try:
            return {"order": rules.write_rules_order(body.order)}
        except ValueError as error:
            raise HTTPException(422, str(error)) from None

    # --- The agents' own instructions, in parts, each with the person's own copy (issue #13) ---
    #
    # agents/definitions.py: a part the person changes is kept on this computer and the agent
    # reads it instead of the app's; Back to default deletes it. Changing it for everyone is a
    # pull request to the project, as the reports do.

    def agent_view(agent: str, pipeline: str = "") -> dict:
        name, role = AGENT_ROLES[agent]
        info = agent_registry.BY_NAME[agent]
        return {"agent": agent, "name": name, "role": role,
                # The Pipeline page's boxes and arrows (agent.json, 2026-10-23).
                "can_switch_off": info.can_switch_off, "off_means": info.off_means,
                "hands_to": [{"to": to, "what": what} for to, what in info.hands_to],
                "placeholders": definitions.PLACEHOLDERS.get(agent, {}),
                "parts": [{"name": part.name, "path": part.path, "text": part.text, "default": part.default,
                           "changed": part.changed, "whose": part.whose} for part in definitions.agent_parts(agent, pipeline=pipeline)]}

    def known_agent(agent: str) -> str:
        if agent not in AGENT_ROLES:
            raise HTTPException(404, f"There's no assistant called {agent!r}.")
        return agent

    def pipeline_view() -> dict:
        """
        The pipeline in use (agents/pipelines.py, 2026-11-02): which assistants the Pipeline page
        shows, and who passes what to whom among them. Ours when the one chosen can't be read.
        """
        problem = ""
        try:
            pipeline = pipelines.chosen()
        except pipelines.PipelineProblem as error:
            # Ours alone: a broken file of the person's own would break pipelines.get() too.
            problem, pipeline = str(error), pipelines.load_ours()[pipelines.DEFAULT]
        return {**pipelines.view(pipeline, pipeline.name), "problem": problem}

    def every_pipeline(in_use: str) -> tuple:
        """
        Every pipeline the page can show, ours first (2026-11-09: Michele wants to see Small steps
        and ours, and choose one), and why the person's own couldn't be read ("" when they could):
        a broken file of theirs leaves ours on the page.
        """
        found, problems = pipelines.load_each()
        # Ours (the default) first, then the app's others, then the person's own: folder order put Small steps first.
        ordered = sorted(found.values(), key=lambda p: (p.name != pipelines.DEFAULT, not p.ours))
        return [pipelines.view(p, in_use) for p in ordered], " ".join(problems)

    def models_view() -> list:
        """Every model a pipeline of the person's own can give an assistant, and whether its key is here."""
        live_prices.keep_fresh()
        return [{**m, "ready": not missing_key_message(m["id"])} for m in model_list.choices()]

    @app.get("/api/agents")
    def agents_instructions(request: Request, pipeline: str = "", allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Every assistant with its instructions, part by part, as this person's assistants read them,
        the pipeline in use (the Pipeline page shows its assistants only), and every pipeline there is.
        With `pipeline`, the instructions as that pipeline's assistants read them."""
        in_use = pipeline_view()
        found, problem = every_pipeline(in_use["name"])
        return {"agents": [agent_view(agent, pipeline) for agent in AGENT_ROLES], "pipeline": in_use, "models": models_view(),
                "pipelines": found, "pipelines_problem": problem}

    @app.put("/api/pipeline")
    def use_pipeline(body: PipelineChoice, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Use this one, where there is no settings.env (the desktop app's is PUT /api/settings/pipeline)."""
        from_this_machine(request)
        try:
            return {"name": pipelines.choose(body.name)}
        except pipelines.PipelineProblem as problem:
            raise HTTPException(422, str(problem)) from None

    @app.put("/api/agents/{agent}/part")
    def save_agent_part(agent: str, path: str, body: RulesBody, request: Request, pipeline: str = "",
                        allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """
        Keep the person's own copy of one part. Refused, with nothing written, when
        the part changed since they opened it (409), or when the edit drops something
        the app fills in or breaks the worked example (422, the message says which).
        With `pipeline`, the text of a pipeline of theirs, read only when it is the one at work.
        """
        try:
            definitions.save_my_part(known_agent(agent), path, body.text, opened_as=body.opened_as, pipeline=pipeline)
        except pipelines.PipelineProblem as problem:
            raise HTTPException(404, str(problem)) from None
        except KeyError:
            raise HTTPException(404, "There's no such part of this assistant's instructions.") from None
        except definitions.PartChanged:
            raise HTTPException(409, "This part changed since you opened it, so your text wasn't saved. "
                                     "Copy it, reload the page to see the change, then make yours again.") from None
        except definitions.PartRefused as refused:
            raise HTTPException(422, str(refused)) from None
        return agent_view(agent, pipeline)

    @app.delete("/api/agents/{agent}/part")
    def reset_agent_part(agent: str, path: str, request: Request, pipeline: str = "",
                         allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Back to the app's own text: the person's copy of the part is deleted."""
        try:
            definitions.reset_my_part(known_agent(agent), path, pipeline=pipeline)
        except KeyError:
            raise HTTPException(404, "There's no such part of this assistant's instructions.") from None
        except pipelines.PipelineProblem as problem:
            raise HTTPException(404, str(problem)) from None
        except definitions.PartRefused as refused:
            raise HTTPException(422, str(refused)) from None
        return agent_view(agent, pipeline)

    # --- The agents' reference material, with the person's own pages (agents/reference_files.py) ---
    #
    # The Documentation tab of the Agents page (issue #13, step 7): any page changed for oneself,
    # switched off (a blank copy), or added; Back to default deletes the person's file.

    def page_view(page: "reference_files.Page") -> dict:
        return {"path": page.path, "text": page.text, "default": page.default, "changed": page.changed,
                "added": page.added, "off": page.off}

    def page_problem(error: Exception) -> HTTPException:
        if isinstance(error, reference_files.PageChanged):
            return HTTPException(409, "This page changed since you opened it, so your text wasn't saved. "
                                      "Copy it, reload the page to see the change, then make yours again.")
        return HTTPException(422, str(error))

    @app.get("/api/reference")
    def reference_pages(request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Every reference page, folder by folder, as this person's agents see them (without their text)."""
        folders = []
        for folder, name in reference_files.FOLDERS.items():
            pages = []
            for path in reference_files.pages_in(folder, include_off=True):
                page = reference_files.page(path)
                # Its title, to find it by (a switched-off page keeps the app's): the list shows paths.
                pages.append({"path": path, "title": reference_files.title_of(path, page.text or page.default),
                              "changed": page.changed, "added": page.added, "off": page.off})
            folders.append({"folder": folder, "name": name, "pages": pages})
        return {"folders": folders}

    @app.get("/api/reference/page")
    def reference_page(path: str, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """One page, with the app's own text beside the person's."""
        try:
            page = reference_files.page(path)
        except reference_files.PageRefused as error:
            raise page_problem(error) from None
        if page is None:
            raise HTTPException(404, "There's no such page.")
        return page_view(page)

    @app.put("/api/reference/page")
    def save_reference_page(path: str, body: RulesBody, request: Request,
                            allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Keep the person's own copy of a page (blank switches it off)."""
        try:
            return page_view(reference_files.save_my_page(path, body.text, opened_as=body.opened_as))
        except (reference_files.PageRefused, reference_files.PageChanged) as error:
            raise page_problem(error) from None

    @app.post("/api/reference/page")
    def add_reference_page(path: str, body: RulesBody, request: Request,
                           allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """A page of the person's own, where the app has none."""
        try:
            return page_view(reference_files.add_my_page(path, body.text))
        except reference_files.PageRefused as error:
            raise page_problem(error) from None

    @app.delete("/api/reference/page")
    def reset_reference_page(path: str, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Back to the app's own page; a page the person added is deleted."""
        try:
            page = reference_files.reset_my_page(path)
        except reference_files.PageRefused as error:
            raise page_problem(error) from None
        return page_view(page) if page else {"path": path, "deleted": True}

    # --- The lists the checks know, with the person's own copies (agents/check_lists.py, issue #66 part 3) ---

    def known_list(name: str) -> str:
        from agents import check_lists
        if name not in check_lists.LISTS:
            raise HTTPException(404, f"There's no list called {name!r}.")
        return name

    @app.put("/api/check-lists/{name}")
    def save_check_list(name: str, body: CheckListBody, request: Request,
                        allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Keep the person's own copy of a list; refused (422, in words) when it doesn't have the list's shape."""
        from agents import check_lists
        try:
            check_lists.save_mine(known_list(name), body.value)
        except check_lists.ListRefused as refused:
            raise HTTPException(422, f"Not saved: {refused}.") from None
        return check_lists.view(name)

    @app.delete("/api/check-lists/{name}")
    def reset_check_list(name: str, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Back to ours: the person's copy of the list is deleted."""
        from agents import check_lists
        check_lists.reset_mine(known_list(name))
        return check_lists.view(name)

    # --- A check's code, the person's own copy (agents/my_code.py, issue #66 part 4): only where it may run ---

    def known_code_step(step: str) -> str:
        from agents import my_code
        if step not in my_code.code_steps():
            raise HTTPException(404, f"There's no check {step!r} whose code can be changed.")
        return step

    def code_view(step: str) -> dict:
        from agents import my_code
        return {**my_code.view(step), "ours": my_code.ours(step), "source": my_code.mine(step) or my_code.ours(step)}

    def code_refused(error) -> HTTPException:
        from agents import my_code
        status = 422 if my_code.available() else 403
        return HTTPException(status, f"Not kept: {error}.")

    @app.get("/api/step-code/{step}")
    def read_step_code(step: str, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """The check's code: ours, the person's copy in use, an assistant's proposal, and whether it can be changed here."""
        return code_view(known_code_step(step))

    @app.put("/api/step-code/{step}")
    def save_step_code(step: str, body: StepCodeBody, request: Request,
                       allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Keep the person's copy through the gate; where it says otherwise than ours on the sample drafts."""
        from agents import my_code
        try:
            differences = my_code.save_mine(known_code_step(step), body.source)
        except my_code.CodeRefused as error:
            raise code_refused(error) from None
        return {**code_view(step), "differences": differences}

    @app.delete("/api/step-code/{step}")
    def reset_step_code(step: str, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Back to ours: the person's copy is deleted."""
        from agents import my_code
        my_code.reset_mine(known_code_step(step))
        return code_view(step)

    @app.post("/api/step-code/{step}/accept")
    def accept_step_code(step: str, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """The person accepts an assistant's proposal: through the gate, then it is theirs."""
        from agents import my_code
        try:
            differences = my_code.accept(known_code_step(step))
        except my_code.CodeRefused as error:
            raise code_refused(error) from None
        return {**code_view(step), "differences": differences}

    @app.delete("/api/step-code/{step}/proposal")
    def discard_step_code(step: str, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """The person drops an assistant's proposal."""
        from agents import my_code
        my_code.discard(known_code_step(step))
        return code_view(step)

    @app.post("/api/agents/undo")
    def undo_instructions(body: InstructionsUndoBody, request: Request,
                          allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Put a part or a page back as it was before an assistant changed the person's copy of it."""
        from agents.instructions_tool import PLACE, UndoRefused, undo_edit
        try:
            undo_edit(body.target, body.path, body.before, body.after)
        except UndoRefused:
            # Where it is edited by hand: a part in Pipeline › Instructions, a page in Reference pages.
            raise HTTPException(409, "It changed since the assistant's change, so it wasn't undone. "
                                     f"Open it in {PLACE.get(body.target, PLACE['part'])} to edit it.") from None
        except (KeyError, ValueError) as error:
            raise HTTPException(404, str(error.args[0] if error.args else error)) from None
        return {"undone": True}

    # The chat's Undo on an assistant's remember_rule notice: refused (409) when the
    # rules changed since, so a later edit is never lost to an old Undo.
    _UNDO_REFUSED = "Your rules changed since this was saved, so it wasn't undone. Open the Rules page to edit them."

    @app.post("/api/rules/mine/undo")
    def undo_my_rule(body: RuleUndoBody, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Put My rules (in every bank, or `bank_name`'s only) back as they were before an assistant saved one."""
        own = body.bank_name or ""
        try:
            rules.undo_rule_change("mine_bank" if own else "mine", body.before, body.after, bank_name=own)
        except rules.RulesChanged:
            raise HTTPException(409, _UNDO_REFUSED) from None
        return {"mine": rules.read_my_rules(own)}

    @app.post("/api/banks/{bank_name}/rules/undo")
    def undo_bank_rule(bank_name: str, body: RuleUndoBody, request: Request,
                       allowed: Allowed = Depends(guard("bank.write", "bank"))):
        """Put the person's proposal for this bank's rules back as it was before an assistant changed it."""
        root = request.app.state.bank_root(bank_name)
        try:
            rules.undo_rule_change("bank", body.before, body.after, root)
        except rules.RulesChanged:
            raise HTTPException(409, _UNDO_REFUSED.replace("Your rules", "This bank's rules")) from None
        except RuntimeError as error:
            raise HTTPException(502, "GitHub didn't accept the change, so the bank's rules are as they were. "
                                     "Check your connection, then try again.") from error
        return rules_view(bank_name, root)

    # --- Reports to the project (agents/reporting.py): a draft filed, a filed one closed ---

    def _our_repo(repo: str) -> None:
        """Only the project's own repo: STACK's tracker is filed by the person on GitHub, never from here."""
        if repo != reporting.main_repo():
            raise HTTPException(422, "Reports from the chat go only to the project's own repository.")

    @app.post("/api/reports/blank")
    def blank_report(body: BlankReportBody, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """The address of a new issue on the project's repo, filled in: the person reads it and sends it on GitHub."""
        return {"url": reporting.blank_issue_url(body.about, body.details, APP_VERSION)}

    @app.post("/api/reports/file")
    def file_report(body: ReportBody, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """File a drafted report on the project's repo (the person pressed File this issue)."""
        _our_repo(body.repo)
        try:
            number, url = reporting.file_issue(body.repo, body.title, body.body)
        except RuntimeError as error:
            raise HTTPException(502, "GitHub didn't accept it, so nothing was filed. Check that you're signed in "
                                     "to GitHub (Settings > GitHub) and can open issues there.") from error
        return {"number": number, "url": url}

    @app.post("/api/reports/close")
    def close_report(body: ReportBody, request: Request, allowed: Allowed = Depends(guard("account.read", "workspace"))):
        """Close an issue the app filed (the chat's Close it)."""
        _our_repo(body.repo)
        try:
            reporting.close_issue(body.repo, body.number)
        except RuntimeError as error:
            raise HTTPException(502, "GitHub didn't accept it, so the issue is still open. Try again, or close it on GitHub.") from error
        return {"closed": body.number}

    # --- + New question: the two roads ---

    @app.post("/api/new-question", status_code=201)
    def start_new_question(body: NewQuestionBody, request: Request,
                           allowed: Allowed = Depends(guard("sitting.create", "workspace"))):
        """
        Write it with the AI author (plan section 3.3): a sitting of its own,
        started straight away on the Planner, with no Concierge turn. Its
        first step makes the draft in the bank (a branch with the empty
        question); the description is the person's first message to the
        Planner. Answers the sitting's state, which names the sitting.
        With `conversation_id`, the sitting is added to that conversation of
        the chat panel (webapp/server/conversations.py; 409 while its own
        live sitting is working).

        With `change_path` (Change with the AI, 2026-10-30): the same road for
        a question already in the bank. Its draft is a fresh branch off main
        (agents/new_question.py's `change`), no issue is filed, and the
        description is what to change. Refused while the question already has
        a draft in progress: two drafts of one question can't both go in.

        Refused (422) with no AI key set up, before anything is made: the page
        then offers to write it by hand (found by the code reading for the UI
        restructure: the page preselected the AI road, and nothing here checked).
        """
        require(request, allowed.account, "bank.write", _bank_thing(request, allowed.account, body.bank_name))
        if not request.app.state.has_ai_key():
            raise HTTPException(422, new_question.NO_AI_KEY)
        if not modes.known(body.mode):
            raise HTTPException(422, f"There's no way of working called {body.mode!r}.")
        description = body.description.strip()
        if not description and not body.images and not body.materials:
            raise HTTPException(422, "Say what to change first." if body.change_path else "Describe the question first.")
        if description.startswith((NAVIGATION_MARKER, DECISION_MARKER)):
            raise HTTPException(422, "A description can't start with the interface's own markers ([[interface-…]]).")
        message = _with_riders(request, _bank_thing(request, allowed.account, body.bank_name), description, body.images, body.materials)
        if not message.strip():  # only images, and none with any text
            raise HTTPException(422, "Describe the question first.")
        # The file is named from what the person typed or, with only a photo, from
        # the photo's text: never from the block's own "[Image ...]" line.
        name_source = description or next((image.text for image in body.images if image.text.strip()), "")
        change = bool(body.change_path)
        if change:
            save_path = _question_to_change(request, allowed.workspace, body.bank_name, body.change_path)
        else:
            save_path = _new_question_path(request, allowed.workspace, body.bank_name, body.category, name_source)
        with joining_conversation(request, allowed.account, body.conversation_id) as conversation:
            # The one road (agents/work.py, issue #46): an item of one, followed by the batch's scheduler.
            started = work.start_question(work.Start(
                body.bank_name, save_path, message, mode="EDIT" if change else "NEW", change=change, go_on=body.go_on,
                title=name_source[:80], owner=(allowed.account.id, allowed.workspace.id),
                pipeline=body.mode if body.mode != modes.LIGHTNING else "",
                before_start=joined_by(request, conversation, name_source)), host=request.app.state.planners)
        return request.app.state.host.state(started.sitting)

    @app.post("/api/sittings/{sitting_id}/blank")
    def blank(sitting_id: str, body: BlankBody, request: Request,
              allowed: Allowed = Depends(guard("sitting.edit", "sitting"))):
        """
        Write it myself (plan section 3.3): a blank question on the sitting,
        for the editor, shaped as Moodle's form starts one. Nothing is
        written to the bank until Save draft or Add to bank.
        """
        require(request, allowed.account, "bank.read", _bank_thing(request, allowed.account, body.bank_name))
        try:
            taken = _taken_paths(request, allowed.workspace, body.bank_name)
            name = body.name
            if body.draft_path and not name.strip():
                # A draft holding only its plan has no name yet: its file names it, as To do does. It went
                # into the bank as "New question", which the form can't change (blind tester P6, 2026-10-31).
                stem = body.draft_path.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".", 1)[0]
                name = re.sub(r"[_-]+", " ", stem).strip().capitalize()
            made = new_question.blank_question(body.bank_name, body.category, name, taken)
            if body.draft_path:
                # The draft's own empty question, not a new file: only one an open draft holds.
                if not _browser(request, allowed.workspace).open_session_branches(body.bank_name).get(body.draft_path):
                    raise ValueError("That draft isn't open in this bank any more.")
                made["relative_path"] = body.draft_path
            if body.copy_path:
                made.update(new_question.as_copy(body.bank_name, body.copy_path, body.name, body.copy_commit))
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(422, str(exc)) from exc
        run = request.app.state.host.sitting(sitting_id).run
        run.log("user", "blank_question", f"A new question, written by hand: {made['relative_path']}",
                relative_path=made["relative_path"], xml=made["xml"], bank_name=body.bank_name,
                blank_sections=made["sections"], new_question=True, **({"copy_of": body.copy_path} if body.copy_path else {}))
        return {"seq": _last_record_seq(run, "blank_question"), "relative_path": made["relative_path"]}

    @app.get("/api/sittings/{sitting_id}/events")
    async def events(sitting_id: str, request: Request, after: int = 0,
                     last_event_id: Optional[str] = Header(default=None),
                     allowed: Allowed = Depends(guard("sitting.read", "sitting"))):
        """
        The sitting's events, as server-sent events (tech plan section 2.5).
        Each has its seq as its id; a reconnecting browser sends the last
        one it saw (Last-Event-ID) and gets exactly what came after, nothing
        lost or doubled. `after` does the same for a page that already
        holds events. The thinking in flight comes as "live_thinking"
        events WITHOUT an id: it is replaced, not kept, so a resume never
        asks for it back. An over sitting with nothing new answers 204,
        which tells a browser's EventSource to stop reconnecting.
        """
        host = request.app.state.host
        if last_event_id and last_event_id.strip().isdigit():
            after = int(last_event_id.strip())
        if host.state(sitting_id)["state"] in ENDED_STATES and not any(
            project_event(event) for event in host.events_after(sitting_id, after)
        ):
            return Response(status_code=204)
        return StreamingResponse(
            _event_stream(request, host, sitting_id, after, stream_seconds, keepalive_seconds),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # --- a question on a record, and hand edits of it ---

    @app.get("/api/sittings/{sitting_id}/records/{seq}/xml")
    def record_xml(sitting_id: str, seq: int, request: Request,
                   allowed: Allowed = Depends(guard("sitting.read", "sitting"))):
        record = _question_record(request, sitting_id, seq)
        return Response(record["xml"], media_type="application/xml")

    @app.get("/api/sittings/{sitting_id}/records/{seq}/fields")
    def record_fields(sitting_id: str, seq: int, request: Request,
                      allowed: Allowed = Depends(guard("sitting.read", "sitting"))):
        """
        The question on record `seq` as the editor's sections, plus what the
        editor shows read-only (`settings`) and which version it is: a
        bank version (`version_number` of `version_count`), a draft on a
        branch (`branch_name`), or just added (`added`). `version_count`
        is as the preview put it, a draft included.
        """
        record = _question_record(request, sitting_id, seq)
        editor = _editor_for(record, seq)
        sections = [{"label": label, "body": body} for label, body in zip(editor["labels"], editor["values"])]
        if record.get("blank_sections"):
            # A blank question shows Moodle's empty form, not what an edit is grafted onto (agents/new_question.py).
            sections = record["blank_sections"]
        sections = [*sections, *({"label": label, "body": text} for label, text in question_details.details_of(record["xml"]).items())]
        return {"relative_path": record.get("relative_path"), "bank_name": record.get("bank_name"),
                "event": record.get("event"), "branch_name": record.get("branch_name"),
                "version_number": record.get("version_number"), "version_count": record.get("version_count"),
                "new_question": bool(record.get("new_question")),
                "sections": sections, "settings": question_settings(record["xml"])}

    @app.post("/api/sittings/{sitting_id}/preview")
    def preview(sitting_id: str, body: PreviewBody, request: Request,
                allowed: Allowed = Depends(guard("sitting.edit", "sitting"))):
        """
        One version of a bank question on the sitting's transcript, for the
        preview: no issue, branch, PR or worktree. Answers {seq}, the record.

        With `prepare` (2026-11-10), also what /api/preview/prepare and the
        first /api/preview/render would answer, {prepared, render}: a
        question's page then opens its preview in one request instead of
        three in a row (preview.py's open_for_preview says why). Checked as
        those routes are: the preview's own permission, this machine only.
        """
        require(request, allowed.account, "bank.read", _bank_thing(request, allowed.account, body.bank_name))
        if body.prepare:
            from_this_machine(request)
            require(request, allowed.account, "preview.use", Thing("workspace", allowed.workspace.id, allowed.workspace.id))
        sitting = request.app.state.host.sitting(sitting_id)
        browser = _browser(request, allowed.workspace)
        try:
            versions = browser.versions(body.bank_name, body.relative_path)
            index = next((i for i, v in enumerate(versions) if v.commit == body.commit), -1) if body.commit else body.index
            if body.commit and index < 0:
                raise HTTPException(409, "That version isn't there any more. Open the question again.")
            if not 0 <= index < len(versions):
                raise HTTPException(422, f"That question has {len(versions)} version(s); there is no number {index}.")
            browser.preview_version(sitting.run, body.bank_name, body.relative_path, versions, index)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(422, f"Couldn't open that version: {exc}") from exc
        sitting.previewed = (body.bank_name, body.relative_path, version_note_label(versions, index))
        seq = _last_record_seq(sitting.run, "question_preview")
        if not body.prepare:
            return {"seq": seq}
        xml = _question_record(request, sitting_id, seq)["xml"]
        return {"seq": seq, **open_for_preview(request.app, allowed.workspace.id, xml, body.language)}

    @app.post("/api/sittings/{sitting_id}/edits/build")
    def build_edit(sitting_id: str, body: EditBody, request: Request,
                   allowed: Allowed = Depends(guard("sitting.edit", "sitting"))):
        """
        The edit as XML, for the preview: not saved. `new_sections`: the
        sections the question text's tags now call for that the edit doesn't
        have yet (an [[input:ans2]] with no INPUT ans2), pre-filled the way
        Moodle starts them, for the page to add.
        """
        editor = _edited(request, sitting_id, body)
        built = preview_edit(editor)
        if built is None:
            raise HTTPException(422, _status(editor)["message"])
        sections = [EditableSection(label=s.label, body=s.body) for s in body.sections]
        return {"xml": built["xml"], "status": _status(editor),
                "new_sections": [{"label": s.label, "body": s.body} for s in sections_for_new_tags(sections)]}

    @app.post("/api/sittings/{sitting_id}/edits/validate")
    def validate(sitting_id: str, body: EditBody, request: Request,
                 allowed: Allowed = Depends(guard("sitting.edit", "sitting"))):
        """
        "Check with STACK": one STACK-API check of the edit, the same check a
        build round runs (the question builds, its question tests run).
        `passed`; `unreachable` when STACK didn't answer; STACK's `messages`
        when it failed; `observations`: question tests expecting less than
        full marks whose mark differed (they don't fail the check); once it
        passes, the `variants` it deploys and which come out `alike`.
        """
        from agents.seed_choice import variants_shown
        editor = _edited(request, sitting_id, body)
        try:
            xml = edited_xml(editor)
        except ValueError as exc:
            raise HTTPException(422, f"Can't build this edit: {exc}") from exc
        checked = _check(xml)
        return {**checked, **(variants_shown(xml, editor_store.StackApiClient()) if checked["passed"] else {"variants": [], "alike": []})}

    @app.post("/api/sittings/{sitting_id}/edits/ready")
    def ready_to_add(sitting_id: str, body: EditBody, request: Request,
                     allowed: Allowed = Depends(guard("sitting.edit", "sitting"))):
        """Add to bank's check of this edit, made while the person is still reading it: nothing is written; Add to bank then uses it."""
        try:
            xml = edited_xml(_edited(request, sitting_id, body))
            check = _check_to_add(xml)
        except ValueError as exc:
            raise HTTPException(422, f"Can't build this edit: {exc}") from exc
        return {**{k: check[k] for k in ("passed", "unreachable", "messages", "failing_tests")}, "tests": passing(check.get("tried"), xml)}

    @app.post("/api/sittings/{sitting_id}/edits/save")
    def save(sitting_id: str, body: SaveBody, request: Request,
             allowed: Allowed = Depends(guard("sitting.edit", "sitting"))):
        """
        Commit the edit. When there is a choice to make (several branches,
        or a different version where it would go), 409 with the options;
        the page asks the person and sends their choice.
        """
        sitting = request.app.state.host.sitting(sitting_id)
        blocked = save_blocked(sitting.run)
        if blocked:
            raise HTTPException(409, blocked)
        editor = _edited(request, sitting_id, body)
        built = built_edit(editor)
        if built is None:
            status = _status(editor)
            if status["kind"] == "error":
                raise HTTPException(422, status["message"])
            return {"saved": False, "status": status}
        xml, new_fields_text = built
        record, path = editor["record"], editor["relative_path"]
        try:
            options, from_record = save_targets(record, path, editor["base_xml"])
        except SaveError as exc:
            raise HTTPException(422, str(exc)) from exc
        target = _save_target(options, editor["base_xml"], body.choice, new_file=bool(record.get("new_question")))
        # The conversation on this draft, not the editor's own idle sitting (issue #63).
        refused = hand_edit_refused(request.app.state.host.list(allowed.workspace.id), target.branch_name, but=sitting_id)
        if refused:
            raise HTTPException(409, refused)
        try:
            session = commit_hand_edit(sitting.run, record, target, from_record, path, xml,
                                       editor["base_fields_text"], new_fields_text, log=False)
        except SaveError as exc:
            raise HTTPException(422, str(exc)) from exc
        _forget_drafts(request, allowed.workspace, record)
        return {"saved": True, "branch_name": session.branch_name, "pr_url": session.pr_url,
                "seq": _last_record_seq(sitting.run, "human_edit")}

    @app.post("/api/sittings/{sitting_id}/edits/add")
    def add(sitting_id: str, body: AddBody, request: Request,
            allowed: Allowed = Depends(guard("sitting.edit", "sitting"))):
        """
        "Add to bank" (plan section 3.3): the edit, or the draft it was
        opened from, becomes the bank's current version. A clear-cut
        decision the SERVER checks: the question is checked with STACK here,
        whatever the page last saw, and nothing is added unless it passes.
        Before that, a question with no text for the student (only its answer
        boxes and feedback tags, as the blank form starts) is refused too.
        Then the edit is committed (when there is one) and its branch merged
        into main. 409 with the options when there is a choice to make, as
        for a save.
        """
        sitting = request.app.state.host.sitting(sitting_id)
        blocked = save_blocked(sitting.run)
        if blocked:
            raise HTTPException(409, blocked)
        editor = _edited(request, sitting_id, body)
        built = built_edit(editor)
        if built is None and _status(editor)["kind"] == "error":
            raise HTTPException(422, _status(editor)["message"])
        xml = built[0] if built else editor["base_xml"]
        if not new_question.has_question_text(xml):
            # The walk of 2026-10-30 put an untouched blank question in the bank: it built and
            # STACK passed it, since answer boxes and a tree are all a question needs to run.
            raise HTTPException(422, "A question needs its text before it goes in your bank. Nothing was changed.")
        check = _check_to_add(xml)
        if check["unreachable"]:
            raise HTTPException(503, "STACK isn't answering, so the question can't be checked before it goes in "
                                     "your bank. Nothing was changed.")
        if not check["passed"]:
            raise HTTPException(422, "STACK's check didn't pass, so it wasn't added to your bank. Nothing was "
                                     "changed. STACK says: " + " ".join(check["messages"]))
        if check["failing_tests"] and not body.anyway:
            raise HTTPException(409, {"message": f"{own_tests.REFUSAL} Fix the test or the question here, or add "
                                                 "it anyway if you know why. Nothing was changed.",
                                      "problems": check["failing_tests"], "anyway": True})
        record, path = editor["record"], editor["relative_path"]
        try:
            options, from_record = save_targets(record, path, editor["base_xml"])
        except SaveError as exc:
            raise HTTPException(422, str(exc)) from exc
        if (built is None and len(options) == 1 and options[0].branch_name
                and not based_on_current(editor["base_xml"], options[0].current_xml)):
            # Nothing typed, and the draft moved on (its author's second look, another window): the choice "replace the version
            # there with mine" was offered and then refused (tester T42, 2026-12-31). The page puts the draft as it is now on show.
            raise HTTPException(409, {"message": "This question's draft holds a different version from the one open here, so nothing was "
                                                 "added. The draft as it is now is on this page: look at it, then press Add to bank again.", "moved": True})
        target = _save_target(options, editor["base_xml"], body.choice, new_file=bool(record.get("new_question")))
        # No Add to bank behind the back of a conversation on this draft (issue #63).
        refused = hand_edit_refused(request.app.state.host.list(allowed.workspace.id), target.branch_name,
                                    but=sitting_id, adding=True)
        if refused:
            raise HTTPException(409, refused)
        # An older version opened and added as it is, into the bank itself: it becomes the current
        # version again (the walk round of 2026-10-30: the editor said "no change from the bank's
        # version" and couldn't put it back). The person said yes to replacing the current one in
        # the "different version" choice; the change is from the current version to this one.
        restoring = built is None and target.branch_name is None and not based_on_current(editor["base_xml"], target.current_xml)
        if built is None and not restoring and not based_on_current(editor["base_xml"], target.current_xml):
            # With no edit, what would go in is whatever the draft holds now, not the
            # version just checked: refuse rather than add something STACK never saw
            # (found by the review of 2026-10-07).
            raise HTTPException(422, "The draft holds a different version from the one you opened, so it wasn't "
                                     "added. Open the draft from the question's page to see it, then add it from there.")
        edit = ((editor["base_fields_text"], built[1]) if built
                else (fields_text_from_xml(target.current_xml), editor["base_fields_text"]) if restoring else None)
        # Changed by hand: once it is in, the page asks whether its description wants a small change.
        checks = description_checks(record.get("bank_name"), [path], target.branch_name, by_hand=edit is not None)
        try:
            add_to_bank(sitting.run, record, target, from_record, path, xml, edit=edit, log=False)
        except MergeFailed as exc:
            # The draft is safe on its branch; the page reopens it from the bank.
            _forget_drafts(request, allowed.workspace, record)
            raise HTTPException(422, {"message": str(exc), "committed": exc.committed,
                                      "technical": exc.technical}) from exc
        except SaveError as exc:
            raise HTTPException(422, str(exc)) from exc
        _browser(request, allowed.workspace).forget()
        return {"added": True, "seq": _last_record_seq(sitting.run, "added_to_bank"), **checks}

    @app.post("/api/sittings/{sitting_id}/edits/export")
    def export(sitting_id: str, body: EditBody, request: Request,
               allowed: Allowed = Depends(guard("sitting.edit", "sitting"))):
        """The edit, saved or not, as a Moodle-importable file the browser downloads."""
        editor = _edited(request, sitting_id, body)
        if not editor.get("relative_path"):
            raise HTTPException(422, "This question doesn't say which file it is, so it can't be exported.")
        try:
            filename, content = import_safe_file(editor["relative_path"], edited_xml(editor))
        except ValueError as exc:
            raise HTTPException(422, f"Can't export this edit: {exc}") from exc
        content = bank_settings.apply(content, _bank_settings_of(request, editor["record"].get("bank_name")))
        return Response(content, media_type="application/xml",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})

    # --- banks (preview only) ---

    @app.get("/api/banks")
    def banks(request: Request, allowed: Allowed = Depends(guard("bank.list", "workspace"))):
        """Each bank with its layout: "gitsync" banks reach Moodle through gitsync, so a question's road ends at "In Moodle"."""
        browser = _browser(request, allowed.workspace)
        return {"banks": [{"name": name, "layout": browser.layout(name)}
                          for name in _bank_names(request, allowed.workspace)]}

    @app.get("/api/banks/{bank_name}/questions")
    def questions(bank_name: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        Each question with what the list shows: idnumber, tags, title,
        category (to group by), how many versions it has on main and when
        it last changed (None when unknown), its open session branches, and
        whether this exact version was reviewed (agents/question_review.py, #28).
        """
        browser = _browser(request, allowed.workspace)
        try:
            paths = browser.questions(bank_name)
            identities = browser.identities(bank_name)
            details = browser.details(bank_name)
            histories = browser.histories(bank_name)
            open_branches = browser.open_session_branches(bank_name)
            reviews = browser.reviews(bank_name)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc
        listed = []
        for path in paths:
            idnumber, tags = identities.get(path, ("", []))
            detail = details.get(path, {})
            version_count, changed = histories.get(path, (None, None))
            listed.append({"path": path, "idnumber": idnumber, "tags": list(tags or []),
                           "title": detail.get("title", ""), "category": detail.get("category", ""),
                           "version_count": version_count, "changed": changed, "variants": detail.get("variants"),
                           "open_branches": open_branches.get(path, []),
                           # Whether this exact version was approved (agents/question_review.py, #28).
                           "review": reviews.get(path, {"state": "never", "by": [], "when": None})})
        return {"questions": listed}

    @app.get("/api/banks/{bank_name}/checked")
    def checked(bank_name: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        The questions STACK has checked as they stand in the bank, and what it made of each (agents/checked_marks.py). Apart
        from /questions: the page asks again while checks go on, and this reads a file only.
        """
        try:
            return {"checked": _browser(request, allowed.workspace).checked(bank_name)}
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc

    @app.get("/api/banks/{bank_name}/versions")
    def versions(bank_name: str, path: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        The question's versions, newest first: the bank's own (on main),
        numbered as Moodle numbers them (v1 the oldest), and above them the
        commits of its one open draft, if any (`draft`: saved, not yet in the
        bank), numbered on from the bank's. `latest` marks the bank's
        current version, never a draft. `index` is the place in this list,
        which /preview takes.
        """
        try:
            found = _browser(request, allowed.workspace).versions(bank_name, path)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the question's versions: {exc}") from exc
        return {"versions": listed_versions(found)}

    @app.get("/api/banks/{bank_name}/versions/changes")
    def version_changes(bank_name: str, path: str, request: Request, index: int = -1, commit: str = "",
                        allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        What is different between the version `commit` (or at `index`, its place in /versions) and the one before it: for a draft, the
        bank's current one. {"number", "against", "parts", "others"} (agents/version_changes.py).
        """
        from agents.question_bank import read_version_xml
        from agents.version_changes import changes
        try:
            found = _browser(request, allowed.workspace).versions(bank_name, path)
            listed = listed_versions(found)
            index = next((v["index"] for v in listed if v["commit"] == commit), -1) if commit else index
            if not 0 <= index < len(listed):
                raise HTTPException(404, "That version isn't there any more. Open the question again.")
            before = next((v for v in listed[index + 1:] if not v["draft"]), None)
            if before is None:
                raise HTTPException(404, "It is the first version: there is nothing before it.")
            bank = resolve_bank(bank_name)
            read = [read_version_xml(found[i], path, bank_root=bank.path, layout=bank.layout) for i in (before["index"], index)]
            return {"number": listed[index]["number"], "against": before["number"], **changes(*read)}
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't compare the two versions: {exc}") from exc

    @app.post("/api/banks/{bank_name}/review")
    def review(bank_name: str, body: ReviewBody, request: Request, allowed: Allowed = Depends(guard("bank.write", "bank"))):
        """
        Mark as reviewed (issue #28): the person approves the bank's current version of a question already
        in the bank. One commit to main, as the person (agents/app_service.py's mark_reviewed). 409 when the
        question changed since the page showed it; 422 when it can't be read; 502 when GitHub refuses.
        """
        try:
            done = mark_reviewed(bank_name, body.path, body.seen_versions)
        except ReviewChanged as exc:
            raise HTTPException(409, str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(502, "GitHub didn't take the mark, so nothing was changed. Check your connection "
                                     f"and that you can work on this bank, then try again. ({exc})") from exc
        _browser(request, allowed.workspace).forget()  # the list reads the new mark
        return {"review": done}

    @app.post("/api/banks/{bank_name}/restore")
    def restore(bank_name: str, body: RestoreBody, allowed: Allowed = Depends(guard("bank.write", "bank"))):
        """
        Restore this version, on an older version's page (2026-12-28; a blind tester asked for it): the question's
        draft, made when there is none, holds that version again; the bank keeps its own until Add to bank. The same
        work as the Guide's put_back. 409 in words (several drafts, an assistant at work on it, nothing to change).
        """
        try:
            return {"branch": guide_work.restore(body.path, body.version, resolve_bank(bank_name))}
        except ValueError as exc:
            raise HTTPException(409, f"Nothing was restored: {exc}") from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"GitHub didn't take the draft, so nothing was restored. ({exc})") from exc

    @app.post("/api/banks/{bank_name}/refresh")
    def refresh(bank_name: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """Forget what was listed: the next read downloads the banks again (the refresh button)."""
        browser = _browser(request, allowed.workspace)
        browser.forget()
        if hasattr(browser, "forget_open_sessions"):  # its drafts too: one just added is no draft any more
            browser.forget_open_sessions(bank_name)
        return {"refreshed": True}

    @app.post("/api/banks/{bank_name}/ready", dependencies=[Depends(from_this_machine)])
    def ready(bank_name: str, body: ReadyBody, request: Request,
              allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        Questions got ready to show before they are opened (at most
        READY_AT_ONCE paths): for each, its versions as /versions lists
        them, the commit a page opens first (the bank's newest), and what
        that version's opening answers (prepared, and its first variant's
        render). {stack_local, stack_failed, questions: {path: ...}}; with
        no paths, only stack_local: STACK runs on this machine, so the page
        goes on to the whole bank. The page's background queue asks a few
        at a time (preview/readyQueue.ts); preview.py's make_ready says why.
        Checked as the opening is: the preview's own permission, this machine.
        """
        require(request, allowed.account, "preview.use", Thing("workspace", allowed.workspace.id, allowed.workspace.id))
        browser = _browser(request, allowed.workspace)

        def reader(path: str):
            def read():
                versions, first, xml = browser.opened_first(bank_name, path)
                return listed_versions(versions), first.commit, xml
            return read

        paths = list(dict.fromkeys(body.paths))[:READY_AT_ONCE]
        made = make_ready(request.app, allowed.workspace.id, ((path, reader(path)) for path in paths), body.language)
        return {"stack_local": stack_is_local(request.app.state.stack_api), **made}

    # --- quizzes (agents/quiz.py, session 4): shown, not edited (the editing screen is deferred) ---

    def _quiz_bank(request: Request, workspace, bank_name: str) -> tuple:
        """(the bank's clone, its layout): every quiz read takes the layout (CLAUDE.md, "Two layouts")."""
        return request.app.state.bank_root(bank_name), _browser(request, workspace).layout(bank_name)

    @app.get("/api/banks/{bank_name}/quizzes")
    def bank_quizzes(bank_name: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """The bank's quizzes: on its main, in an open draft (a pull request), or both."""
        root, layout = _quiz_bank(request, allowed.workspace, bank_name)
        try:
            listed = quizzes.list_quizzes(bank_root=root, layout=layout)
        except (RuntimeError, ValueError) as exc:
            raise HTTPException(502, f"Couldn't read the bank's quizzes: {exc}") from exc
        return {"quizzes": [{"stem": q.stem, "name": q.name, "on_main": q.on_main, "draft": q.draft} for q in listed]}

    def _quiz_or_404(root: str, layout: str, stem: str) -> tuple:
        try:
            return quizzes.read_quiz(stem, bank_root=root, layout=layout)
        except quizzes.QuizNotFound as exc:
            raise HTTPException(404, f"There's no quiz '{stem}' in this bank.") from exc
        except ValueError as exc:  # a file that isn't a quiz gitsync could read
            raise HTTPException(422, f"This quiz's files can't be read: {exc}") from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"Couldn't read the quiz: {exc}") from exc

    @app.get("/api/banks/{bank_name}/quizzes/{stem}")
    def bank_quiz(bank_name: str, stem: str, request: Request, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        One quiz as its page shows it: its open draft's version when there is
        one, else the bank's. Each slot with the question's title, the
        settings in Moodle's words, and what keeps it from being built.
        `on_main`: the bank has it too, so a draft holds changes to it.
        """
        root, layout = _quiz_bank(request, allowed.workspace, bank_name)
        quiz, draft = _quiz_or_404(root, layout, stem)
        titles = {path: detail.get("title", "") for path, detail in
                  _browser(request, allowed.workspace).details(bank_name).items()}
        problems = quizzes.check_quiz(quiz, root, layout, ref=f"origin/{draft['branch']}" if draft else "origin/main")
        slots = []
        for slot in quiz.slots_in_order():
            if isinstance(slot, quizzes.QuizQuestion):
                slots.append({"slot": slot.slot, "page": slot.page, "maxmark": slot.maxmark, "kind": "question",
                              "question": slot.question, "title": titles.get(slot.question, ""),
                              "in_quiz_folder": slot.in_quiz_folder, "requireprevious": slot.requireprevious})
            else:
                slots.append({"slot": slot.slot, "page": slot.page, "maxmark": slot.maxmark, "kind": "random",
                              "category": slot.category, "randomcount": slot.randomcount,
                              "includesubcategories": slot.includesubcategories})
        return {
            "stem": quiz.stem, "name": quiz.name, "intro": quiz.intro, "draft": draft, "layout": layout,
            # In the bank already (its draft, if any, holds changes): the page then says "changes in a draft".
            "on_main": quiz.stem in quizzes._quiz_stems_on_ref("origin/main", root, layout),
            "files": [quizzes.quiz_file_path(quiz.stem, layout), quizzes.settings_file_path(quiz.stem, layout)],
            "slots": slots,
            "sections": [{"firstslot": s.firstslot, "heading": s.heading, "shufflequestions": s.shufflequestions}
                         for s in quiz.sections],
            "feedback": [{"feedbacktext": b.feedbacktext, "mingrade": b.mingrade, "maxgrade": b.maxgrade}
                         for b in quiz.feedback],
            "settings": [{"label": label, "value": value} for label, value in quizzes.settings_rows(quiz)],
            "problems": problems,
            "edit": _quiz_for_editing(quiz, titles),
        }

    def _quiz_for_editing(quiz, titles: dict) -> dict:
        """
        The quiz as the editing screen starts from: the shape save_quiz takes
        (quiz_as_request), with every setting filled in, not only the changed
        ones, so each box of the form shows its value; each question with its title.
        """
        request = quizzes.quiz_as_request(quiz)
        request["settings"] = {k: v for k, v in quizzes.settings_file(quiz).items() if k != "randomslots"}
        for slot in request["slots"]:
            if "question" in slot:
                slot["title"] = titles.get(slot["question"], "")
        return request

    @app.get("/api/banks/{bank_name}/quiz-form")
    def bank_quiz_form(bank_name: str, allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """What the quiz editor's boxes offer, in Moodle's words, and a new quiz's settings (Moodle's defaults)."""
        return {
            "behaviours": quizzes.BEHAVIOURS,
            "grade_methods": {str(k): v for k, v in quizzes.GRADE_METHODS.items()},
            "overdue_handling": quizzes.OVERDUE_HANDLING,
            "review_fields": quizzes.REVIEW_FIELDS,
            "review_times": quizzes.REVIEW_TIMES,
            "defaults": {k: v for k, v in quizzes.settings_file(quizzes.Quiz(name="new")).items() if k != "randomslots"},
        }

    def _save_quiz_by_hand(request: Request, workspace, bank_name: str, body: dict, stem: str = "") -> dict:
        """
        A save from the quiz editor: the same checks and the same draft as the
        Concierge's save_quiz (one branch and pull request per quiz). The person
        pressed Save, which is the asking (CLAUDE.md's standing rule).
        """
        root, layout = _quiz_bank(request, workspace, bank_name)
        fields = {k: body[k] for k in ("sections", "settings", "intro", "grade", "navmethod", "questionsperpage",
                                       "feedback", "introformat") if k in body}
        # A question's "title" is only shown (_quiz_for_editing adds it): what the editor was given, it may send back.
        slots = [{k: v for k, v in s.items() if k != "title"} if isinstance(s, dict) else s for s in body.get("slots") or []]
        try:
            quiz = quizzes.quiz_from_request(str(body.get("name") or ""), slots, stem=stem, **fields)
            saved = quizzes.save_quiz_draft(quiz, bank_root=root, layout=layout, is_new=not stem,
                                            message=f"{'Change' if stem else 'Make'} the quiz \"{quiz.name}\" by hand")
        except quizzes.QuizProblems as exc:
            raise HTTPException(422, {"message": "This quiz can't be saved as it is.", "problems": exc.problems}) from exc
        except ValueError as exc:
            raise HTTPException(422, {"message": "This quiz can't be saved as it is.", "problems": [str(exc)]}) from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"Couldn't save the quiz on GitHub: {exc}") from exc
        return {"stem": quiz.stem, "number": saved["number"], "url": saved["url"], "branch": saved["branch"],
                "changed": saved["changed"]}

    @app.post("/api/banks/{bank_name}/quizzes")
    def new_bank_quiz(bank_name: str, request: Request, body: dict = Body(...),
                      allowed: Allowed = Depends(guard("bank.write", "bank"))):
        """A new quiz from the editor: its draft and pull request. Refused when one with its file name exists."""
        return _save_quiz_by_hand(request, allowed.workspace, bank_name, body)

    @app.put("/api/banks/{bank_name}/quizzes/{stem}")
    def change_bank_quiz(bank_name: str, stem: str, request: Request, body: dict = Body(...),
                         allowed: Allowed = Depends(guard("bank.write", "bank"))):
        """A change from the editor, the whole quiz each time: on its draft, opened or added to."""
        return _save_quiz_by_hand(request, allowed.workspace, bank_name, body, stem=stem)

    @app.get("/api/banks/{bank_name}/quizzes/{stem}/export")
    def bank_quiz_export(bank_name: str, stem: str, part: str, request: Request,
                         allowed: Allowed = Depends(guard("bank.read", "bank"))):
        """
        A download for Moodle: `part=xml`, the questions as one import-safe
        Moodle XML file; `part=steps`, the steps to build the quiz by hand.
        The quiz as its page shows it; the questions as on the bank's main.
        """
        if part not in ("xml", "steps"):
            raise HTTPException(422, "Ask for part=xml or part=steps.")
        root, layout = _quiz_bank(request, allowed.workspace, bank_name)
        quiz, draft = _quiz_or_404(root, layout, stem)
        try:
            export = quizzes.export_quiz(quiz, bank_root=root, layout=layout,
                                         ref=f"origin/{draft['branch']}" if draft else "origin/main")
        except ValueError as exc:  # QuizProblems among them: said in plain words
            raise HTTPException(422, f"This quiz can't be exported yet: {exc}") from exc
        except RuntimeError as exc:
            raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc
        if part == "xml":
            xml = bank_settings.apply(export.xml, bank_settings.settings_for(root))
            return Response(xml, media_type="application/xml",
                            headers={"Content-Disposition": f'attachment; filename="{export.xml_filename}"'})
        return Response(export.checklist, media_type="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{export.checklist_filename}"'})

    # --- the STACK preview (webapp/server/preview.py) ---

    app.include_router(preview_routes(guard, require, _question_record))
    app.include_router(stackjs_routes())

    # --- the editor's forms (webapp/server/editor.py) ---

    app.include_router(form_routes(guard))
    app.include_router(batch_routes(guard))
    app.include_router(document_routes(guard))  # questions made from a document (agents/document_run.py)
    app.include_router(set_routes(guard))  # a set of questions made together (agents/question_set.py)
    app.include_router(pipeline_routes(guard))  # a person's own pipelines (agents/my_pipelines.py)
    app.include_router(analysis_routes(guard))  # a bank's questions looked at as a set (agents/analysis_run.py)

    # --- a question's plan, edited by hand (webapp/server/plan_routes.py) ---

    app.include_router(plan_routes(guard, _browser))
    app.include_router(description_routes(guard))  # after a hand edit is added: its description, checked
    app.include_router(bank_admin_routes(guard, _browser))  # moving and deleting questions by hand
    app.include_router(bring_in_routes(guard, _browser))  # questions from a Moodle file (agents/bring_in.py)

    # --- requests and drafts: the bank's GitHub issues and pull requests (webapp/server/requests_routes.py) ---

    app.include_router(requests_routes(guard, _browser, _new_question_path, _check_to_add))

    # --- Moodle: questions downloaded for import, and the import page (webapp/server/moodle_routes.py) ---

    app.include_router(moodle_routes(guard, _browser))

    # --- questions on paper (webapp/server/sheet_routes.py) ---

    app.include_router(sheet_routes(guard, _browser))

    # --- a bank's Overview: its description, activity and people (webapp/server/overview_routes.py) ---

    app.include_router(overview_routes(guard))

    # --- a question's Community or Private choice, and its contribution to the open bank (webapp/server/sharing_routes.py) ---

    app.include_router(sharing_routes(guard, _browser))

    # --- the chat panel's conversations (webapp/server/conversations.py) ---

    app.include_router(conversations_routes(guard, _with_riders, MessageBody))

    # --- the app's documentation (issue #47): mounted before the desktop app's pages take "/" ---

    app.mount("/help", _Help(directory=HELP_DIR, html=True, check_dir=False), name="help")

    # The open bank (agents/open_bank.py): copied, or updated if a day old, in the background as the server
    # starts, so it is there by the first plan. Nothing waits for it.
    from agents import open_bank
    open_bank.refresh_in_background()
    # And the community banks beside it (agents/community_banks.py), the same way.
    from agents import community_banks
    community_banks.refresh_in_background()
    # And the plans they hold, indexed in the background now and kept up to date, so the first search
    # doesn't wait seconds for the index (agents/similar_questions.py).
    from agents import similar_questions
    similar_questions.watch_in_background()

    return app


# --- Helpers for the routes ----------------------------------------------------------


async def _event_stream(request: Request, host: RunHost, sitting_id: str, after: int,
                        stream_seconds: float, keepalive_seconds: float):
    """
    The events after `after`, then each new one as it comes, until the
    sitting is over, the browser leaves, or `stream_seconds` pass (the
    browser then reconnects from its last id). While the stream is open the
    tab is attached to the sitting; leaving never stops the sitting.
    """
    sitting = host.sitting(sitting_id)
    with sitting.lock:
        sitting.attached += 1
    try:
        deadline = time.monotonic() + stream_seconds
        live_version, draft = None, []
        # Come back within a second, not the browser's default 3-5: closing every
        # `stream_seconds` is routine, and the page shows a gap only if it lasts.
        yield format_sse_event(retry=RECONNECT_MILLISECONDS)
        while True:
            for event in host.events_after(sitting_id, after):
                after = event.seq
                item = project_event(event, host.crash_text(sitting_id) if event.kind == ERROR else "")
                if item is not None:
                    yield format_sse_event(data_str=json.dumps(item), event=event.kind, id=str(event.seq))
                if event.kind == FINISHED:
                    return
            version, live = host.live_thinking(sitting_id)
            if version != live_version:
                # On connecting with nothing in flight there is nothing to clear.
                if live is not None or live_version is not None:
                    yield format_sse_event(data_str=json.dumps(live), event="live_thinking")
                live_version = version
                written = host.live_draft(sitting_id)
                if written != draft:
                    draft = written
                    yield format_sse_event(data_str=json.dumps(draft), event="live_draft")
            remaining = deadline - time.monotonic()
            if remaining <= 0 or await request.is_disconnected():
                return
            news = await anyio.to_thread.run_sync(
                host.wait_for_news, sitting_id, after, live_version, min(keepalive_seconds, remaining),
            )
            if not news:
                yield format_sse_event(comment="keep-alive")
    finally:
        with sitting.lock:
            sitting.attached -= 1


def _taken_paths(request: Request, workspace: Workspace, bank_name: str) -> set:
    """
    The question paths a new question's name must not repeat: the bank's own,
    and those only in an open draft (a new question not added yet). Found by
    the review of 2026-10-07: two new questions with the same description got
    the same path, and the second's merge would conflict.
    """
    browser = _browser(request, workspace)
    taken = set(browser.questions(bank_name))
    if hasattr(browser, "open_session_branches"):
        taken |= set(browser.open_session_branches(bank_name))
    return taken


def _new_question_path(request: Request, workspace: Workspace, bank_name: str, category: str, description: str) -> str:
    """Where a New question's draft goes: its category's folders and a file name from its description (agents/new_question.py)."""
    try:
        taken = _taken_paths(request, workspace, bank_name)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc
    names = {path.replace("\\", "/").rsplit("/", 1)[-1] for path in taken}
    try:
        return new_question.save_path_for(category, new_question.file_name_for(description, names, from_description=True))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


def _question_to_change(request: Request, workspace: Workspace, bank_name: str, path: str) -> str:
    """
    The question Change with the AI works on: one on the bank's main (422
    otherwise), with no draft open on it (409: a second draft of the same
    question could never go in beside the first). Answers its path.
    """
    browser = _browser(request, workspace)
    try:
        in_bank = path in browser.questions(bank_name)
        open_drafts = browser.open_session_branches(bank_name).get(path, [])
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(502, f"Couldn't read the bank: {exc}") from exc
    if not in_bank:
        raise HTTPException(422, "That question isn't in your bank, so there's nothing to change. Nothing was started.")
    if open_drafts:
        raise HTTPException(409, "This question already has a draft in progress. Carry on with that draft "
                                 "(To do › In progress), or add it to your bank first. Nothing was started.")
    return path


def _question_record(request: Request, sitting_id: str, seq: int) -> dict:
    """The record at `seq` on the sitting, which must carry a question: looked up here, never taken from the page."""
    record = request.app.state.host.record(sitting_id, seq)
    if record is None or not record.get("xml"):
        raise HTTPException(404, "That event carries no question.")
    return record


def _editor_for(record: dict, seq: int) -> dict:
    """An editor store (agents/editor_store.py) loaded from the record; 422 for a question not editable by hand."""
    try:
        return new_editor(record, draft_number=seq)
    except ValueError as exc:
        raise HTTPException(422, f"This question can't be edited here: {exc}") from exc


def _bank_settings_of(request: Request, bank_name: Optional[str]) -> dict:
    """The settings of the bank named `bank_name` (agents/bank_settings.py); the defaults, which change nothing, for none."""
    if not bank_name:
        return dict(bank_settings.DEFAULTS)
    try:
        return bank_settings.settings_for(request.app.state.bank_root(bank_name))
    except (RuntimeError, ValueError, KeyError):
        return dict(bank_settings.DEFAULTS)   # a bank no longer set up: the file as the editor has it


def _edited(request: Request, sitting_id: str, body: EditBody) -> dict:
    """The editor store for record `body.seq`, holding the page's sections."""
    editor = _editor_for(_question_record(request, sitting_id, body.seq), body.seq)
    # Its tags, ID number, variants... aren't sections of the question's fields: they go in the file (agents/question_details.py).
    editor["details"] = {section.label: section.body for section in body.sections if section.label in question_details.LABELS}
    sections = [section for section in body.sections if section.label not in question_details.LABELS]
    editor["labels"] = [section.label for section in sections]
    editor["values"] = [section.body for section in sections]
    editor["extra"] = body.extra
    editor["a_copy"] = bool(_question_record(request, sitting_id, body.seq).get("copy_of"))
    return editor


def _status(editor: dict) -> dict:
    status = editor.get("status") or ("info", "")
    return {"kind": status[0], "message": status[1]}


_SEED = re.compile(r"^Seed (\S+): ")


def _in_short(messages: list) -> list:
    """
    STACK's messages for the person who wrote the question: the first variant that fails in full, the others counted (the table
    under them shows each), without the marks of a web page in them. An assistant still reads them all, as they are.
    """
    first, others, seeds, tidy = None, 0, 0, []
    for message in messages:
        seed = _SEED.match(message)
        if seed:
            seeds += 1
            first = first or seed.group(1)
        if seeds > 1 and (seed or message.startswith("  ")):
            others += 1 if seed else 0
            continue
        message = re.sub(r"</?[a-z][^>]*>", "", message).strip().replace("Test case , ", "The model answers (the question has no test of its own), ")
        tidy.append(message.replace("got score None", "got no mark").replace(", penalty None (expected 0)", ""))
    return tidy + ([f"{others} other variant{'s' if others != 1 else ''} fail{'s' if others == 1 else ''} too."] if others else [])


def _check_to_add(xml: str) -> dict:
    """_check, for Add to bank: this very question having just passed, or being checked now, that is the answer (agents/checked_already.py)."""
    return _check(xml, again=False)


def _check(xml: str, again: bool = True) -> dict:
    """
    One STACK-API check of `xml` (agents/stack_api_client.py's
    check_question), in the shape the page shows. The client is looked up
    on agents/editor_store at call time, where tests and the stand-in
    server put theirs.
    """
    client = editor_store.StackApiClient()
    result = client.check_question(xml) if again else checked_already.once(xml, lambda: client.check_question(xml))
    if result.connection_error:
        return {"passed": False, "unreachable": True, "messages": [str(result.connection_error)], "observations": [],
                "failing_tests": [], "tried": tests_tried(xml, None)}
    # Alone, when there are any: whatever else STACK found is most often only what comes of it.
    unknown = unknown_functions_in(xml, client)
    if unknown:
        return {"passed": False, "unreachable": False, "messages": unknown, "observations": [], "failing_tests": [],
                "tried": tests_tried(xml, getattr(result, "test_response", None))}
    return {
        "passed": bool(result.passed), "unreachable": False, "messages": _in_short([str(m) for m in result.messages]),
        # Each in the engine's own numbers (QtestObservation.describe), as the Planner review quotes them.
        "observations": [o.describe() for o in (result.observations or [])],
        # The tests that fail, in words, for Add to bank's refusal (agents/own_tests.py).
        "failing_tests": own_tests.in_words(result),
        "tried": tests_tried(xml, getattr(result, "test_response", None)),
    }


def _forget_drafts(request: Request, workspace: Workspace, record: dict) -> None:
    """A save made or moved a draft: list the bank's open drafts again (read locally, so it's quick)."""
    bank_name = record.get("bank_name")
    browser = _browser(request, workspace)
    if bank_name and hasattr(browser, "forget_open_sessions"):
        browser.forget_open_sessions(bank_name)


def _save_target(options: list, base_xml: str, choice: Optional[SaveChoice], new_file: bool = False):
    """
    Where the save goes: straight to the one place when there's nothing to
    choose, otherwise the person's choice, which must be one of `options`
    and say yes to replacing a different version there. 409 with the
    options when the choice is missing or incomplete. `new_file`: a blank
    question's first save, which goes where its one empty file is: a new
    branch while it is in no draft and not in the bank, or the draft made
    for it from a request, whose question is still empty (2026-10-12). In
    both there is no version to replace.
    """
    if choice is None and new_file and len(options) == 1 and not options[0].current_xml.strip():
        return options[0]
    if choice is None and not save_needs_a_choice(options, base_xml):
        return options[0]
    offered = [{"branch_name": o.branch_name, "different_version": not based_on_current(base_xml, o.current_xml)}
               for o in options]
    chosen = None if choice is None else next((o for o in options if o.branch_name == choice.branch_name), None)
    if chosen is None or (not based_on_current(base_xml, chosen.current_xml) and not choice.replace):
        raise _ChoiceNeeded(offered)
    return chosen


class _ChoiceNeeded(HTTPException):
    def __init__(self, options: list):
        super().__init__(409, {"message": "Choose where to save (and whether to replace a different version there).",
                               "options": options})


def listed_versions(found: list) -> list:
    """
    A question's versions as the page lists them (/versions, and /ready for a
    question got ready ahead): newest first, the bank's own (on main) numbered
    as Moodle numbers them (v1 the oldest), and above them the commits of its
    one open draft, numbered on from the bank's. `latest` marks the bank's
    current version, never a draft; `index` is the place in this list, which
    the sitting's /preview takes.
    """
    in_bank = [v for v in found if v.ref_label == "main"]
    drafts = [v for v in found if v.ref_label != "main"]
    listed = []
    for i, v in enumerate(found):
        draft = v.ref_label != "main"
        number = (len(in_bank) + len(drafts) - drafts.index(v)) if draft else len(in_bank) - in_bank.index(v)
        listed.append({"index": i, "number": number, "latest": bool(in_bank) and v is in_bank[0],
                       "draft": draft, "label": version_label(v), "date": v.date, "ref_label": v.ref_label,
                       "subject": v.subject, "commit": v.commit})
    return listed


def _last_record_seq(run, event_name: str) -> Optional[int]:
    """The seq of the sitting's newest record of `event_name`."""
    for event in reversed(run.session.events.events_after(0)):
        if event.data.get("event") == event_name:
            return event.seq
    return None
