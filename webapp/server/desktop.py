"""
The server in desktop mode: the same API and pages, run for one person by
the desktop app (docs/desktop_plan.md, step 2; built 2026-10-08).

    python -m webapp.server.desktop [--data-dir DIR] [--pages DIR] [--watch-stdin]

What is different from `uvicorn webapp.server.app:create_app` (README):

- SETTINGS COME FROM THE PERSON'S FOLDER, `%APPDATA%\\STACK Authoring`, not
  from this project's .env: `settings.env` there (the same names as
  .env.example), `question_banks.json` there (the banks list). The STACK
  address is IDEMS's unless settings.env names another. A value in this
  project's .env never leaks in (PYTHON_DOTENV_DISABLED, see
  load_settings): an installed app has no such file, and a developer
  running desktop mode from a clone sees what a colleague would.
  Until step 3 (Settings) the AI keys also sit in settings.env; step 3
  moves them to Windows Credential Manager.
- THE RECORDS GO THERE TOO: the agents' logs, draft copies and sitting
  transcripts under `logs\\` (webapp/server/log_folder.py), the server's
  own output in `logs\\server.log`, and the Concierge's files for Moodle
  under `moodle_exports\\`.
- ONLY THE APP MAY USE THE API. Each launch takes a free port and makes a
  new secret key. The server prints one line, READY_PREFIX followed by
  JSON with the port and the address that opens the app; the desktop shell
  reads it and opens that address, which hands the window the key as a
  cookie named after the port (cookies ignore ports, so two launches in one
  browser would otherwise overwrite each other's). Every /api request
  without it gets 401, and one sent from any other page, even another
  server on this machine, gets 403: another program on the same computer,
  or a web page in a browser, can't drive the agents, read the banks or
  spend the AI keys. The key never appears in a log.
- IT SERVES THE BUILT PAGES (webapp/web/dist, MathJax included), so no
  Vite and no second server.
- GIT AND GH COME WITH THE APP (packaged, docs/desktop_plan.md step 4):
  use_bundled_tools() puts them first on PATH for this server and every
  program it starts, and makes git sign in to GitHub with gh's login, so
  nobody installs either and pushing never stops at a password prompt.
- --watch-stdin: the server stops when its standard input closes, which is
  what happens when the desktop shell that started it quits or crashes. No
  server is left running in the background: open connections (an events
  stream) get SHUTDOWN_GRACE_SECONDS to finish, then are cut.

Everything here sits around create_app(): no route changes for desktop
mode, so all of it carries over to the web app (where hosting replaces the
key with real sign-in).
"""

import argparse
import dataclasses
import json
import logging
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
from typing import Callable, Optional

from dotenv import dotenv_values
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agents import analysis_run, assistant_switch, computer_banks, idle_checks, local_github, local_stack, moodle_export, question_banks
from agents.app_name import APP_NAME
from agents.question_bank import read_all_question_files
from agents.stack_api_client import StackApiClient
from webapp.server import foundations
from webapp.server.app import create_app, guard
from webapp.server.log_folder import use_log_folder
from webapp.server.run_host import CREATED, ENDED_STATES, WAITING_FOR_USER, InProcessRunHost
from webapp.server.settings import (EDINBURGH_STACK_API_URL, DesktopSettings, Gh, KeyStore, WindowsKeyStore, apply_assistants, check_key,
                                    save_enabled, settings_routes)

APP_FOLDER_NAME = "STACK Authoring"
SETTINGS_FILE = "settings.env"
BANKS_FILE = "question_banks.json"

# IDEMS's STACK server (docs/desktop_plan.md): the desktop app's default, so
# nobody needs Docker. settings.env's STACK_API_URL overrides it.
IDEMS_STACK_API_URL = "https://stackapi-1-43834256136.europe-west1.run.app"

_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DEFAULT_PAGES_DIR = os.path.join(_PROJECT_ROOT, "webapp", "web", "dist")

# The line the desktop shell waits for on the server's standard output.
READY_PREFIX = "STACK_DESKTOP_READY "

KEY_COOKIE = "stack_desktop_key"

