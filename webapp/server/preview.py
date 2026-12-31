"""
The STACK preview routes of the web app (tech plan section 8.1, "prepare
once, refer by hash"; built 2026-10-07).

WHY A PROXY AT ALL: the dev UI's page (ui/preview_assets/stackapicalls.js)
talks to the STACK-API straight from the browser and sends the whole
question, 12-104 KB of XML, on every keystroke. Here the page sends the
question ONCE (prepare) and gets back a short id; every render, validate
and grade after that names the id and the server fills in the XML. The
server also keeps what the browser can't control: a fixed language for the
STACK-API (Accept-Language: en, never the browser's own, which made a
German-preferring browser see the Italian block of an it/en question), and
the plots, fetched once and served from here by content hash.

THE ROUTES (all POST bodies JSON):
- POST /api/preview/prepare {xml} or {reference: {sitting_id, seq}}: the
  question checked and kept (in memory, per workspace, the last 500).
  Answers {preview_id, seeds, languages, title}.
  (A bank question's page does this and its first render in the same call
  that puts the version on its sitting: app.py's /api/sittings/{id}/preview
  with prepare=true, through open_for_preview below. And app.py's
  /api/banks/{bank}/ready gets questions ready before they are opened,
  a few at a time, through make_ready below.)
- POST /api/preview/render {preview_id, seed?, language?, answers?}
- POST /api/preview/validate {preview_id, seed, language?, answers, inputName}
- POST /api/preview/grade {preview_id, seed, language?, answers}
  Each answers the STACK-API's own JSON reply, with its plot names
  (questionassets, gradingassets) turned into this server's plot URLs.
- GET /api/preview/plots/{sha}.{ext}: a plot, from this server's memory.

THE INTERACTIVE PARTS (JSXGraph, Parsons; 2026-10-13): STACK sends each one
in a reply's `iframes` as a whole HTML page meant for a sandboxed srcdoc
frame. Here the page is kept instead, by content hash, and the reply names
its address: a srcdoc frame would inherit the preview frame's strict policy,
which refuses the widget's own inline scripts. Outside /api, since the
widget runs with no origin and so carries no cookie or key:
- GET /stackjs/{file}: STACK's own widget scripts and styles (its cors.php),
  fetched once from the STACK-API, with Access-Control-Allow-Origin: * (ES
  modules loaded from a frame with no origin).
- GET /stackjs/widget/{sha}.html: one widget page, with its own policy: its
  scripts, this server's files, no network. MathJax comes from this server
  (STACK names a public CDN), as everywhere in the preview (tech plan 8.1).

WHAT THE PAGE SEES GO WRONG: 410 when the preview id is unknown (the
server restarted, or it was pushed out by newer ones: prepare again); 503
"STACK isn't answering." when the STACK-API can't be reached (the page
shows "STACK is down"); 502 with STACK's own message when it answered with
an error; 422 for XML that can't be previewed.

NEVER WRITES TO A BANK: the seed forcing and the language renaming are
preview-only (agents/preview_service.py); what is kept is the question as
it was sent, and only in memory.

LOOPBACK ONLY, FOR NOW: until the separate preview origin and its token
exist (tech plan 8.2), these routes answer only a browser on this machine.

NOT YET: /download (a file a question offers for download), GeoGebra,
the separate preview origin and preview token (8.2), rate limits (8.3).
GeoGebra needs two things (measured 2026-11-22 with GeoGebra 5.0.721.0,
PROJECT_LOG of that day): https://www.geogebra.org in the widget's policy
(its program, styles, images and the applet's file all come from there,
nothing else), AND a frame with allow-same-origin: its loader reaches into a
blank frame of its own, which a sandbox without it forbids ("Sandbox access
violation"). A frame's sandbox includes its parent's (the browsers' rule,
not tried here), and the student preview's own frame is sandboxed, so this
waits for the separate preview origin (8.2); giving the app's own origin to
a question's code is not the way.
"""

import copy
import hashlib
import json
import os
import re
import threading
from collections import OrderedDict
from typing import Any, Callable, Optional
from urllib.parse import urlparse
from xml.etree import ElementTree

import requests
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel

from agents import stack_turn
from agents.preview_service import deployed_seeds, prepared_preview_xml, question_languages, question_title, written_in
from agents.stack_api_client import StackApiClient, stack_words, with_check_seeds
from webapp.server.foundations import Thing

# --- Talking to the STACK-API ------------------------------------------------------

# The language the STACK-API answers in unless a request's `lang` says another (_stack_body): an older API knows
# only this header, so agents/preview_service.py also renames another language's [[lang]] blocks to this one.
STACK_LANGUAGE = "en"

# The prefix of every input's name in the rendered HTML: the STACK-API puts
# it in front of each input's name (renderInputs). The page reads its answers
# back from inputs named like this and sends them without the prefix, as
# stackapicalls.js does with its "q1_stackapi_input_" (one question per page here).
RENDER_INPUTS_PREFIX = "stackapi_input_"


class StackUnreachable(Exception):
    """The STACK-API didn't answer at all: not running, or too slow."""


