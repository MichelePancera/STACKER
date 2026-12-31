"""
webapp/server/desktop.py: the server in desktop mode (docs/desktop_plan.md,
step 2, 2026-10-08) and webapp/server/log_folder.py. Settings from the
person's folder and never from this project's .env, the launch key on every
/api request, the built pages, the records in the person's folder, and one
real launch the way the desktop shell will start it. No key, no Docker, no
call outside this machine.

The review of 2026-10-08 added the tests marked "(review)": each failed on
the first version.
"""

import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest
import requests
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from agents import api_check_log, moodle_export, pipeline_runner, pipeline_usage_log, question_banks, usage_log
from tests.test_session_draft import QUESTION_XML
from webapp.server import desktop
from webapp.server.log_folder import use_log_folder

KEY = "the-key-of-this-launch"
PORT = 8123
COOKIE = desktop.key_cookie_name(PORT)
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(autouse=True)
def restore_module_settings(monkeypatch):
    """Desktop mode moves module settings for the whole process: put each back after the test."""
    for module, name in ((question_banks, "_config_path"), (pipeline_runner, "DRAFTS_DIR"),
                         (moodle_export, "EXPORT_DIR"),
                         (usage_log, "LOG_PATH"), (api_check_log, "LOG_PATH"),
                         (pipeline_usage_log, "LOG_PATH"), (pipeline_usage_log, "JOURNAL_PATH")):
        monkeypatch.setattr(module, name, getattr(module, name))


@pytest.fixture
def pages(tmp_path):
    """A stand-in for webapp/web/dist: the page, a script, and MathJax with one font."""
    folder = tmp_path / "pages"
    (folder / "assets").mkdir(parents=True)
    (folder / "mathjax" / "fonts").mkdir(parents=True)
    (folder / "index.html").write_text("<!doctype html><title>STACK authoring</title>", encoding="utf-8")
    (folder / "assets" / "app.js").write_text("export {};", encoding="utf-8")
    (folder / "mathjax" / "MathJax.js").write_text("// MathJax", encoding="utf-8")
    (folder / "mathjax" / "fonts" / "MathJax_Main-Regular.woff").write_bytes(b"wOFF")
    return str(folder)


def _desktop_client(data, pages, port=PORT, **options):
    app = desktop.create_desktop_app(str(data), KEY, port, pages_dir=pages, **options)
    return TestClient(app, base_url=f"http://127.0.0.1:{port}")


@pytest.fixture
def client(tmp_path, pages):
    return _desktop_client(tmp_path / "data", pages)


def _write(path, text, encoding="utf-8"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding=encoding)
    return str(path)


# --- Settings ----------------------------------------------------------------------


def test_settings_come_from_the_persons_folder(tmp_path):
    data = tmp_path / "data"
    _write(data / "settings.env", "XAI_API_KEY=from-settings\nGITHUB_LOGIN=someone\n")
    environ = {}

    applied = desktop.load_settings(str(data), environ=environ)

    assert applied == {"XAI_API_KEY": "from-settings", "GITHUB_LOGIN": "someone"}
    assert environ == {"XAI_API_KEY": "from-settings", "GITHUB_LOGIN": "someone",
                       "PYTHON_DOTENV_DISABLED": "1", "STACK_API_URL": desktop.IDEMS_STACK_API_URL}


def test_nothing_from_the_projects_env_reaches_the_agents_even_a_name_added_later(tmp_path, monkeypatch):
    """
    (review) The first version set each name of the project's .env blank at
    launch: a name added afterwards still came in through the agents' own
    load_dotenv() calls, and a blank ANTHROPIC_BASE_URL is not an absent one.
    """
    for name in ("PYTHON_DOTENV_DISABLED", "STACK_API_URL", "ANTHROPIC_BASE_URL", "DESKTOP_TEST_LATER"):
        monkeypatch.delenv(name, raising=False)
    project_env = _write(tmp_path / "repo" / ".env", "ANTHROPIC_BASE_URL=http://somewhere\n")

    desktop.load_settings(str(tmp_path / "data"), environ=os.environ)
    _write(tmp_path / "repo" / ".env", "ANTHROPIC_BASE_URL=http://somewhere\nDESKTOP_TEST_LATER=leaked\n")
    load_dotenv(project_env)   # what each agent module does, when it needs a value

    assert "ANTHROPIC_BASE_URL" not in os.environ
    assert "DESKTOP_TEST_LATER" not in os.environ