# How long open connections get to finish when the server is asked to stop.
# Without a limit, an events stream kept the server alive for up to 5
# minutes after its shell had gone (review, 2026-10-08).
SHUTDOWN_GRACE_SECONDS = 3

# A plot the student preview shows: named by the SHA-256 of its bytes
# (webapp/server/preview.py), so nobody can ask for one without already
# knowing what it contains. It needs no key because the preview runs in a
# sandboxed frame with no origin of its own, whose requests go without the
# window's cookie (seen in Chromium, the review of 2026-10-08).
_PLOT_PATH = re.compile(r"^/api/preview/plots/[0-9a-f]{64}\.[a-z0-9]{1,5}$")

# The server's own log is started afresh above this size (the previous one is kept as server.log.1).
_SERVER_LOG_LIMIT_BYTES = 5_000_000


# Where the packaged app keeps git and gh, under the folder of its server program
# (packaging/build_server.py puts them there): MinGit's cmd\git.exe, gh's bin\gh.exe.
BUNDLED_GIT = os.path.join("tools", "git", "cmd" if sys.platform == "win32" else "bin")
BUNDLED_GH = os.path.join("tools", "gh", "bin")
# gh's program in that folder: a Mac's has no ".exe".
GH_PROGRAM = "gh.exe" if sys.platform == "win32" else "gh"


def _has_git() -> bool:
    """
    Whether this Mac has a git that runs. A new one has only /usr/bin/git, a stand-in that opens a window to install Apple's
    command line tools; xcode-select says whether they are there without opening it.
    """
    found = shutil.which("git")
    if found != "/usr/bin/git":
        return bool(found)
    return subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True, stdin=subprocess.DEVNULL).returncode == 0


def _carried_git(app_dir: str, environ) -> list:
    """
    The folder of the app's own git to put on PATH, or none. On Windows always. On a Mac only when the computer has none
    (2026-12-31): a person's own knows their sign-ins (the Keychain's helper comes with Apple's git, not with ours).
    Ours was made to stand anywhere, so it is told where its parts are.
    """
    folder = os.path.join(app_dir, BUNDLED_GIT)
    if not os.path.isdir(folder) or (sys.platform == "darwin" and _has_git()):
        return []
    if sys.platform == "darwin":
        environ.update(where_its_parts_are(folder))
    return [folder]


def where_its_parts_are(folder: str) -> dict:
    """What a Mac's git carried by the app has to be told; `folder`: the one its program is in."""
    root = os.path.dirname(folder)
    return {"GIT_EXEC_PATH": os.path.join(root, "libexec", "git-core"),
            "GIT_TEMPLATE_DIR": os.path.join(root, "share", "git-core", "templates"),
            "GIT_CONFIG_SYSTEM": os.path.join(root, "etc", "gitconfig")}


def use_bundled_tools(app_dir: str, environ=os.environ) -> list:
    """
    Put the app's own git and gh first on PATH, and answer the folders put
    there (none outside the packaged app, where these folders don't exist).

    With gh there, git is also told to sign in to GitHub through `gh auth
    git-credential`, which is what `gh auth setup-git` writes into a
    person's settings; here it is set for this process and its children only
    (GIT_CONFIG_COUNT), so the person's own git configuration is never
    changed. There is no blank entry to clear other helpers: Windows deletes
    an environment variable set to "", so git would see GIT_CONFIG_COUNT
    promise a value that isn't there and stop ("missing config value",
    exit 128). MinGit has no helper of its own, and gh's is added last.
    """
    added = _carried_git(app_dir, environ) + [folder for folder in [os.path.join(app_dir, BUNDLED_GH)] if os.path.isdir(folder)]
    if added:
        environ["PATH"] = os.pathsep.join(added + [environ.get("PATH", "")])
    gh = os.path.join(app_dir, BUNDLED_GH, GH_PROGRAM)
    if os.path.isfile(gh):
        count = int(environ.get("GIT_CONFIG_COUNT", "0") or 0)
        helper = "credential.https://github.com.helper"
        environ[f"GIT_CONFIG_KEY_{count}"] = helper
        environ[f"GIT_CONFIG_VALUE_{count}"] = f"!'{gh.replace(os.sep, '/')}' auth git-credential"
        environ["GIT_CONFIG_COUNT"] = str(count + 1)
    return added