class StackFailed(Exception):
    """The STACK-API answered with an error; `message` is its own words."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class StackApiUpstream:
    """
    The real STACK-API, for the preview routes: its address is the one
    the rest of the project uses (STACK_API_URL in .env, see
    agents/stack_api_client.py). Tests and the stand-in server pass an
    object with the same two methods instead.
    """

    # Where a STACK-API hands over a plot file: STACK 4.13 and 4.14 (ours and
    # Edinburgh's, checked 2026-11-10) at plot.php/<name>, answering 405 at
    # plots/<name>; an older one (IDEMS's
    # server, 2026-11-02) at plots/<name> only. Each server's is remembered.
    PLOT_ROUTES = ("plot.php", "plots")

    def __init__(self, base_url: Optional[str] = None, timeout_seconds: float = 30):
        self.base_url = (base_url or StackApiClient().base_url).rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._plot_routes: dict = {}   # STACK's address -> the route that handed over a plot there

    def post(self, route: str, body: dict) -> dict:
        """POST one route ("render", "validate", "grade"); its JSON reply. StackUnreachable or StackFailed otherwise."""
        try:
            # Shorter in the queue than a check: somebody is looking at the page.
            response = stack_turn.post(f"{self.base_url}/{route}", patience=20, json=body, timeout=self.timeout_seconds,
                                       headers={"Accept-Language": STACK_LANGUAGE})
        except requests.exceptions.RequestException as exc:
            raise StackUnreachable(str(exc)) from exc
        try:
            reply = response.json()
        except ValueError:
            reply = None
        if response.status_code in stack_turn.FULL:
            raise StackUnreachable("Too many people are using the STACK server now.")
        if response.status_code >= 400:
            message = reply.get("message") if isinstance(reply, dict) else None
            raise StackFailed(stack_words(message or "") or f"STACK answered with an error (status {response.status_code}).")
        if not isinstance(reply, dict):
            raise StackFailed("STACK answered with something that isn't a JSON object.")
        if isinstance(reply.get("validation"), str):
            # STACK's own marks for the stars it would add, left in some of its messages: "in 2@@Is@@x." (T20, 2026-12-30)
            reply["validation"] = reply["validation"].replace("@@Is@@", " ").replace("@@IS@@", "*")
        return reply

    def plot(self, filename: str) -> tuple:
        """
        One plot file the STACK-API made: (its bytes, its content type). Asked
        at the route that worked on this server before, then at the other
        (PLOT_ROUTES): until 2026-11-02 only plots/ was asked, so on STACK
        4.13 every question with a plot failed to show.
        """
        known = self._plot_routes.get(self.base_url)
        first_failure = None
        for route in sorted(self.PLOT_ROUTES, key=lambda r: r != known):
            try:
                response = requests.get(f"{self.base_url}/{route}/{filename}", timeout=self.timeout_seconds,
                                        headers={"Accept-Language": STACK_LANGUAGE})
            except requests.exceptions.RequestException as exc:
                raise StackUnreachable(str(exc)) from exc
            if response.status_code < 400:
                self._plot_routes[self.base_url] = route
                return response.content, response.headers.get("Content-Type", "")
            first_failure = first_failure or response.status_code
        raise StackFailed(f"STACK couldn't hand over the plot {filename} (status {first_failure}).")

    def library(self, filename: str) -> bytes:
        """One of STACK's widget scripts or styles (its cors.php?name=...): the file's bytes."""
        try:
            response = requests.get(f"{self.base_url}/cors.php", params={"name": filename}, timeout=self.timeout_seconds)
        except requests.exceptions.RequestException as exc:
            raise StackUnreachable(str(exc)) from exc
        if response.status_code >= 400:
            raise StackFailed(f"STACK couldn't hand over {filename} (status {response.status_code}).")
        return response.content


# --- What is kept, per workspace ---------------------------------------------------

# Per workspace, the least recently used forgotten first. 500 questions and renders since 2026-11-11, when a
# whole bank started being got ready in the background (make_ready): a bank of 400 fits with room to work.
KEPT_QUESTIONS = 500   # a forgotten one's id answers 410, and the page prepares it again
KEPT_PLOTS = 500
KEPT_RENDERS = 500     # STACK's render of a question, variant and language

_PLOT_TYPES = {"svg": "image/svg+xml", "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
               "gif": "image/gif", "webp": "image/webp"}

# A plot name the STACK-API gives, and one this server gives: plain file
# names only, so neither can point anywhere else.
_UPSTREAM_PLOT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")
_OUR_PLOT_NAME = re.compile(r"^([0-9a-f]{64})\.([a-z0-9]{1,5})$")


class _Kept:
    """At most `limit` entries; reading one keeps it longer, the least recently used goes first."""

    def __init__(self, limit: int):
        self._limit = limit
        self._entries: OrderedDict = OrderedDict()

    def get(self, key):
        if key not in self._entries:
            return None
        self._entries.move_to_end(key)
        return self._entries[key]

    def put(self, key, value) -> None:
        self._entries[key] = value
        self._entries.move_to_end(key)
        while len(self._entries) > self._limit:
            self._entries.popitem(last=False)


class PreviewMemory:
    """One workspace's prepared questions (by the SHA-256 of their XML) and plots (by the SHA-256 of their bytes)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.questions = _Kept(KEPT_QUESTIONS)
        self.plots = _Kept(KEPT_PLOTS)                  # our name -> (bytes, content type)
        self.plot_names = _Kept(KEPT_PLOTS)             # STACK's file name -> our name, so a plot is fetched once
        self.renders = _Kept(KEPT_RENDERS)              # (STACK's address, id, seed, language) -> (reply, our plot names)
        self.checks = _Kept(KEPT_QUESTIONS)             # id -> what STACK's check of it said (/checked)
        self.rendering: dict = {}                       # the same key -> an Event set when that render is done
        self.readying = threading.Lock()                # one /ready request at a time (make_ready)