def test_the_stack_address_is_idems_unless_settings_name_another(tmp_path):
    environ = {}
    desktop.load_settings(str(tmp_path / "empty"), environ=environ)
    assert environ["STACK_API_URL"] == desktop.IDEMS_STACK_API_URL

    data = tmp_path / "data"
    _write(data / "settings.env", "STACK_API_URL=http://localhost:3080\n")
    environ = {}
    desktop.load_settings(str(data), environ=environ)
    assert environ["STACK_API_URL"] == "http://localhost:3080"


def test_the_environment_the_app_was_started_with_is_kept_unless_settings_change_it(tmp_path):
    data = tmp_path / "data"
    _write(data / "settings.env", "XAI_API_KEY=from-settings\n")
    environ = {"ANTHROPIC_API_KEY": "from-windows", "XAI_API_KEY": "from-windows"}

    desktop.load_settings(str(data), environ=environ)

    assert environ["ANTHROPIC_API_KEY"] == "from-windows"
    assert environ["XAI_API_KEY"] == "from-settings"


def test_a_settings_file_saved_by_powershell_is_read_or_named(tmp_path):
    """(review) A BOM used to rename the first setting; UTF-16 stopped the server with a traceback."""
    data = tmp_path / "bom"
    _write(data / "settings.env", "ANTHROPIC_API_KEY=k\nXAI_API_KEY=x\n", encoding="utf-8-sig")
    environ = {}
    desktop.load_settings(str(data), environ=environ)
    assert environ["ANTHROPIC_API_KEY"] == "k"

    data = tmp_path / "utf16"
    path = _write(data / "settings.env", "ANTHROPIC_API_KEY=k\n", encoding="utf-16")
    with pytest.raises(desktop.SettingsUnreadable, match="save it as UTF-8") as raised:
        desktop.load_settings(str(data), environ={})
    assert path in str(raised.value)


def test_the_persons_folder_is_in_appdata(monkeypatch):
    monkeypatch.setenv("APPDATA", r"C:\Users\someone\AppData\Roaming")
    assert desktop.default_data_dir() == os.path.join(r"C:\Users\someone\AppData\Roaming", "STACK Authoring")


# --- Only the app may use the API ---------------------------------------------------------


def test_the_api_refuses_a_request_without_the_launch_key(client):
    response = client.get("/api/me")
    assert response.status_code == 401
    assert client.get("/api/openapi.json").status_code == 401


def test_the_open_address_hands_the_window_the_key_and_the_api_then_answers(client):
    refused = client.get("/desktop/open?key=wrong", follow_redirects=False)
    assert refused.status_code == 403 and "from its icon" in refused.text   # words for a person, not JSON
    assert client.get("/desktop/open", follow_redirects=False).status_code == 403

    response = client.get(f"/desktop/open?key={KEY}", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}={KEY};")
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    me = client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["desktop"] is True   # the pages ask for Settings only on the desktop app
    model_keys = [c for c in me.json()["account"]["connections"] if c["kind"] == "model_keys"]
    assert model_keys[0]["source"].endswith("settings.env")


def test_a_key_from_another_launch_is_refused(client):
    client.cookies.set(COOKIE, "the-key-of-yesterdays-launch")
    assert client.get("/api/me").status_code == 401
    client.cookies.clear()
    not_ascii = f"{COOKIE}=k\u00e9y".encode("latin-1")
    assert client.get("/api/me", headers={"cookie": not_ascii}).status_code == 401   # refused, not a crash


def test_two_launches_in_one_browser_keep_their_own_keys(tmp_path, pages):
    """(review) Cookies ignore the port: with one cookie name, opening the second launch logged the first out."""
    first = _desktop_client(tmp_path / "data1", pages, port=8123)
    second = _desktop_client(tmp_path / "data2", pages, port=8124)
    first.get(f"/desktop/open?key={KEY}")
    second.get(f"/desktop/open?key={KEY}")

    first.cookies.update(second.cookies)   # one browser's cookie jar holds both

    assert len(first.cookies) == 2
    assert first.get("/api/me").status_code == 200


def test_only_this_servers_own_pages_may_call_the_api(client):
    """(review) app.py lets any local port through; in desktop mode, a page from another local server is refused."""
    client.get(f"/desktop/open?key={KEY}")
    for origin in ("http://127.0.0.1:8888", "http://localhost:3000", "http://[::1]:8123", "null"):
        assert client.post("/api/sittings", headers={"Origin": origin}).status_code == 403, origin
    for origin in (f"http://127.0.0.1:{PORT}", f"http://localhost:{PORT}"):
        assert client.get("/api/me", headers={"Origin": origin}).status_code == 200, origin


