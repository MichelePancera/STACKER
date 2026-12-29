"""
The desktop app's built pages (webapp/web/dist) on the real desktop-mode
server, in headless Chrome at desktop width (1440 px): what only a browser
shows, because the pages keep things in memory between screens.

The server runs in this process with a stand-in gh, a key check and keys
kept in memory (as tests/test_webapp_settings.py): nothing reaches GitHub,
an AI provider or Windows Credential Manager. The bank folder is a real git
repository in a temporary folder; its question list is answered by the test
(reading it would download from its GitHub address).

Skipped without Playwright, a local Chrome or built pages, and when the
pages are older than their sources (`npm run build` in webapp/web): an old
build would test old code.
"""

import json
import os
import re
import threading
import time
from pathlib import Path

import pytest

from agents import api_check_log, moodle_export, pipeline_runner, pipeline_usage_log, question_banks, usage_log
from tests.test_webapp_settings import FakeGh, _checker, _git_repo
from webapp.server import desktop
from webapp.server.settings import KeyStore

sync_api = pytest.importorskip("playwright.sync_api")
uvicorn = pytest.importorskip("uvicorn")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB = PROJECT_ROOT / "webapp" / "web"
DIST = WEB / "dist"
KEY = "the-key-of-this-launch"


def _pages_are_current() -> bool:
    built = DIST / "index.html"
    if not built.is_file():
        return False
    newest_source = max(p.stat().st_mtime for p in (WEB / "src").rglob("*") if p.is_file())
    return built.stat().st_mtime >= newest_source


pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(not _pages_are_current(), reason="no built pages, or older than webapp/web/src: run `npm run build` in webapp/web"),
]


@pytest.fixture(autouse=True)
def restore_module_settings(monkeypatch):
    """Desktop mode moves module settings and environment names for the whole process: put each back after the test."""
    for module, name in ((question_banks, "_config_path"), (pipeline_runner, "DRAFTS_DIR"),
                         (moodle_export, "EXPORT_DIR"),
                         (usage_log, "LOG_PATH"), (api_check_log, "LOG_PATH"),
                         (pipeline_usage_log, "LOG_PATH"), (pipeline_usage_log, "JOURNAL_PATH")):
        monkeypatch.setattr(module, name, getattr(module, name))
    # create_desktop_app removes QUESTION_BANK_ROOT, which tests/conftest.py relies on: setenv records it to restore.
    monkeypatch.setenv("QUESTION_BANK_ROOT", os.environ.get("QUESTION_BANK_ROOT", ""))
    for name in ("ANTHROPIC_API_KEY", "XAI_API_KEY", "STACK_API_URL", "MOODLE_IMPORT_URL"):
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    monkeypatch.setenv("PYTHON_DOTENV_DISABLED", "1")


@pytest.fixture
def app_address(tmp_path):
    """The desktop server on a free port, serving the built pages; its address. A first run already done, no bank yet."""
    data = tmp_path / "data"
    data.mkdir()
    (data / "app.json").write_text(json.dumps({"setup_done": True}), encoding="utf-8")
    sock = desktop.bind_free_port()
    port = sock.getsockname()[1]
    app = desktop.create_desktop_app(str(data), KEY, port, pages_dir=str(DIST), key_store=KeyStore(),
                                     gh=FakeGh(), key_checker=_checker({}))
    server = uvicorn.Server(uvicorn.Config(app, log_config=None, access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        assert time.monotonic() < deadline, "the server didn't start"
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def page(app_address):
    with sync_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome")
        except Exception as problem:
            pytest.skip(f"no local Chrome for Playwright: {problem}")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        # A bank's question list would download from its GitHub address: answered here, empty.
        page.route("**/api/banks/*/questions", lambda route: route.fulfill(json={"questions": []}))
        # The first-open dialog ("About STACKER") would cover the page: marked as seen.
        page.add_init_script("try { localStorage.setItem('overview-seen', '1'); } catch (e) {}")
        page.goto(f"{app_address}/desktop/open?key={KEY}")
        yield page
        browser.close()


def test_a_bank_opened_from_the_first_screen_shows_at_once_on_home_and_in_the_top_bar(page, tmp_path):
    """
    Found 2026-10-08 on the first installed run: the home page read the list
    of banks (empty) once, and after a bank was added it still said there was
    none, until the app was reopened. The list is now read again after every
    settings change. The bank opens by the name chosen, not its folder's (the
    server's answer had it wrong, found by this test). Since 2026-12-29 a
    person with no bank starts on the first screen, not on an empty home.
    """
    expect = sync_api.expect
    folder = _git_repo(str(tmp_path / "linear-algebra"), "https://github.com/school/linear-algebra.git", questions=2)

    page.get_by_role("button", name="Open a bank I already have").click()
    page.get_by_role("radio", name="Use a folder on this computer").click()
    page.get_by_label("Folder").fill(folder)
    page.get_by_role("button", name="Look inside").click()
    expect(page.get_by_text("Found 2 questions.")).to_be_visible()
    page.get_by_label("Name here").fill("Linear algebra")
    page.get_by_role("button", name="Add this bank").click()
    expect(page).to_have_url(re.compile(r"/banks/Linear%20algebra$"))

    # The top bar knows the bank without a reload, and home opens it.
    expect(page.locator(".bank-switch__name")).to_have_text("Linear algebra")
    page.get_by_role("link", name="STACKER").click()
    expect(page).to_have_url(re.compile(r"/banks/Linear%20algebra$"))
    expect(page.get_by_role("link", name="New question")).to_be_visible()
    assert page.errors == []


def test_one_click_on_the_first_screen_opens_the_example_s_first_question(page):
    """The road of a person with no GitHub and no key (2026-12-29): one click, and a question is on the screen."""
    expect = sync_api.expect
    page.get_by_role("button", name="Try the example bank").click()
    expect(page.get_by_role("heading", name="An integral with helpful feedback", level=1)).to_be_visible(timeout=30_000)
    expect(page.locator(".bank-switch__name")).to_have_text("Example bank")
    page.go_back()   # the first screen was replaced, so Back doesn't return to it
    expect(page.get_by_role("button", name="Try the example bank")).to_have_count(0)


def test_reports_in_settings_are_automatic_by_default_and_one_click_to_change(page):
    """Settings > Reports (agents/reporting.py, issue #13): the defaults shown checked; a choice saves at once and stays."""
    expect = sync_api.expect
    page.get_by_role("link", name="Settings", exact=True).click()
    page.locator(".settings-nav").get_by_role("link", name="Reports").click()
    expect(page.get_by_role("radio", name=re.compile("Report them automatically"))).to_be_checked()
    expect(page.get_by_role("radio", name=re.compile("Draft a report for me to file"))).to_be_checked()
    page.get_by_role("radio", name=re.compile("Ask me first")).check()
    expect(page.get_by_text("Saved.")).to_be_visible()
    page.reload()
    expect(page.get_by_role("radio", name=re.compile("Ask me first"))).to_be_checked()
    assert page.errors == []