# --- Renders kept on disk -----------------------------------------------------------

# How much the disk keeps, the least recently used deleted first: renders by count, plots by size.
KEPT_ON_DISK_RENDERS = 3000
KEPT_ON_DISK_PLOT_BYTES = 300 * 1024 * 1024
_PRUNE_EVERY = 100   # writes between two prunings


class PreviewStore:
    """
    Renders and their plots kept on disk, so a question shown before shows
    at once after a restart too (Michele, 2026-11-11: "i want to be able to
    save the preview"). In the desktop app, the person's data folder's
    previews\\ (desktop.py); the other servers keep nothing on disk.

        renders/<sha256 of the key>.json   {"reply": ..., "plots": [our names]}
        plots/<sha256 of the bytes>.<ext>  as /api/preview/plots/ serves it

    The key is _kept_render's: STACK's address, the preview id (the hash of
    the question's XML), the variant and the language. So a kept render is
    never out of date: a changed question, or another STACK server, has
    another key. The plots are named by their content, as in memory.

    WHY ON THE SERVER, not in the page's storage: it outlives a cleared
    browser, and on a hosted server one person's render serves the next
    person who opens the same version. That is safe: a render is only
    handed out for a preview id the asking page prepared, which needs the
    question's XML (the render route, _kept_question).

    Only a head start: a file that can't be read or written is ignored,
    and the render is asked of STACK as without it.
    """

    def __init__(self, folder: str):
        self.folder = folder
        self.lock = threading.Lock()
        self.writes = 0

    def _render_path(self, key) -> str:
        name = hashlib.sha256(json.dumps(list(key), ensure_ascii=False).encode("utf-8")).hexdigest()
        return os.path.join(self.folder, "renders", f"{name}.json")

    def _plot_path(self, name: str) -> Optional[str]:
        return os.path.join(self.folder, "plots", name) if _OUR_PLOT_NAME.match(name) else None

    def load_plot(self, name: str) -> Optional[tuple]:
        """(bytes, content type) of a plot kept on disk, or None."""
        path = self._plot_path(name)
        if not path:
            return None
        try:
            with open(path, "rb") as f:
                content = f.read()
            os.utime(path)   # used now: the last to be deleted
        except OSError:
            return None
        return content, _PLOT_TYPES.get(name.rsplit(".", 1)[-1], "application/octet-stream")

    def load_render(self, key, memory: PreviewMemory) -> Optional[dict]:
        """A render kept on disk, its plots put back in memory; None when it, or one of its plots, isn't there."""
        path = self._render_path(key)
        try:
            with open(path, encoding="utf-8") as f:
                kept = json.load(f)
            reply, names = kept["reply"], [str(n) for n in kept["plots"]]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        plots = {}
        for name in names:
            with memory.lock:
                found = memory.plots.get(name)
            found = found or self.load_plot(name)
            if found is None:
                return None   # a plot gone: rendered afresh, which fetches it again
            plots[name] = found
        with memory.lock:
            for name, found in plots.items():
                memory.plots.put(name, found)
        try:
            os.utime(path)
        except OSError:
            pass
        return reply

    def save_render(self, key, reply: dict, plots: dict) -> None:
        """Keep a render and its plots ({our name: (bytes, type)}); the plots first, so a kept render always finds them."""
        try:
            for name, (content, _) in plots.items():
                path = self._plot_path(name)
                if path and not os.path.exists(path):
                    _write_atomically(path, content)
            _write_atomically(self._render_path(key),
                              json.dumps({"reply": reply, "plots": list(plots)}, ensure_ascii=False).encode("utf-8"))
        except OSError:
            return
        with self.lock:
            self.writes += 1
            due = (self.writes - 1) % _PRUNE_EVERY == 0   # the first write after a start, then every _PRUNE_EVERY
        if due:
            self.prune()

    def prune(self) -> None:
        """Delete the least recently used beyond KEPT_ON_DISK_RENDERS renders and KEPT_ON_DISK_PLOT_BYTES of plots."""
        for sub, too_many in (("renders", lambda files: len(files) > KEPT_ON_DISK_RENDERS),
                              ("plots", lambda files: sum(size for _, size, _ in files) > KEPT_ON_DISK_PLOT_BYTES)):
            folder = os.path.join(self.folder, sub)
            try:
                files = []
                for entry in os.scandir(folder):
                    if entry.is_file():
                        stat = entry.stat()
                        files.append((stat.st_mtime, stat.st_size, entry.path))
            except OSError:
                continue
            files.sort()   # oldest first
            while files and too_many(files):
                _, _, path = files.pop(0)
                try:
                    os.remove(path)
                except OSError:
                    pass