def test_a_preview_plot_needs_no_key_because_its_name_is_its_contents_hash(tmp_path, pages):
    """The sandboxed preview frame loads plots without the window's cookie (desktop._PLOT_PATH)."""
    # The preview's own "this machine only" check would answer the test client first.
    client = _desktop_client(tmp_path / "data", pages, preview_loopback_only=False)
    plot = client.get("/api/preview/plots/" + "a" * 64 + ".svg")
    assert plot.status_code == 404   # the route answered: no such plot here
    assert client.get("/api/preview/plots/notahash.svg").status_code == 401


def test_a_preview_widget_needs_no_key_and_is_never_the_app_page(tmp_path, pages):
    """(2026-10-13) A JSXGraph/Parsons widget runs with no origin, so no cookie: /stackjs sits outside /api."""
    client = _desktop_client(tmp_path / "data", pages, preview_loopback_only=False)
    widget = client.get("/stackjs/widget/" + "a" * 64 + ".html", headers={"Origin": "null"})
    assert widget.status_code == 404 and "STACK authoring" not in widget.text   # the route answered: no such widget
    assert client.get("/stackjs/Not a file").status_code == 404


def test_a_request_naming_another_site_is_refused(client):
    """A web page that pointed its own name at 127.0.0.1 (DNS rebinding) is refused before anything else."""
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/", headers={"host": "localhost:5000"}).status_code == 200


# --- The pages -------------------------------------------------------------------------