def default_data_dir() -> str:
    """The person's own folder for the app: %APPDATA%\\STACK Authoring (the home folder where there is no APPDATA)."""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    return os.path.join(base, APP_FOLDER_NAME)


class SettingsUnreadable(ValueError):
    """settings.env exists but can't be read as text: the message says which file and what to do."""


def load_settings(data_dir: str, environ=os.environ) -> dict:
    """
    Put settings.env's values into `environ` (the process's environment by
    default; the agents read their settings from there) and answer them.

    In order: PYTHON_DOTENV_DISABLED turns off every load_dotenv() call in
    this process and in any it starts, so the agents' own calls (seven, each
    reading this project's .env when a value is needed) read nothing, even a
    name added to that file later; then settings.env's values win over the
    environment the app was started with; then STACK_API_URL becomes IDEMS's
    address if it is still blank.

    WHY THE SWITCH, not setting each of the project .env's names blank (the
    first version, changed after the review of 2026-10-08): that missed a
    name added to .env after launch, and a blank name is not an absent one
    (ANTHROPIC_BASE_URL='' gives the Anthropic client an empty address).
    The switch is python-dotenv's own (requirements.txt pins a version that
    has it); dotenv_values(), used here for settings.env, ignores it.

    settings.env is read as UTF-8 with or without a BOM (PowerShell writes
    one); anything else raises SettingsUnreadable rather than renaming the
    first setting or stopping with a traceback.
    """
    path = os.path.join(data_dir, SETTINGS_FILE)
    settings = {}
    if os.path.exists(path):
        try:
            values = dotenv_values(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            raise SettingsUnreadable(f"{path} isn't UTF-8 text: open it in Notepad and save it as UTF-8.") from None
        settings = {name: value for name, value in values.items() if value is not None}
    environ["PYTHON_DOTENV_DISABLED"] = "1"
    environ.update(settings)
    if not environ.get("STACK_API_URL"):
        environ["STACK_API_URL"] = IDEMS_STACK_API_URL
    return settings


def _desktop_directory(data_dir: str) -> foundations.Directory:
    """The one local account, saying where its model keys come from in desktop mode."""
    account = dataclasses.replace(
        foundations.local_account(),
        connections=(foundations.Connection(kind="repos", source="the local gh login"),
                     foundations.Connection(kind="model_keys", source=os.path.join(data_dir, SETTINGS_FILE))),
    )
    return foundations.Directory(accounts=[account], workspaces=[foundations.local_workspace()])


def _key_matches(given: str, key: str) -> bool:
    return secrets.compare_digest(given.encode("utf-8"), key.encode("utf-8"))


class _Pages(StaticFiles):
    """
    The built pages, and index.html for every address that is a page of the
    app rather than a file (/banks/Linear algebra, /settings/stack): the
    pages route themselves in the browser, so reloading the window on one of
    those addresses would otherwise answer "not found". A missing file at
    the top (/favicon.png) and anything under /api, /assets, /mathjax,
    /preview or /stackjs still answer 404. A page's address may end in .xml: a
    question's is its file's path in the bank.
    """

    _NOT_PAGES = ("api", "assets", "mathjax", "preview", "stackjs")

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as missing:
            parts = path.replace("\\", "/").split("/")
            top_level_file = len(parts) == 1 and "." in parts[0]
            if missing.status_code != 404 or parts[0] in self._NOT_PAGES or top_level_file:
                raise
            return await super().get_response("index.html", scope)


def _serve_pages(app: FastAPI, pages_dir: str) -> None:
    """The built pages at /, after every API route."""
    if not os.path.isfile(os.path.join(pages_dir, "index.html")):
        raise FileNotFoundError(f"No built pages in {pages_dir}: run `npm run build` in webapp/web first.")
    # Windows reads these types from the registry, where another program may
    # have changed them (.js as text/plain is a known case), and a browser
    # refuses a module script that isn't served as JavaScript.
    for content_type, extension in (("text/javascript", ".js"), ("text/css", ".css"), ("image/svg+xml", ".svg"),
                                    ("font/woff", ".woff"), ("font/otf", ".otf"), ("application/json", ".json")):
        mimetypes.add_type(content_type, extension)
    app.mount("/", _Pages(directory=pages_dir, html=True), name="pages")


def key_cookie_name(port: int) -> str:
    """The key's cookie, one per port: cookies are shared by every port of 127.0.0.1."""
    return f"{KEY_COOKIE}_{port}"


def create_desktop_app(data_dir: str, key: str, port: int, pages_dir: str = DEFAULT_PAGES_DIR,
                       key_store: Optional[KeyStore] = None, gh: Optional[Gh] = None,
                       key_checker: Callable = check_key, **create_app_options) -> FastAPI:
    """
    The API and the pages for desktop mode, served on 127.0.0.1:`port`, with
    the person's banks list and records in `data_dir` and every /api
    request needing `key` (see the module docstring). Call load_settings()
    first. The Settings and first run (webapp/server/settings.py) keep AI
    keys in `key_store` (Windows Credential Manager in the real app; this
    process only by default) and reach GitHub through `gh`; tests pass
    stand-ins for both, for `key_checker`, and in `create_app_options` for
    create_app().
    """
    os.makedirs(data_dir, exist_ok=True)
    banks_file = os.path.join(data_dir, BANKS_FILE)
    question_banks._config_path = lambda: banks_file
    # The person's banks are question_banks.json in their folder, nothing else:
    # the single-bank QUESTION_BANK_ROOT fallback (a developer's setting) would
    # show a bank they never added, and saving the list would keep it there.
    os.environ.pop("QUESTION_BANK_ROOT", None)
    new_sitting_session = use_log_folder(os.path.join(data_dir, "logs"))
    moodle_export.EXPORT_DIR = os.path.join(data_dir, "moodle_exports")
    # The person's private materials (agents/materials.py), with their other files.
    os.environ["MATERIALS_DIR"] = os.path.join(data_dir, "materials")
    # The person's own rules (agents/rules.py: the "My rules" layer), there too.
    os.environ["MY_RULES_FILE"] = os.path.join(data_dir, "my_rules.md")
    # And their Moodles' import pages (agents/moodle_sites.py, Settings › Moodle).
    os.environ["MOODLES_FILE"] = os.path.join(data_dir, "moodles.json")
    # And their own copies of the assistants' instructions (agents/definitions.py, the Agents page).
    os.environ["MY_AGENTS_DIR"] = os.path.join(data_dir, "my_agents")
    # And the pipelines they make (agents/pipelines.py).
    os.environ["MY_PIPELINES_DIR"] = os.path.join(data_dir, "my_pipelines")
    # And their own copies of the lists the checks know (agents/check_lists.py, issue #66).
    os.environ["MY_CHECKS_DIR"] = os.path.join(data_dir, "my_checks")
    # And their own code for a check (agents/my_code.py, issue #66): only here, on their own computer, may it run.
    os.environ["MY_CODE_DIR"] = os.path.join(data_dir, "my_code")
    # And their own reference pages (agents/reference_files.py, the Documentation tab).
    os.environ["MY_REFERENCE_DIR"] = os.path.join(data_dir, "my_reference")
    # The batches (agents/batch.py, session 5), kept so a restart loses none.
    os.environ["BATCHES_DIR"] = os.path.join(data_dir, "batches")
    # The plan library's index of their banks (agents/plan_library.py), built by itself: beside their banks'
    # list, since the app's own folder may be read-only once installed.
    os.environ["PRIVATE_PLAN_INDEX"] = os.path.join(data_dir, "private_plan_index.json")
    # The kept transcriptions of images in GitHub issues (agents/issue_images.py).
    os.environ["ISSUE_IMAGES_DIR"] = os.path.join(data_dir, "issue_images")
    # The open bank's copy, which the app makes and keeps up to date by itself (agents/open_bank.py), with
    # their other files: the app's own folder may be read-only once installed. OPEN_BANK_DIR in settings.env,
    # a copy of their own, still wins.
    os.environ["OPEN_BANK_HOME"] = os.path.join(data_dir, "open_bank")
    # The banks kept on this computer only (agents/computer_banks.py): the repositories their copies push to.
    os.environ[local_github.HOME_ENV] = os.path.join(data_dir, "computer_banks")
    cookie = key_cookie_name(port)
    own_origins = {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}
    settings = DesktopSettings(data_dir, key_store or KeyStore(), gh or Gh(), key_checker, IDEMS_STACK_API_URL)

    def new_session_with_choices():
        """A sitting's session: the setup the keys allow, then the person's own choices of model per assistant."""
        session = new_sitting_session()
        apply_assistants(session, settings)
        return session

    create_app_options.setdefault("host", InProcessRunHost(new_session=new_session_with_choices))
    create_app_options.setdefault("directory", _desktop_directory(data_dir))
    # The chat panel's conversations: the person's own, with their other files, never in a bank (issue #6).
    create_app_options.setdefault("conversations_dir", os.path.join(data_dir, "conversations"))
    # The question previews STACK rendered, kept so a question seen before shows at once after a restart.
    create_app_options.setdefault("preview_store_dir", os.path.join(data_dir, "previews"))
    app = create_app(**create_app_options)

    @app.middleware("http")
    async def _only_this_app(request: Request, call_next):
        """
        Every /api request comes from this server's own pages, if it names
        a page at all (app.py's own check lets any local port through), and
        carries this launch's key (a cookie the window got from
        /desktop/open); plots excepted, see _PLOT_PATH.
        """
        path = request.url.path
        if path == "/api" or path.startswith("/api/"):
            origin = request.headers.get("origin")
            if origin is not None and origin not in own_origins:
                return JSONResponse(status_code=403, content={"detail": "Only the app's own pages may call it."})
            if not _PLOT_PATH.match(path) and not _key_matches(request.cookies.get(cookie, ""), key):
                return JSONResponse(status_code=401, content={"detail": f"Only the {APP_NAME} app may use this server."})
        return await call_next(request)

    @app.middleware("http")
    async def _mathjax_for_the_preview(request: Request, call_next):
        """MathJax's fonts are fetched with CORS from the preview's sandboxed frame (webapp/web/vite.config.ts does the same)."""
        response = await call_next(request)
        if request.url.path.startswith("/mathjax/"):
            response.headers["Access-Control-Allow-Origin"] = "*"
        elif not request.url.path.startswith(("/api", "/assets/")):
            # The address is the same at each launch (bind_usual_port): after an update the window must ask
            # whether its pages changed. /assets/ names change with their content.
            response.headers.setdefault("Cache-Control", "no-cache")
        return response

    # Outermost: a request must name this machine (a web page that renamed
    # its own site to 127.0.0.1's address, "DNS rebinding", is refused).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

    @app.get("/desktop/open", include_in_schema=False)
    def open_the_app(request: Request):
        """
        Where the desktop shell first points its window: with the right key
        it hands the window the key as a cookie (HttpOnly, so no page script
        can read it) and sends it to the app. Outside /api: it is the
        sign-in, not a thing in a workspace, so it has no guard().
        """
        if not _key_matches(request.query_params.get("key", ""), key):
            # Seen by a person who opened the address in a browser: words, not JSON.
            return HTMLResponse(_ONLY_FROM_THE_APP, status_code=403)
        response = RedirectResponse("/", status_code=303)
        response.set_cookie(cookie, key, httponly=True, samesite="strict", path="/")
        return response

    app.include_router(settings_routes(guard, settings))
    app.state.desktop_settings = settings
    app.state.idle_checks = _idle_checks(app, settings)

    @app.post("/api/here", status_code=204)
    def somebody_is_here(allowed=Depends(guard("bank.read", "workspace"))):
        """A key or a click in the app: the checks it runs by itself stop (agents/idle_checks.py)."""
        app.state.idle_checks.person_is_here()

    settings.ask_github()   # now, in the background: the first page doesn't wait for GitHub's answer
    # An agent's switch_assistant, at the person's request, saves the choice where Settings keeps it.
    assistant_switch.use_saver(lambda agent, on: save_enabled(settings, agent, on))
    _serve_pages(app, pages_dir)
    return app


def _idle_checks(app: FastAPI, settings: DesktopSettings) -> idle_checks.IdleChecks:
    """The checks run while nobody uses the app (agents/idle_checks.py), on this app's banks and its STACK. main() starts them."""
    def browser():
        browsers = app.state.browsers
        if foundations.LOCAL_WORKSPACE_ID not in browsers:
            browsers[foundations.LOCAL_WORKSPACE_ID] = app.state.new_browser()
        return browsers[foundations.LOCAL_WORKSPACE_ID]

    def read(bank_name: str) -> tuple:
        bank = question_banks.resolve_bank(bank_name)
        return read_all_question_files(bank_root=bank.path, layout=bank.layout), bank.path

    def client():
        address = (os.environ.get("STACK_API_URL") or settings.idems_stack_url).rstrip("/")
        return None if address in (settings.idems_stack_url.rstrip("/"), EDINBURGH_STACK_API_URL) else StackApiClient()

    def busy() -> bool:
        return analysis_run.any_alive() or any(
            s["state"] not in ENDED_STATES + (CREATED, WAITING_FOR_USER) for s in app.state.host.list(foundations.LOCAL_WORKSPACE_ID))

    return idle_checks.IdleChecks(
        banks=lambda: browser().bank_names(), keys=lambda bank: browser().marks_of(bank), read=read,
        changed=lambda bank: {path: when for path, (_, when) in browser().histories(bank).items()}, client=client, busy=busy)


_ONLY_FROM_THE_APP = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>{APP_NAME}</title>
<body style="font: 16px/1.5 system-ui, sans-serif; max-width: 32rem; margin: 20vh auto; padding: 0 1rem">
<h1 style="font-size: 1.4rem">Open {APP_NAME} from its icon</h1>
<p>This address works only inside the {APP_NAME} app's own window. Close this page and start {APP_NAME} from
the desktop or the Start menu: your work is there.</p></body></html>"""

PORT_FILE = "port"   # in the person's folder: the port their app was opened on last


def bind_usual_port(data_dir: str) -> socket.socket:
    """
    The port of the last launch if it is still free, else a new one, kept for the next.

    WHY (Michele, 2026-12-28: "it takes ages to open"): the window keeps what it remembers by address, port
    included. With a new port at each launch every list, the last bank and "About STACKER was seen" were
    forgotten, so each opening read the bank from GitHub again before showing anything.
    """
    path = os.path.join(data_dir, PORT_FILE)
    try:
        with open(path, encoding="ascii") as f:
            usual = int(f.read().strip())
        if 1024 <= usual <= 65535:
            return bind_free_port(usual)
    except (OSError, ValueError):
        pass   # never written, not a number, or taken by another program just now
    sock = bind_free_port()
    try:
        os.makedirs(data_dir, exist_ok=True)
        with open(path, "w", encoding="ascii") as f:
            f.write(str(sock.getsockname()[1]))
    except OSError:
        pass   # opens all the same; the next launch takes another
    return sock


def bind_free_port(port: int = 0) -> socket.socket:
    """
    A socket on this machine only (127.0.0.1), on a port the system picks
    free (or on `port`; OSError when it is taken). Bound here and handed to the server, so no other program can take
    the port between choosing and listening. On Windows it is also
    exclusive: another program can't bind the same port beside it.
    """
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        sock.bind(("127.0.0.1", port))
    except OSError:
        sock.close()
        raise
    return sock


def ready_line(port: int, key: str) -> str:
    """The one line the desktop shell reads: the port, and the address that opens the app with this launch's key."""
    return READY_PREFIX + json.dumps({"port": port, "open": f"http://127.0.0.1:{port}/desktop/open?key={key}"})


def exit_when_stream_closes(server, stream) -> None:
    """Read `stream` until it ends (the desktop shell quit or crashed), then ask the server to stop; also if reading fails."""
    try:
        for _ in stream:
            pass
    finally:
        server.should_exit = True


_WINDOWS_STANDARD_HANDLES = {0: -10, 1: -11, 2: -12}   # STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE


def replace_standard_stream(source_fd: int, standard_fd: int) -> None:
    """
    Make `standard_fd` (0, 1 or 2) a copy of `source_fd`, and tell Windows too.

    WHY (found 2026-10-12, a colleague's first run: "[WinError 6] The handle
    is invalid" for every gh and git call): os.dup2 updates Windows' own
    standard handle only in plain Python. In the packaged server (PyInstaller)
    it doesn't, so Windows' handle kept pointing at the pipe dup2 had just
    closed, and Python, starting any program without its own stdin, copies
    that dead handle and fails. Setting it here makes both runs the same.
    """
    os.dup2(source_fd, standard_fd)
    if sys.platform == "win32":
        import ctypes
        import msvcrt
        ctypes.windll.kernel32.SetStdHandle(_WINDOWS_STANDARD_HANDLES[standard_fd],
                                            ctypes.c_void_p(msvcrt.get_osfhandle(standard_fd)))


def detach_standard_input():
    """
    The shell's pipe, for exit_when_stream_closes only; from here on the server's
    own standard input is NUL, and so is every program it starts (git, gh).

    WHY (found 2026-10-08, the first time a page made the server run git): on
    Windows, starting a program copies the server's standard input to it, and
    while the watcher's read is waiting on that pipe the copy waits too, for
    ever. Every git and gh call, the agents' included, would have hung in the
    desktop app. The watcher reads a private copy no program inherits.
    """
    private = os.dup(0)   # not inherited by programs the server starts
    nul = os.open(os.devnull, os.O_RDONLY)
    replace_standard_stream(nul, 0)
    os.close(nul)
    return os.fdopen(private, "r", encoding="utf-8", errors="replace")


def _open_server_log(data_dir: str):
    """logs/server.log, for appending; one over the size limit is kept as server.log.1 and started afresh."""
    logs = os.path.join(data_dir, "logs")
    os.makedirs(logs, exist_ok=True)
    path = os.path.join(logs, "server.log")
    if os.path.exists(path) and os.path.getsize(path) > _SERVER_LOG_LIMIT_BYTES:
        os.replace(path, path + ".1")
    return open(path, "a", encoding="utf-8", buffering=1)


def main(argv: Optional[list] = None) -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="The server in desktop mode (the desktop app starts it).")
    parser.add_argument("--data-dir", default=None, help=f"the person's folder (default: %%APPDATA%%\\{APP_FOLDER_NAME})")
    parser.add_argument("--pages", default=DEFAULT_PAGES_DIR, help="the built pages (default: webapp/web/dist)")
    parser.add_argument("--watch-stdin", action="store_true", help="stop when standard input closes")
    args = parser.parse_args(argv)

    if getattr(sys, "frozen", False):
        use_bundled_tools(os.path.dirname(sys.executable))
    data_dir = args.data_dir or default_data_dir()
    try:
        load_settings(data_dir)
    except SettingsUnreadable as problem:
        print(problem, file=sys.stderr)
        sys.exit(2)
    computer_banks.give_git_a_name(data_dir)
    key_store = WindowsKeyStore()
    key_store.load(os.path.join(data_dir, SETTINGS_FILE))
    key = secrets.token_urlsafe(32)
    sock = bind_usual_port(data_dir)
    port = sock.getsockname()[1]
    app = create_desktop_app(data_dir, key, port, pages_dir=args.pages, key_store=key_store)

    app.state.idle_checks.start()
    local_stack.start_if_used()

    server_log = _open_server_log(data_dir)
    handler = logging.StreamHandler(server_log)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)

    class AnnouncingServer(uvicorn.Server):
        """Says it is ready only once it listens; from then on, everything it prints goes to server.log."""

        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if not self.should_exit:
                print(ready_line(port, key), flush=True)
                # Everything printed from now on, by the server or a program it
                # starts, goes to server.log, never into the shell's pipe (which
                # nobody reads any more: a full pipe would stop whoever writes).
                sys.stdout.flush()
                replace_standard_stream(server_log.fileno(), 1)
                replace_standard_stream(server_log.fileno(), 2)
                sys.stdout = sys.stderr = server_log

    # No access log: the address that opens the app carries the key.
    server = AnnouncingServer(uvicorn.Config(app, log_config=None, access_log=False,
                                             timeout_graceful_shutdown=SHUTDOWN_GRACE_SECONDS))
    if args.watch_stdin:
        threading.Thread(target=exit_when_stream_closes, args=(server, detach_standard_input()), daemon=True).start()
    try:
        server.run(sockets=[sock])
    finally:
        local_stack.stop()


if __name__ == "__main__":
    main()