def _write_atomically(path: str, content: bytes) -> None:
    """Write a file whole or not at all: a server stopped halfway leaves no half file to read."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    temporary = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
    with open(temporary, "wb") as f:
        f.write(content)
    os.replace(temporary, path)


# --- Kept renders, and questions made ready before they are opened ------------------

# The most questions one /ready request makes ready (the page sends a few at a time).
READY_AT_ONCE = 10


def _kept_render(stack_api, memory: PreviewMemory, preview_id: str, xml: str, seed: int, language: Optional[str],
                 store: Optional[PreviewStore] = None) -> dict:
    """
    STACK's render with no answers, from memory when it was rendered before
    (see the render route), else from `store` on disk (one kept before a
    restart), else asked now and kept in both. When another thread is
    rendering the same one (a /ready request, or a second tab), this waits for
    it rather than asking STACK twice.
    """
    key = (getattr(stack_api, "base_url", ""), preview_id, seed, language)
    if _stack_says_it_in(xml, language) != STACK_LANGUAGE:   # one kept before STACK was asked for it says it in English
        key += ("in its language",)
    while True:
        with memory.lock:
            kept = memory.renders.get(key)
            if kept is not None and all(memory.plots.get(name) is not None for name in kept[1]):
                return copy.deepcopy(kept[0])
            underway = memory.rendering.get(key)
            if underway is None:
                done = memory.rendering[key] = threading.Event()
                break
        underway.wait(timeout=60)   # then look again: kept now, or this thread renders it
    try:
        reply = store.load_render(key, memory) if store else None
        if reply is None:
            reply = {"questionlang": _stack_says_it_in(xml, language)} | _with_our_plot_urls(stack_api, memory, _ask_stack(stack_api, "render", _stack_body(xml, seed, language, {})))
            if store:
                with memory.lock:
                    plots = {name: memory.plots.get(name) for name in _our_plot_names(reply)}
                if all(plots.values()):
                    store.save_render(key, reply, plots)
        with memory.lock:
            memory.renders.put(key, (copy.deepcopy(reply), _our_plot_names(reply)))
        return reply
    finally:
        with memory.lock:
            memory.rendering.pop(key, None)
        done.set()


def prepared_answer(memory: PreviewMemory, xml: str) -> dict:
    """Check the question and keep it: what /prepare answers, its id, seeds, languages and title. 422 when it can't be previewed."""
    _check_previewable(xml)
    preview_id = hashlib.sha256(xml.encode("utf-8")).hexdigest()
    # Numbers drawn but no variant deployed: the ones the checks run on, so the page can show how it varies.
    xml = with_check_seeds(xml)
    with memory.lock:
        memory.questions.put(preview_id, xml)
    return {"preview_id": preview_id, "seeds": deployed_seeds(xml),
            "languages": question_languages(xml), "title": question_title(xml)}


def open_for_preview(app, workspace_id: str, xml: str, preferred_language: Optional[str]) -> dict:
    """
    /prepare and the first /render in one call: {prepared, render}, where
    `render` is {seed, language, reply} for the variant and language a page
    shows first (the first variant; the preferred language, else English,
    else the first: StudentPreview's own choice when it remembers none), or
    {seed, language, status, detail} when STACK failed, so the page shows
    that without asking STACK a second time.

    WHY (2026-11-10, Michele: a question's preview took 70 s): opening a
    question was four requests in a row (versions, put it on the sitting,
    prepare, render), and the browser sends at most six at once to this
    server. With slower reads holding those six, each of the four waited
    for one to finish. The last three are one call now. The render is kept
    as /render keeps it, so a page that wants another variant or language
    asks /render as before, and one that asks for this one is answered from
    memory.
    """
    memory = _memory_of(app, workspace_id)
    prepared = prepared_answer(memory, xml)
    seed = prepared["seeds"][0]
    language = shown_language(prepared["languages"], preferred_language)
    try:
        reply = _kept_render(app.state.stack_api, memory, prepared["preview_id"], xml, seed, language, _store(app))
    except HTTPException as failure:
        return {"prepared": prepared, "render": {"seed": seed, "language": language,
                                                 "status": failure.status_code, "detail": failure.detail}}
    return {"prepared": prepared,
            "render": {"seed": seed, "language": language, "reply": with_widget_urls(app.state.preview_widgets, reply)}}


def shown_language(languages: list, preferred: Optional[str]) -> Optional[str]:
    """The language the page shows a question in first (StudentPreview's languageShown): the preferred one, else English, else its first."""
    if preferred and preferred in languages:
        return preferred
    if "en" in languages:
        return "en"
    return languages[0] if languages else None


def stack_is_local(stack_api) -> bool:
    """Whether the STACK-API runs on this machine: the page then gets the whole bank ready, not only the current category."""
    host = urlparse(str(getattr(stack_api, "base_url", "") or "")).hostname or ""
    return host in ("localhost", "127.0.0.1", "::1")


