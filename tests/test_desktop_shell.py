"""
The desktop shell, desktop/ (docs/desktop_plan.md, step 5, 2026-10-08): the
real Electron app started as a person would, with the real server
(`python -m webapp.server.desktop`) and stand-in pages, driven through
Chromium's debugging port with Playwright. The window at desktop width
(1440 px).

Checked: the window opens on the app and its API answers; the pages get
window.stackDesktop and no Node; a link, a new window or a frame going
outside the app opens nothing in the app (web addresses are handed to the
browser, which the test records instead of opening); a download goes
through the shell; a second copy doesn't start; closing the window stops
the server; the key never reaches a log; and the starting page's states
(settings unreadable, didn't start, server stopped) with their buttons.

Like test_a_real_launch_as_the_desktop_shell_will_do_it, the server gets a
keyring that holds nothing (never this computer's Credential Manager) and a
PATH with git but no gh, so it can't reach GitHub. No key, no Docker, no
call outside this machine: STACK_DESKTOP_TEST_RECORD makes the shell write
down "open the browser / Explorer / save a download" instead of doing it.

Skipped when Electron isn't installed (`npm install` in desktop/).
"""

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import pytest
import requests

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESKTOP = os.path.join(PROJECT_ROOT, "desktop")
ELECTRON = os.path.join(DESKTOP, "node_modules", "electron", "dist", "electron.exe")
# The shell's files, each named so that tools/affected_tests.py picks this test for a
# change to one of them (package-lock.json holds Electron's version).
SHELL_FILES = ["src/main.js", "src/server.js", "src/window.js", "src/rules.js", "src/preload.js",
               "src/start.html", "src/start.js", "src/start.css", "package-lock.json"]

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not os.path.isfile(ELECTRON), reason="Electron isn't installed: run `npm install` in desktop/"),
    pytest.mark.skipif(not all(os.path.isfile(os.path.join(DESKTOP, f)) for f in SHELL_FILES), reason="no desktop shell here"),
]

# Like Playwright, psutil is only needed for this test: skipped where it isn't installed (GitHub's test run).
psutil = pytest.importorskip("psutil")
sync_api = pytest.importorskip("playwright.sync_api")