def test_the_built_pages_are_served_without_a_key(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "STACK authoring" in page.text

    script = client.get("/assets/app.js")
    assert script.headers["content-type"].startswith("text/javascript")
    assert "access-control-allow-origin" not in script.headers

    mathjax = client.get("/mathjax/MathJax.js")
    assert mathjax.status_code == 200
    assert mathjax.headers["access-control-allow-origin"] == "*"


def test_mathjax_fonts_load_in_the_sandboxed_preview_frame(client):
    """(review) The frame fetches fonts with Origin "null", which app.py's check refused on every path: math showed in fallback glyphs."""
    font = client.get("/mathjax/fonts/MathJax_Main-Regular.woff", headers={"Origin": "null"})
    assert font.status_code == 200
    assert font.headers["access-control-allow-origin"] == "*"


def test_reloading_the_window_on_a_page_of_the_app_shows_the_app(client):
    """(step 3) The pages route themselves in the browser: a reload on /banks/... used to answer 404."""
    for address in ("/banks/Linear%20algebra", "/banks/Linear%20algebra/questions/a/b.xml", "/settings/stack", "/setup"):
        page = client.get(address)
        assert page.status_code == 200, address
        assert "STACK authoring" in page.text, address
    assert client.get("/assets/missing.js").status_code == 404
    assert client.get("/missing.png").status_code == 404
    assert client.get("/mathjax/nothing").status_code == 404
    assert client.get("/api/nothing").status_code in (401, 404)   # never the page


def test_no_built_pages_says_what_to_do(tmp_path):
    with pytest.raises(FileNotFoundError, match="npm run build"):
        desktop.create_desktop_app(str(tmp_path / "data"), KEY, PORT, pages_dir=str(tmp_path / "nothing"))


# --- The records go to the person's folder --------------------------------------------------


def test_the_banks_list_and_every_record_live_in_the_persons_folder(tmp_path, pages):
    data = tmp_path / "data"
    desktop.create_desktop_app(str(data), KEY, PORT, pages_dir=pages)

    logs = str(data / "logs")
    assert question_banks._config_path() == str(data / "question_banks.json")
    for path in (usage_log.LOG_PATH, api_check_log.LOG_PATH, pipeline_usage_log.LOG_PATH,
                 pipeline_usage_log.JOURNAL_PATH, pipeline_runner.DRAFTS_DIR):
        assert path.startswith(logs + os.sep)
    assert moodle_export.EXPORT_DIR == str(data / "moodle_exports")


def test_the_concierges_file_for_moodle_goes_to_the_persons_folder(tmp_path, pages):
    """(review) export_to_moodle wrote into this project's moodle_exports/, inside the installed app."""
    data = tmp_path / "data"
    desktop.create_desktop_app(str(data), KEY, PORT, pages_dir=pages)

    export = moodle_export.export_for_moodle("algebra/sample/sample.xml", QUESTION_XML)

    assert export.file_path == str(data / "moodle_exports" / "sample.xml")
    assert os.path.isfile(export.file_path)


def test_each_sitting_gets_its_own_transcript_in_the_log_folder(tmp_path):
    new_sitting_session = use_log_folder(str(tmp_path / "logs"))
    first, second = new_sitting_session(), new_sitting_session()
    assert os.path.dirname(first.log_path) == str(tmp_path / "logs" / "sessions")
    assert first.log_path != second.log_path
    assert first.session_id in first.log_path


# --- The launch -------------------------------------------------------------------------


def test_the_ready_line_gives_the_port_and_the_address_that_opens_the_app():
    line = desktop.ready_line(51234, KEY)
    assert line.startswith(desktop.READY_PREFIX)
    details = json.loads(line[len(desktop.READY_PREFIX):])
    assert details == {"port": 51234, "open": f"http://127.0.0.1:51234/desktop/open?key={KEY}"}


def test_a_free_port_on_this_machine_only():
    sock = desktop.bind_free_port()
    try:
        address, port = sock.getsockname()
        assert address == "127.0.0.1"
        assert port > 0
    finally:
        sock.close()


def test_each_launch_opens_on_the_port_of_the_last_one(tmp_path):
    """The window remembers by address: a new port each time forgot every list (Michele, 2026-12-28)."""
    first = desktop.bind_usual_port(str(tmp_path))
    port = first.getsockname()[1]
    beside = desktop.bind_usual_port(str(tmp_path))     # taken: another, and it opens all the same
    assert beside.getsockname()[1] != port
    beside.close()
    first.close()
    (tmp_path / desktop.PORT_FILE).write_text(str(port), encoding="ascii")
    again = desktop.bind_usual_port(str(tmp_path))
    assert again.getsockname()[1] == port
    again.close()
    (tmp_path / desktop.PORT_FILE).write_text("nonsense", encoding="ascii")
    desktop.bind_usual_port(str(tmp_path)).close()


def test_the_pages_are_asked_again_after_an_update_and_the_named_files_are_not(client):
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/assets/app.js").headers


def test_the_server_stops_when_the_desktop_shell_goes_away():
    server = SimpleNamespace(should_exit=False)
    desktop.exit_when_stream_closes(server, io.StringIO("anything\n"))
    assert server.should_exit is True


def test_the_server_stops_even_if_reading_from_the_shell_fails():
    """(review) A failed read used to end the watcher thread without stopping the server."""
    class Broken:
        def __iter__(self):
            raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    server = SimpleNamespace(should_exit=False)
    with pytest.raises(UnicodeDecodeError):
        desktop.exit_when_stream_closes(server, Broken())
    assert server.should_exit is True


# A process started like the packaged server, whose os.dup2 leaves Windows' own
# standard handle on what it just closed, as PyInstaller's does; then the
# server's own steps, then git started the way Gh.run used to (no stdin=).
_PACKAGED_DUP2_CHILD = r"""
import ctypes, os, subprocess, sys
sys.path.insert(0, sys.argv[1])
from webapp.server import desktop

kernel32 = ctypes.windll.kernel32
kernel32.GetStdHandle.restype = ctypes.c_void_p
real_dup2 = os.dup2

def packaged_dup2(source, target):
    left = kernel32.GetStdHandle(-10 - target)
    real_dup2(source, target)
    kernel32.SetStdHandle(-10 - target, ctypes.c_void_p(left))

os.dup2 = packaged_dup2
desktop.detach_standard_input()
print(subprocess.run(["git", "--version"], capture_output=True, text=True).stdout.strip())
"""


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' standard handles")
def test_the_packaged_server_can_still_start_programs_after_leaving_the_shells_pipe():
    """
    2026-10-12, a colleague's first run: every gh and git call in the installed
    app failed with "[WinError 6] The handle is invalid" (the page said to check
    the internet). The packaged server's dup2 left Windows' standard input on
    the closed pipe; replace_standard_stream now sets it. Started with a pipe
    and no window, as the desktop shell starts the server.
    """
    child = subprocess.run([sys.executable, "-c", _PACKAGED_DUP2_CHILD, PROJECT_ROOT], input="",
                           capture_output=True, text=True, timeout=60, creationflags=0x08000000)
    assert child.returncode == 0, child.stderr
    assert child.stdout.startswith("git version"), child.stdout


def test_every_program_the_app_starts_gets_no_standard_input():
    """
    Same day, the second guard: a program started without stdin= inherits the
    server's own standard input, which in the desktop app is a handle Windows
    can lose (above) or a pipe that hangs (detach_standard_input). Every
    subprocess call in the app's code names its stdin (DEVNULL, PIPE or input=).
    """
    import ast

    missing = []
    for folder in ("agents", os.path.join("webapp", "server"), "bank_tools"):
        for name in sorted(os.listdir(os.path.join(PROJECT_ROOT, folder))):
            if not name.endswith(".py"):
                continue
            path = os.path.join(PROJECT_ROOT, folder, name)
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess"
                        and node.func.attr in ("run", "Popen", "check_output", "check_call", "call")
                        and not {k.arg for k in node.keywords} & {"stdin", "input"}):
                    missing.append(f"{folder}/{name}:{node.lineno}")
    assert missing == []