def make_ready(app, workspace_id: str, questions, preferred_language: Optional[str]) -> dict:
    """
    Questions made ready before they are opened: for each of `questions`
    (an iterable of (path, read), where read() gives (what the page lists
    as its versions, the commit a page opens first, that version's XML)),
    what open_for_preview answers, so the page shows the question with no
    request to wait for: {"questions": {path: {versions, commit, prepared,
    render}}}. A question that can't be read or previewed, or that STACK
    answers with an error, is left out: opening it says why.

    One request at a time per workspace (a second waits), and in it one
    STACK call at a time, so STACK sees one extra request at once (IDEMS's
    server too). When STACK isn't answering (503), nothing more is asked of
    it: "stack_failed" is true and the page waits a while before its next.

    WHY (Michele, 2026-11-11, "For the idle: yes. with priority to current
    category (even if not on that page)"): the server preloaded a category
    opened in the list since 2026-10-08, but the page still asked for the
    question's versions and opened it before showing it, ~0.8 s of the ~1.1
    s a first open took. The page (preview/readyQueue.ts) now asks for
    these a few at a time while it waits on nothing else, the current
    category first, and keeps them; this replaced the server's own queue
    (queue_preloads), which would have asked STACK beside it.
    """
    memory = _memory_of(app, workspace_id)
    made: dict = {}
    with memory.readying:
        for path, read in questions:
            try:
                versions, commit, xml = read()
            except (RuntimeError, ValueError):
                continue
            try:
                opened = open_for_preview(app, workspace_id, xml, preferred_language)
            except HTTPException:   # 422: can't be previewed
                continue
            render = opened["render"]
            if "reply" not in render:
                if render.get("status") == 503:
                    return {"questions": made, "stack_failed": True}
                continue   # STACK's error on this question: opening it shows it
            made[path] = {"versions": versions, "commit": commit, **opened}
    return {"questions": made, "stack_failed": False}


# --- Request bodies -----------------------------------------------------------------


class Reference(BaseModel):
    """A question already on a sitting: the record `seq` that carries it."""

    sitting_id: str
    seq: int


class PrepareBody(BaseModel):
    xml: Optional[str] = None
    reference: Optional[Reference] = None


class RenderBody(BaseModel):
    preview_id: str
    seed: Optional[int] = None
    language: Optional[str] = None
    answers: dict[str, Any] = {}


class GradeBody(BaseModel):
    preview_id: str
    seed: int
    language: Optional[str] = None
    answers: dict[str, Any] = {}


class ValidateBody(GradeBody):
    inputName: str


# --- The routes ---------------------------------------------------------------------


def preview_routes(guard: Callable, require: Callable, question_record: Callable) -> APIRouter:
    """
    The preview routes, given app.py's permission dependency (`guard`), its
    check for a second thing in a body (`require`) and its record lookup
    (`question_record`); passed in rather than imported, since app.py
    imports this module.
    """
    router = APIRouter(prefix="/api/preview", dependencies=[Depends(from_this_machine)])

    @router.post("/prepare")
    def prepare(body: PrepareBody, request: Request, allowed=Depends(guard("preview.use", "workspace"))):
        """Check the question and keep it; answer its id, seeds, languages and title. Nothing is written anywhere."""
        if (body.xml is None) == (body.reference is None):
            raise HTTPException(422, "Send either the question's XML or a reference to a question on a sitting, not both.")
        if body.reference is not None:
            xml = _referenced_xml(request, allowed, body.reference, require, question_record)
        else:
            xml = body.xml
        return prepared_answer(_memory(request, allowed.workspace.id), xml)

    @router.post("/render")
    def render(body: RenderBody, request: Request, allowed=Depends(guard("preview.use", "workspace"))):
        """
        One variant of the question, rendered: the STACK-API's /render reply.

        KEPT (2026-10-08): a render with no answers is kept and answered
        from memory the next time. STACK took 2-4 s for each one (measured
        on IDEMS's server), and the page asks again for exactly the same
        thing: going back to a question, opening Edit (the editor's first
        preview is the same XML, so the same id), a variant seen before.
        The key holds STACK's address, so choosing another STACK server in
        Settings renders afresh; a reply whose plots were forgotten is
        rendered afresh too. One being made ready (make_ready) is waited
        for, not asked twice.
        """
        memory = _memory(request, allowed.workspace.id)
        xml = _kept_question(memory, body.preview_id)
        seed = body.seed if body.seed is not None else deployed_seeds(xml)[0]
        stack_body = _stack_body(xml, seed, body.language, body.answers)
        stack_api = request.app.state.stack_api
        if body.answers:
            reply = _with_our_plot_urls(stack_api, memory, _ask_stack(stack_api, "render", stack_body))
        else:
            reply = _kept_render(stack_api, memory, body.preview_id, xml, seed, body.language, _store(request.app))
        return with_widget_urls(request.app.state.preview_widgets, reply)

    @router.get("/marking")
    def how_it_is_marked(preview_id: str, request: Request, allowed=Depends(guard("preview.use", "workspace"))):
        """The question's response trees as rows to read, and its variables as written: {"trees", "variables"} (agents/marking_table.py)."""
        from agents.marking_table import marking, variables
        try:
            xml = _kept_question(_memory(request, allowed.workspace.id), preview_id)
            return {"trees": marking(xml), "variables": variables(xml)}
        except ValueError as exc:
            raise HTTPException(422, f"The trees can't be read: {exc}") from exc

    @router.get("/checked")
    def what_was_checked(preview_id: str, request: Request, allowed=Depends(guard("preview.use", "workspace"))):
        """
        STACK's check of the question on screen, in the editor's shape (app.py's _check): it builds, and what each of its question
        tests got on each variant. Kept while the question is: the same text is checked once. No AI.
        """
        from webapp.server.app import _check
        memory = _memory(request, allowed.workspace.id)
        xml = _kept_question(memory, preview_id)
        with memory.lock:
            kept = memory.checks.get(preview_id)
        if kept is None:
            kept = _check(xml)
            if not kept["unreachable"]:
                with memory.lock:
                    memory.checks.put(preview_id, kept)
        return kept

    @router.post("/validate")
    def validate(body: ValidateBody, request: Request, allowed=Depends(guard("preview.use", "workspace"))):
        """How STACK reads one input's answer so far: the STACK-API's /validate reply."""
        memory = _memory(request, allowed.workspace.id)
        xml = _kept_question(memory, body.preview_id)
        stack_body = _stack_body(xml, body.seed, body.language, body.answers)
        stack_body["inputName"] = body.inputName
        stack_api = request.app.state.stack_api
        reply = _with_our_plot_urls(stack_api, memory, _ask_stack(stack_api, "validate", stack_body))
        return with_widget_urls(request.app.state.preview_widgets, reply)

    @router.post("/grade")
    def grade(body: GradeBody, request: Request, allowed=Depends(guard("preview.use", "workspace"))):
        """The answers marked: the STACK-API's /grade reply (scores, feedback per PRT)."""
        memory = _memory(request, allowed.workspace.id)
        xml = _kept_question(memory, body.preview_id)
        stack_api = request.app.state.stack_api
        reply = _ask_stack(stack_api, "grade", _stack_body(xml, body.seed, body.language, body.answers))
        return with_widget_urls(request.app.state.preview_widgets, _with_our_plot_urls(stack_api, memory, reply))

    @router.get("/plots/{name}")
    def plot(name: str, request: Request, allowed=Depends(guard("preview.use", "workspace"))):
        """A plot a reply named, from memory. Its name is its content's hash, so it can be cached for good."""
        memory = _memory(request, allowed.workspace.id)
        with memory.lock:
            kept = memory.plots.get(name) if _OUR_PLOT_NAME.match(name) else None
        store = _store(request.app)
        if kept is None and store:   # forgotten in memory, or kept from before a restart
            kept = store.load_plot(name)
            if kept is not None:
                with memory.lock:
                    memory.plots.put(name, kept)
        if kept is None:
            raise HTTPException(404, "There is no such plot (it may have expired: show the question again).")
        content, content_type = kept
        return Response(content, media_type=content_type, headers={
            "Cache-Control": "private, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff",
            # An SVG can carry script; opened on its own it must not run any.
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'",
        })

    return router


