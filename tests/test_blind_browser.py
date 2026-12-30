"""The blind testers' browser (tools/blind_browser_mcp.py): it presses what the tester named, and a visit finds the last one's browser."""
import os
import sys

import pytest

pytest.importorskip("playwright", reason="the testers' browser drives Playwright, which the app itself doesn't need")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import blind_browser_mcp as blind  # noqa: E402

PAGE = """<button onclick="document.title='put back'">All back to last save</button>
<button onclick="document.title='saved'">Save</button><button onclick="document.title='quiz'">Save the quiz</button>"""


@pytest.mark.slow
def test_a_button_named_exactly_wins_over_one_that_only_holds_the_word():
    """2026-12-28: "Save" pressed "All back to last save", and the tester reported a lost edit."""
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        try:
            chrome = p.chromium.launch(channel="chrome")
        except playwright.Error:
            pytest.skip("no Chrome here")
        page = chrome.new_page()
        page.set_content(PAGE)
        browser = blind.Browser.__new__(blind.Browser)
        browser.pages, browser.current = [page], 0
        for role in ("button", None):
            found, many = browser._clickable("Save", role, 0)
            found.click()
            assert (page.title(), many) == ("saved", 1)
        browser._clickable("Save the", None, 0)[0].click()
        assert page.title() == "quiz", "part of the words still finds it"
        # A sentence of the page that holds the word, and the preview's own button in its frame: three testers "saw no mark" (2026-12-30).
        page.set_content("""<p onclick="document.title='text'">STACK checks it first: Check</p>
<iframe srcdoc="<button onclick=&quot;top.document.title='checked'&quot;>Check</button>"></iframe>""")
        page.frame_locator("iframe").get_by_role("button").wait_for()
        browser._clickable("Check", None, 0)[0].click()
        assert page.title() == "checked"
        # Waiting ends when the work on the screen does, not at the last second.
        page.set_content("""<span class="spinner" id="s">.</span><script>setTimeout(() => document.getElementById('s').remove(), 1500)</script>""")
        assert int(browser._waited(30).split()[0]) <= 6
        chrome.close()


def test_the_visits_of_one_person_share_a_browser_and_a_single_visit_starts_new(tmp_path):
    assert blind.kept_browser(str(tmp_path / "T08" / "round1")) == blind.kept_browser(str(tmp_path / "T08" / "round2"))
    assert blind.kept_browser(str(tmp_path / "T07")) == ""