def test_the_shells_rules_hold():
    """desktop/tests/rules.test.js: where the window may go and what leaves it, without a window."""
    result = subprocess.run(["node", "--test", "tests/rules.test.js"], cwd=DESKTOP, capture_output=True, text=True,
                            encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.fixture
def pages(tmp_path):
    """Stand-in built pages: the app's page and the preview's frame."""
    folder = tmp_path / "pages"
    (folder / "assets").mkdir(parents=True)
    (folder / "preview").mkdir()
    (folder / "index.html").write_text("<!doctype html><title>STACK authoring</title><h1>The app</h1>", encoding="utf-8")
    (folder / "preview" / "frame.html").write_text("<!doctype html><title>preview</title>", encoding="utf-8")
    return str(folder)


class Shell:
    """One launch of the desktop app: Electron, its output, and Playwright attached to its window."""

    def __init__(self, tmp_path, pages, data, python=sys.executable):
        self.data = data
        self.record_file = tmp_path / "record.jsonl"
        path = os.pathsep.join([os.path.dirname(shutil.which("git")), os.path.dirname(sys.executable),
                                os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32")])
        assert shutil.which("gh", path=path) is None, "gh sits next to git here: this test would reach GitHub"
        self.env = {**os.environ, "PATH": path, "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring",
                    "STACK_DESKTOP_PYTHON": python, "STACK_DESKTOP_PAGES": pages,
                    "STACK_DESKTOP_TEST_RECORD": str(self.record_file)}
        self.env.pop("ELECTRON_RUN_AS_NODE", None)   # VS Code's terminals set it: Electron would run as plain Node
        self.process = subprocess.Popen(
            [ELECTRON, DESKTOP, f"--data-dir={data}", "--remote-debugging-port=0"],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=self.env, text=True, encoding="utf-8", errors="replace")
        self.output = []
        self._devtools = threading.Event()
        threading.Thread(target=self._read, daemon=True).start()
        assert self._devtools.wait(60), f"Electron didn't open its debugging port: {self.output!r}"
        self.endpoint = next(m.group(1) for line in self.output if (m := re.search(r"DevTools listening on (ws://\S+)", line)))
        self.debug_list = "http://" + self.endpoint.split("/")[2] + "/json/list"
        self.playwright = sync_api.sync_playwright().start()
        self.browser = None
        self.page = None
        self._window()

    def _read(self):
        for line in self.process.stdout:
            self.output.append(line)
            if "DevTools listening on" in line:
                self._devtools.set()

    def _window(self, prefix=("file:", "http:"), timeout=30):
        """
        The window's page, once it shows an address starting with `prefix`.
        The address is read from Chromium's own list of pages: going from the
        starting page (a file) to the app (http), or back, moves the page to
        another of Chromium's processes, and Playwright, attached to Electron,
        doesn't follow. So it is attached again whenever that happened.
        """
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            urls = [t["url"] for t in requests.get(self.debug_list, timeout=5).json() if t["type"] == "page"]
            if any(url.startswith(prefix) for url in urls):
                if self.page is None or self.page.is_closed() or not self.page.url.startswith(prefix):
                    if self.browser is not None:
                        self.browser.close()
                    self.browser = self.playwright.chromium.connect_over_cdp(self.endpoint)
                    self.page = next(p for c in self.browser.contexts for p in c.pages if p.url.startswith(prefix))
                    self.page.set_viewport_size({"width": 1440, "height": 900})
                return self.page
            time.sleep(0.2)
        raise AssertionError(f"no window at {prefix}; pages: {urls}")

    def windows(self):
        """The app's windows, as Chromium lists them."""
        return [t for t in requests.get(self.debug_list, timeout=5).json() if t["type"] == "page"]

    def wait_for(self, predicate, what, timeout=60):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.2)
        raise AssertionError(f"timed out waiting for {what}; the window is at {self.page.url[:60]}")

    def wait_for_app(self):
        page = self._window("http://127.0.0.1:", timeout=60)
        page.wait_for_load_state()
        return int(page.url.split(":")[2].split("/")[0])

    def wait_for_start_page(self, state):
        self.wait_for(lambda: any(f"state={state}" in t["url"] for t in self.windows()), f"the {state} page")
        self._window("file:")
        self.page.wait_for_load_state()

    def recorded(self):
        if not self.record_file.exists():
            return []
        return [json.loads(line) for line in self.record_file.read_text(encoding="utf-8").splitlines()]

    def servers(self):
        """The app's server processes (with a venv, its python.exe starts the real one: both count)."""
        found = []
        for child in psutil.Process(self.process.pid).children(recursive=True):
            try:
                if "webapp.server.desktop" in " ".join(child.cmdline()):
                    found.append(child)
            except psutil.Error:
                pass
        return found

    def detach(self):
        """
        Lets go of the window. Needed before it may ask "leave without
        saving?": attached this way, Playwright would take that question for
        itself, and Electron's own handling (the shell's) would never run.
        """
        if self.browser is not None:
            self.browser.close()   # attached over CDP: this only disconnects
        self.browser = self.page = None

    def close_window(self):
        """What the person does: close the window (Windows' close message, as the X sends); the app then quits."""
        self.detach()
        subprocess.run(["taskkill", "/pid", str(self.process.pid)], capture_output=True)
        self.process.wait(timeout=30)

    def shell_log(self):
        return (self.data / "logs" / "shell.log").read_text(encoding="utf-8")

    def end(self):
        try:
            self.playwright.stop()
        except Exception:
            pass
        if self.process.poll() is None:
            subprocess.run(["taskkill", "/pid", str(self.process.pid), "/T", "/F"], capture_output=True)
            self.process.wait(timeout=30)


def test_the_window_opens_the_app_and_the_shell_keeps_it_safe(tmp_path, pages):
    data = tmp_path / "data"
    shell = Shell(tmp_path, pages, data)
    try:
        port = shell.wait_for_app()
        page = shell.page
        assert page.title() == "STACK authoring"
        assert page.evaluate("window.innerWidth") == 1440

        # The API answers the window (it holds the key's cookie).
        me = page.evaluate("fetch('/api/me').then(async r => [r.status, await r.json()])")
        assert me[0] == 200 and me[1]["desktop"] is True
        key = next(c["value"] for c in page.context.cookies() if c["name"] == f"stack_desktop_key_{port}")

        # The pages get the three functions of the DesktopBridge, and no Node.
        assert page.evaluate("Object.keys(window.stackDesktop).sort()") == ["onUpdateProgress", "openExternal", "openFolder", "pickFolder", "update"]   # update + its progress since 0.4.0 (desktop/src/update.js)
        assert page.evaluate("[typeof require, typeof process, typeof module, typeof Buffer, typeof window.stackStart]") == [
            "undefined"] * 5

        # Outside links: a target=_blank link, window.open and a navigation of the page itself. None opens a
        # window or leaves the app; the web addresses are handed to the browser.
        page.evaluate("""() => {
            const link = document.createElement('a');
            link.href = 'https://example.org/blank'; link.target = '_blank'; link.textContent = 'out';
            document.body.appendChild(link); link.click();
            window.open('https://example.org/popup');
        }""")
        page.evaluate("location.href = 'https://example.org/navigate'")
        shell.wait_for(lambda: len([r for r in shell.recorded() if r["kind"] == "browser"]) >= 3, "the browser handovers", 30)
        time.sleep(1)
        assert len(shell.windows()) == 1
        assert page.url.startswith(f"http://127.0.0.1:{port}/")
        assert [r["value"] for r in shell.recorded() if r["kind"] == "browser"] == [
            "https://example.org/blank", "https://example.org/popup", "https://example.org/navigate"]

        # A frame inside the page, sandboxed like the student preview, can't go outside either.
        page.evaluate("""() => { const f = document.createElement('iframe'); f.id = 'f';
            f.setAttribute('sandbox', 'allow-scripts allow-same-origin');
            f.src = '/preview/frame.html'; document.body.appendChild(f); }""")
        frame_at = """() => { try { return document.getElementById('f').contentWindow.location.href; }
                              catch { return 'another site'; } }"""
        shell.wait_for(lambda: page.evaluate(frame_at).endswith("/preview/frame.html"), "the frame")
        page.evaluate("document.getElementById('f').src = 'https://example.org/in-a-frame'")
        # Waits for the shell's own word, not a pause a slow connection would outlast (review).
        shell.wait_for(lambda: "blocked: a frame inside the page tried to leave the app" in shell.shell_log(), "the block", 30)
        assert page.evaluate(frame_at) != "another site"
        assert not any(r["value"].endswith("/in-a-frame") for r in shell.recorded())

        # The bridge's own checks.
        assert page.evaluate("stackDesktop.openExternal('file:///C:/Windows/').then(() => 'opened', () => 'refused')") == "refused"
        assert page.evaluate("stackDesktop.openExternal('https://github.com/x').then(() => 'opened')") == "opened"
        assert page.evaluate("stackDesktop.openFolder('C:\\\\no\\\\such\\\\folder').then(() => 'opened', () => 'refused')") == "refused"
        assert page.evaluate("stackDesktop.openFolder('\\\\\\\\server\\\\share').then(() => 'opened', () => 'refused')") == "refused"
        assert page.evaluate(f"stackDesktop.openFolder({json.dumps(str(tmp_path))}).then(() => 'opened')") == "opened"

        # A download (Download for Moodle saves a file like this one) goes through the shell's Save As.
        page.evaluate("""() => { const a = document.createElement('a');
            a.href = URL.createObjectURL(new Blob(['<quiz/>'], {type: 'text/xml'})); a.download = 'question.xml';
            document.body.appendChild(a); a.click(); }""")
        shell.wait_for(lambda: {"kind": "download", "value": "question.xml"} in shell.recorded(), "the download", 30)
        assert {"kind": "browser", "value": "https://github.com/x"} in shell.recorded()
        assert {"kind": "folder", "value": str(tmp_path)} in shell.recorded()

        # One copy at a time: a second one for the same folder ends at once, without a window or a server.
        servers = {p.pid for p in shell.servers()}
        assert servers
        second = subprocess.run([ELECTRON, DESKTOP, f"--data-dir={data}"], env=shell.env, capture_output=True, timeout=30)
        assert second.returncode == 0
        assert len(shell.windows()) == 1
        assert {p.pid for p in shell.servers()} == servers

        # A page with changes not saved asks to stay (the editor does): Electron alone would keep the
        # window open without a word, so closing did nothing (review). The shell asks; the test answers Leave.
        # (Attached afresh: Playwright still waits for the navigation the shell blocked above.)
        shell.detach()
        page = shell.wait_for_app() and shell.page
        page.click("h1")   # a person's click: a page may only ask to stay after one
        page.evaluate("window.addEventListener('beforeunload', (e) => e.preventDefault())")

        # Closing the window stops the server, within the server's own grace time: the shell's own word,
        # "stopped" (it says "killed" past STOP_GRACE_MS, desktop/src/server.js). A stopwatch here failed
        # only when the full suite loaded the machine, 22 s of a busy Electron quitting (2026-11-25).
        server_processes = shell.servers()
        shell.close_window()
        gone, alive = psutil.wait_procs(server_processes, timeout=30)
        assert not alive, "the server outlived the app"
        assert "quitting (server: stopped)" in shell.shell_log()
        assert {"kind": "asked-to-leave", "value": "Leave"} in shell.recorded()
    finally:
        shell.end()

    # The key: not in Electron's output, the shell's log or the server's.
    assert key not in "".join(shell.output)
    assert key not in shell.shell_log()
    assert key not in (data / "logs" / "server.log").read_text(encoding="utf-8")


def test_the_starting_page_says_what_went_wrong(tmp_path, pages):
    """Settings unreadable (desktop.py's message, word for word), Try again once it's fixed, and a server that stops."""
    data = tmp_path / "data"
    data.mkdir()
    (data / "settings.env").write_text("STACK_API_URL=http://127.0.0.1:1\n", encoding="utf-16")
    shell = Shell(tmp_path, pages, data)
    try:
        shell.wait_for_start_page("settings")
        assert shell.page.text_content("#problem-title") == "Your settings file can't be read."
        assert shell.page.text_content("#problem-text") == (f"{data / 'settings.env'} isn't UTF-8 text: "
                                                      "open it in Notepad and save it as UTF-8.")
        assert shell.page.evaluate("[typeof window.stackDesktop, typeof require]") == ["undefined", "undefined"]
        shell.page.click("#show-settings")
        shell.wait_for(lambda: {"kind": "show", "value": str(data / "settings.env")} in shell.recorded(), "Show the file", 30)

        (data / "settings.env").write_text("", encoding="utf-8")
        shell.page.click("#retry")
        shell.wait_for_app()

        # The server stops by itself (here: killed): the window says so and starts it again, even
        # from a page asking to stay, since nothing can be saved any more (review).
        shell.page.evaluate("document.body.innerHTML = '<h1>The app</h1>'")
        shell.page.click("h1")
        shell.page.evaluate("window.addEventListener('beforeunload', (e) => e.preventDefault())")
        shell.detach()
        for process in shell.servers():
            process.kill()
        shell.wait_for_start_page("stopped")
        assert shell.page.text_content("#problem-title") == "STACKER's server stopped."
        shell.page.click("#retry")
        shell.wait_for_app()
        shell.close_window()
    finally:
        shell.end()


@pytest.mark.parametrize("python", ["no-python.exe", "python.cmd"])
def test_a_server_that_cant_start(tmp_path, pages, python):
    """
    No program where the shell looks, or one Windows won't start this way (a
    .cmd file): "didn't start", the log folder opens, and Try again really
    tries again (review: it did nothing after a missing program, and a .cmd
    left the page on "Starting" for ever).
    """
    data = tmp_path / "data"
    program = tmp_path / python
    if python.endswith(".cmd"):
        program.write_text("@echo off\n", encoding="utf-8")
    shell = Shell(tmp_path, pages, data, python=str(program))
    try:
        shell.wait_for_start_page("failed")
        assert shell.page.text_content("#problem-title") == "STACKER didn't start."
        shell.page.click("#logs")
        shell.wait_for(lambda: {"kind": "folder", "value": str(data / "logs")} in shell.recorded(), "the log folder", 30)
        assert "couldn't be started" in shell.shell_log()
        shell.page.click("#retry")
        shell.wait_for(lambda: shell.shell_log().count("starting the server") == 2, "a second try", 30)
        shell.wait_for_start_page("failed")
        shell.close_window()
    finally:
        shell.end()