# --- The interactive parts (STACK-JS widgets) ----------------------------------------

KEPT_WIDGETS = 500   # widget pages, for every workspace together (the address is the content's hash)

# A file STACK's cors.php hands over: a plain name, a script or a style.
_LIBRARY_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,100}\.(js|css)$")
_LIBRARY_TYPES = {"js": "text/javascript", "css": "text/css"}
_WIDGET_NAME = re.compile(r"^([0-9a-f]{64})\.html$")

# How a widget page names STACK's files, and how it names MathJax (a public CDN).
_CORS_PREFIX = "/cors.php?name="
_PUBLIC_MATHJAX = re.compile(r"<script\b[^>]*\bsrc=[\"']https?://[^\"']*mathjax[^\"']*[\"'][^>]*>\s*</script>", re.IGNORECASE)
# MathJax 2.7.9 as the preview serves it, with the widget's settings first (a file: no inline config needed).
_OUR_MATHJAX = ('<script src="/preview/widget-config.js"></script>'
                '<script src="/mathjax/MathJax.js?config=TeX-MML-AM_CHTML"></script>')

# A drawing whose code stops was an empty white frame, and nothing said so (T50, 2026-12-30).
_SAYS_ERRORS = '<script src="/preview/widget-errors.js"></script>'

# What a widget page may do: run its own scripts and this server's, show images; no network, no forms.
WIDGET_POLICY = ("default-src 'none'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                 "font-src 'self'; img-src 'self' data: blob:; connect-src 'none'; form-action 'none'; "
                 "frame-src 'none'; base-uri 'none'")


class WidgetPages:
    """The widget pages replies named (by content hash), and STACK's files (by STACK's address and name)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.pages = _Kept(KEPT_WIDGETS)
        self.files: dict = {}


# A stylesheet from a public CDN (a Parsons widget's Bootstrap and Font Awesome): the
# classes it uses are in this app's own widget.css instead, linked once.
_PUBLIC_STYLESHEET = re.compile(r"<link\b[^>]*\bhref=[\"']https?://[^\"']*[\"'][^>]*>(\s*</link>)?", re.IGNORECASE)
_OUR_STYLESHEET = '<link href="/preview/widget.css" rel="stylesheet">'


def widget_page(html: str) -> str:
    """STACK's widget page as this server serves it: STACK's files from /stackjs, MathJax and styles from this server."""
    page = re.sub(r"<head\b[^>]*>", lambda head: head.group(0) + _SAYS_ERRORS, str(html), count=1, flags=re.IGNORECASE)
    page = _PUBLIC_MATHJAX.sub(lambda _: _OUR_MATHJAX, page).replace(_CORS_PREFIX, "/stackjs/")
    linked = []
    page = _PUBLIC_STYLESHEET.sub(lambda _: "" if linked else linked.append(1) or _OUR_STYLESHEET, page)
    return page


# A stylesheet's @import (STACK's sortable.min.css imports Bootstrap and Font Awesome from
# public CDNs, and Moodle's ../styles.css): dropped, and this app's widget.css imported instead.
_CSS_IMPORT = re.compile(rb"@import\s+[^;]*;")


def library_file(name: str, content: bytes) -> bytes:
    """One of STACK's widget files as this server serves it: a stylesheet imports nothing from elsewhere."""
    if not name.endswith(".css") or not _CSS_IMPORT.search(content):
        return content
    return b'@import url("/preview/widget.css");\n' + _CSS_IMPORT.sub(b"", content)