def test_a_real_launch_as_the_desktop_shell_will_do_it(tmp_path, pages):
    """
    Starts `python -m webapp.server.desktop --watch-stdin` with a folder of
    its own, reads the ready line, opens the app, asks the API, holds a
    sitting's events stream open, then closes standard input as a quitting
    shell would: the server must stop within seconds even with the stream
    open (review: it used to wait up to 5 minutes), and its log must not
    hold the key.

    The server gets a keyring that holds nothing (never this computer's
    Credential Manager) and a PATH with git but no gh, so it can't reach
    GitHub: that is also the "gh isn't there" case, which must not be a
    server error (review, 2026-10-08).
    """
    data = tmp_path / "data"
    git = os.path.dirname(shutil.which("git"))
    if os.name != "nt":   # Homebrew keeps git and gh in one folder: git alone, in one of its own
        (tmp_path / "git").mkdir()
        os.symlink(shutil.which("git"), tmp_path / "git" / "git")
        git = str(tmp_path / "git")
    path = os.pathsep.join([git, os.path.dirname(sys.executable), *([] if os.name == "nt" else ["/usr/bin", "/bin"]),
                            os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")])
    assert shutil.which("gh", path=path) is None, "gh sits next to git here: this test would reach GitHub"
    process = subprocess.Popen(
        [sys.executable, "-m", "webapp.server.desktop", "--data-dir", str(data), "--pages", pages, "--watch-stdin"],
        cwd=PROJECT_ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8",
        env={**os.environ, "PATH": path, "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring"},
    )
    try:
        lines = []
        reader = threading.Thread(target=lambda: lines.append(process.stdout.readline()), daemon=True)
        reader.start()
        reader.join(timeout=60)
        assert lines and lines[0].startswith(desktop.READY_PREFIX), f"no ready line: {lines!r}"
        details = json.loads(lines[0][len(desktop.READY_PREFIX):])
        base = f"http://127.0.0.1:{details['port']}"
        key = details["open"].split("key=", 1)[1]

        assert requests.get(f"{base}/api/me", timeout=10).status_code == 401
        window = requests.Session()
        opened = window.get(details["open"], timeout=10)
        assert opened.status_code == 200 and "STACK authoring" in opened.text
        assert window.get(f"{base}/api/me", timeout=10).status_code == 200

        # (step 3) The server runs git while it watches its input: on Windows that
        # used to hang for ever (desktop.detach_standard_input).
        repo = tmp_path / "bank"
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run(["git", "remote", "add", "origin", "https://github.com/a/b.git"], cwd=repo, check=True)
        looked = window.post(f"{base}/api/settings/banks/inspect", json={"path": str(repo)}, timeout=30)
        assert looked.status_code == 200 and looked.json()["state"] == "found"
        assert looked.json()["can_save"] is None   # no gh: GitHub can't say

        sitting = window.post(f"{base}/api/sittings", timeout=10).json()["id"]
        events = window.get(f"{base}/api/sittings/{sitting}/events", stream=True, timeout=30)
        assert events.status_code == 200

        stopped_at = time.monotonic()
        process.stdin.close()
        process.wait(timeout=20)
        assert time.monotonic() - stopped_at < desktop.SHUTDOWN_GRACE_SECONDS + 10
        events.close()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    server_log = (data / "logs" / "server.log").read_text(encoding="utf-8")
    assert key not in server_log


def test_the_desktop_app_keeps_its_previews_in_the_persons_data_folder(tmp_path, pages):
    """Renders kept on disk (webapp/server/preview.py's PreviewStore) go with the person's other files, never in a bank."""
    data = tmp_path / "data"
    client = _desktop_client(data, pages)
    assert client.app.state.preview_store.folder == str(data / "previews")