def with_widget_urls(widgets: WidgetPages, reply: dict) -> dict:
    """
    The reply with each widget's page kept and replaced by its address. STACK
    sends `iframes` as [id, page, holder div, title, scrolling, evil]; the
    page becomes "/stackjs/widget/<sha>.html", the rest is passed on.
    """
    frames = reply.get("iframes")
    if not isinstance(frames, list) or not frames:
        return reply
    ours = []
    for frame in frames:
        if not isinstance(frame, list) or len(frame) < 3:
            continue
        page = widget_page(frame[1]).encode("utf-8")
        name = f"{hashlib.sha256(page).hexdigest()}.html"
        with widgets.lock:
            widgets.pages.put(name, page)
        ours.append([frame[0], f"/stackjs/widget/{name}", *frame[2:]])
    return {**reply, "iframes": ours}


def stackjs_routes() -> APIRouter:
    """
    /stackjs: what a widget loads. Outside /api with no guard: a widget runs
    with no origin, so it carries no cookie; what it may load is STACK's
    public scripts and a page whose address is its content's hash.
    """
    router = APIRouter(prefix="/stackjs", dependencies=[Depends(from_this_machine)])

    @router.get("/widget/{name}")
    def widget(name: str, request: Request):
        widgets: WidgetPages = request.app.state.preview_widgets
        with widgets.lock:
            page = widgets.pages.get(name) if _WIDGET_NAME.match(name) else None
        if page is None:
            raise HTTPException(404, "There is no such widget (it may have expired: show the question again).")
        return Response(page, media_type="text/html; charset=utf-8", headers={
            "Content-Security-Policy": WIDGET_POLICY, "Cache-Control": "private, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})

    @router.get("/{name}")
    def library(name: str, request: Request):
        if not _LIBRARY_NAME.match(name):
            raise HTTPException(404, "STACK has no such file.")
        stack_api = request.app.state.stack_api
        widgets: WidgetPages = request.app.state.preview_widgets
        key = (getattr(stack_api, "base_url", ""), name)
        with widgets.lock:
            content = widgets.files.get(key)
        if content is None:
            try:
                content = library_file(name, stack_api.library(name))
            except StackUnreachable:
                raise HTTPException(503, "STACK isn't answering.") from None
            except StackFailed as exc:
                raise HTTPException(404, exc.message) from None
            with widgets.lock:
                widgets.files[key] = content
        return Response(content, media_type=_LIBRARY_TYPES[name.rsplit(".", 1)[1]], headers={
            # ES modules loaded from a frame with no origin need this; they are STACK's public code.
            "Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=3600",
            "X-Content-Type-Options": "nosniff"})

    return router


# --- Helpers ------------------------------------------------------------------------

_LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}


def from_this_machine(request: Request) -> None:
    """403 unless the browser is on this machine (until the preview origin and its token exist, tech plan 8.2)."""
    if not request.app.state.preview_loopback_only:
        return
    host = request.client.host if request.client else ""
    if host not in _LOOPBACK_HOSTS:
        raise HTTPException(403, "The preview only answers a browser on this machine for now.")


def _store(app) -> Optional[PreviewStore]:
    """The renders kept on disk, when this server keeps them (create_app's preview_store_dir)."""
    return getattr(app.state, "preview_store", None)


def _memory(request: Request, workspace_id: str) -> PreviewMemory:
    return _memory_of(request.app, workspace_id)


def _memory_of(app, workspace_id: str) -> PreviewMemory:
    memories = app.state.preview_memories
    with app.state.preview_lock:
        if workspace_id not in memories:
            memories[workspace_id] = PreviewMemory()
        return memories[workspace_id]


def _referenced_xml(request: Request, allowed, reference: Reference, require: Callable, question_record: Callable) -> str:
    """The XML on a sitting's record, after asking the permission check for that sitting too."""
    try:
        sitting = request.app.state.host.sitting(reference.sitting_id)
    except KeyError:
        raise HTTPException(404, "There is no such sitting.") from None
    require(request, allowed.account, "sitting.read", Thing("sitting", reference.sitting_id, sitting.workspace_id))
    return question_record(request, reference.sitting_id, reference.seq)["xml"]


# A DOCTYPE or an entity declaration: a question never needs one, and an
# entity is how a crafted file reads the server's files or blows up its memory.
_DECLARATION = re.compile(r"<!\s*(DOCTYPE|ENTITY)", re.IGNORECASE)

# The first STACK question in the file, as text (so its CDATA sections stay
# exactly as written): what stackapicalls.js sends, wrapped in <quiz>.
_STACK_QUESTION = re.compile(r"<question\b[^>]*\btype\s*=\s*([\"'])stack\1[^>]*>.*?</question>", re.DOTALL | re.IGNORECASE)


def _check_previewable(xml: str) -> None:
    """422 for XML that can't be previewed: a DOCTYPE or entity, XML that doesn't parse, or no STACK question in it."""
    if _DECLARATION.search(xml):
        raise HTTPException(422, "The XML declares a DOCTYPE or an entity, which a question never needs: take it out.")
    try:
        ElementTree.fromstring(xml)
    except ElementTree.ParseError as exc:
        raise HTTPException(422, f"The XML doesn't parse: {exc}") from exc
    if not _STACK_QUESTION.search(xml):
        raise HTTPException(422, "There is no STACK question in this XML (a <question type=\"stack\">).")


def _kept_question(memory: PreviewMemory, preview_id: str) -> str:
    with memory.lock:
        xml = memory.questions.get(preview_id)
    if xml is None:
        raise HTTPException(410, "The preview expired: prepare it again.")
    return xml


def _stack_body(xml: str, seed: int, language: Optional[str], answers: dict) -> dict:
    """
    What stackapicalls.js's collectData() sends, with the question prepared
    for the preview: one forced variant (`seed`) and, for a multilingual
    question, the chosen language (agents/preview_service.py).
    """
    if language is not None and language.strip().lower() not in question_languages(xml) + [STACK_LANGUAGE]:
        raise HTTPException(422, f"This question isn't written in '{language}'.")
    prepared = prepared_preview_xml(xml, seed=seed, language=language)
    question = _STACK_QUESTION.search(prepared).group(0)
    return {"questionDefinition": f"<quiz>\n{question}\n</quiz>", "answers": dict(answers), "seed": seed,
            "renderInputs": RENDER_INPUTS_PREFIX, "readOnly": False, "lang": _stack_says_it_in(xml, language)}


def _stack_says_it_in(xml: str, language: Optional[str]) -> str:
    """The language STACK's own words are asked for in: the one being shown, else the one the question is written in."""
    return language.strip().lower() if language else written_in(xml)


def _ask_stack(stack_api, route: str, body: dict) -> dict:
    """One STACK-API call: 503 when it doesn't answer, 502 with its message when it answers with an error."""
    try:
        return stack_api.post(route, body)
    except StackUnreachable:
        raise HTTPException(503, "STACK isn't answering.") from None
    except StackFailed as exc:
        raise HTTPException(502, exc.message) from None


# The reply fields that name plot files, as {name in the HTML: STACK's file
# name}: questionassets in a render reply, gradingassets in a grade reply
# (stackapicalls.js reads both).
_PLOT_FIELDS = ("questionassets", "gradingassets")


def _with_our_plot_urls(stack_api, memory: PreviewMemory, reply: dict) -> dict:
    """
    The reply with each plot fetched now and its file name replaced by this
    server's URL for it. Same shape as before, so a page replaces each name
    in the HTML with the value, as stackapicalls.js does (minus its own
    apiUrl prefix: the value is the whole URL now).
    """
    for field in _PLOT_FIELDS:
        assets = reply.get(field)
        if isinstance(assets, dict):   # PHP sends an empty one as [], left as it is
            reply[field] = {name: _our_plot_url(stack_api, memory, str(file)) for name, file in assets.items()}
    return reply


def _our_plot_names(reply: dict) -> list:
    """The plots a reply (already given this server's URLs) points at, by their names in memory."""
    names = []
    for field in _PLOT_FIELDS:
        assets = reply.get(field)
        if isinstance(assets, dict):
            names += [str(url).rsplit("/", 1)[-1] for url in assets.values()]
    return names


def _our_plot_url(stack_api, memory: PreviewMemory, upstream_name: str) -> str:
    """Fetch one plot from the STACK-API unless it was fetched before; keep it under its content hash."""
    with memory.lock:
        known = memory.plot_names.get(upstream_name)
        if known is not None and memory.plots.get(known) is not None:
            return f"/api/preview/plots/{known}"
    if not _UPSTREAM_PLOT_NAME.match(upstream_name) or ".." in upstream_name:
        raise HTTPException(502, f"STACK named a plot this server can't fetch: {upstream_name!r}.")
    try:
        content, content_type = stack_api.plot(upstream_name)
    except StackUnreachable:
        raise HTTPException(503, "STACK isn't answering.") from None
    except StackFailed as exc:
        raise HTTPException(502, exc.message) from None
    extension = upstream_name.rsplit(".", 1)[-1].lower() if "." in upstream_name else ""
    if not re.fullmatch(r"[a-z0-9]{1,5}", extension):
        extension = "bin"
    content_type = _PLOT_TYPES.get(extension) or content_type or "application/octet-stream"
    ours = f"{hashlib.sha256(content).hexdigest()}.{extension}"
    with memory.lock:
        memory.plots.put(ours, (content, content_type))
        memory.plot_names.put(upstream_name, ours)
    return f"/api/preview/plots/{ours}"
