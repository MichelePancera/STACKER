"""Browser test of the web app's first screens, at desktop width (1440 x 900).

    python webapp/web/e2e/browser_test.py [--parts] [--shots DIR] [--axe] [--url http://127.0.0.1:5173] [--only REGEX]

--only runs the checks whose name matches, and the first open, which the rest need: a minute, to look
into one failure. A check can lean on one before it, so the whole run is the one that counts.

--parts is the whole run as four stretches at the same time (PARTS), 6 minutes instead of 25: the
way to run it all.

Without --url it starts its own stand-in server (webapp/server/standin.py: a
stand-in bank and a fake STACK-API, no Docker, no network, nothing billed) and
its own Vite dev server pointed at it, and stops both at the end. With --url it
tests a web app already running against the stand-in. Its ports are 8766 (the stand-in)
and 5174 (Vite) unless BROWSER_TEST_STANDIN_PORT and BROWSER_TEST_VITE_PORT say others,
so two runs can go side by side.

Desktop width only, run once at the end of a batch (plan section 0, "How to run
the build"). Needs Playwright (Python), a local Chrome and `npm install` done in
webapp/web. Exit code 1 if any check failed.

What it checks: the top bar (docs/ui_restructure.md 2.1: the places of your
work (three since the Moodle place went, 2026-11-09), the current one marked on every page; the last bank opened, which "/" opens; the
bank switcher keeping the place; Agents gone, Pipeline after the line; the area tabs of
the Pipeline, one page for the back link; the run pill's Finish later asking
once); About STACKER, once, never over Setup; the list (categories, idnumbers, tags,
versions, search, category filter, folding); a question (versions menu and an
older version, the road on a bank Moodle uses and its one-time note); the
student preview (render with maths, live validation, Check and its mark, fill
in correct answers, start again, variants, languages, plots, STACK down; a question opened
before shown at once from the page's memory, not drawn again, and one never opened once its
category has been got ready in the background; Hide remembered
on every page, the preview in a window of its own: Check in it, kept on a page without a
preview, back on close, and in the editor following the unsaved edits); the
hand editor (Moodle's sections in order, the question page's preview moved in still loaded,
the colours in the code boxes, the preview following the edit, a box's
Undo, the tree from the server's parser with D3's quiet line, Check with STACK,
Save draft, Add to bank, Download for Moodle, leaving with unsaved changes); the
design page; + New question's two roads (the AI author's on the stand-in's
scripted conversation: plan, Build it, a build, a review with a mark to confirm,
Add to bank; Stop from the top bar; a photo attached, read into text, corrected
and sent; the blank form filled in and saved as a draft); requests and drafts (issue
#5: the stand-in GitHub's issues with assignees and nested sub-issues, New issue,
comment, assign, Start working on this by hand and with the AI author, the Drafts tab,
close as done; the lists read again when shown, and a batch's way back from In progress); the chat with the agents (issue #6: opened from the top bar, a message
to the stand-in Concierge, the same panel on the next page with its "Sees:" line
following, Hide and Show, in a window of its own and back (issue #18), no "Reconnecting" through the server's routine stream closes, a reload back to the same conversation, the AI author's page
showing it in its column, and its messages joined across sittings); the plan editor (issue
#6 part B: a question's plan as sections, edited and saved as a draft; the Planner's first
draft opened from the AI author's page, a hand save the chat hears, and the Planner's
Build it while edits are unsaved asking Keep mine / Take the Planner's); the Agents page (issue
#13: a part of an assistant's instructions saved as your own copy, kept, put back to default, and
the worked example's check); the Pipeline page (a box per assistant, its arrows, a name to its
instructions); the restructure's pages (docs/ui_restructure.md 8.5-8.10: Waiting for you, the empty
bank's start card, ticked questions into one Moodle file or a quiz, a plan-only draft, a question's
draft added with its Next bar, the calm blank form, the Planner asking with the cursor in the chat,
Change with the AI, Run as a batch from the row, Questions' Download for Moodle menu and a quiz's two steps,
Settings' groups, the first screen with the desktop answers faked); the
polish of 2026-10-30 (the run pill's few words on one line beside the bank's whole name; the editor's chat
as a narrow rail; an ended conversation left behind on a new question's page, a live one saying what it is
about; Edit the plan once on the AI page; no build chip on an untouched blank form);
every page has a way forward (docs/ui_restructure.md 8.11: a filled button or a Next
bar, or a back link on an expert page, and one filled button at most); no script errors,
no sideways scroll; both themes, with the preview light in the dark theme; with --axe,
WCAG 2.1 A/AA by axe-core.
"""
import argparse
import os
import re
import socket
import stat
import subprocess
import sys
import struct
import time
import traceback
import zlib
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

WEB = Path(__file__).resolve().parent.parent
REPO = WEB.parent.parent
AXE = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
# Two runs side by side (two builders' worktrees, say) each give their own ports.
STANDIN_PORT = int(os.environ.get("BROWSER_TEST_STANDIN_PORT") or 8766)
VITE_PORT = int(os.environ.get("BROWSER_TEST_VITE_PORT") or 5174)
# The servers and taskkill start with no console window of their own on Windows: started from a
# process without one (an agent's shell), each flashed a window on Michele's desktop (2026-10-30).
NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
# Short, so the chat checks live through the server's routine stream closes (5 minutes for real).
STANDIN_STREAM_SECONDS = 5


def wait_for(url: str, seconds: float = 60) -> None:
    import urllib.request
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return
        except Exception:
            time.sleep(0.5)
    raise RuntimeError(f"{url} didn't answer within {seconds}s")


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def start_servers(folder: str) -> list:
    for port in (STANDIN_PORT, VITE_PORT):
        if not port_free(port):
            raise RuntimeError(f"Port {port} is in use: stop whatever runs there, or pass --url.")
    standin = subprocess.Popen([sys.executable, "-m", "webapp.server.standin", "--port", str(STANDIN_PORT),
                                "--stream-seconds", str(STANDIN_STREAM_SECONDS), "--folder", folder], cwd=REPO,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    env = {**os.environ, "WEBAPP_API": f"http://127.0.0.1:{STANDIN_PORT}"}
    vite = subprocess.Popen(f"npx vite --port {VITE_PORT}", cwd=WEB, env=env, shell=True,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    wait_for(f"http://127.0.0.1:{STANDIN_PORT}/api/banks")
    wait_for(f"http://127.0.0.1:{VITE_PORT}/")
    return [standin, vite]


def own_standin_folder() -> str:
    """This run's own folder for the stand-in's banks (a short temporary path: git refuses long ones)."""
    import tempfile
    return tempfile.mkdtemp(prefix="stack-standin-browser-")


def stop(processes: list, folder: str) -> None:
    """
    Stop the servers, then delete this run's stand-in folder, and only that one (the walk round of
    2026-10-30: deleting every stack-standin-* folder that appeared during the run wiped other runs'
    live banks mid-walk).
    """
    import shutil
    for p in processes:
        if os.name == "nt":  # the whole tree: npx starts node, which starts esbuild
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=NO_WINDOW)
        else:
            p.terminate()
    # Stopped this way, the stand-in can't delete its own folder: do it here.
    # A killed process lets go of its files a moment later: try a few times.
    for _ in range(10 if folder else 0):
        if not os.path.exists(folder):
            break
        time.sleep(0.5)
        try:
            # git keeps its objects read-only, which Windows won't delete: clear that first.
            shutil.rmtree(folder, onexc=lambda fn, path, _: (os.chmod(path, stat.S_IWRITE), fn(path)))
        except OSError:
            pass  # still held: the next try


class Run:
    """Collects failures instead of stopping at the first, so one run reports everything."""

    def __init__(self, page: Page, shots):
        self.page, self.shots, self.failures, self.errors = page, shots, [], []
        self.only = None  # --only: the checks to run
        self.part, self.at = 0, 1  # --part: which, and the one the run has reached
        # Every control seen anywhere in the run, with what it says when the pointer rests on it (shell/explain.ts): looked at twice a
        # second, so a dialog or a menu that opens for one step counts too. Kept beside the photos, to read the lines over.
        self.explained = set()
        page.expose_function("__heardExplained", lambda found: self.explained.update(found))
        page.add_init_script("if (window === window.top) setInterval(() => { const f = window.__explained?.() ?? []; if (f.length) window.__heardExplained(f); }, 500);")
        page.on("pageerror", lambda e: self.errors.append(f"page error: {e}"))
        # A resource that failed to load is named by its address, so a check can tell an expected one from the rest.
        page.on("console", lambda m: self.errors.append(f"console: {m.text}" + (f" ({m.location.get('url', '')})" if "Failed to load resource" in m.text else ""))
                if m.type == "error" and "favicon" not in m.text else None)

    def check(self, name: str, fn) -> None:
        if self.only and not self.only.search(name) and not name.startswith("first open"):
            return
        self.at = PARTS.index(name) + 2 if name in PARTS else self.at
        if self.part and OF_PART.get(name, self.at) != self.part and not name.startswith(("first open", "every ")):
            return
        self.errors.clear()
        began = time.monotonic()
        try:
            fn()
        except Exception as e:  # noqa: BLE001 - every failure is reported, with its check's name
            lines = str(e).splitlines()
            # Playwright's first line says what failed; its call log says which locator ("waiting for ...").
            waited = next((line.strip() for line in lines if "waiting for" in line), "")
            # The line of the check it stopped at: some of Playwright's messages don't say what was waited for.
            at = [f.lineno for f in traceback.extract_tb(e.__traceback__) if f.filename.endswith("browser_test.py")]
            self.failures.append(f"{name}: line {at[-1] if at else '?'}: {lines[0][:300]}" + (f" ({waited[:200]})" if waited else ""))
            self.shot(f"FAILED-{re.sub(r'[^a-z0-9]+', '-', name.lower())[:40]}")
        over = self.page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        if over > 1:
            self.failures.append(f"{name}: the page scrolls sideways by {over}px")
        for err in self.errors:
            self.failures.append(f"{name}: {err[:300]}")
        if self.shots:
            (self.shots / "explained.txt").write_text("\n".join(sorted(self.explained)), encoding="utf-8")
        took = time.monotonic() - began
        print(("ok    " if not any(f.startswith(name + ":") for f in self.failures) else "FAIL  ") + name + (f"  ({took:.0f} s)" if took >= 10 else ""))

    def shot(self, name: str) -> None:
        if self.shots:
            self.page.screenshot(path=str(self.shots / f"{name}.png"), full_page=True)

    def axe(self, name: str) -> None:
        # Colours are read once what opens has finished opening: half faded in, any text is pale.
        # A second at most: an animation held still never ends, and the whole run waited on it (2026-12-29).
        self.page.evaluate("Promise.race([new Promise(r => setTimeout(r, 1000)), Promise.all(document.getAnimations().filter(a => a.effect.getTiming().iterations !== Infinity).map(a => a.finished.catch(() => 0)))])")
        self.page.add_script_tag(url=AXE)
        found = self.page.evaluate("axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa']}})"
                                   ".then(r => r.violations.map(v => v.id + ' (' + v.impact + ') ' + v.nodes.slice(0,2).map(n => n.target.join(' ')).join(', ')))")
        for v in found:
            self.failures.append(f"{name}: axe {v}")


def tiny_png() -> bytes:
    """A real 40 x 20 PNG (grey), made here so the test needs no image file or library."""
    width, height = 40, 20
    rows = b"".join(b"\x00" + b"\x99\x99\x99" * width for _ in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def confirm_add_private(page: Page) -> bool:
    """
    Add to bank asks whether the question is a Community or a Private question, Private picked (work/sharing.tsx, 2026-11-29): the
    dialog's Add to bank, the choice left as it is. Once a bank: Private is remembered (2026-12-29), so later adds don't ask.
    """
    if page.evaluate("Object.keys(localStorage).some(k => k.startsWith('stack-authoring.private-in.'))"):
        return False
    dialog = page.get_by_role("alertdialog", name="Add this to your bank?")
    expect(dialog.get_by_role("radio", name=re.compile("^Private question"))).to_be_checked()
    expect(dialog.get_by_role("radio", name=re.compile("^Community question"))).not_to_be_checked()
    dialog.get_by_role("button", name="Add to bank").click()
    return True


def plan_first(page: Page) -> None:
    """New question, once described: Careful, with the plan shown first (components/Modes.tsx, 2026-12-29)."""
    page.get_by_role("radio", name="Careful").click()
    page.get_by_role("checkbox", name=re.compile("Show me the plan first")).check()
    page.get_by_role("button", name=re.compile("^Make the (question|change)$")).click()


def frame(page: Page):
    # The page's own preview: a kept one waiting off screen sits outside <main> (shell/Keep.tsx).
    return page.frame_locator("main iframe.preview-iframe")


def mark_frame(page: Page, value: str) -> None:
    """Leaves a mark inside the preview's frame: a frame loaded again has lost it."""
    page.locator("main iframe.preview-iframe").element_handle().content_frame().evaluate("v => { window.__mark = v; }", value)


def frame_mark(page: Page):
    return page.locator("main iframe.preview-iframe").element_handle().content_frame().evaluate("() => window.__mark ?? null")


# Where the run can be cut: a check often uses what the one before it made, and these three start afresh. Every part also opens the app
# and ends with the checks that look at all it has seen.
PARTS = ("editor: Moodle's sections in Moodle's order, tests folded, the preview, the colours",
         "AI road: New question, plan, Build it, review with an answer to confirm, Add to bank",
         "chat: open by default on the bank page, a message to the Concierge")

# One of the last stretch that ends the drafts the third one makes.
OF_PART = {"in progress: a draft's page shows the draft, and Add to bank puts it in the bank after a warning": 3}


def in_parts(rest: list) -> int:
    """The whole run in `n` processes, each with its own servers, bank and browser: 25 minutes one after the other (2026-12-31)."""
    import tempfile
    n = len(PARTS) + 1
    print(f"{n} parts at the same time; what each says comes when it ends.", flush=True)
    going = []
    for k in range(1, n + 1):
        said = tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")
        env = {**os.environ, "BROWSER_TEST_STANDIN_PORT": str(STANDIN_PORT + 20 * k), "BROWSER_TEST_VITE_PORT": str(VITE_PORT + 20 * k), "PYTHONIOENCODING": "utf-8"}
        going.append((said, subprocess.Popen([sys.executable, __file__, *rest, "--part", str(k)], env=env, stdout=said, stderr=said, creationflags=NO_WINDOW)))
    bad = 0
    for k, (said, process) in enumerate(going, 1):
        bad += process.wait() != 0
        said.seek(0)
        print(f"--- part {k} of {n}\n{said.read()}", flush=True)
    print(f"{bad} of {n} parts with problems")
    return 1 if bad else 0


def main() -> int:
    # A check's name can hold a character Windows' console code page can't print ("⋯"); without this the
    # print of its "ok" line crashed the whole run and every later check was skipped (2026-12-04).
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--url")
    ap.add_argument("--shots")
    ap.add_argument("--axe", action="store_true")
    ap.add_argument("--only", type=re.compile)
    ap.add_argument("--part", type=int, default=0, help="one stretch of the run (PARTS)")
    ap.add_argument("--parts", action="store_true", help="the whole run, its stretches at the same time")
    args = ap.parse_args()
    if args.parts:
        return in_parts([a for a in sys.argv[1:] if a != "--parts"])
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    folder = "" if args.url else own_standin_folder()
    processes = [] if args.url else start_servers(folder)
    base = args.url or f"http://127.0.0.1:{VITE_PORT}"
    try:
        with sync_playwright() as p:
            # Chrome as people have it: Playwright turns off Chromium's slowing of timers in hidden frames and
            # background windows, which hid a preview frame typesetting at one step a second in the desktop app
            # (2026-11-11: 10-15 s a question). Left on, the preview checks that time a question catch it.
            browser = p.chromium.launch(channel="chrome", ignore_default_args=[
                "--disable-background-timer-throttling", "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"])
            context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
            page = context.new_page()
            expect.set_options(timeout=15_000)
            run = Run(page, shots)
            run.only = args.only
            run.part = args.part
            q = lambda title: page.get_by_role("link", name=title, exact=True)  # noqa: E731
            # What one check makes and a later one reads: the AI road's page (ai_url).
            made = {}
            filled = re.compile(r"\bbtn--primary\b")

            def open_categories():
                """Categories start closed (2026-10-08): open each one still closed."""
                expect(page.locator(".qgroup__head").first).to_be_visible()
                closed = page.locator(".qgroup__head button[aria-expanded='false']")
                while closed.count():
                    closed.first.click()

            def pick(title):
                """A question from the list, its category opened first."""
                open_categories()
                q(title).click()

            def end_the_run():
                """The run pill: Stop while an assistant works; while it waits for you, Finish later, which asks once."""
                pill = page.locator(".run-pill")
                later = pill.get_by_role("button", name=re.compile(r"^(Finish later|End chat)$"))
                stop = pill.get_by_role("button", name="Stop", exact=True)
                idle = page.locator(".assistant").get_by_text("Waiting for you", exact=True).first
                expect(later.or_(stop).or_(idle).first).to_be_visible()
                page.wait_for_timeout(500)
                if not pill.count():
                    # A Guide or Coordinator that only waits, its panel in sight, has no pill (2026-12-28): ended on the server.
                    for item in page.request.get(base + "/api/conversations").json()["conversations"]:
                        if item.get("now"):
                            page.request.post(f"{base}/api/sittings/{item['now']['sitting']}/commands", data={"type": "stop", "client_id": "test"})
                    return
                if later.is_visible():
                    later.click()
                    page.get_by_role("dialog").get_by_role("button", name="End it").click()
                else:
                    stop.click()

            def bar_during_a_run():
                """The top bar during a run (polish A1, 2026-10-30): the bank's name whole, the run pill's few
                words on one line, the full sentence on hover. At 1440 px the pill's status line had wrapped
                over two lines, cut, and squeezed the name to "Stand-…"."""
                name = page.locator(".bank-switch__name")
                expect(name).to_have_text("Stand-in bank")
                assert name.evaluate("n => n.scrollWidth <= n.clientWidth"), "the bank's name is cut"
                label = page.locator(".run-pill__label")
                fits = label.evaluate("l => [l.getBoundingClientRect().height < 1.6 * parseFloat(getComputedStyle(l).fontSize),"
                                      " l.scrollWidth <= l.clientWidth + 1]")
                assert fits == [True, True], f"the pill's words on one line, not cut: {fits} {label.inner_text()!r}"
                assert len(label.inner_text()) <= 30, label.inner_text()
                assert page.locator(".run-pill__text").get_attribute("title"), "the full sentence is on hover"

            def places():
                """The top bar's three places of your work (the Overview is the bank's name, before them)."""
                return page.get_by_role("navigation", name="Your work")

            def area_tabs(name):
                """An area's tabs under the top bar: "Assistants"."""
                return page.get_by_role("navigation", name=name, exact=True)

            def top_link(name):
                return page.locator(".topbar").get_by_role("link", name=name, exact=True)

            def open_assistants():
                # The Assistants page is in Settings' menu, For experts, since it left the top bar (2026-11-11).
                # Already in Settings, a person uses the menu in front of them, not the gear (which opens AI keys).
                if "/settings/" not in page.url:
                    top_link("Settings").click()
                page.get_by_role("navigation", name="Settings sections").get_by_role("link", name="Assistants", exact=True).click()
                expect(page).to_have_url(re.compile(r"/pipeline$"))

            # --- About STACKER: by itself the first time on a bank page (never over Setup), then
            # from ? ---
            def overview():
                first = page.get_by_role("dialog", name="What do you want to do?")
                knows = page.get_by_role("region", name="Have you written STACK questions before?")
                dialog = page.get_by_role("dialog", name="About STACKER")
                page.goto(base + "/setup/start")
                expect(page.locator("main")).to_be_visible()
                page.wait_for_timeout(800)
                expect(first).to_have_count(0)   # never over Setup (issue #7)
                page.evaluate("localStorage.setItem('last-bank', 'Stand-in bank')")   # "/" pinned to the first bank
                page.goto(base + "/")
                # Before anything else, once: whether they know STACK, which decides the form questions open in (Michele, 2026-12-31).
                expect(knows.get_by_role("button", name=re.compile("^No, or only a little"))).to_be_visible()
                run.shot("first-open-stack")
                knows.get_by_role("button", name=re.compile("^No, or only a little")).click()
                expect(knows).to_have_count(0)
                assert page.evaluate("localStorage.getItem('stack-authoring.editor-form')") == "words"
                # The chat's rail isn't beside the box, which is the same chat; on every other page it is.
                expect(page.locator(".chat-rail")).to_have_count(0)
                # The Overview's own box asks it (2026-12-28): no window over it, also the first time.
                expect(page.get_by_role("region", name="What would you like to do?")).to_be_visible()
                page.wait_for_timeout(800)
                expect(first).to_have_count(0)
                # On the questions, the first time, a window does (never over one question, opened from a link);
                # About STACKER is one click away.
                page.evaluate("localStorage.removeItem('overview-seen')")
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/expand_a_square/expand_a_square.xml")
                expect(page.get_by_role("heading", level=1)).to_have_text("Expand a square")
                page.wait_for_timeout(800)
                expect(first).to_have_count(0)
                page.goto(base + "/banks/Stand-in%20bank/questions")
                expect(first.get_by_role("link", name=re.compile("^Make a question"))).to_have_attribute("href", re.compile(r"/new$"))
                expect(first.get_by_role("link", name=re.compile("^Make several together"))).to_have_attribute(
                    "href", re.compile(r"/new\?way=several$"))
                run.shot("first-open")
                first.get_by_role("button", name="About STACKER").click()
                expect(dialog).to_contain_text("question bank management and authoring system")
                expect(dialog).to_contain_text("only as a community question")
                # One link, to the documentation, at the page on screen.
                expect(dialog.get_by_role("link")).to_have_count(1)
                expect(dialog.get_by_role("link", name="Documentation")).to_have_attribute("href", "/help/pages/questions/")
                run.shot("overview")
                dialog.get_by_role("button", name="Got it").click()
                expect(dialog).to_have_count(0)
                # Opened by itself, it had no opener: focus goes to the page's heading, not <body> (the walk round, 2026-10-30).
                assert page.evaluate("document.activeElement.tagName") == "H1", page.evaluate("document.activeElement.outerHTML.slice(0, 80)")
                page.reload()
                expect(page.get_by_role("heading", level=1)).to_have_text("Stand-in bank")
                expect(first).to_have_count(0)   # once only
                expect(knows).to_have_count(0)
                expect(page.locator(".chat-rail")).to_contain_text("Ask the Guide")
                page.evaluate("localStorage.setItem('stack-authoring.editor-form', 'fields')")   # the other checks: the whole form
                page.get_by_role("button", name="About STACKER").click()
                expect(dialog).to_be_visible()
                page.keyboard.press("Escape")
                expect(dialog).to_have_count(0)
                # Later checks clear localStorage: keep it seen on every page they open (the
                # app's own frame only: the preview's sandboxed frame has no localStorage).
                context.add_init_script("if (window === window.top) { try { localStorage.setItem('overview-seen', '1'); "
                                        # The editor's checks are about the whole form; the words alone have their own.
                                        "if (!localStorage.getItem('stack-authoring.editor-form')) localStorage.setItem('stack-authoring.editor-form', 'fields'); } catch (e) {} }")
            run.check("first open: About STACKER, once, and again from ?", overview)

            # --- The bank's Overview: what "/" and choosing a bank open (Michele, 2026-11-09) ---
            def overview_page():
                page.evaluate("localStorage.setItem('last-bank', 'Stand-in bank')")   # "/" pinned to the first bank
                page.goto(base + "/")
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank$"))
                expect(page.get_by_role("heading", level=1)).to_have_text("Stand-in bank")
                # The bank's name in the top bar is the Overview's way in, marked here (not a fourth place: 2026-11-09).
                expect(page.locator(".bank-switch--home")).to_have_attribute("aria-current", "page")
                expect(places().get_by_role("link")).to_have_count(3)
                # Its figures, its year and its people are folded, their sum said on the fold (2026-12-29).
                page.get_by_role("heading", name="This bank so far").click()
                figures = page.get_by_role("region", name="This bank in figures")
                expect(figures).to_contain_text("Questions")
                expect(figures.locator(".ov-figure__value").first).to_have_text("6")
                # A bar a top category, the most questions first, each a way into the list.
                page.get_by_role("heading", name="Questions by category").click()
                expect(page.locator(".ov-bar")).to_have_count(2)
                expect(page.locator(".ov-bar").first).to_contain_text("algebra")
                # The calendar: a year of days, and the stand-in bank's history in it.
                expect(page.locator(".ov-cal__grid .ov-cal__cell:not(.is-out)")).to_have_count(371)
                expect(page.locator(".ov-cal__grid .ov-lv1, .ov-cal__grid .ov-lv2, .ov-cal__grid .ov-lv3, .ov-cal__grid .ov-lv4").first).to_be_visible()
                expect(page.locator(".ov-recent li").first).to_be_visible()
                run.shot("overview")
                # The description: written, saved to the bank (its README), shown as Markdown.
                about = page.get_by_role("region", name="About this bank")
                about.locator("summary").click()
                about.get_by_role("button", name=re.compile("^(Write a description|Edit)$")).click()
                about.get_by_label("The bank's description").fill(
                    "# Algebra first\n\nFor the **first year**, unit by unit.\n\n- warm-ups\n- [STACK](https://stack-assessment.org)")
                about.get_by_role("button", name="Save").click()
                expect(page.get_by_text("Saved: the bank's description.")).to_be_visible(timeout=30_000)
                expect(about.get_by_role("heading", name="Algebra first")).to_be_visible()
                expect(about.locator("strong")).to_have_text("first year")
                expect(about.get_by_role("link", name="STACK")).to_have_attribute("target", "_blank")
                expect(about.locator("summary")).to_contain_text("For the first year, unit by unit.")   # its first words, on the line
                run.shot("overview-described")
                # The bank's settings (agents/bank_settings.py): Save waits for a change, then commits to main.
                settings = page.get_by_role("region", name="Settings", exact=True)
                settings.locator("summary").click()  # folded: nobody's first task (2026-12-29)
                version = settings.get_by_label("STACK version on your Moodle")
                expect(version).to_have_value("")
                expect(settings.get_by_role("radio", name=re.compile("^Next to its answer box"))).to_be_checked()
                expect(settings.get_by_role("button", name="Save")).to_be_disabled()
                expect(settings).to_contain_text("Nothing changed yet")
                version.select_option(label="STACK 4.11.1")
                settings.get_by_role("radio", name=re.compile("^All together after the question")).check()
                run.shot("overview-settings")
                settings.get_by_role("button", name="Save").click()
                expect(page.get_by_text("Saved: this bank's settings.")).to_be_visible(timeout=30_000)
                expect(version).to_have_value("2026010500")
                expect(settings.get_by_role("button", name="Save")).to_be_disabled()
                if args.axe:
                    run.axe("overview")
                page.get_by_role("link", name="Questions", exact=True).click()
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank/questions$"))
            run.check("overview: figures, categories, a year of activity, a description saved as the README", overview_page)

            # --- A Moodle file on New question is put right by the Guide, never read as a wish (2026-12-28) ---
            def mend_a_file():
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                page.locator('input[type="file"][accept^="image/*"]').set_input_files(
                    os.path.join(REPO, "evals", "files", "T04", "question_from_chat.xml"))
                expect(page.get_by_role("button", name="Put it right")).to_be_enabled()
                expect(page.get_by_role("radiogroup", name="How should it work?")).to_have_count(0)
                run.shot("new-question-moodle-file")
            run.check("New question: a Moodle file is put right, by one button", mend_a_file)

            # --- Bring in from Moodle: a file's questions into the bank (2026-12-28; agents/bring_in.py) ---
            def bring_in():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                page.get_by_role("button", name="Bring in from Moodle").click()
                dialog = page.get_by_role("dialog", name="Bring in from Moodle")
                expect(dialog.get_by_role("button", name="Add")).to_be_disabled()
                choose = dialog.get_by_label("The Moodle XML file")
                choose.set_input_files({"name": "notes.xml", "mimeType": "text/xml", "buffer": b"<notes/>"})
                expect(dialog).to_contain_text("This isn't a Moodle XML file with questions in it.")
                run.errors[:] = [e for e in run.errors if "status of 422" not in e]   # the refusal is the point
                choose.set_input_files(os.path.join(REPO, "evals", "files", "T04", "question_from_chat.xml"))
                expect(dialog.get_by_role("list", name="Questions in the file")).to_contain_text("Expand a product")
                expect(dialog.get_by_role("button", name="Add 1 question")).to_be_enabled()
                run.shot("bring-in")
                dialog.get_by_role("button", name="Cancel").click()
                expect(dialog).to_have_count(0)
            run.check("Bring in from Moodle: a file's questions listed, one that holds none refused in words", bring_in)

            def brought_in_again():
                """The bank's own download brought back made a second copy of every question (2026-12-30)."""
                page.goto(base + "/banks/Stand-in%20bank/questions")
                same = page.request.post(base + "/api/banks/Stand-in%20bank/moodle-export", data={"paths": [
                    "algebra/expand_a_square/expand_a_square.xml", "algebra/solve_a_linear_equation/solve_a_linear_equation.xml"]},
                    headers={"Origin": base}).text()
                assert "<quiz>" in same, same[:200]
                page.get_by_role("button", name="Bring in from Moodle").click()
                dialog = page.get_by_role("dialog", name="Bring in from Moodle")
                dialog.get_by_label("The Moodle XML file").set_input_files({"name": "back.xml", "mimeType": "text/xml", "buffer": same.encode()})
                expect(dialog).to_contain_text("Your bank has them all, the same: nothing to bring in.")
                expect(dialog.get_by_role("button", name="Add", exact=True)).to_be_disabled()
                changed = same.replace("Expand \\(", "Multiply out, please: \\(", 1)
                changed = changed if changed != same else same.replace("Multiply out", "Multiply out, please:", 1)
                assert changed != same
                dialog.get_by_label("The Moodle XML file").set_input_files({"name": "mended.xml", "mimeType": "text/xml", "buffer": changed.encode()})
                expect(dialog.get_by_text("New version", exact=True)).to_have_count(1)
                expect(dialog.get_by_text("Already here", exact=True)).to_have_count(1)
                expect(dialog.get_by_role("button", name="Update 1 question")).to_be_enabled()
                expect(dialog.get_by_label("Where they go in your bank")).to_have_count(0)
                run.shot("bring-in-again")
                dialog.get_by_label("Make copies of those already here").check()
                expect(dialog.get_by_role("button", name="Add 2 questions")).to_be_enabled()
                dialog.get_by_role("button", name="Cancel").click()
            run.check("Bring in from Moodle: a question already here is said to be, and one mended in Moodle is its next version", brought_in_again)

            # What was just brought in is marked in the list, its category open (tester T28, 2026-12-29). The bank's own answer is stood in for: nothing is added.
            def just_added():
                there = "algebra/expand_a_square/expand_a_square.xml"
                page.route("**/bring-in/add", lambda route: route.fulfill(json={"paths": {"1": there}}))
                page.goto(base + "/banks/Stand-in%20bank/questions")
                page.get_by_role("button", name="Bring in from Moodle").click()
                dialog = page.get_by_role("dialog", name="Bring in from Moodle")
                dialog.get_by_label("The Moodle XML file").set_input_files(os.path.join(REPO, "evals", "files", "T04", "question_from_chat.xml"))
                dialog.get_by_label("Then analyze them").uncheck()
                dialog.get_by_role("button", name="Add 1 question").click()
                expect(page.get_by_role("heading", level=1)).to_have_text("Expand a square")
                page.unroute("**/bring-in/add")
                page.get_by_role("link", name="Questions", exact=True).first.click()
                row = page.get_by_role("row").filter(has=page.get_by_role("link", name="Expand a square", exact=True))
                expect(row).to_contain_text("Just added")
                expect(page.get_by_text("Just added", exact=True)).to_have_count(1)
                run.shot("just-added")
            run.check("Bring in from Moodle: what was just added is marked, and its category open", just_added)

            # --- What would you like to do?: the Overview's box is the chat's first message (2026-12-28) ---
            def ask_box():
                page.goto(base + "/banks/Stand-in%20bank")
                box = page.get_by_role("region", name="What would you like to do?")
                expect(box.get_by_role("button", name="Ask")).to_be_disabled()
                box.get_by_role("button", name="what is missing here").click()
                expect(box.get_by_role("textbox")).to_have_value("What is in this bank, and what is missing?")
                # A file goes with it, and shows as a file, not as the line the assistant is sent (2026-12-29).
                box.locator("input[type=file]").set_input_files({"name": "sheet.md", "mimeType": "text/markdown", "buffer": b"Exercise 1. Solve 2x = 6."})
                expect(box.locator(".chip--file")).to_have_text("sheet.md", timeout=15_000)
                # A way that plans offers to wait at the plan; Quick has none (2026-12-29).
                expect(box.get_by_label("Show me the plan first, and wait for me")).to_have_count(0)
                box.get_by_role("radio", name="Careful").click()
                expect(box.get_by_label("Show me the plan first, and wait for me")).to_be_checked()
                box.get_by_role("radio", name="Quick").click()
                box.get_by_role("button", name="Ask").click()
                dock = page.locator(".chat-dock")
                expect(dock.locator(".msg--you .chip--file")).to_have_text("sheet.md", timeout=15_000)
                expect(dock).not_to_contain_text("read_material")
                expect(dock).to_contain_text("What is in this bank, and what is missing?", timeout=15_000)
                # One chat: the box steps aside for the panel, which is the same conversation.
                expect(box.get_by_role("textbox")).to_have_count(0)
                expect(box).to_contain_text("The Guide is open on the right")
                run.shot("ask-box")
                # A Guide that only waits for the next message, its panel in sight: no pill over the page.
                expect(dock).to_contain_text("Waiting for you", timeout=30_000)
                expect(page.locator(".run-pill")).to_have_count(0)
                page.get_by_role("button", name="New chat").click()
                expect(page.locator(".also-at-work")).to_have_count(0)
            run.check("overview: what you type in its box is the chat's first message; an idle chat shows no pill", ask_box)

            # --- The bank's list ---
            def list_page():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                expect(page.get_by_role("heading", level=1)).to_have_text("Stand-in bank")
                expect(page.locator(".qgroup__head")).to_have_count(3)
                expect(page.get_by_role("rowgroup", name="algebra, 3 questions")).to_be_visible()
                # Categories start closed; opening one shows its rows and makes it the current category, whose
                # questions are got ready for the preview first (preview/readyQueue.ts; the stand-in's STACK isn't
                # on this machine, so only that category).
                expect(page.locator(".qrow")).to_have_count(0)
                # A closed category shows its count and its first two titles (docs/ui_restructure.md 8.5).
                algebra = page.get_by_role("rowgroup", name="algebra, 3 questions")
                expect(algebra.locator(".qgroup__peek")).to_have_text("Expand a square, Solve a linear equation, …")
                with page.expect_request(lambda r: r.url.endswith("/ready") and bool((r.post_data_json or {}).get("paths"))) as asked:
                    page.get_by_role("button", name=re.compile("^algebra")).click()
                sent = asked.value.post_data_json
                assert sorted(sent["paths"]) == ["algebra/expand_a_square/expand_a_square.xml", "algebra/solve_a_linear_equation/solve_a_linear_equation.xml",
                                                 "algebra/sum_of_two_integers/sum_of_two_integers.xml"], sent
                expect(page.locator(".qrow")).to_have_count(3)
                expect(algebra.locator(".qgroup__peek")).to_have_count(0)   # open, its rows instead
                open_categories()
                row = page.locator(".qrow", has=q("Sum of two integers"))
                expect(row).to_contain_text("TS.DEMO.ALG.01")
                # The repeated "In your bank" column became Status (the #28 slot): the version count, a draft open.
                expect(row.locator(".qrow__status")).to_contain_text("v3")
                # Its review (#28): the stand-in bank keeps none, so every question is Never reviewed.
                expect(row.locator(".qrow__status")).to_contain_text("Never reviewed")
                expect(page.locator(".qhead")).not_to_contain_text("In your bank")
                expect(row.locator(".qtag")).to_have_text(["algebra", "warm-up"])
                expect(page.locator(".qrow", has=q("Solve a linear equation"))).to_contain_text("no ID number")
                expect(page.locator(".qhead")).to_contain_text("ID number")   # the editor's and Details' word, not "idnumber"
                run.shot("list")
                if args.axe:
                    run.axe("list")
            run.check("list: grouped by category, idnumber and tags on every row; a closed category shows its count and first titles", list_page)


            def search_and_filter():
                page.get_by_label("Search questions").fill("warm-up")
                expect(page.locator(".qrow")).to_have_count(1)
                expect(page).to_have_url(re.compile(r"\?q=warm-up"))
                page.get_by_label("Search questions").fill("TS.DEMO.CAL")
                expect(page.locator(".qrow")).to_have_count(3)
                page.get_by_label("Search questions").fill("")
                page.get_by_label("Category").select_option("calculus / derivatives")
                expect(page.locator(".qrow")).to_have_count(1)
                page.get_by_label("Category").select_option("")
                page.get_by_label("Search questions").fill("no such thing")
                expect(page.get_by_text("No question matches “no such thing”.")).to_be_visible()
                page.get_by_role("button", name="Clear search").click()
                expect(page.locator(".qrow")).to_have_count(6)
                page.get_by_role("button", name=re.compile("^algebra")).click()
                expect(page.locator(".qrow")).to_have_count(3)
                page.get_by_role("button", name=re.compile("^algebra")).click()
            run.check("list: search, category, folding", search_and_filter)

            # --- Mark as reviewed (#28's follow-up, 2026-11-11): the bank's version approved by hand; the button goes. ---
            def mark_reviewed_road():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Expand a square")
                expect(page.get_by_role("heading", level=1)).to_have_text("Expand a square")
                head = page.locator(".qtitle-row")
                expect(head.get_by_text("Never reviewed", exact=True)).to_be_visible()
                page.get_by_role("button", name="Mark as reviewed").click()
                expect(head.get_by_text("Added by a person", exact=True)).to_be_visible(timeout=15_000)
                expect(page.get_by_role("button", name="Mark as reviewed")).to_have_count(0)
                run.shot("question-reviewed")
            run.check("question: Mark as reviewed marks the bank's version, and the button goes (#28)", mark_reviewed_road)

            def bank_switch():
                def switch_to(name):
                    page.get_by_role("button", name=re.compile("^Bank:")).click()
                    page.get_by_role("menuitemradio", name=re.compile(name)).click()
                # Choosing a bank opens its Overview, from any page (Michele, 2026-11-09; it kept the place before).
                page.goto(base + "/banks/Stand-in%20bank/drafts")
                switch_to("Stand-in gitsync bank")
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20gitsync%20bank$"))
                expect(page.locator(".bank-switch--home")).to_have_attribute("aria-current", "page")
                expect(page.get_by_role("heading", level=1)).to_have_text("Stand-in gitsync bank")
                expect(page.get_by_text("Synced with Moodle")).to_be_visible()
                page.goto(base + "/banks/Stand-in%20bank/materials")
                switch_to("Stand-in gitsync bank")
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20gitsync%20bank$"))
                page.goto(base + "/banks/Stand-in%20gitsync%20bank/questions")
                expect(page.locator(".qrow")).to_have_count(0)   # its categories start closed too
                open_categories()
                expect(page.locator(".qrow")).to_have_count(2)
            run.check("top bar: choosing a bank opens its Overview", bank_switch)

            def home_is_the_last_bank():
                # Outside a bank, the bar keeps the last bank opened, and "/" opens it (docs/ui_restructure.md 2.1, 2.2).
                page.goto(base + "/settings/keys")
                expect(page.locator(".bank-switch__name")).to_have_text("Stand-in gitsync bank")
                expect(places().get_by_role("link", name="Questions")).to_have_attribute("href", "/banks/Stand-in%20gitsync%20bank/questions")
                expect(page.locator(".bank-switch--home")).to_have_attribute("href", "/banks/Stand-in%20gitsync%20bank")
                page.goto(base + "/")
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20gitsync%20bank$"))
                expect(page.get_by_role("heading", level=1)).to_have_text("Stand-in gitsync bank")
            run.check("home: / opens the last bank", home_is_the_last_bank)

            # --- What waits for you, on top of Questions (docs/ui_restructure.md 2.2, 8.5) ---
            def waiting_for_you():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                box = page.get_by_role("region", name="Waiting for you")
                expect(box).to_contain_text(re.compile(r"Issue #\d+ “Questions on completing the square” is yours, no open drafts"), timeout=20_000)
                line = box.locator(".work-card", has_text="Questions on completing the square")
                expect(line.get_by_role("link", name="Start working on this")).to_have_attribute("href", re.compile(r"/requests/\d+\?start=1$"))
                expect(box).not_to_have_attribute("aria-busy", "true", timeout=20_000)
                # Two lines at most, and never two of one kind (Michele, 2026-10-31: the first page looked clogged).
                cards = box.locator(".work-card")
                assert cards.count() <= 2, cards.count()
                kinds = [c.get_attribute("class") for c in cards.all()]
                assert len(kinds) == len(set(kinds)), kinds
                expect(page.locator("main .btn--primary:visible")).to_have_count(1)
                expect(places().locator(".place__count")).to_be_visible()   # the In progress number
                run.shot("waiting-for-you")
                page.goto(base + "/banks/Stand-in%20empty%20bank/questions")
                expect(page.get_by_role("heading", level=1)).to_have_text("Stand-in empty bank")
                expect(page.get_by_role("region", name="Your first question")).to_be_visible(timeout=15_000)
                expect(page.get_by_role("region", name="Waiting for you")).to_have_count(0)
            run.check("Waiting for you: an issue assigned to you, at most three lines, one filled; none on an empty bank", waiting_for_you)

            def empty_bank_start_card():
                page.goto(base + "/banks/Stand-in%20empty%20bank/questions")
                card = page.get_by_role("region", name="Your first question")
                expect(card).to_contain_text("Your bank has no questions yet.", timeout=15_000)
                ai = card.get_by_role("link", name="Write it with the AI")
                expect(ai).to_have_attribute("href", "/banks/Stand-in%20empty%20bank/new?way=ai")
                # Most people starting here have questions in Moodle already: that one is filled (2026-12-29).
                expect(card.get_by_role("button", name="Bring in from Moodle")).to_have_class(filled)
                expect(card.get_by_role("link", name="Write it myself")).to_have_attribute("href", "/banks/Stand-in%20empty%20bank/new?way=write")
                expect(page.locator("main .btn--primary:visible")).to_have_count(1)
                run.shot("empty-bank")
                card.get_by_role("button", name="Tell the chat what you need").click()
                composer = page.locator("#composer")
                expect(composer).to_be_focused()
                expect(composer).to_have_value("")
            run.check("empty bank: the start card with both roads, and the chat ready to type", empty_bank_start_card)

            def ticked_category_download():
                from urllib.parse import unquote
                page.goto(base + "/banks/Stand-in%20bank/questions")
                page.get_by_role("button", name=re.compile("^algebra")).click()
                page.get_by_role("checkbox", name="Tick every question in algebra").check()
                bar = page.get_by_role("region", name="Ticked questions")
                expect(bar).to_contain_text("3 questions ticked")
                download = bar.get_by_role("button", name="Download for Moodle")
                expect(download).to_have_class(filled)
                # The only filled button: the Waiting box's first line steps back while something is ticked.
                expect(page.locator("main .btn--primary:visible")).to_have_count(1)
                href = bar.get_by_role("link", name="Make a quiz from these").get_attribute("href")
                assert href.startswith("/banks/Stand-in%20bank/new-quiz?questions="), href
                assert unquote(href.split("questions=", 1)[1]).split(",") == [
                    "algebra/expand_a_square/expand_a_square.xml", "algebra/solve_a_linear_equation/solve_a_linear_equation.xml",
                    "algebra/sum_of_two_integers/sum_of_two_integers.xml"], href
                run.shot("ticked")
                with page.expect_download() as got:
                    download.click()
                assert got.value.suggested_filename == "Stand-in-bank_3-questions.xml", got.value.suggested_filename
                dialog = page.get_by_role("dialog", name=re.compile("^Downloaded"))
                expect(dialog).to_contain_text("Question bank › Import › Moodle XML")
                dialog.locator(".dialog__foot").get_by_role("button", name="Close").click()
                expect(dialog).to_have_count(0)
                # On paper (2026-12-28): the boxes are lines, the title is the person's, the answers come when asked.
                bar.get_by_role("button", name="Print").click()
                sheet = page.frame_locator("iframe[title='The sheet']")
                expect(page.get_by_role("button", name="Print or save as PDF")).to_be_enabled(timeout=20_000)
                expect(sheet.locator("main .question")).to_have_count(3)
                expect(sheet.locator("main .line")).to_have_count(3)
                expect(sheet.locator("input")).to_have_count(0)
                expect(sheet.locator(".answers")).to_be_hidden()
                page.get_by_label("With the answers").check()
                expect(sheet.locator(".answers")).to_be_visible()
                sheet.locator("h1").fill("Friday")
                page.get_by_role("button", name="Other numbers").click()
                expect(page.get_by_role("button", name="Print or save as PDF")).to_be_enabled(timeout=20_000)
                expect(sheet.locator("h1")).to_have_text("Friday")
                run.shot("sheet")
                page.get_by_role("dialog", name="On paper").get_by_role("button", name="Close").click()
                # The ticks live in the page's history entry, which a reload (or a goto to the same address) keeps: clear them.
                page.locator(".bulk-bar").get_by_role("button", name="Clear").click()
                expect(bar).to_have_count(0)
            run.check("ticked category: Download for Moodle gives one file, Make a quiz from these takes the paths", ticked_category_download)

            def ticks_kept_and_mixed():
                # The walk round (2026-10-30): a partly ticked category showed no mixed state, and the ticks were
                # lost after looking at one question.
                page.goto(base + "/banks/Stand-in%20bank/requests")
                places().get_by_role("link", name="Questions").click()   # a fresh visit: no ticks
                expect(page.get_by_role("region", name="Ticked questions")).to_have_count(0)
                page.get_by_role("button", name=re.compile("^algebra")).click()
                page.get_by_role("checkbox", name="Tick Solve a linear equation").check()
                page.get_by_role("checkbox", name="Tick Expand a square").check()
                whole = page.get_by_role("checkbox", name="Tick every question in algebra")
                assert whole.evaluate("el => el.indeterminate"), "a partly ticked category shows a dash"
                q("Sum of two integers").click()
                expect(page.get_by_role("heading", level=1)).to_have_text("Sum of two integers")
                page.go_back()
                bar = page.get_by_role("region", name="Ticked questions")
                expect(bar).to_contain_text("2 questions ticked")
                # A quiz made from them keeps the order they were ticked in, not the list's (tester, 2026-12-28).
                href = bar.get_by_role("link", name="Make a quiz from these").get_attribute("href")
                assert href.index("solve_a_linear") < href.index("expand_a_square"), href
                page.locator(".bulk-bar").get_by_role("button", name="Clear").click()
                expect(bar).to_have_count(0)
            run.check("ticked questions: a partly ticked category shows it, and the ticks survive a look at one question",
                      ticks_kept_and_mixed)

            def missing_bank_and_server_down():
                # A link to a bank that isn't set up: a way out that works, and the switcher keeps a real bank;
                # the server not answering behind the proxy: plain words, not "Bad Gateway" (the walk round, 2026-10-30).
                page.goto(base + "/banks/No%20such%20bank")
                expect(page.get_by_text("There is no bank called “No such bank”.")).to_be_visible(timeout=15_000)
                expect(page.locator("main").get_by_role("link", name=re.compile(r"^Open "))).to_be_visible()
                expect(page.locator("main").get_by_role("button", name="Try again")).to_have_count(0)
                expect(page.locator(".bank-switch__name")).not_to_have_text("No such bank")
                run.errors[:] = [e for e in run.errors if "404" not in e]
                page.route("**/api/banks/Stand-in%20bank/questions*",
                           lambda r: r.fulfill(status=502, body="Bad Gateway", content_type="text/plain"))
                try:
                    page.goto(base + "/banks/Stand-in%20bank/questions")
                    expect(page.get_by_text("The app's server isn't answering. Nothing was changed.")).to_have_count(1, timeout=15_000)
                    expect(page.locator("main").get_by_text("Bad Gateway")).to_have_count(0)
                finally:
                    page.unroute("**/api/banks/Stand-in%20bank/questions*")
                # Leave the page first, so its last 502s have been said before the filter (2026-12-04: one landed
                # after it in 2 runs of 3).
                page.goto(base + "/")
                page.wait_for_timeout(1000)   # not networkidle: the chat keeps a stream open
                # The missing bank's own 404s, also those that land late (the chat's materials picker asks for its
                # materials, and its answer can come after the filter above; browser run 1 of the polish, 2026-10-31).
                run.errors[:] = [e for e in run.errors if "502" not in e and "No%20such%20bank" not in e]
            run.check("a bank that isn't set up offers a way out; a gateway's error is said in words", missing_bank_and_server_down)

            def plan_only_draft():
                # Walk S1 #5: a draft holding only a plan has no question to preview yet: say so, ask nothing.
                asked = []
                listen = lambda r: asked.append(r.url)  # noqa: E731
                page.on("request", listen)
                try:
                    page.goto(base + "/banks/Stand-in%20bank/questions/algebra/difference_of_two_squares/difference_of_two_squares.xml?v=draft")
                    expect(page.get_by_text("Only the plan so far: the question isn't written yet.")).to_be_visible(timeout=20_000)
                    expect(page.get_by_role("heading", level=1)).to_have_text("New question")
                    expect(page.locator("main .btn--primary:visible")).to_have_text(["Carry on with the AI"])
                    expect(page.locator("main").get_by_role("link", name="Write it myself")).to_have_attribute(
                        "href", re.compile(r"/new/write\?draft=algebra%2Fdifference_of_two_squares%2Fdifference_of_two_squares\.xml"))
                    expect(page.locator("details.plan-card[open]")).to_be_visible()
                    expect(page.locator(".road__step.is-current")).to_contain_text("Build")
                    run.shot("plan-only-draft")
                    page.wait_for_timeout(1500)
                finally:
                    page.remove_listener("request", listen)
                previews = [u for u in asked if re.search(r"/api/sittings/[^/]+/preview|/api/preview/prepare", u)]
                assert not previews, previews
                # Its plan page names it in words, not by its file (the walk round, 2026-10-30: "difference_of_two_squares").
                page.locator(".plan-card-wrap").get_by_role("link", name="Edit the plan").click()
                expect(page.get_by_role("heading", level=1)).to_have_text("Difference of two squares", timeout=15_000)
                page.go_back()
            run.check("a plan-only draft: only the plan, Carry on with the AI, no preview asked for", plan_only_draft)

            def three_places():
                # Questions · In progress · Issues on every page, the one you are in marked; Pipeline
                # after the line (To do's two tabs became places of their own, 2026-11-09; the Moodle
                # place went the same day, its quizzes now under Questions).
                bank = "/banks/Stand-in%20bank"
                for address, marked in ((bank, "Overview"), (bank + "/questions", "Questions"),
                                        (bank + "/questions/algebra/sum_of_two_integers/sum_of_two_integers.xml", "Questions"),
                                        (bank + "/materials", "Questions"), (bank + "/new", "Questions"),
                                        (bank + "/drafts", "In progress"), (bank + "/requests", "Issues"), (bank + "/requests/1", "Issues"),
                                        (bank + "/quizzes", "Questions"), (bank + "/new-quiz", "Questions"),
                                        ("/pipeline", "Assistants"), ("/agents", "Assistants"), (bank + "/rules", "Assistants"),
                                        ("/settings/keys", None)):
                    page.goto(base + address)
                    expect(places().get_by_role("link")).to_have_count(3)
                    home = page.locator(".bank-switch--home")
                    if marked == "Overview":
                        expect(home).to_have_attribute("aria-current", "page")
                    else:
                        expect(home).not_to_have_attribute("aria-current", re.compile(".+"))
                    for name in ("Questions", "In progress", "Issues"):
                        link = places().get_by_role("link", name=re.compile("^" + name))
                        if name == marked:
                            expect(link).to_have_attribute("aria-current", re.compile("page|location"))
                        else:
                            expect(link).not_to_have_attribute("aria-current", re.compile(".+"))
                    # The gear is lit in Settings and on the Assistants pages, which its menu opens (2026-11-11).
                    gear = top_link("Settings")
                    if marked == "Assistants" or address.startswith("/settings"):
                        expect(gear).to_have_attribute("aria-current", "location")
                    else:
                        expect(gear).not_to_have_attribute("aria-current", re.compile(".+"))
                # Agents left the bar: it is the Pipeline's Instructions tab; Assistants left it for Settings.
                expect(page.locator(".topbar").get_by_role("link", name="Agents")).to_have_count(0)
                expect(top_link("Assistants")).to_have_count(0)
                page.goto(base + bank + "/drafts")
                run.shot("top-bar-to-do")
            run.check("top bar: three places, the current one marked, on every page", three_places)
            # Back to the gitsync bank's list for the next check (it opens a question there).
            page.goto(base + "/banks/Stand-in%20gitsync%20bank/questions")

            # --- A question on a bank Moodle uses: the road, and its note shown once ---
            def road():
                page.evaluate("localStorage.clear(); localStorage.setItem('overview-seen', '1'); localStorage.setItem('stack-authoring.editor-form', 'fields')")
                pick("Area of a square")
                expect(page.get_by_role("list", name="Where this question is")).to_contain_text("In your bank")
                expect(page.get_by_role("list", name="Where this question is")).to_contain_text("In Moodle")
                expect(page.locator(".road-note")).to_be_visible()
                page.go_back()
                pick("Perimeter of a rectangle")
                expect(page.get_by_role("list", name="Where this question is")).to_be_visible()
                expect(page.locator(".road-note")).to_have_count(0)
            run.check("question: the road ends In Moodle, its note shows once (D1, D4)", road)

            # --- A question with three versions, previewed on the fake STACK-API ---
            def preview():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Sum of two integers")
                expect(page.get_by_role("heading", level=1)).to_have_text("Sum of two integers")
                expect(page.locator(".road")).to_have_count(0)  # a bank nothing is known to use: no road of one dot
                f = frame(page)
                expect(f.locator(".frame-content[data-shown] > .que")).to_contain_text("Add the two whole numbers")
                expect(f.locator(".frame-content[data-shown] > .que .MathJax_CHTML").first).to_be_visible()
                box = f.locator('.frame-content[data-shown] > .que input[name$="ans1"]')
                box.fill("8")
                expect(f.locator('[data-validation="ans1"]')).to_be_visible()
                f.get_by_role("button", name="Check").click()
                expect(f.locator(".mark")).to_contain_text("Mark")
                f.get_by_role("button", name="Start again").click()
                expect(box).to_have_value("")
                expect(f.locator(".mark")).to_have_text("")
                f.get_by_role("button", name="Fill in correct answers").click()
                expect(box).not_to_have_value("")
                height = page.locator("iframe.preview-iframe").evaluate("e => e.getBoundingClientRect().height")
                assert height > 200, f"the frame didn't grow to its content ({height}px)"
                run.shot("question")
                if args.axe:
                    run.axe("question")
            run.check("preview: render, validation, Check, start again, fill in", preview)

            def variants_and_versions():
                variant = page.get_by_label("Variant", exact=True)
                first = variant.input_value()
                named = variant.locator("option").all_text_contents()
                assert named == [str(n + 1) for n in range(len(named))], named   # their place, never a seed with a gap before it
                page.get_by_role("button", name="New variant").click()
                expect(variant).not_to_have_value(first)
                # Check on the new variant: the frame names the render it shows, the page grades that one.
                f = frame(page)
                expect(f.locator(f'.frame-content[data-shown][data-seed="{variant.input_value()}"] > .que')).to_have_count(1)
                f.get_by_role("button", name="Fill in correct answers").click()
                f.get_by_role("button", name="Check").click()
                expect(f.locator(".mark")).to_contain_text("Mark")
                page.get_by_role("button", name=re.compile(r"^History: version 3 of 3")).click()
                page.get_by_role("menuitemradio", name=re.compile("^Version 1")).click()
                expect(page).to_have_url(re.compile(r"\?v=1$"))
                expect(page.get_by_text("You're looking at version 1, not the current one.")).to_be_visible()
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible()
                # Edit on an older version: it says which, and Add to bank can put it back (the walk round,
                # 2026-10-30: "Nothing to add: no change from the bank's version").
                page.get_by_role("link", name="Edit", exact=True).click()
                expect(page.locator(".editor-head .badge")).to_have_text("Editing version 1 (the current one is 3)", timeout=15_000)
                expect(page.get_by_text("Nothing to add: no change from the bank's version")).to_have_count(0)
                expect(page.get_by_role("button", name="Add to bank", exact=True)).to_be_enabled()
                # No Download for Moodle there: it would give version 1 while the bank holds 3 (walk V10's leftover).
                expect(page.locator(".editor-head").get_by_role("button", name="Download for Moodle")).to_have_count(0)
                expect(page.locator(".editor-head").get_by_role("link", name="Open it in your bank")).to_be_visible()
                page.go_back()
                expect(page).to_have_url(re.compile(r"\?v=1$"))
                page.get_by_role("button", name="Go to current").click()
                expect(page.get_by_role("button", name=re.compile(r"^History: version 3 of 3"))).to_be_visible()
            run.check("question: variants, an older version, back to current", variants_and_versions)

            def edit_keeps_the_preview():
                # Edit takes over the question page's preview: the same variant, no second start (2026-10-08),
                # and the very same frame, still loaded, never drawn again (2026-10-13: shell/Keep.tsx).
                variant = page.get_by_label("Variant", exact=True)
                variant.select_option("3")
                expect(frame(page).locator('.frame-content[data-shown][data-seed="3"] > .que')).to_have_count(1)
                mark_frame(page, "kept")
                page.get_by_role("link", name="Edit", exact=True).click()
                expect(page.get_by_role("heading", level=1)).to_have_text("Sum of two integers")
                expect(page.get_by_label("Variant", exact=True)).to_have_value("3")
                expect(frame(page).locator('.frame-content[data-shown][data-seed="3"] > .que')).to_have_count(1)
                assert frame_mark(page) == "kept", "Edit loaded the preview again instead of moving it"
                expect(page.locator(".preview-loading")).to_have_count(0)
                page.get_by_role("button", name="Hide the preview").click()
                page.get_by_role("button", name="Show preview").click()
                expect(frame(page).locator('.frame-content[data-shown][data-seed="3"] > .que')).to_have_count(1)
                assert frame_mark(page) == "kept", "Hide and Show loaded the preview again"
                # Done editing steps back through the history, as Back does.
                page.get_by_role("link", name="Done editing").click()
                expect(page.get_by_label("Variant", exact=True)).to_have_value("3")
                expect(frame(page).locator('.frame-content[data-shown][data-seed="3"] > .que')).to_have_count(1)
                assert frame_mark(page) == "kept", "Back loaded the preview again"
            run.check("edit: opens on the preview's variant, and Back keeps it", edit_keeps_the_preview)

            def preview_never_shows_another_question():
                # The walk round (2026-10-30): while a question's versions loaded, the previous question's
                # preview stayed on screen under the new title. Here its versions are held back 2.5 s.
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible()
                page.evaluate("""() => {
                    const real = window.fetch; window.__realFetch = real;
                    window.fetch = (input, init) => /\\/versions\\?/.test(String(input))
                        ? new Promise((done) => setTimeout(done, 2500)).then(() => real(input, init)) : real(input, init);
                }""")
                try:
                    places().get_by_role("link", name="Questions").click()
                    pick("Solve a linear equation")
                    expect(page.get_by_role("heading", level=1)).to_have_text("Solve a linear equation")
                    expect(page.locator("main .preview-loading")).to_be_visible()
                    expect(page.locator("main .preview-frame__body--frame.is-waiting")).to_have_count(1)
                finally:
                    page.evaluate("() => { if (window.__realFetch) window.fetch = window.__realFetch; }")
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Solve", timeout=15_000)
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/sum_of_two_integers/sum_of_two_integers.xml")
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible(timeout=15_000)
            run.check("question: another question's preview never shows while this one's versions load",
                      preview_never_shows_another_question)

            def question_seen_before_at_once():
                # Michele, 2026-11-10: "when I go from a question to another the preview reloads". One opened
                # before in this run shows from the page's memory (preview/previewMemory.ts): here its versions
                # and its opening are held back 4 s, and it must be on screen well before, with no render
                # asked, and not drawn again when they answer.
                places().get_by_role("link", name="Questions").click()
                pick("Solve a linear equation")
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Solve")
                renders = []
                listen = lambda r: "/api/preview/render" in r.url and renders.append(r.url)  # noqa: E731
                page.on("request", listen)
                page.evaluate("""() => {
                    const real = window.fetch; window.__realFetch = real;
                    window.fetch = (input, init) => /\\/versions\\?|\\/api\\/sittings\\/[^/]+\\/preview$/.test(String(input))
                        ? new Promise((done) => setTimeout(done, 4000)).then(() => real(input, init)) : real(input, init);
                }""")
                try:
                    places().get_by_role("link", name="Questions").click()
                    with page.expect_request(re.compile(r"/api/sittings/[^/]+/preview$"), timeout=15_000) as opening:
                        pick("Sum of two integers")
                        shown = frame(page).locator(".frame-content[data-shown] > .que")
                        expect(shown).to_contain_text("Add the two whole numbers", timeout=2500)
                        page.locator("main iframe.preview-iframe").element_handle().content_frame().evaluate(
                            "() => { document.querySelector('.frame-content[data-shown]').dataset.drawnOnce = '1'; }")
                    opening.value.response()   # the opening, sent 4 s late, has answered
                    page.wait_for_timeout(300)
                    drawn = page.locator("main iframe.preview-iframe").element_handle().content_frame().evaluate(
                        "() => document.querySelector('.frame-content[data-shown]').dataset.drawnOnce || null")
                    assert drawn == "1", "the question was drawn again when its opening answered"
                    assert not renders, f"a render was asked for a question shown before: {renders}"
                finally:
                    page.remove_listener("request", listen)
                    page.evaluate("() => { if (window.__realFetch) window.fetch = window.__realFetch; }")
            run.check("question: one opened before shows at once, and isn't drawn again", question_seen_before_at_once)

            def question_opens_at_its_top():
                # Michele, 2026-11-25: a question opened after scrolling down the list, or down another question,
                # opened as far down, below the start of its preview; the same question opened again too
                # (shell/scrollReset.ts). The body is padded so every page here can scroll.
                page.evaluate("() => { document.body.style.paddingBottom = '2400px'; }")
                try:
                    # Another question, then the same one again, each after reading down the last page.
                    for name in ["Solve a linear equation", "Sum of two integers", "Sum of two integers"]:
                        places().get_by_role("link", name="Questions").click()
                        expect(page).to_have_url(re.compile(r"/questions$"))
                        page.wait_for_function("() => window.scrollY === 0", polling=100, timeout=3_000)
                        page.evaluate("() => window.scrollTo(0, 700)")
                        pick(name)
                        expect(page.locator("main h1")).to_contain_text(name)
                        page.wait_for_timeout(300)   # the question's versions and preview arrive after its title
                        down = page.evaluate("() => window.scrollY")
                        assert down == 0, f"{name} opened {down} px down"
                        page.evaluate("() => window.scrollTo(0, 900)")   # read down the question before the next one
                finally:
                    page.evaluate("() => { document.body.style.paddingBottom = ''; }")
            run.check("question: a question opened starts at its top, after scrolling the list or another question",
                      question_opens_at_its_top)

            def question_never_opened_at_once():
                # Michele, 2026-11-11 ("For the idle: yes. with priority to current category"): the current
                # category's questions are got ready in the background, so one never opened shows at once too.
                # A fresh page on the algebra category; once "Expand a square" is ready, its versions and its
                # opening are held back 6 s, and it must be on screen well before (the frame loads afresh too).
                with page.expect_response(lambda r: r.url.endswith("/ready") and "expand_a_square" in (r.request.post_data or ""),
                                          timeout=20_000) as got:
                    page.goto(base + "/banks/Stand-in%20bank/questions?cat=algebra")
                assert "algebra/expand_a_square/expand_a_square.xml" in got.value.json()["questions"]
                page.evaluate("""() => {
                    const real = window.fetch; window.__realFetch = real;
                    window.fetch = (input, init) => /\\/versions\\?|\\/api\\/sittings\\/[^/]+\\/preview$/.test(String(input))
                        ? new Promise((done) => setTimeout(done, 6000)).then(() => real(input, init)) : real(input, init);
                }""")
                try:
                    q("Expand a square").click()
                    expect(page.get_by_role("heading", level=1)).to_have_text("Expand a square")
                    expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Expand", timeout=4000)
                finally:
                    page.evaluate("() => { if (window.__realFetch) window.fetch = window.__realFetch; }")
                # The checks after this one start on "Sum of two integers", as the one before left it.
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/sum_of_two_integers/sum_of_two_integers.xml")
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible(timeout=15_000)
            run.check("question: one never opened shows at once once its category is got ready", question_never_opened_at_once)

            def preview_hidden_and_own_window():
                # Michele, 2026-10-14: Hide on every page, remembered; the preview in a window of its
                # own (shell/Keep.tsx), the page showing a line instead; on a page without a preview
                # the window keeps the last question; closing it brings the preview back.
                page.get_by_role("button", name="Hide the preview").click()
                expect(page.get_by_text("The preview is hidden.")).to_be_visible()
                expect(page.locator("main iframe.preview-iframe")).to_have_count(0)
                page.reload()
                expect(page.get_by_text("The preview is hidden.")).to_be_visible()
                page.get_by_role("link", name="Edit", exact=True).click()
                expect(page.locator(".editor.editor--solo")).to_have_count(1)
                expect(page.get_by_role("button", name="Show preview")).to_be_visible()
                page.go_back()
                expect(page.get_by_text("The preview is hidden.")).to_be_visible()
                with page.expect_popup() as opened:
                    page.get_by_role("button", name="Open in its own window").click()
                win = opened.value
                in_window = win.frame_locator("iframe.preview-iframe").locator(".frame-content[data-shown] > .que")
                expect(in_window).to_be_visible()
                expect(win).to_have_title("Preview: Sum of two integers")
                expect(page.get_by_text("The preview is in its own window.")).to_be_visible()
                expect(page.locator("main iframe.preview-iframe")).to_have_count(0)
                run.shot("preview-own-window-page")
                if shots:
                    win.screenshot(path=str(shots / "preview-own-window.png"))
                # Check in the window: its frame speaks to the window, which asks the server.
                win.frame_locator("iframe.preview-iframe").get_by_role("button", name="Fill in correct answers").click()
                win.frame_locator("iframe.preview-iframe").get_by_role("button", name="Check").click()
                expect(win.frame_locator("iframe.preview-iframe").locator(".mark")).to_contain_text("Mark")
                # A page with no preview: the window keeps the last question.
                page.locator(".brand").click()
                expect(page.get_by_text("The preview is in its own window.")).to_have_count(0)
                expect(in_window).to_be_visible()
                expect(win).to_have_title("Preview: Sum of two integers")
                page.go_back()  # within the page: a reload of the app would close the window with it
                expect(page.get_by_text("The preview is in its own window.")).to_be_visible()
                win.close()
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible()
                expect(page.get_by_text("The preview is in its own window.")).to_have_count(0)
            run.check("preview: Hide remembered on every page, its own window, back", preview_hidden_and_own_window)

            def languages_and_plots():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Limit of a rational function")
                language = page.get_by_label("Language of the question")
                expect(language).to_be_visible()
                language.select_option("it")
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible()
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Where a parabola crosses the axis")
                img = frame(page).locator(".frame-content[data-shown] > .que img").first
                expect(img).to_have_attribute("src", re.compile(r"/api/preview/plots/"))
                loaded = img.evaluate("i => i.complete && i.naturalWidth > 0")
                assert loaded, "the plot didn't load"
            run.check("preview: languages, plots", languages_and_plots)

            def stack_down():
                # The first render comes inside the question's opening (2026-11-10, api.openVersion), as
                # {status, detail} when STACK failed it; any other comes from /render.
                def opening_with_stack_down(route):
                    answer = route.fetch()
                    body = answer.json()
                    if "render" in body:
                        body["render"] = {"seed": body["render"]["seed"], "language": body["render"]["language"],
                                          "status": 503, "detail": "STACK isn't answering."}
                    route.fulfill(response=answer, json=body)
                page.route("**/api/preview/render", lambda r: r.fulfill(status=503, json={"detail": "STACK isn't answering."}))
                opening = re.compile(r"/api/sittings/[^/]+/preview$")
                page.route(opening, opening_with_stack_down)
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Expand a square")
                expect(page.get_by_text("STACK, the question engine, isn't answering right now")).to_be_visible()
                run.shot("stack-down")
                page.unroute("**/api/preview/render")
                page.unroute(opening)
                run.errors.clear()  # the 503 itself is logged by the browser; that's the point of the check
                page.get_by_role("button", name="Try again").click()  # as every error card says it (the walk round, 2026-10-30)
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible()
            run.check("preview: STACK down, then back", stack_down)

            def design():
                page.goto(base + "/design")
                expect(page.get_by_role("heading", level=1)).to_have_text("STACKER: design system")
                expect(page.locator("[data-token='accent'] .r")).to_contain_text(":1 on surface")
                run.shot("design")
                if args.axe:
                    run.axe("design")
            run.check("design system page", design)

            def question_steps():
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/sum_of_two_integers/sum_of_two_integers.xml")
                expect(page.get_by_role("heading", level=1)).to_have_text("Sum of two integers")
                main = page.locator("main#main")
                expect(main.locator(".btn--primary:visible")).to_have_text(["Edit"], timeout=15_000)
                expect(main.get_by_role("link", name="Change with the AI")).to_have_attribute(
                    "href", "/banks/Stand-in%20bank/new?change=algebra%2Fsum_of_two_integers%2Fsum_of_two_integers.xml")
                with page.expect_download() as got:
                    main.get_by_role("button", name="Download for Moodle").click()
                assert got.value.suggested_filename.endswith(".xml"), got.value.suggested_filename
                dialog = page.get_by_role("dialog", name=re.compile("^Downloaded"))
                expect(dialog).to_contain_text("Question bank › Import › Moodle XML")
                dialog.locator(".dialog__foot").get_by_role("button", name="Close").click()
                # Its plan is in "...", with Move and Delete.
                page.get_by_role("button", name="More for this question").click()
                expect(page.get_by_role("menuitem")).to_have_text(["Its plan", "Make a copy", "Rename", "Details", "Move to…", "Delete…"])
                run.shot("question-menu")
                # Details: the file path and the ID number, folded here (the walk round, 2026-10-30).
                page.get_by_role("menuitem", name="Details").click()
                details = page.get_by_role("dialog", name="Details")
                expect(details).to_contain_text("algebra/sum_of_two_integers/sum_of_two_integers.xml")
                expect(details).to_contain_text("Version 3, the current one")
                details.locator(".dialog__foot").get_by_role("button", name="Close").click()
                expect(details).to_have_count(0)
            run.check("question: Edit, Change with the AI, Download for Moodle; its plan in ...", question_steps)

            # --- Edit by hand: the form, the preview from the edit, check, save, add, download ---
            def editor_opens():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Expand a square")
                page.get_by_role("link", name="Edit", exact=True).click()
                expect(page).to_have_url(re.compile(r"/edit/algebra/expand_a_square/expand_a_square\.xml\?v=1$"))
                expect(page.get_by_role("heading", level=1)).to_have_text("Expand a square")
                expect(page.locator(".editor-head .badge")).to_have_text("Editing version 1, the current one")
                titles = [t.strip() for t in page.locator(".ed-sec__title").all_inner_texts()]
                assert titles == ["General", "Question variables", "Question text", "Specific feedback", "General feedback",
                                  "Question description", "Question note", "Input: ans1", "Potential response tree: prt1",
                                  "Options", "Multiple tries", "Tags", "Question tests (0)", "Deployed variants"], titles
                assert page.locator("#sec-tests").get_attribute("open") is None, "question tests start folded"
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Expand")
                # The colours: the STACK tag in the question text, under a box whose own letters are transparent.
                expect(page.locator("#sec-text .code-area__back .t-block").first).to_contain_text("[[input:ans1]]")
                text_box = page.get_by_role("textbox", name="Question text", exact=True)
                assert text_box.evaluate("e => getComputedStyle(e).color") == "rgba(0, 0, 0, 0)", "the box's own letters show over the colours"
                expect(page.locator(".chat-rail")).to_be_visible()   # the chat as a rail beside the form (polish A2)
                run.shot("editor-rail")
            run.check("editor: Moodle's sections in Moodle's order, tests folded, the preview, the colours", editor_opens)

            def editor_types_and_undoes():
                text = page.get_by_role("textbox", name="Question text", exact=True)
                text.fill(text.input_value().replace("Expand", "Multiply out"))
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Multiply out")
                expect(page.locator(".editor-head .badge")).to_have_text("Your edit · not saved yet")
                text.press("Tab")  # leaving the box records one undo step
                page.locator("#sec-text").get_by_role("button", name=re.compile("^Undo")).click()
                expect(text).to_have_value(re.compile("Expand"))
                text.fill(text.input_value().replace("Expand", "Multiply out"))
                text.press("Tab")
            run.check("editor: typing follows in the preview, a box's own Undo", editor_types_and_undoes)

            def editor_tries_the_worked_solution():
                """Issue #87: the worked solution read as it is written, beside a student's answer, with nothing saved."""
                shown = frame(page).locator(".frame-content[data-shown]")
                shown.get_by_text("Worked solution").click()
                answer = shown.locator(".que input").first
                answer.fill("7")
                box = page.get_by_role("textbox", name="General feedback", exact=True)
                if not box.is_visible():
                    page.locator("#sec-general-fb > summary").click()
                before = box.input_value()
                box.fill(before + "<p>Look at the signs.</p>")
                expect(shown.locator('[data-fold="solution"][open]').get_by_text("Look at the signs.")).to_be_visible(timeout=20_000)
                expect(shown.locator(".que input").first).to_have_value("7")
                box.fill(before)
                box.press("Tab")
                expect(shown.get_by_text("Look at the signs.")).to_have_count(0, timeout=20_000)
            run.check("editor: the worked solution stays open, and the answer typed, while it is changed", editor_tries_the_worked_solution)

            def editor_preview_in_own_window():
                # The window shows the editor's preview: it follows the unsaved edits, and comes back.
                with page.expect_popup() as opened:
                    page.get_by_role("button", name="Open the preview in its own window").click()
                win = opened.value
                in_window = win.frame_locator("iframe.preview-iframe").locator(".frame-content[data-shown] > .que")
                expect(in_window).to_contain_text("Multiply out")
                expect(page.locator(".editor.editor--solo")).to_have_count(1)
                expect(page.get_by_role("button", name="Bring the preview back")).to_be_visible()
                text = page.get_by_role("textbox", name="Question text", exact=True)
                text.fill(text.input_value().replace("Multiply out", "Work out"))
                expect(in_window).to_contain_text("Work out")
                text.fill(text.input_value().replace("Work out", "Multiply out"))
                text.press("Tab")
                expect(in_window).to_contain_text("Multiply out")
                win.get_by_role("button", name="Back into the app").click()
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Multiply out")
                expect(page.locator(".editor.editor--solo")).to_have_count(0)
                assert win.is_closed(), "Back into the app left the window open"
            run.check("editor: the preview in its own window follows the edits, and comes back", editor_preview_in_own_window)

            def editor_form_in_own_window():
                """The form in a window of its own (Michele, 2026-12-31): typed there, the page and the preview follow; Ctrl+S there; back."""
                expect(page.get_by_text("moves the form, the preview or the chat out of this one")).to_have_count(0)   # said once: Own window was used above
                with page.expect_popup() as opened:
                    page.get_by_role("button", name="open the form in its own window").click()
                win = opened.value
                text = win.get_by_role("textbox", name="Question text", exact=True)
                expect(text).to_be_visible(timeout=15_000)
                expect(page.get_by_text("The form is in its own window.")).to_be_visible()
                expect(page.get_by_role("textbox", name="Question text", exact=True)).to_have_count(0)
                was = text.input_value()
                text.press("Control+End")
                text.press_sequentially(" Typed there.")
                assert text.input_value() == was + " Typed there.", "a key was lost in the form's window"
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Typed there.", timeout=20_000)
                run.shot("editor-form-own-window-page")
                if shots:
                    win.screenshot(path=str(shots / "editor-form-own-window.png"))
                text.fill(was)
                win.get_by_role("button", name="Back into the app").click()
                expect(page.get_by_role("textbox", name="Question text", exact=True)).to_have_value(was, timeout=15_000)
                expect(page.get_by_text("The form is in its own window.")).to_have_count(0)
            run.check("editor: the form in its own window, typed there, and back", editor_form_in_own_window)

            def editor_checked_ahead():
                """Add to bank's check made before the press, and Improve beside it (Michele, 2026-12-31)."""
                asked = []
                page.on("request", lambda r: asked.append(r.url) if r.url.endswith("/edits/ready") else None)
                text = page.get_by_role("textbox", name="Question text", exact=True)
                text.fill(text.input_value() + "<!-- once more -->")
                text.press("Tab")
                expect(page.get_by_text("Checked, ready to add")).to_be_visible(timeout=20_000)
                assert asked, "nothing was checked ahead"
                head = page.locator(".editor-head")
                expect(head.get_by_role("button", name="Improve")).to_be_visible()
                add = head.get_by_role("button", name="Add to bank", exact=True)
                right = lambda b: b.bounding_box()["x"] + b.bounding_box()["width"]   # noqa: E731
                assert right(add) >= right(head.get_by_role("button", name="Improve")), "Add to bank isn't the last one"
                run.shot("editor-checked-ahead")
                if shots:
                    page.screenshot(path=str(shots / "editor-checked-ahead-as-seen.png"))
                text.fill(text.input_value().replace("<!-- once more -->", ""))
                text.press("Tab")
            run.check("editor: checked for the bank before the press, Improve beside Add to bank", editor_checked_ahead)

            def editor_prt():
                page.locator("#sec-prt-prt1 > summary").click()
                prt = page.locator("#sec-prt-prt1")
                expect(prt.locator(".prt-tree")).to_be_visible()
                expect(prt.get_by_text("This node has no description, so the drawing shows its answer test instead.")).to_be_visible()
                expect(prt.locator(".field-warn")).to_have_count(0)  # D3: one quiet line, no warning
                expect(prt.get_by_label("Penalty, if true").first).to_have_attribute("placeholder", "0")
                description = prt.get_by_label("Node 1 description (optional)", exact=True)
                description.fill("Is it the expansion?")
                description.press("Enter")
                expect(prt.locator(".prt-tree .cap").first).to_have_text("Is it the expansion?")
                expect(prt.get_by_text("This node has no description")).to_have_count(0)
                prt.get_by_role("button", name="Add node").click()
                expect(prt.locator(".dtable--nodes tbody tr")).to_have_count(2)
                expect(prt.get_by_text("Nothing leads to node 2")).to_be_visible()
                run.shot("editor-prt")
                prt.get_by_role("button", name=re.compile("^Undo")).click()
                expect(prt.locator(".dtable--nodes tbody tr")).to_have_count(1)
                # From a branch: added and already pointed at, and the node it was made in stays open (a STACK expert, 2026-12-30).
                prt.get_by_label("Next, if false").select_option("a new node")
                expect(prt.locator(".dtable--nodes tbody tr")).to_have_count(2)
                expect(prt.get_by_label("Next, if false")).to_have_value("1")
                expect(prt.get_by_text("Nothing leads to node 2")).to_have_count(0)
                expect(prt.get_by_role("heading", name="Node 1", exact=True)).to_be_visible()
                prt.get_by_role("button", name=re.compile("^Undo")).click()
                expect(prt.locator(".dtable--nodes tbody tr")).to_have_count(1)
                if args.axe:
                    run.axe("editor")
            run.check("editor: the tree from the server's parser, D3's quiet line, add node, undo", editor_prt)

            def editor_check_save_add():
                # No road while writing: beside "STACK accepts it" its first step read as "not checked yet" (T17, 2026-12-30).
                expect(page.locator(".editor-head .road")).to_have_count(0)
                page.get_by_role("button", name="Check with STACK").click()
                expect(page.get_by_text("Checked with STACK just now: it builds")).to_be_visible()
                expect(page.locator(".editor-head .road")).to_have_count(1)
                # Saving says so in a line: no dialog to close, on the first save or any other (testers, 2026-12-29).
                page.get_by_role("button", name="Save draft").click()
                page.get_by_role("textbox", name="Question text", exact=True).focus()
                expect(page.locator(".editor-head .badge")).to_have_text("Draft · not in your bank yet")
                page.wait_for_timeout(300)
                expect(page.get_by_role("dialog", name="Saved as a draft")).to_have_count(0)
                # Regression (review 2026-10-07): a form box left by clicking Save draft is saved too, not lost.
                prt = page.locator("#sec-prt-prt1")
                prt.get_by_label("Node 1 description (optional)", exact=True).fill("Is it fully expanded?")
                page.get_by_role("button", name="Save draft").click()
                expect(page.get_by_text("Your bank keeps its version until Add to bank.").first).to_be_visible()
                expect(page.get_by_role("dialog", name="Saved as a draft")).to_have_count(0)
                expect(page.locator(".editor-head .badge")).to_have_text("Draft · not in your bank yet")
                expect(prt.locator(".dtable--nodes tbody tr").first).to_contain_text("Is it fully expanded?")
                # It goes in with no more questions (it is in the bank already, so it is private or community already); the page stays
                # with its Next bar. A draft added to the bank is one version, however many saves it had: version 2.
                page.get_by_role("button", name="Add to bank", exact=True).click()
                expect(page.get_by_role("alertdialog", name="Add this to your bank?")).to_have_count(0)   # in the bank already: its sharing isn't asked again
                bar = page.locator("main#main .next-bar")
                expect(bar).to_contain_text("Done. In your bank as version 2.", timeout=15_000)
                expect(page).to_have_url(re.compile(r"/edit/algebra/expand_a_square/"))
                expect(page.locator(".editor-head .badge")).to_have_text("In your bank · v2")
                expect(page.locator(".road__step.is-current")).to_contain_text("In your bank")
                expect(page.locator("main#main .btn--primary:visible")).to_have_count(1)
                expect(bar.get_by_role("link", name="Write another")).to_be_visible()
                run.shot("editor-added")
                # What went in, right where it is said to be in (T28, 2026-12-30: the version menu wasn't found).
                bar.get_by_role("button", name="See what changed").click()
                compared = page.get_by_role("dialog", name="Version 2, against version 1")
                expect(compared.locator(".v-change").first).to_be_visible(timeout=15_000)
                run.shot("editor-see-what-changed")
                compared.locator(".dialog__foot").get_by_role("button", name="Close").click()
                with page.expect_download() as got:
                    bar.get_by_role("button", name="Download for Moodle").click()
                assert got.value.suggested_filename == "expand_a_square.xml", got.value.suggested_filename
                downloaded = page.get_by_role("dialog", name="Downloaded expand_a_square.xml")
                expect(downloaded).to_contain_text("Question bank › Import › Moodle XML")
                downloaded.locator(".dialog__foot").get_by_role("button", name="Close").click()
            run.check("editor: Check with STACK, Save draft, Add to bank, Download for Moodle", editor_check_save_add)

            def editor_leave():
                text = page.get_by_role("textbox", name="Question text", exact=True)
                text.fill(text.input_value() + " ")
                # Every way out asks first, not only Done editing (the walk round, 2026-10-30): a top-bar
                # place, and the browser's Back; Keep editing stays with the edit.
                leave = page.get_by_role("dialog", name="You have 1 unsaved change")
                places().get_by_role("link", name="Issues").click()
                expect(leave).to_be_visible()
                leave.get_by_role("button", name="Keep editing").click()
                expect(page).to_have_url(re.compile(r"/edit/algebra/expand_a_square/"))
                expect(text).to_have_value(re.compile(r" $"))
                page.go_back()
                expect(leave).to_be_visible()
                leave.get_by_role("button", name="Keep editing").click()
                expect(page).to_have_url(re.compile(r"/edit/algebra/expand_a_square/"))
                expect(text).to_have_value(re.compile(r" $"))
                page.get_by_role("link", name="Done editing").click()
                page.get_by_role("button", name="Throw them away").click()
                # Back to the page it was opened from: the question.
                expect(page).to_have_url(re.compile(r"/questions/algebra/expand_a_square/expand_a_square\.xml"))
                expect(page.get_by_role("button", name=re.compile(r"^History: version 2 of 2"))).to_be_visible()
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Multiply out")
                # How it is marked, read where the question is, with no editor (two STACK experts, 2026-12-30).
                marked = page.locator("details", has=page.get_by_text("How it is marked"))
                marked.locator("summary").click()
                expect(marked.locator("tbody tr").first).to_contain_text("Is it fully expanded?")
                gap = marked.bounding_box()["y"] - (page.locator(".preview-iframe").bounding_box()["y"] + frame(page).locator("body").evaluate("e => e.scrollHeight"))
                assert gap < 60, f"the preview's frame is taller than its question: {gap}px of nothing"
                run.shot("question-how-it-is-marked")
                marked.locator("summary").click()
                # What this version changed, and that nothing else did (tester T28, 2026-12-29).
                page.get_by_role("button", name=re.compile(r"^History: version 2 of 2")).click()
                page.get_by_role("menuitem", name="What changed in version 2").click()
                compared = page.get_by_role("dialog", name="Version 2, against version 1")
                expect(compared.locator(".is-now").first).to_contain_text("Multiply out", timeout=15_000)
                expect(compared.locator(".is-before").first).to_contain_text("Expand")
                # The bank marks a question with its STACK version once somebody has set one, as an earlier check does.
                expect(compared).to_contain_text(re.compile(r"Nothing else is different\.|Also different: the STACK version it is marked with \(the bank writes it\)\."))
                expect(compared).not_to_contain_text("INSERTSTARS")   # STACK's defaults, written out at the save
                run.shot("version-changes")
                compared.get_by_role("button", name="Close").last.click()

            run.check("editor: leaving with unsaved changes asks, by Done editing, the top bar or Back; the bank has version 2", editor_leave)

            def variants_side_by_side():
                """Two STACK experts wanted to see that the numbers are neat on every variant (T20, T31, 2026-12-30)."""
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/expand_a_square/expand_a_square.xml")
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible(timeout=30_000)
                fold = page.locator("details", has=page.get_by_text("Its variants, side by side"))
                fold.locator("summary").click()
                cards = fold.frame_locator("iframe")
                expect(cards.locator(".variant-card[data-drawn]")).to_have_count(6, timeout=30_000)
                expect(cards.locator(".variant-card .blank").first).to_be_visible()
                expect(cards.locator(".variant-card input[type=text]")).to_have_count(0)   # to read, not to answer
                expect(cards.locator(".variant-card .right").first).to_contain_text("ans1")
                expect(fold.get_by_role("status")).to_contain_text("variants.", timeout=15_000)
                run.shot("question-variants")
                second = cards.locator(".variant-card").nth(1)
                number = second.get_attribute("data-variant")
                second.get_by_role("button", name="Try this one").click()
                expect(page.get_by_label("Variant", exact=True)).to_have_value(number)
                fold.locator("summary").click()
            run.check("question: its variants side by side, and one of them tried", variants_side_by_side)

            def what_was_checked():
                """"It passed" left seven lecturers in eight asking what had been checked (2026-12-30)."""
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/expand_a_square/expand_a_square.xml")
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible(timeout=30_000)
                fold = page.locator("details", has=page.get_by_text("What was checked"))
                fold.locator("summary").first.click()
                expect(fold.get_by_role("status").first).to_contain_text("it has no question tests, so no answer was tried", timeout=30_000)
                expect(fold.get_by_text("add question tests in Edit")).to_be_visible()
                run.shot("what-was-checked")
                fold.locator("summary").first.click()
            run.check("question: what was checked, and that nothing was where it has no tests", what_was_checked)

            def variant_left_out():
                """An ugly variant had to be left out by typing the seeds to keep (T56, 2026-12-30)."""
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/expand_a_square/expand_a_square.xml")
                page.get_by_role("link", name="Edit", exact=True).click()
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible(timeout=30_000)
                before = page.get_by_label("Variant", exact=True).locator("option").count()
                fold = page.locator("details", has=page.get_by_text("Its variants, side by side"))
                fold.locator("summary").click()
                cards = fold.frame_locator("iframe")
                card = cards.locator(".variant-card").nth(1)
                number = card.get_attribute("data-variant")
                card.get_by_role("button", name="Leave it out").click(timeout=30_000)
                expect(page.get_by_label("Variant", exact=True).locator("option")).to_have_count(before - 1, timeout=30_000)
                assert number not in page.get_by_label("Variant", exact=True).locator("option").evaluate_all("all => all.map(o => o.value)")
                expect(cards.locator(".variant-card[data-drawn]")).to_have_count(min(6, before - 1), timeout=30_000)
                expect(page.get_by_text("1 section changed")).to_be_visible()
                run.shot("variant-left-out")
                page.get_by_role("button", name="All back to last save").click()
                expect(page.get_by_label("Variant", exact=True).locator("option")).to_have_count(before, timeout=30_000)
            run.check("editor: a variant is left out with one press", variant_left_out)

            def named_as_it_goes_in():
                """A question went into the bank as "New question", unsaid (T53, 2026-12-30)."""
                page.goto(base + "/banks/Stand-in%20bank/new/write")
                page.get_by_role("radio", name="All the fields").click()
                text = page.get_by_role("textbox", name="Question text", exact=True)
                text.fill("<p>What is 2+2?</p>" + text.input_value())
                text.blur()
                add = page.get_by_role("button", name="Add to bank", exact=True).first
                expect(add).to_be_enabled(timeout=30_000)
                add.click()
                dialog = page.get_by_role("alertdialog", name="Add this to your bank?")
                dialog.get_by_label("What is it called?").fill("A name at last")
                dialog.get_by_label("What is it called?").press("Enter")
                expect(page.get_by_role("heading", level=1)).to_have_text("A name at last", timeout=15_000)
                expect(dialog.get_by_label("What is it called?")).to_be_visible()   # the button under the pointer doesn't move
                run.shot("named-as-it-goes-in")
                dialog.get_by_role("button", name="Cancel").click()
                # As it was for the checks after this one: nothing kept, the short form first.
                page.get_by_role("button", name="All back to last save").click()
                page.get_by_role("radio", name="Short form").click()
                page.goto(base + "/banks/Stand-in%20bank/questions")
                page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('stack-authoring.unsaved.')).forEach(k => localStorage.removeItem(k))")
            run.check("editor: a question with no name is asked for one as it goes in", named_as_it_goes_in)

            def several_answers():
                """A STACK expert with four answers and four marks in mind (T36, 2026-12-30); Enter checks, as in Moodle; the box has a name."""
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/expand_a_square/expand_a_square.xml")
                f = frame(page)
                box = f.get_by_label("Your answer")
                box.fill("8")
                box.press("Enter")
                expect(f.locator(".mark")).to_contain_text("Mark", timeout=15_000)
                fold = page.locator("details", has=page.get_by_text("Try several answers at once"))
                fold.locator("summary").click()
                fold.get_by_label("Answers, one a line").fill("8\n\nx^2+1\n9")
                fold.get_by_role("button", name="Mark them all").click()
                expect(fold.locator("tbody tr")).to_have_count(3)
                expect(fold.locator("tbody tr td:nth-child(2)").filter(has_text=re.compile(r"of|Not marked"))).to_have_count(3, timeout=20_000)
                # Another variant on screen: marked again by themselves (T36, 2026-12-31: old marks read as "not corrected").
                was = page.get_by_label("Variant", exact=True).input_value()
                page.get_by_role("button", name="New variant").click()
                expect(page.get_by_text("these are being marked again")).to_be_visible(timeout=10_000)
                now = page.get_by_label("Variant", exact=True).input_value()
                assert now != was
                expect(page.get_by_text("these are being marked again")).to_have_count(0, timeout=20_000)
                expect(fold.locator("tbody tr td:nth-child(2)").filter(has_text=re.compile(r"of|Not marked"))).to_have_count(3, timeout=20_000)
                run.shot("question-several-answers")
                # The preview drawn again elsewhere lost them, and they were typed twice (T31, T55, 2026-12-30).
                page.get_by_role("link", name="In progress").first.click()
                expect(page).to_have_url(re.compile("/drafts"), timeout=20_000)
                page.go_back()
                expect(fold.locator("tbody tr")).to_have_count(3, timeout=20_000)
                expect(fold.get_by_label("Answers, one a line")).to_have_value("8\n\nx^2+1\n9")
            run.check("question: several answers marked at once, and Enter checks", several_answers)

            def answers_kept_as_tests():
                """T43 and T48, 2026-12-30: the list of answers they had just tried was the test they wanted to keep."""
                page.goto(base + "/banks/Stand-in%20bank/edit/algebra/expand_a_square/expand_a_square.xml?v=1")
                fold = page.locator("details", has=page.get_by_text("Try several answers at once"))
                fold.locator("summary").click(timeout=20_000)
                fold.get_by_label("Answers, one a line").fill("x^2+1\n9")
                fold.get_by_role("button", name="Mark them all").click()
                fold.get_by_role("button", name="Keep these 2 as question tests").click(timeout=20_000)
                title = page.locator(".ed-sec__title", has_text="Question tests")
                expect(title).to_contain_text("Question tests (2)")
                fold.get_by_role("button", name="Keep these 2 as question tests").click()
                expect(title).to_contain_text("Question tests (2)")
                page.get_by_role("button", name="All back to last save").click()
                expect(title).to_contain_text("Question tests (0)")
            run.check("editor: answers tried are kept as question tests", answers_kept_as_tests)

            def rename_from_the_menu():
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/expand_a_square/expand_a_square.xml")
                for name in ("Square of a sum", "Expand a square"):   # and back, for the checks after this one
                    page.get_by_role("button", name="More for this question").click()
                    page.get_by_role("menuitem", name="Rename").click()
                    box = page.get_by_role("dialog").get_by_label("Its name")
                    expect(box).to_be_focused(timeout=15_000)
                    box.fill(name)
                    box.press("Enter")
                    expect(page.get_by_role("dialog")).to_have_count(0, timeout=30_000)
                    expect(page.get_by_role("heading", level=1)).to_have_text(name, timeout=20_000)
                page.goto(base + "/banks/Stand-in%20bank/edit/algebra/expand_a_square/expand_a_square.xml?rename=1")
                box = page.get_by_role("textbox", name="Question name").first
                expect(box).to_be_focused(timeout=15_000)
                box.fill("Square of a sum")   # it counts as it is typed
                expect(page.locator(".editor-head")).to_contain_text("1 section changed")
                box.press("Enter")
                expect(page.locator(".editor-head h1")).to_have_text("Square of a sum")
                page.get_by_role("button", name="All back to last save").click()
                expect(page.locator(".editor-head h1")).not_to_have_text("Square of a sum")
            run.check("question: renamed from its menu", rename_from_the_menu)

            def editor_just_the_words():
                # 2026-12-29: a tester who wanted one sentence changed: "I can't fix a word myself with confidence".
                page.evaluate("localStorage.setItem('stack-authoring.editor-form', 'words'); sessionStorage.removeItem('stack-authoring.editor-form-now')")   # Settings > Display: Text and answers
                page.goto(base + "/banks/Stand-in%20bank/edit/algebra/expand_a_square/expand_a_square.xml")
                expect(page.get_by_role("radio", name="Just the words")).to_have_count(0)
                text = page.get_by_label("What students read")
                expect(text).to_have_value(re.compile("Multiply out"))
                expect(text).not_to_have_value(re.compile("<p>"))
                expect(page.get_by_text("not saved yet")).to_have_count(0)   # shown another way, nothing changed
                expect(page.get_by_label("Question variables")).to_have_count(0)
                run.shot("editor-words")
                if args.axe:
                    run.axe("editor, just the words")
                text.fill(text.input_value().replace("Multiply out", "Expand"))
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Expand", timeout=15_000)
                page.get_by_role("button", name="A message for a wrong answer").click()
                told = page.locator(".words-form textarea[id^='words-prt1-']").first
                told.fill("Look at the middle term again.")
                # The answer that marks it is beside the text: a tester changed the one and not the other (2026-12-29).
                answer = page.get_by_label("The right answer")
                expect(answer).to_have_value("x^2+2*a*x+a^2")
                answer.fill("x^2 + 2*a*x + a^2")
                # One button says what finished means; the rest is behind the dots (T17, three times, 2026-12-29).
                head = page.locator(".editor-head")
                expect(head.get_by_role("button", name="Add to bank", exact=True)).to_be_enabled()
                expect(head.get_by_role("button", name="Save draft")).to_be_visible()
                expect(head.get_by_role("button", name="Check with STACK")).to_have_count(0)
                expect(head.get_by_role("button", name="Download for Moodle")).to_have_count(0)
                head.get_by_role("button", name="More for this question").click()
                expect(page.get_by_role("menuitem", name="Download for Moodle")).to_be_visible()
                page.keyboard.press("Escape")
                page.get_by_role("button", name="Show all the fields").click()
                expect(page.locator("#sec-vars textarea")).to_have_value("a: 1+rand(6); ta1: x^2 + 2*a*x + a^2;")
                expect(page.get_by_role("textbox", name="Question text", exact=True)).to_have_value(re.compile("<p>Expand"))
                expect(page.get_by_text("3 sections changed")).to_be_visible(timeout=15_000)
                page.get_by_role("button", name="All back to last save").click()
                expect(page.get_by_text("sections changed")).to_have_count(0)
                page.get_by_role("button", name="Show only the text and the answers").click()
                expect(page.get_by_label("What students read")).to_have_value(re.compile("Multiply out"))
                expect(page.locator(".words-form textarea[id^='words-prt1-']")).to_have_count(0)
                page.evaluate("localStorage.setItem('stack-authoring.editor-form', 'fields'); sessionStorage.removeItem('stack-authoring.editor-form-now')")   # as the later checks want it
            run.check("editor: just the words, one sentence and one message changed, the rest untouched", editor_just_the_words)

            def editor_adds_a_question_test():
                # The walk round (2026-10-30): a new test's empty "INPUT ans1:" turned the question red with
                # "Input ans1 appears more than once" until its answer was filled in.
                page.goto(base + "/banks/Stand-in%20bank/edit/calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial.xml")
                expect(page.get_by_role("heading", level=1)).to_have_text("Derivative of a polynomial", timeout=15_000)
                expect(page.locator(".build-chip--ok")).to_be_visible(timeout=15_000)
                page.locator("#sec-tests > summary").click()
                page.get_by_role("button", name="Add a question test").click()
                expect(page.locator(".editor-head .badge")).to_have_text("Your edit · not saved yet")
                page.wait_for_timeout(1200)  # the edit's build, a moment after the change
                expect(page.locator(".build-chip--ok")).to_be_visible(timeout=15_000)
                expect(page.get_by_text("appears more than once")).to_have_count(0)
                expect(page.locator(".build-chip--bad")).to_have_count(0)
                # What was checked, not only that it passed: a mark pressed says what was typed and why it got it (2026-12-30).
                page.get_by_role("button", name="Check with STACK").click()
                page.get_by_text(re.compile("^What it tried: ")).click()
                tried = page.locator(".dtable--tried")
                tried.get_by_role("button", name=re.compile("variant 2: .*, as expected")).first.click()
                expect(tried.locator(".tried__why")).to_contain_text("Variant 2, typed:")
                run.shot("editor-tried")
                page.get_by_role("button", name="All back to last save").click()
                expect(page.locator(".editor-head .badge")).not_to_have_text("Your edit · not saved yet")
            run.check("editor: Add a question test keeps the question building", editor_adds_a_question_test)

            def editor_copies_a_question():
                page.goto(base + "/banks/Stand-in%20bank/questions/calculus/parabola_crossing/parabola_crossing.xml")
                page.get_by_role("button", name="More for this question").click()
                page.get_by_role("menuitem", name="Make a copy").click()
                expect(page.get_by_label("Question name")).to_have_value(re.compile(r"\(copy\)$"), timeout=15_000)
                expect(page.get_by_role("button", name="Save draft")).to_be_enabled(timeout=15_000)
                expect(page.get_by_role("button", name="All back to last save")).to_have_count(0)   # it emptied a copy
                text = page.get_by_role("textbox", name="Question text", exact=True)
                expect(text).to_have_value(re.compile("ans1"))
                text.fill(text.input_value() + "<p>And in the copy.</p>")
                # Another name for it keeps what was written, before and while its new place is on its way.
                page.locator("#new-name").fill("A second parabola")
                page.locator("#new-name").press("Enter")
                expect(text).to_have_value(re.compile("And in the copy"), timeout=15_000)
                page.locator("#sec-tags > summary").click()
                page.get_by_label("Tags", exact=True).fill("parabola, first year")
                page.keyboard.press("Control+s")   # from inside the box, its last words with it
                expect(page.locator(".editor-head .badge")).to_have_text("Draft · not in your bank yet", timeout=30_000)
                expect(page.get_by_role("heading", level=1)).to_have_text("A second parabola")
                expect(page.locator("#sec-tags")).to_contain_text("parabola, first year")
                expect(page.locator("#sec-tags")).to_have_attribute("open", "")   # what was unfolded stays so when the page becomes the draft's own
            run.check("editor: a copy of a question, renamed, tagged and saved by hand", editor_copies_a_question)

            # --- A question's draft (S1): Draft open on its row, See the draft, Add to bank, the Next bar ---
            def question_draft_added():
                page.goto(base + "/banks/Stand-in%20bank/edit/calculus/parabola_crossing/parabola_crossing.xml")
                expect(page.get_by_role("heading", level=1)).to_have_text("Where a parabola crosses the axis", timeout=15_000)
                text = page.get_by_role("textbox", name="Question text", exact=True)
                text.fill(text.input_value() + "<p>Give both points.</p>")
                text.press("Tab")
                page.get_by_role("button", name="Save draft").click()
                expect(page.locator(".editor-head .badge")).to_have_text("Draft · not in your bank yet", timeout=30_000)
                page.wait_for_timeout(500)
                page.goto(base + "/banks/Stand-in%20bank/questions?cat=calculus")
                open_categories()
                row = page.locator(".qrow", has=q("Where a parabola crosses the axis"))
                expect(row.get_by_role("link", name="Draft open")).to_be_visible(timeout=15_000)
                q("Where a parabola crosses the axis").click()
                main = page.locator("main#main")
                expect(main.get_by_text("A draft of this question is open.")).to_be_visible(timeout=15_000)
                see = main.get_by_role("link", name="See the draft")
                expect(see).to_have_class(filled)
                see.click()
                expect(page).to_have_url(re.compile(r"\?v=draft$"))
                expect(main).to_contain_text("Draft · not in your bank yet")
                add = main.get_by_role("button", name="Add to bank", exact=True)
                expect(add).to_have_class(filled)
                add.click()   # it closes no issue and nobody else is on it: nothing to ask
                expect(page.get_by_role("alertdialog", name="Add this to your bank?")).to_have_count(0)   # in the bank already: its sharing isn't asked again
                bar = main.locator(".next-bar")
                expect(bar).to_contain_text("Done. “Where a parabola crosses the axis” is in your bank.", timeout=30_000)
                # The bank's version says which it is, with the button that changes it.
                expect(main.locator(".sharing-line")).to_contain_text("Private question", timeout=15_000)
                expect(main.get_by_role("button", name="Make it a community question")).to_be_visible()
                expect(bar.get_by_role("button", name="Download for Moodle")).to_have_class(filled)
                expect(page).not_to_have_url(re.compile(r"\?v="))
                expect(main.locator(".btn--primary:visible")).to_have_count(1)
                run.shot("question-draft-added")
            run.check("a question's draft: Draft open on its row, See the draft, Add to bank, the Next bar", question_draft_added)

            # --- The dark theme: the app turns dark, the student preview stays light ---
            def dark():
                page.emulate_media(color_scheme="dark")
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Sum of two integers")
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible()
                bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
                assert bg == "rgb(15, 21, 23)", f"the page isn't dark: {bg}"
                frame_bg = frame(page).locator("body").evaluate("b => getComputedStyle(b).backgroundColor")
                assert frame_bg == "rgb(255, 255, 255)", f"the preview isn't light: {frame_bg}"
                run.shot("question-dark")
                if args.axe:
                    run.axe("question-dark")
                page.goto(base + "/banks/Stand-in%20bank/questions")
                open_categories()
                expect(page.locator(".qrow")).to_have_count(6)
                run.shot("list-dark")
            run.check("dark theme, preview stays light", dark)

            page.emulate_media(color_scheme="light")

            # --- + New question: the AI author's road, on the stand-in's recorded conversation ---
            def ai_road():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                page.get_by_role("link", name="New question").click()
                expect(page.get_by_role("radio", name="One question")).to_have_attribute("aria-checked", "true")
                page.get_by_label("What question do you want?").fill("Students factorise a monic quadratic with two whole-number roots")
                plan_first(page)
                expect(page).to_have_url(re.compile(r"/ai/[0-9a-f]+$"))
                made["ai_url"] = page.url
                expect(page.locator(".msg--you").last).to_contain_text("factorise a monic quadratic")
                expect(page.locator(".run-pill")).to_be_visible()
                expect(page.locator("main .chat-host .assistant")).to_be_visible()  # the tab's chat, in the page's column
                # One Stop while it works, the run pill's (docs/ui_restructure.md 2.5; the walk round, 2026-10-30).
                expect(page.locator("main .chat-host .assistant").get_by_role("button", name="Stop", exact=True)).to_have_count(0)
                expect(page.get_by_text("The Planner asked you something. Answer in the chat beside this page.")).to_be_visible(timeout=30_000)
                # The stand-in's plan is never "ready to build": this is the chat foot's quiet Build it.
                build = page.get_by_role("button", name="Build it")
                expect(build).to_be_visible(timeout=30_000)
                run.shot("ai-planning")
                build.click()
                expect(page.get_by_role("region", name="The Planner's plan")).to_be_visible(timeout=30_000)
                expect(page.locator(".card-kind", has_text="The build")).to_be_visible()
                # While it builds and the Planner reviews: a few words, never the server's long status line.
                if page.locator(".run-pill__label").count():
                    expect(page.locator(".run-pill__label")).to_have_text(
                        re.compile(r"^(Building|Planner reviewing the draft|Planner working on the plan|Review ready)$"))
                    bar_during_a_run()
                    run.shot("ai-building-top-bar")
                expect(page.get_by_text("Answers to confirm (1 left)")).to_be_visible(timeout=60_000)
                # Issue #62: what is positioned inside the chat (the build steps' words for screen readers) is held
                # by the chat's own scroll boxes, not by the page: far down the transcript, they made the page as
                # long, and in the chat's own window that was a page of blank space below the chat.
                held = page.locator("main .chat-host .assistant").evaluate(
                    "a => [...a.querySelectorAll('.steps .sr-only')].filter((e) => e.getClientRects().length)"
                    ".map((e) => !!(e.offsetParent && e.offsetParent.closest('.assistant__body, .assistant__pinned')))")
                assert held and all(held), f"the build steps' screen-reader words held outside the chat's scroll boxes: {held}"
                expect(page.locator(".thinking > summary", has_text=re.compile(r"Thought for \d"))).not_to_have_count(0)
                expect(page.get_by_text("Confirm 1 answer first")).to_be_visible()
                # The page's line beside an answer to confirm: never just "looking at the draft" (the Planner may
                # still be reviewing, and the answer can be confirmed already), then "Review ready" (polish of 2026-10-30).
                expect(page.locator("main .next-head__say")).to_have_text(re.compile(
                    r"^(The Planner is still reviewing the draft\. You can confirm 1 answer beside this page now\."
                    r"|Review ready: confirm 1 answer, then add it\.)$"))
                # ... and the chat's head agrees: "Reviewing" while the Planner is mid-turn, never a bare "Working".
                expect(page.locator("main .chat-host .assistant__state")).to_have_text(re.compile(r"^(Reviewing|Review ready)$"))
                # The plan card, folded, says what it holds beside the page's fold marker (it read as an empty bar).
                expect(page.locator("main .plan-card > summary")).to_have_text(re.compile(r"^The plan\s*· \d+ parts?$"))
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible(timeout=30_000)
                run.shot("ai-review")
                # The chat beside it followed its newest line through the build and the review, untouched (tester,
                # 2026-12-04: a line that grew before the jump's scroll event arrived made it believe the person had
                # scrolled up, and the Planner's review message stayed out of sight below the build card).
                page.wait_for_function("() => { const b = document.querySelector('main .chat-host .assistant__body');"
                                       " return !!b && b.scrollHeight - b.scrollTop - b.clientHeight < 40; }", timeout=15_000)
                # Edit the plan once (polish A4): on the page's plan card, not again in the chat beside it.
                expect(page.locator("main .plan-card-wrap").get_by_role("link", name="Edit the plan")).to_be_visible()
                expect(page.locator("main .chat-host").get_by_role("link", name="Edit the plan")).to_have_count(0)
                # Edit by hand once on the AI page (Michele, 2026-12-04: it showed twice): the page's Next bar has
                # it, the review card on the page doesn't.
                expect(page.locator("main .qmain").get_by_text("Edit by hand", exact=True)).to_have_count(1)
                # From another page, Questions says the review waits, first (docs/ui_restructure.md 2.2).
                page.goto(base + "/banks/Stand-in%20bank/questions")
                first = page.get_by_role("region", name="Waiting for you").locator(".work-card").first
                expect(first).to_contain_text(re.compile("“.+” is ready for your review"), timeout=20_000)
                expect(first.get_by_role("link", name="Open it")).to_have_attribute(
                    "href", re.compile(re.escape(made["ai_url"][len(base):]) + "$"))
                page.go_back()
                expect(page).to_have_url(made["ai_url"])
                # The answer to confirm, asked in plain words (walk S1 #2); test and PRT names under Details.
                card = page.locator(".mark-card")
                expect(card).to_contain_text("Should this answer get full marks?", timeout=30_000)
                # Michele, 2026-12-03: the review's cards and buttons are on the AI page itself, above the draft
                # (ChatPanel.tsx ReviewOnPage), and the chat beside it no longer pins them. At 900 px the chat's foot
                # still stays inside its panel; the bar keeps the bank's name whole beside the run pill (polish A1).
                panel = page.locator("main .chat-host .assistant")
                review = page.locator("main .review-on-page")
                expect(review).to_be_visible()
                expect(panel.locator(".assistant__pinned")).to_have_count(0)
                expect(review.locator(".mark-card")).to_have_count(1)
                foot_inside = panel.evaluate("a => a.querySelector('.assistant__foot').getBoundingClientRect().bottom"
                                             " <= a.getBoundingClientRect().bottom + 1")
                assert foot_inside, "the chat's foot runs past its panel"
                # The review's acts below Yes and No, each there once (the walk round, 2026-10-30).
                acts = review.evaluate("r => { const bar = r.querySelector('.decision-bar').getBoundingClientRect();"
                                       " const yes = [...r.querySelectorAll('.mark-card button')].find(b => /^Yes/.test(b.textContent.trim())).getBoundingClientRect();"
                                       " const named = (n) => [...r.querySelectorAll('.decision-bar button')].filter(b => b.textContent.trim() === n).length;"
                                       " return [yes.bottom <= bar.top + 1, ...['Keep as a draft', 'Discard this draft'].map(named)]; }")
                assert acts == [True, 1, 1], f"Yes above the acts, and each act once: {acts}"
                # The test's own words first, the STACK code under Details (the walk round, 2026-10-30).
                expect(card).to_contain_text("A student gives the expanded form (right value, not factorised)")
                # Michele, 2026-11-25: Hide folds the answers to confirm under one line that still counts them.
                pinned = review
                pinned.get_by_role("button", name="Hide the answers to confirm and the students' findings").click()
                expect(card).to_have_count(0)
                expect(pinned.locator(".review-fold")).to_have_text(re.compile(r"^Answers to confirm \(1 left\)\s*Show$"))
                expect(page.get_by_text("Confirm 1 answer first")).to_be_visible()   # Add to bank still says what waits
                pinned.get_by_role("button", name="Show", exact=True).click()
                expect(card).to_contain_text("Should this answer get full marks?")
                # No: nothing left to confirm, and the page says to send it to be fixed (it said "add it to your
                # bank"). Michele, 2026-12-04: no typing needed to go on, so No no longer fills the reply box;
                # Fix these and build again sends what was marked, and Ask for changes starts the box from it,
                # in the teacher's words, no test number or tree name. (Fix isn't pressed: it starts a build.)
                card.get_by_role("button", name=re.compile("^No")).click()
                ask = page.get_by_label("Ask for changes", exact=True)
                expect(ask).to_have_value("")
                expect(review.get_by_role("button", name="Fix these and build again", exact=True)).to_be_enabled()
                review.get_by_role("button", name="Ask for changes", exact=True).click()
                expect(ask).to_have_value(re.compile(
                    r"^Please fix what I marked, and build it again:\n- A student who gives the expanded form .* should get no marks"))
                said = ask.input_value()
                assert "prt_" not in said and "ans1=" not in said and "test 4" not in said, said
                expect(page.get_by_text("Answers to confirm (0 left)")).to_be_visible()
                expect(page.locator("main").get_by_text("A mark needs fixing")).to_be_visible()
                # Answered, the card folds to one line so the chat keeps its room. No See the draft here: this
                # page shows the draft just below (2026-12-28); from the chat's own window the review offers it.
                expect(card).to_have_class(re.compile(r"\bmark-card--folded\b"))
                expect(review.get_by_role("button", name="See the draft")).to_have_count(0)
                card.get_by_role("button", name="Undo").click()
                ask.fill("")
                expect(page.get_by_text("Answers to confirm (1 left)")).to_be_visible()
                bar_during_a_run()
                card.get_by_role("button", name=re.compile("^Yes")).click()
                expect(page.get_by_text("Answers to confirm (0 left)")).to_be_visible()
                # No issue to close: Add to bank asks only community or private. Here from the chat beside Questions, whose
                # list then shows the question without Read the bank again (blind trial, 2026-10-31: it didn't).
                name = page.locator("main h1").inner_text().strip()
                places().get_by_role("link", name="Questions").click()
                expect(page.locator(".chat-rail, .chat-dock").first).to_be_visible(timeout=15_000)  # drawn, then opened if folded
                if page.locator(".chat-rail").is_visible():
                    page.locator(".chat-rail").click()
                page.locator(".chat-dock").get_by_role("button", name="Add to bank", exact=True).click()
                confirm_add_private(page)
                page.get_by_label("Search questions").fill(name)
                expect(page.locator("main").get_by_role("link", name=name, exact=True)).to_be_visible(timeout=60_000)
                page.go_back()
                expect(page).to_have_url(made["ai_url"])
                bar = page.locator("main .next-bar")
                expect(bar).to_contain_text("is in your bank", timeout=60_000)
                expect(page.locator("main .btn--primary")).to_have_text(["Download for Moodle"])
                expect(page.locator(".road__step.is-current")).to_contain_text("In your bank")
                expect(page.locator(".run-pill")).to_have_count(0)
                run.shot("ai-added")
                page.get_by_role("link", name="Open it in your bank").click()
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible(timeout=30_000)
            run.check("AI road: New question, plan, Build it, review with an answer to confirm, Add to bank", ai_road)

            def fresh_tab_follows_its_conversation():
                fresh = context.new_page()
                try:
                    fresh.goto(made["ai_url"])
                    expect(fresh.locator("main .chat-host .assistant")).to_be_visible(timeout=15_000)
                    expect(fresh.locator("main .chat-past")).to_have_count(0)
                    expect(fresh.locator("main .msg--you").first).to_contain_text("factorise a monic quadratic", timeout=15_000)
                finally:
                    fresh.close()
                # Beside any page but the question's own, the chat says what's next after its last question.
                page.goto(base + "/banks/Stand-in%20bank/questions")
                expect(page.locator(".chat-dock .chat-ending .next-bar")).to_contain_text("is in your bank", timeout=15_000)
            run.check("fresh tab: the AI page's column follows its conversation; the chat's ending beside another page",
                      fresh_tab_follows_its_conversation)

            def taken_before_the_review_ends():
                """Every button of a long review was greyed out on a question STACK had passed (tester T31, 2026-12-30)."""
                page.goto(base + "/banks/Stand-in%20bank/new")
                page.get_by_label("What question do you want?").fill("Factorise a monic quadratic, with a slow review")
                plan_first(page)
                expect(page.get_by_text("The Planner asked you something. Answer in the chat beside this page.")).to_be_visible(timeout=30_000)
                page.get_by_role("button", name="Build it").click()
                take = page.get_by_role("button", name="Don't wait: take it now")
                expect(take).to_be_visible(timeout=60_000)
                run.shot("ai-take-it-now")
                take.click()
                expect(page).to_have_url(re.compile(r"/questions/.+v=draft"), timeout=30_000)
                expect(page.locator("main").get_by_role("link", name="Edit", exact=True).first).to_be_visible(timeout=30_000)
                expect(page.locator("main").get_by_role("button", name="Add to bank", exact=True).first).to_be_enabled(timeout=30_000)
                run.shot("ai-taken")
            run.check("AI road: a question that passes is taken while its review still runs", taken_before_the_review_ends)

            def built_from_another_page():
                """Build it, pressed in the chat beside the Overview, left three minutes of nothing to see (T55, 2026-12-30)."""
                page.goto(base + "/banks/Stand-in%20bank/new")
                page.get_by_label("What question do you want?").fill("Factorise a monic quadratic. I may ask for changes at the review.")
                plan_first(page)
                expect(page.get_by_role("button", name="Build it")).to_be_visible(timeout=30_000)
                conversation = page.url
                page.locator(".app-header a.bank-switch--home, a.bank-switch--home").first.click()
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank$"))
                in_chat = page.locator(".assistant").get_by_role("button", name="Build it")
                expect(page.get_by_role("heading", name="What would you like to do?")).to_be_visible(timeout=15_000)
                if not in_chat.is_visible():
                    page.locator(".chat-rail").click()
                in_chat.click()
                expect(page).to_have_url(conversation, timeout=15_000)   # where the question is seen being written
                expect(page.get_by_text(re.compile(r"^Step \d of 4"))).to_be_visible(timeout=30_000)   # how far it is (work/HowFar.tsx)
                run.shot("planned-how-far")
                # A review that says what it would do is two lines long; its reasons are a press away.
                expect(page.get_by_text("Answers to confirm (1 left)")).to_be_visible(timeout=60_000)
                # What was checked, said without a press on a draft; opened, answer by answer.
                checked = page.locator("details", has=page.get_by_text("What was checked"))
                expect(checked.get_by_role("status").first).to_contain_text("all marked as expected", timeout=30_000)
                checked.locator("summary").first.click()
                expect(checked.get_by_text("not that its mathematics is right")).to_be_visible()
                # The variables and the trees, open on a draft: read before it is added (T36, 2026-12-31). Folded once, it stays folded.
                marked = page.locator("details", has=page.get_by_text("How it is marked"))
                expect(marked.get_by_role("heading", name="Question variables")).to_be_visible(timeout=15_000)
                expect(marked.locator("tbody tr").first).to_be_visible()
                run.shot("what-was-checked")
                box = page.locator(".assistant .composer textarea")
                box.fill("The form matters: the answer must be factorised.")
                page.get_by_role("button", name="Send to the Planner").click()   # waits until it can be pressed
                reasons = page.locator(".msg details.thinking", has=page.get_by_text("Its reasons", exact=True))
                expect(reasons).to_have_count(1, timeout=90_000)
                expect(page.get_by_text("both orders of the factors still get full marks")).to_be_hidden()
                run.shot("ai-short-review")
                reasons.locator("summary").click()
                expect(page.get_by_text("both orders of the factors still get full marks")).to_be_visible()
                end_the_run()
            run.check("AI road: Build it beside another page goes to the question being written; a review is short, its reasons folded",
                      built_from_another_page)

            def the_planner_asks():
                # A fresh tab: on Questions the chat is the narrow rail, and opens on no list of past
                # conversations (Michele, 2026-10-31: they took a third of the first page).
                p2 = context.new_page()
                try:
                    p2.goto(base + "/banks/Stand-in%20bank/questions")
                    expect(p2.locator(".chat-rail")).to_be_visible(timeout=15_000)
                    expect(p2.locator(".chat-past")).to_have_count(0)
                    p2.goto(base + "/banks/Stand-in%20bank/new")
                    p2.get_by_label("What question do you want?").fill("Expand a square")
                    plan_first(p2)
                    expect(p2.get_by_text("The Planner asked you something. Answer in the chat beside this page.")).to_be_visible(timeout=30_000)
                    # Regression (2026-10-31): coming from the rail, the dock and this column both asked for the
                    # chat at once, and it ended parked off screen; the column must hold it.
                    expect(p2.locator("main .chat-host .assistant")).to_be_visible()
                    expect(p2.locator(".kept-parking #composer")).to_have_count(0)
                    expect(p2.locator("main .chat-past")).to_have_count(0)
                    expect(p2.locator("main #composer")).to_be_focused()
                    expect(p2.locator("main .btn--primary")).to_have_count(0)   # nothing filled while the Planner asks
                    expect(p2.locator("main .plan-in-message summary").first).to_contain_text("The plan, in")
                    if shots:
                        p2.screenshot(path=str(shots / "ai-planner-asks.png"), full_page=True)
                    # Still waiting for you, it follows you onto another question's page, its head saying what it
                    # is about (polish A3); on an empty bank, Tell the chat doesn't put the cursor in its reply box (V12).
                    p2.goto(base + "/banks/Stand-in%20bank/questions/algebra/sum_of_two_integers/sum_of_two_integers.xml")
                    # There the chat is the rail (2026-10-31), saying the Planner waits for you; opened, its head says what it is about.
                    expect(p2.locator(".chat-rail.is-waiting")).to_be_visible(timeout=15_000)
                    p2.locator(".chat-rail").click()
                    head = p2.locator(".chat-dock .assistant__head")
                    expect(head).to_contain_text(re.compile(r"About: .+, Stand-in bank"), timeout=15_000)
                    expect(p2.locator(".chat-dock .plan-in-message").first).to_be_visible()
                    p2.goto(base + "/banks/Stand-in%20empty%20bank/questions")
                    p2.get_by_role("region", name="Your first question").get_by_role("button", name="Tell the chat what you need").click()
                    p2.wait_for_timeout(300)
                    expect(p2.locator("#composer")).not_to_be_focused()
                    # ... and the card says why, with the way to that conversation (A's note 1).
                    refused = p2.get_by_role("region", name="Your first question").get_by_role("status").filter(
                        has_text="Your question in Stand-in bank is waiting for you.")
                    expect(refused).to_be_visible()
                    expect(refused.get_by_role("link", name="Open it")).to_have_attribute("href", re.compile(r"/banks/Stand-in%20bank/ai/"))
                    expect(head).to_contain_text("About: ")
                    p2.locator(".run-pill").get_by_role("button", name=re.compile(r"^(Finish later|End chat)$")).click()
                    p2.get_by_role("dialog").get_by_role("button", name="End it").click()
                    expect(p2.locator(".run-pill")).to_have_count(0, timeout=15_000)
                finally:
                    p2.close()
            run.check("the Planner asks: the page says where to answer, and the cursor is in the chat", the_planner_asks)

            # --- Similar questions found in the banks, as cards (Michele, 2026-11-26). The Planner's side
            # (the similar_shown record, the [[start_from:<id>]] it reads) is the pipeline's; the stand-in's
            # scripted sitting never finds any, so this sitting is faked in the browser: its state, its
            # events and its commands are routed here. It proves what the page draws and what it sends,
            # not the Planner. ---
            def similar_questions_as_cards():
                import json
                sys.path.insert(0, str(REPO))
                from webapp.server.standin import _NATIVE_QUESTIONS
                xml = _NATIVE_QUESTIONS[0][2]  # Expand a square: what the stand-in STACK can render
                sid = "similar0000"
                found_id = "open bank/Topics/Algebra/expand a square.xml"   # opaque: spaces and slashes
                plan = ("GOAL: The student expands (x+a)^2.\nSTRUCTURE: One algebraic input.\n"
                        "RANDOMIZATION: a from 1 to 6.\nADDITIONAL LANGUAGES: (none)")
                candidates = [
                    {"id": found_id, "title": "Expand a square", "where": "the open bank (Topics/Algebra/expand a square.xml, CC BY-SA 4.0)",
                     "why": "It asks students to expand a square.", "differs": "nothing", "plan": plan, "xml": xml},
                    {"id": "Test bank/algebra/roots", "title": "Roots of a quadratic", "where": "your bank, Test bank/algebra/roots",
                     "why": "", "differs": "It solves instead of expanding.", "plan": "GOAL: Solve.\nSTRUCTURE: One input.\nFEEDBACK: A hint.", "xml": ""},
                ]
                at = "2026-11-26T10:00:00"
                events = [
                    {"seq": 1, "kind": "message", "agent": "user", "event": "message", "show": "bubble", "text": "Students expand a square.", "timestamp": at},
                    {"seq": 2, "kind": "message", "agent": "planner", "event": "message", "show": "bubble",
                     "text": "I found two questions close to this one. Look at them on the page.", "timestamp": at},
                    {"seq": 3, "kind": "status", "agent": "planner", "event": "similar_shown", "show": "status", "text": "",
                     "timestamp": at, "details": {"candidates": candidates}},
                    {"seq": 4, "kind": "waiting", "waiting": True, "prompt_kind": "chat"},
                ]
                state = {"id": sid, "state": "waiting_for_user", "prompt_kind": "chat", "created_at": at, "talking_to": "planner",
                         "build_running": False, "activity": "", "working_since": None, "crash": "", "last_seq": 4,
                         "first_reply_pending": False, "server_time": at,
                         "conversation": {"phase": "planning", "round": 0, "question": {"bank_name": "Stand-in bank", "relative_path": "", "branch_name": None},
                                          "review": None, "outcome": None, "added": False, "ready_to_build": False, "batch": None}}
                sent = []

                def stream(route):
                    # Ends at once: the browser opens it again half a second later, and so sees what was added since.
                    body = "retry: 500\n\n" + "".join(f"event: {e['kind']}\nid: {e['seq']}\ndata: {json.dumps(e)}\n\n" for e in events)
                    route.fulfill(status=200, headers={"Content-Type": "text/event-stream", "Cache-Control": "no-cache"}, body=body)

                def commands(route):
                    body = route.request.post_data_json
                    sent.append(body.get("text"))
                    if len(sent) < 3:   # the first two are refused, so the third can still be chosen
                        route.fulfill(status=409, json={"detail": "Not sent: the assistant isn't waiting for an answer any more."})
                        return
                    events.extend([{"seq": 5, "kind": "message", "agent": "user", "event": "message", "show": "bubble", "text": body["text"], "timestamp": at},
                                   {"seq": 6, "kind": "waiting", "waiting": False, "prompt_kind": None}])
                    state.update(state="working", prompt_kind=None, last_seq=6)
                    route.fulfill(json={"accepted": True, "state": state})

                page.route(f"**/api/sittings/{sid}", lambda r: r.fulfill(json=state))
                page.route(f"**/api/sittings/{sid}/events*", stream)
                page.route(f"**/api/sittings/{sid}/commands", commands)
                try:
                    page.goto(base + f"/banks/Stand-in%20bank/ai/{sid}")
                    main = page.locator("main#main .qmain")
                    expect(main.get_by_text("The Planner found similar questions. Look at them, then choose.")).to_be_visible(timeout=15_000)
                    cards = main.locator(".similar-card")
                    expect(cards).to_have_count(2)
                    first, second = cards.nth(0), cards.nth(1)
                    expect(first).to_contain_text("From the open bank (Topics/Algebra/expand a square.xml, CC BY-SA 4.0)")
                    expect(first).to_contain_text("How it differs: nothing: it is what you asked for.")
                    expect(second).to_contain_text("Its question isn't on this computer")
                    expect(second.get_by_role("button", name="See the question")).to_have_count(0)
                    # One filled button on the page: the first card's Start from this.
                    expect(page.locator("main .btn--primary:visible")).to_have_text(["Start from this"])
                    # Its plan in plain words, folded; "(none)" parts left out.
                    first.locator(".similar-card__plan summary").click()
                    expect(first.locator(".similar-card__plan")).to_contain_text("What it's for")
                    expect(first.locator(".similar-card__plan")).not_to_contain_text("Other languages")
                    expect(first.locator(".similar-card__plan summary")).to_contain_text("3 parts")
                    # Its question in the page's own preview, in the draft's place, then put away.
                    first.get_by_role("button", name="See the question").click()
                    expect(frame(page).locator(".frame-content[data-shown] > .que")).to_contain_text("Expand", timeout=30_000)
                    expect(main.get_by_text("A similar question: “Expand a square”, not your draft")).to_be_visible()
                    run.shot("ai-similar-cards")
                    first.get_by_role("button", name="Hide it").click()
                    expect(main.get_by_text("The question's text and values appear here a few seconds after it starts being written")).to_be_visible()
                    # The chat says it in one line.
                    chat = page.locator("main .assistant")
                    expect(chat.get_by_text("The Planner found 2 similar questions in the banks")).to_be_visible()
                    # One decision at a time: the chat's own Build it waits until the person chose.
                    expect(chat.get_by_role("button", name="Build it", exact=True)).to_have_count(0)
                    # The three messages, exactly (the first two refused, their refusal said beside them).
                    second.get_by_role("button", name="Build it as it is").click()
                    expect(main.locator(".similar [role=alert]")).to_contain_text("isn't waiting for an answer")
                    main.get_by_role("button", name="None of these").click()
                    for _ in range(50):   # its refusal reads the same: wait for the message itself
                        if len(sent) >= 2:
                            break
                        page.wait_for_timeout(100)
                    expect(first.get_by_role("button", name="Start from this")).to_be_enabled()
                    first.get_by_role("button", name="Start from this").click()
                    expect(main.locator(".similar-fold > summary")).to_have_text("Similar questions: you started from “Expand a square”", timeout=15_000)
                    assert sent == ["[[build_as_is:Test bank/algebra/roots]]", "[[none_of_these]]", f"[[start_from:{found_id}]]"], sent
                    # The chat shows the choice as a sentence, never the [[...]] the Planner reads.
                    expect(chat.locator(".msg--you").last).to_have_text(re.compile("You chose to start from “Expand a square”."))
                    expect(chat.get_by_text("[[start_from", exact=False)).to_have_count(0)
                    # Folded: one line; opened, the same cards to read, with no choice left on them.
                    main.locator(".similar-fold > summary").click()
                    expect(main.locator(".similar-fold .similar-card")).to_have_count(2)
                    expect(main.locator(".similar-fold").get_by_role("button", name="Start from this")).to_have_count(0)
                    run.shot("ai-similar-folded")
                finally:
                    # Off the faked sitting first: its stream and state would be asked again of the real server (404).
                    page.goto(base + "/banks/Stand-in%20bank/questions")
                    page.unroute(f"**/api/sittings/{sid}")
                    page.unroute(f"**/api/sittings/{sid}/events*")
                    page.unroute(f"**/api/sittings/{sid}/commands")
                    run.errors[:] = [e for e in run.errors if "status of 409" not in e]   # the refusals are the point
            run.check("similar questions: cards, their plan and question, the three choices sent exactly, then folded", similar_questions_as_cards)

            def change_with_the_ai():
                # A question with no draft open (the check above added its draft); this one leaves a draft on it.
                page.goto(base + "/banks/Stand-in%20bank/new?change=calculus/parabola_crossing/parabola_crossing.xml")
                page.get_by_label("What should change?").fill("Ask for both crossing points.")
                plan_first(page)
                expect(page.get_by_role("heading", level=1)).to_contain_text("Changing: ", timeout=15_000)
                expect(page.locator(".qtitle-row")).to_contain_text("Changing a question in your bank")
                expect(page.locator(".preview-frame__bar .badge")).to_have_text("In your bank: the draft starts from it", timeout=15_000)
                run.shot("ai-change")
                end_the_run()
                expect(page.locator(".run-pill")).to_have_count(0, timeout=15_000)
            run.check("Change with the AI: the title says Changing, the bank's version shows first", change_with_the_ai)

            def ai_stop():
                # The last chat's history comes slowly: started before it was read, this question was filed under the
                # last one's name (2026-12-30); the check after this one looks for its own.
                slowly = re.compile(r"/history$")
                page.route(slowly, lambda route: None)   # held until unroute, which lets it go
                page.goto(base + "/banks/Stand-in%20bank/new")
                page.get_by_label("What question do you want?").fill("Expand a square")
                plan_first(page)
                expect(page).to_have_url(re.compile(r"/ai/[0-9a-f]+$"), timeout=15_000)
                page.unroute(slowly)
                expect(page.get_by_role("button", name="Build it")).to_be_visible(timeout=30_000)
                conversation = page.url
                page.goto(base + "/banks/Stand-in%20bank/questions")
                # The pill goes back to the page the Planner works on, and the chat (Michele, 2026-10-28).
                page.locator(".run-pill__text").click()
                expect(page).to_have_url(conversation)
                page.goto(base + "/banks/Stand-in%20bank/questions")  # it ends from any page
                # While the Planner waits for you, the pill's quiet Finish later asks once, in the Planner's words.
                page.locator(".run-pill").get_by_role("button", name="Finish later").click()
                ask = page.get_by_role("dialog", name="End this conversation?")
                expect(ask).to_contain_text("The draft stays in In progress")
                ask.get_by_role("button", name="End it").click()
                expect(page.locator(".run-pill")).to_have_count(0, timeout=15_000)
                page.go_back()
                # .last: a conversation can hold more than one sitting stopped by you (since polish A3 a new
                # question's page starts a fresh chat when the last one ended, so here it is usually one).
                expect(page.get_by_text(re.compile("Stopped by you")).last).to_be_visible(timeout=15_000)
                expect(page.locator("main .next-bar")).to_contain_text("Stopped. The conversation ended")
                # A stop isn't drawn as a success (the walk round, 2026-10-30): no "Done.", no green tick.
                expect(page.locator("main .next-bar")).not_to_contain_text("Done.")
                expect(page.locator("main .next-bar.next-bar--neutral")).to_have_count(1)
                expect(page.locator("main .next-bar").get_by_role("button", name="Carry on with the AI")).to_be_visible()
                # The message box stays: the next message starts the Concierge in the same conversation (issue #6).
                expect(page.get_by_label("Message to the Guide")).to_be_visible()
            run.check("AI road: the run pill opens the question's page; Finish later from the top bar asks, on another page", ai_stop)

            def ended_conversation_stays_behind():
                # Polish A3 (2026-10-30): the walk's blank form had, beside it, a Planner's conversation about another
                # question, "Stopped by you", under a Concierge head. The check above stopped this tab's conversation:
                # a new question's page starts the chat fresh, the ended one stays in Past conversations, and its own
                # page still shows it.
                stopped_at = page.url
                page.locator(".topbar").get_by_role("link", name="New question").click()
                expect(page.get_by_label("What question do you want?")).to_be_visible(timeout=15_000)
                if page.locator(".chat-rail").count():
                    page.locator(".chat-rail").click()     # folded, unless a check before this one opened it
                dock = page.locator(".chat-dock")
                expect(dock.get_by_text("Ask me to write a question, change one, make a quiz, or find something in your bank.")).to_be_visible(timeout=15_000)
                expect(dock).not_to_contain_text("Stopped by you")
                expect(dock.locator(".assistant__name b")).to_have_text("Guide")
                dock.get_by_role("button", name="Conversations").click()
                page.get_by_role("menuitem", name="Past conversations").click()
                expect(dock.get_by_role("region", name="Past conversations").get_by_role("button", name=re.compile("Expand a square")).first).to_be_visible(timeout=15_000)
                run.shot("ended-left-behind")
                page.goto(stopped_at)
                expect(page.get_by_text(re.compile("Stopped by you")).last).to_be_visible(timeout=15_000)
            run.check("an ended conversation stays behind: a new question's chat starts fresh, the old one is in the list", ended_conversation_stays_behind)

            def two_questions_at_once():
                # Issue #38 (the blind team: the authors couldn't start a second question while the first was
                # with the AI): the second gets a chat of its own, and the first goes on in the top bar's list.
                page.goto(base + "/banks/Stand-in%20bank/new")
                page.get_by_label("What question do you want?").fill("Expand a cube")
                plan_first(page)
                expect(page.get_by_role("button", name="Build it")).to_be_visible(timeout=30_000)
                # The chat's handle works on this page too (2026-11-29: its grid held the column at a
                # fixed width, so a drag here changed nothing).
                col = page.locator("main .chat-host-col")
                before = col.bounding_box()["width"]
                grip = col.get_by_role("separator", name="Chat width").bounding_box()
                page.mouse.move(grip["x"] + 5, grip["y"] + 200)
                page.mouse.down()
                page.mouse.move(grip["x"] - 150, grip["y"] + 200, steps=5)
                page.mouse.up()
                assert col.bounding_box()["width"] > before + 100, (before, col.bounding_box()["width"])
                col.get_by_role("separator", name="Chat width").focus()
                page.keyboard.press("Home")  # back to the usual width, for the checks after this one
                first = page.url
                page.goto(base + "/banks/Stand-in%20bank/new")
                expect(page.get_by_text("Your other question goes on in its own chat")).to_be_visible(timeout=15_000)
                page.get_by_label("What question do you want?").fill("Factorise a difference of two squares")
                plan_first(page)
                expect(page).not_to_have_url(first)
                expect(page).to_have_url(re.compile(r"/ai/[0-9a-f]+$"))
                second = page.url
                more = page.locator(".also-at-work")
                # Readable on the dark bar: it was the page's dark green on it (2026-12-30).
                assert more.evaluate("e => getComputedStyle(e).color") == "rgb(255, 255, 255)"
                expect(more).to_have_text(re.compile(r"1 more at work"), timeout=15_000)
                # The pill was squeezed to nothing, its button over "1 more at work" (T18, 2026-12-30).
                pill, button = page.locator(".run-pill").bounding_box(), page.locator(".run-pill .btn").bounding_box()
                assert button["x"] + button["width"] <= pill["x"] + pill["width"] + 1 <= more.bounding_box()["x"] + 1, (pill, button, more.bounding_box())
                run.shot("two-at-once")
                for leaving in (first, second):
                    more.click()
                    page.get_by_role("menuitem", name=re.compile(r"^Open")).click()
                    expect(page).to_have_url(leaving)
                    # Its page brings its conversation into the chat: the run pill is now its own.
                    page.locator(".run-pill").get_by_role("button", name="Finish later").click(timeout=15_000)
                    page.get_by_role("dialog", name="End this conversation?").get_by_role("button", name="End it").click()
                    if leaving == first:
                        expect(more).to_have_text(re.compile(r"1 more at work"), timeout=15_000)
                expect(page.locator(".run-pill")).to_have_count(0, timeout=15_000)
                expect(more).to_have_count(0, timeout=15_000)
            run.check("two questions with the AI at once: the second in a chat of its own, the first in the top bar", two_questions_at_once)

            # --- A photo of a paper exercise on New question (plan decision 41): read into
            # text when attached, the text checked and corrected, only the text sent. ---
            def photo_road():
                page.goto(base + "/banks/Stand-in%20bank/new")
                page.locator('main#main input[type="file"][accept^="image/*"]').set_input_files(   # the chat beside it has one too
                    {"name": "esercizio.png", "mimeType": "image/png", "buffer": tiny_png()})
                chip = page.locator(".chip--file", has_text="esercizio.png")
                expect(chip).to_be_visible()
                expect(chip).to_contain_text("Read", timeout=15_000)
                page.locator(".attachments__text > summary").click()
                text = page.get_by_label("The text read from esercizio.png")
                expect(text).to_have_value(re.compile("Esercizio 1"))
                text.fill("Esercizio 1. Calcola l'integrale di x^2 tra 0 e 1.")
                run.shot("photo-attached")
                plan_first(page)
                expect(page).to_have_url(re.compile(r"/ai/[0-9a-f]+$"))
                you = page.locator(".msg--you").last
                expect(you).to_contain_text("esercizio.png: the text read from it")   # folded, not as the line the AI is sent
                you.locator("summary").click()
                expect(you).to_contain_text("Calcola l'integrale di x^2")
                expect(page.get_by_role("button", name="Build it")).to_be_visible(timeout=30_000)
                expect(page.get_by_role("button", name=re.compile("Attach a photo"))).to_be_visible()
                expect(page.locator(".thinking-live__label")).to_have_count(0)   # it waits for you: nobody is thinking
                end_the_run()
                expect(page.locator(".run-pill")).to_have_count(0, timeout=15_000)
            run.check("photo road: an image on New question is read, corrected and sent as text", photo_road)

            def lightning_road():
                """2026-12-28: the fast way is one click on New question: the Guide gets the description and writes at once."""
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                page.get_by_label("What question do you want?").fill("Expand a square, small numbers")
                page.get_by_role("radio", name="Quick").click()
                expect(page.get_by_text("Show me the plan first")).to_have_count(0)   # Quick has none
                run.shot("new-lightning")
                page.get_by_role("button", name="Make the question").click()
                expect(page).to_have_url(re.compile(r"/new/write\?writing=1"), timeout=15_000)   # the editor, filling in (work/LiveBoard.tsx)
                page.locator(".run-pill__text, .chat-rail").first.click()
                expect(page.locator(".chat-dock .msg--you").last).to_contain_text(re.compile(r"Write this question now.*Expand a square, small numbers"), timeout=15_000)
            run.check("New question: Quick sends the description to the Guide, to be written at once", lightning_road)

            def usable_before_the_second_look():
                """2026-12-30: a question is in the editor as soon as STACK takes it; its author's second look comes in by itself, or leaves what the person typed."""
                def write(name):
                    page.goto(base + "/banks/Stand-in%20bank/questions")
                    expect(page.locator(".chat-rail, .chat-dock").first).to_be_visible(timeout=15_000)   # drawn first
                    if page.locator(".chat-rail").is_visible():
                        page.locator(".chat-rail").click()
                    page.locator(".chat-dock textarea").fill(f"write: {name}")
                    page.keyboard.press("Enter")
                    # How far it is, moving on from step to step (work/HowFar.tsx; Michele, 2026-12-31).
                    line = page.get_by_role("progressbar", name="How far it is")
                    expect(page.get_by_text(re.compile(r"^Step 1 of 2"))).to_contain_text("You can leave this page", timeout=15_000)
                    at_first = int(line.get_attribute("aria-valuenow"))
                    expect(page.get_by_text(re.compile(r"^Step 2 of 2"))).to_be_visible(timeout=15_000)
                    assert int(line.get_attribute("aria-valuenow")) > at_first, "the line didn't move on"
                    run.shot("quick-how-far")
                    expect(page).to_have_url(re.compile(r"/edit/"), timeout=30_000)
                    expect(page.get_by_text("A second look is going on")).to_be_visible(timeout=15_000)
                    return page.locator(".editor__form textarea").filter(has_text=re.compile("After the")).first
                text = write("Second look one")
                expect(text).to_have_value(re.compile("After the first go"), timeout=15_000)
                run.shot("second-look")
                expect(page.locator(".editor__form textarea").filter(has_text=re.compile("After the second look")).first).to_be_visible(timeout=30_000)
                expect(page.get_by_text("A second look is going on")).to_have_count(0)
                text = write("Second look two")
                text.fill("<p>Mine:</p>" + text.input_value().replace("After the first go", "after the first go"))
                expect(page.get_by_text("A second look is going on")).to_have_count(0, timeout=30_000)
                expect(page.locator(".editor__form textarea").filter(has_text="Mine:").first).to_be_visible()
                # Saved, it stays: the page read the second look again over it (T25, 2026-12-31).
                page.get_by_role("button", name="Save draft").click()
                expect(page.get_by_text(re.compile("^Saved as a draft")).first).to_be_visible(timeout=30_000)
                page.wait_for_timeout(4_000)
                expect(page.locator(".editor__form textarea").filter(has_text="Mine:").first).to_be_visible()
            run.check("a question is in the editor before its second look, which never writes over what is typed", usable_before_the_second_look)

            def a_broken_page_leaves_the_app_standing():
                """2026-12-29: one wrong label took the whole window down, chat included."""
                page.route("**/api/banks/*/quizzes", lambda route: route.fulfill(json={"quizzes": [None], "problems": []}))
                page.goto(base + "/banks/Stand-in%20bank/quizzes")
                expect(page.get_by_text("This page stopped working.")).to_be_visible(timeout=15_000)
                expect(page.get_by_role("link", name=re.compile("Report it"))).to_have_attribute("href", re.compile(r"^https://github\.com/.*/issues/new"))
                expect(page.get_by_role("link", name=re.compile("New question"))).to_be_visible()
                run.shot("broken-page")
                page.unroute("**/api/banks/*/quizzes")
                run.errors.clear()   # made on purpose
            run.check("a page that breaks leaves the rest standing, and can be reported", a_broken_page_leaves_the_app_standing)

            def analyze_a_category():
                """2026-12-29: Analyze on the Overview checks a category and fills in its own page."""
                page.goto(base + "/banks/Stand-in%20bank")
                page.get_by_role("button", name="Analyze", exact=True).click()
                asks = page.get_by_role("dialog", name="Analyze your questions")
                asks.get_by_label("Which questions?").select_option(index=1)
                run.shot("analyze-dialog")
                asks.get_by_role("checkbox", name=re.compile("Have the AI try")).uncheck()
                asks.get_by_role("button", name="Analyze", exact=True).click()
                expect(page).to_have_url(re.compile(r"/analysis/"), timeout=15_000)
                expect(page.get_by_role("button", name="Stop", exact=True)).to_have_count(0, timeout=60_000)
                expect(page.locator(".an-legend")).to_be_visible()
                expect(page.get_by_role("heading", name=re.compile("need.* fixing|for you to judge|[Nn]othing to fix"))).to_be_visible()
                expect(page.get_by_role("button", name="Have the AI try them")).to_be_visible()
                run.shot("analysis")
                run.axe("analysis")
                # The AI's part: the set as teaching opens what it says, with advice to tick (2026-12-29).
                page.get_by_role("button", name="Have the AI try them").click()
                teaching = page.get_by_role("region", name="As teaching")
                expect(teaching.get_by_text("Carry out a known method")).to_be_visible(timeout=90_000)
                tick = teaching.get_by_role("checkbox", name=re.compile("Show a wrong solution"))
                tick.click()   # not check(): the tick shows once the server has it
                expect(tick).to_be_checked(timeout=15_000)
                expect(page.get_by_role("button", name="Put it right with the AI")).to_be_visible(timeout=15_000)
                teaching.get_by_text(re.compile("^Usual mistakes")).click()
                expect(teaching.get_by_text("not answered")).to_be_visible()
                run.shot("analysis-teaching")
                run.axe("analysis-teaching")
                page.goto(base + "/banks/Stand-in%20bank")
                page.get_by_role("button", name="Analyze", exact=True).click()
                expect(page.get_by_text("Earlier:")).to_be_visible(timeout=15_000)
                page.keyboard.press("Escape")
            run.check("Analyze: a category is checked on its own page, and is found again on the Overview", analyze_a_category)

            def improve_a_question():
                """2026-12-29: Improve on a question: what is found comes ticked, is put right in a draft, and the question gets its plan."""
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/expand_a_square/expand_a_square.xml")
                page.get_by_role("button", name="Improve", exact=True).click()
                expect(page).to_have_url(re.compile(r"/analysis/"), timeout=20_000)
                expect(page.get_by_role("heading", level=1, name=re.compile("^Improve “"))).to_be_visible()
                go = page.get_by_role("button", name="Improve it")
                expect(go).to_be_enabled(timeout=90_000)
                expect(page.get_by_role("checkbox", name=re.compile("^Put right")).first).to_be_checked()
                run.shot("improve")
                run.axe("improve")
                go.click()
                expect(page.get_by_role("button", name="Add to bank", exact=True)).to_be_enabled(timeout=90_000)
                expect(page.get_by_role("button", name="Look again")).to_be_visible()
                shown = frame(page).locator(".frame-content[data-shown] > .que")
                expect(shown).to_contain_text("Write it without brackets", timeout=15_000)
                page.get_by_role("button", name="Before", exact=True).click()
                expect(shown).not_to_contain_text("Write it without brackets", timeout=15_000)
                page.get_by_role("button", name="After", exact=True).click()
                expect(shown).to_contain_text("Write it without brackets", timeout=15_000)
                run.shot("improved")
                run.axe("improved")
            run.check("Improve: a question's faults come ticked, and are put right in a draft", improve_a_question)

            def from_a_document():
                """2026-12-29: a sheet's exercises listed, one corrected, one left out, the rest made in one draft."""
                page.goto(base + "/banks/Stand-in%20bank/new?way=document")
                page.locator(".doc-drop input[type=file]").set_input_files({"name": "Sheet 3.txt", "mimeType": "text/plain",
                    "buffer": b"Sheet 3\n1. Expand \\((x+2)^2\\).\n2. Factorise \\(x^2-9\\).\n3. Prove that 2 is prime.\n4. Solve \\(2x=6\\).\n"})
                page.get_by_role("button", name="Find the questions").click()
                expect(page).to_have_url(re.compile(r"/documents/"), timeout=15_000)
                found = page.get_by_role("region", name="The questions found")
                expect(found.locator(".an-row")).to_have_count(3, timeout=20_000)
                expect(page.get_by_text("A computer can't mark these (1)")).to_be_visible()
                run.shot("document")
                run.axe("document")
                found.get_by_role("button", name=re.compile("^Change Expand")).click()
                page.get_by_label("Name", exact=True).fill("Square of a sum")
                page.wait_for_timeout(700)   # long enough for the form's controls to be heard (every_control_is_explained): they were, one run in several
                page.get_by_role("button", name="Keep the change").click()
                expect(found.get_by_text("Square of a sum")).to_be_visible()
                found.get_by_role("checkbox", name=re.compile("Make it: Solve")).uncheck()
                page.get_by_role("button", name="Make the 2 questions").click()
                expect(page.get_by_text("2 of 2 made")).to_be_visible(timeout=60_000)
                page.get_by_role("link", name="Look at them, and add them").click()
                expect(page).to_have_url(re.compile(r"square_sum.*v=draft|Sheet"), timeout=15_000)
                page.goto(base + "/banks/Stand-in%20bank/new?way=document")
                expect(page.get_by_text("Read before:")).to_be_visible(timeout=15_000)
            run.check("From a document: its exercises are listed, and the ticked ones made in one draft", from_a_document)

            def a_set_on_one_page():
                """2026-12-29: several questions on one page: written at once, tried in place, changed from one box, undone, ordered, added together."""
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                page.get_by_role("radio", name=re.compile("^Several together")).click()
                page.get_by_role("radio", name="Quick").click()
                go = page.get_by_role("button", name="Make the questions")
                expect(go).to_be_disabled()
                page.get_by_label("Which questions do you want?").fill("Three questions on squares.")
                run.shot("new-several")
                go.click()
                expect(page).to_have_url(re.compile(r"/sets/squares|/sets/three"), timeout=30_000)
                rows = page.get_by_role("list", name="The questions").locator("button.set-item")
                one, talk = page.get_by_role("region", name="The question"), page.get_by_role("complementary", name="Say what should change")
                expect(rows).to_have_count(3, timeout=30_000)
                expect(page.get_by_role("button", name="Add all 3 to bank")).to_be_enabled(timeout=60_000)
                expect(page.get_by_role("heading", level=1)).to_have_text("Squares")
                expect(page.locator(".chat-dock textarea")).to_have_count(0)   # one box on the page: the Guide's chat is folded (2026-12-30)
                rows.nth(0).click()
                expect(one.get_by_role("heading", level=2)).to_have_text("Expand a square")
                expect(page.frame_locator(".set-one iframe").locator("input").first).to_be_visible(timeout=30_000)   # large, to be tried
                run.axe("set")
                run.shot("set")
                box = page.locator("#set-say")
                rows.nth(1).click()
                expect(talk.get_by_role("radio", name="Question 2")).to_be_checked()
                box.fill("smaller numbers")
                page.keyboard.press("Enter")
                expect(one.get_by_text("2 versions, this is the last")).to_be_visible(timeout=30_000)
                expect(page.get_by_role("log", name="What you asked")).to_contain_text("Changed.")
                expect(page.get_by_role("log", name="What you asked")).to_contain_text("Question 2: done")
                rows.nth(0).click()
                expect(one.get_by_text("2 versions")).to_have_count(0)
                page.get_by_role("log", name="What you asked").get_by_role("button", name="2").click()   # to the one it is about
                one.get_by_text("2 versions").click()
                run.shot("set-versions")
                one.get_by_role("button", name="Go back to version 1").click()
                expect(one.get_by_text("this is number 1")).to_be_visible(timeout=30_000)
                one.get_by_role("button", name="Go back to version 2").click()
                expect(one.get_by_text("this is the last")).to_be_visible(timeout=30_000)
                one.get_by_role("button", name="Undo the last change").click()   # the same, without looking for the versions
                expect(one.get_by_text("this is number 1")).to_be_visible(timeout=30_000)
                rows.nth(2).click()
                one.get_by_role("button", name=re.compile("^More for")).click()
                page.get_by_role("menuitem", name="Move up").click()
                expect(rows.nth(1)).to_contain_text("Solve an equation")
                rows.nth(2).click()
                one.get_by_role("button", name=re.compile("^More for")).click()
                page.get_by_role("menuitem", name="Leave it out").click()
                expect(page.get_by_role("button", name="Add all 2 to bank")).to_be_visible(timeout=60_000)
                page.get_by_text("Left out (1)").click()
                page.get_by_role("button", name="Put it back").click()
                expect(page.get_by_role("button", name="Add all 3 to bank")).to_be_visible(timeout=60_000)
                address = page.url
                page.goto(base + "/banks/Stand-in%20bank/drafts")
                expect(page.get_by_role("link", name="Squares", exact=True)).to_be_visible(timeout=30_000)
                page.goto(address)
                expect(page.get_by_role("button", name="Add all 3 to bank")).to_be_enabled(timeout=60_000)
                rows.nth(0).click()
                page.get_by_role("button", name="Add only this one to bank").click()   # one goes in, the others wait (2026-12-30)
                if not page.evaluate("Object.keys(localStorage).some(k => k.startsWith('stack-authoring.private-in.'))"):
                    page.get_by_role("alertdialog").get_by_role("button", name="Add only this one to bank").click()
                expect(page.get_by_role("button", name="Add the other 2 to bank")).to_be_visible(timeout=60_000)
                expect(rows.nth(0)).to_contain_text("In your bank")
                run.shot("set-one-added")
                page.get_by_role("button", name="Add the other 2 to bank").click(timeout=30_000)
                # Who can find them is asked once a bank (2026-12-29): an earlier check may have answered it.
                if not page.evaluate("Object.keys(localStorage).some(k => k.startsWith('stack-authoring.private-in.'))"):
                    page.get_by_role("alertdialog").get_by_role("button", name="Add the other 2 to bank").click()
                expect(page.get_by_role("link", name="Make a quiz of them")).to_be_visible(timeout=60_000)
                expect(page.get_by_role("button", name="Download all for Moodle")).to_be_visible()
                run.shot("set-added")
            run.check("a set of questions: one page from the wish to the bank", a_set_on_one_page)

            def a_set_asked_in_the_chat():
                """The Guide opens the same page (agents/several_now.py); its draft is gone through on the question's page too."""
                page.goto(base + "/banks/Stand-in%20bank/questions")
                expect(page.locator(".chat-rail, .chat-dock").first).to_be_visible(timeout=15_000)   # drawn first
                if page.locator(".chat-rail").is_visible():
                    page.locator(".chat-rail").click()
                page.locator(".chat-dock textarea").fill("set: Circle radius, Circle centre, Circle area")
                page.keyboard.press("Enter")
                expect(page).to_have_url(re.compile(r"/sets/asked-in-the-chat"), timeout=60_000)
                expect(page.get_by_role("button", name="Add all 3 to bank")).to_be_enabled(timeout=60_000)
                page.goto(base + "/banks/Stand-in%20bank/questions/algebra/circle_radius.xml?v=draft")
                row = page.get_by_role("navigation", name="Written together")
                expect(row.get_by_role("link")).to_have_count(2, timeout=30_000)
                page.get_by_role("button", name="More for this question").click()
                page.get_by_role("menuitem", name="Discard…").click()
                page.get_by_role("alertdialog").get_by_role("button", name="Leave it out").click()
                expect(page.get_by_role("button", name="Add all 2 to bank")).to_be_visible(timeout=60_000)
            run.check("a set asked for in the chat opens its page, and is one draft", a_set_asked_in_the_chat)

            # --- Materials: add (private, then shared with the bank as a commit), read the text,
            # search, make a question from one, remove (agents/materials.py). ---
            def materials_road():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                page.locator("main").get_by_role("link", name="Your materials").click()   # from the Questions head
                expect(page.get_by_role("heading", name="Materials")).to_be_visible()
                picker = page.locator('input[type="file"][accept^=".pdf"]')
                picker.set_input_files({"name": "appunti.md", "mimeType": "text/markdown",
                                        "buffer": "Esercizio 3. Applica Gram-Schmidt ai vettori dati.".encode()})
                expect(page.get_by_role("region", name="Only you").get_by_text("appunti.md")).to_be_visible(timeout=15_000)
                # A Next bar: the step the file is for, with the file already picked.
                expect(page.locator("main#main .next-bar")).to_contain_text("“appunti.md” is in your materials.")
                expect(page.locator("main#main .next-bar").get_by_role("link", name="Make questions from it")).to_have_attribute(
                    "href", re.compile(r"/new\?way=document&material=private%2Fappunti\.md$"))
                page.get_by_label(re.compile("Everyone on Stand-in bank")).check()
                picker.set_input_files({"name": "foglio.txt", "mimeType": "text/plain", "buffer": b"Foglio condiviso: matrici inverse."})
                shared = page.get_by_role("region", name="Everyone on this bank")
                expect(shared.get_by_text("foglio.txt")).to_be_visible(timeout=30_000)
                page.get_by_role("button", name="Show text").first.click()
                expect(page.get_by_text("What the assistants read from this file.")).to_be_visible()
                page.get_by_label("Search your materials").fill("gram schmidt")
                page.get_by_role("button", name="Search", exact=True).click()
                expect(page.locator(".search-hit").first).to_contain_text("appunti.md")
                run.shot("materials")
                shared.get_by_role("button", name="Remove foglio.txt").click()
                page.get_by_role("alertdialog").get_by_role("button", name="Remove").click()
                expect(shared).to_have_count(0, timeout=30_000)
                expect(page.locator('a[href*="way=document&material=private%2Fappunti.md"]', has_text="Make questions from this")).to_have_count(1)
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai&material=private%2Fappunti.md")
                expect(page.locator(".chip--file", has_text="appunti.md")).to_be_visible()
                plan_first(page)
                expect(page.locator(".msg--you").last.locator(".chip--file")).to_have_text("appunti.md", timeout=15_000)
                expect(page.get_by_role("button", name=re.compile("Attach from your materials"))).to_be_visible(timeout=30_000)
                end_the_run()
                expect(page.locator(".run-pill")).to_have_count(0, timeout=15_000)
            run.check("materials: add private and shared, show the text, search, make a question from one, remove", materials_road)

            # --- Rules (issue #13): the layers that look the same; My rules saved on this
            # computer, the bank's as a commit to its main; both still there after a reload. ---
            def rules_road():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                # Rules is a Pipeline tab now, in the last bank opened.
                open_assistants()
                area_tabs("Assistants").get_by_role("link", name="Rules").click()
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank/rules$"))
                expect(page.get_by_role("heading", name="Rules", exact=True)).to_be_visible()
                expect(page.get_by_role("tab", name="My rules")).to_have_attribute("aria-selected", "true")
                page.get_by_role("textbox", name="My rules").fill("Write the worked solution in Italian.")
                expect(page.get_by_role("tab", name=re.compile(r"My rules.*not saved"))).to_be_visible()
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.get_by_text("My rules saved.")).to_be_visible(timeout=15_000)
                expect(page.get_by_role("tab", name="My rules", exact=True)).to_be_visible()
                # My rules for this bank only, from the dropdown (2026-10-15).
                page.get_by_label("Where my rules apply").select_option("Stand-in bank")
                page.get_by_role("textbox", name="My rules for Stand-in bank").fill("Dropdowns for true/false here.")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.get_by_text("Your rules for Stand-in bank saved.")).to_be_visible(timeout=15_000)
                # The order of the layers: Up and Down (drag and drop does the same).
                order = page.get_by_role("region", name="Which wins")
                order.get_by_role("button", name="Move This bank's rules down").click()
                expect(page.get_by_text("Order saved.", exact=False)).to_be_visible(timeout=15_000)
                expect(order.locator(".rules-order__row").first).to_contain_text("My rules, in every bank")
                # The bank's rules: a pull request, merged by someone with write access (the stand-in lets you).
                page.get_by_role("tab", name="This bank's rules").click()
                expect(page.get_by_text("A file shared with everyone working on Stand-in bank.")).to_be_visible()
                page.get_by_role("textbox", name="Stand-in bank's rules").fill("Use a dropdown for true/false parts.")
                page.get_by_role("button", name="Propose the change").click()
                expect(page.get_by_text("Proposed: it applies once someone who can change the bank accepts it.")).to_be_visible(timeout=30_000)
                expect(page.get_by_text("Waiting for review")).to_be_visible()
                proposal = page.locator(".rules-proposal")
                expect(proposal.get_by_role("link", name=re.compile(r"^On GitHub"))).to_be_visible()
                expect(proposal).not_to_contain_text("pull request")
                run.shot("rules")
                page.reload()
                expect(page.get_by_role("textbox", name="Stand-in bank's rules")).to_have_value("Use a dropdown for true/false parts.", timeout=15_000)
                page.get_by_role("button", name="Accept the change", exact=True).click()
                expect(page.get_by_text("Accepted: everyone on the bank follows them now.")).to_be_visible(timeout=30_000)
                expect(page.get_by_text("Waiting for review")).to_have_count(0)
                expect(page.get_by_role("textbox", name="Stand-in bank's rules")).to_have_value("Use a dropdown for true/false parts.")
                page.get_by_role("tab", name="My rules").click()
                page.get_by_label("Where my rules apply").select_option("")
                expect(page.get_by_role("textbox", name="My rules")).to_have_value("Write the worked solution in Italian.")
                # No "This issue" tab (it was always empty); its old address opens My rules.
                expect(page.get_by_role("tab")).to_have_count(2)
                page.goto(base + "/banks/Stand-in%20bank/rules?layer=request")
                expect(page.get_by_role("tab", name="My rules")).to_have_attribute("aria-selected", "true")
                # The old Everyone tab's address goes to Pipeline › Instructions.
                page.goto(base + "/banks/Stand-in%20bank/rules?layer=everyone")
                expect(page.get_by_role("heading", name="Instructions", exact=True)).to_be_visible()
            run.check("rules: My rules for every bank and one bank, the order, the bank's change proposed and accepted, no This issue tab", rules_road)

            # --- Agents (issue #13, 2026-10-15): each assistant's instructions part by part; your own
            # copy of a part saved, kept after a reload, then back to the app's; a broken example refused. ---
            def agents_road():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                # Agents left the top bar: it is the Pipeline's Instructions tab.
                open_assistants()
                area_tabs("Assistants").get_by_role("link", name="Instructions").click()
                expect(page).to_have_url(re.compile(r"/agents$"))
                expect(page.get_by_role("heading", name="Instructions", exact=True)).to_be_visible()
                # Rules is a link in the last bank opened (the area tabs have a Rules link too).
                expect(page.locator(".page-head").get_by_role("link", name="Rules", exact=True)).to_have_attribute(
                    "href", "/banks/Stand-in%20bank/rules")
                # Every assistant in one table (2026-10-23): a name opens its parts below.
                table = page.locator(".agents-table")
                row = lambda name: table.locator("tr", has=page.get_by_role("button", name=name, exact=True))
                # The pointer resting on a word explains it in one line (Michele, 2026-10-31): an assistant, its role.
                table.get_by_role("button", name="Planner", exact=True).hover()
                expect(page.get_by_role("tooltip")).to_have_text("Planner: plans a question with you and reviews every draft.")
                table.get_by_role("button", name="Planner", exact=True).click()
                expect(page.get_by_role("tooltip")).to_have_count(0)
                expect(page.get_by_text("Planner · plans a question with you and reviews every draft")).to_be_visible()
                parts = page.get_by_role("navigation", name="Planner's instructions")
                parts.get_by_role("link", name="Talk").click()
                text = page.get_by_role("textbox", name="Talk")
                expect(text).to_have_value(re.compile("Never use the user's name"))
                expect(page.get_by_text("The app's", exact=True)).to_be_visible()
                text.fill("- Short messages.\n- Answer in Italian.")
                expect(row("Planner")).to_contain_text("not saved")
                # Leaving with a part not saved asks first, from the top bar too (the walk round, 2026-10-30).
                places().get_by_role("link", name="Questions").click()
                leave = page.get_by_role("dialog", name="You have unsaved changes")
                expect(leave).to_be_visible()
                leave.get_by_role("button", name="Keep editing").click()
                expect(page).to_have_url(re.compile(r"/agents\?"))
                expect(text).to_have_value("- Short messages.\n- Answer in Italian.")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.get_by_text(re.compile("Talk: your copy is saved"))).to_be_visible(timeout=15_000)
                expect(page.get_by_text("Your copy", exact=True)).to_be_visible()
                expect(row("Planner")).to_contain_text("1 yours")
                run.shot("agents")
                page.reload()
                expect(page.get_by_role("textbox", name="Talk")).to_have_value("- Short messages.\n- Answer in Italian.", timeout=15_000)
                page.get_by_role("button", name="Back to default").click()
                page.get_by_role("alertdialog").get_by_role("button", name="Back to default").click()
                expect(page.get_by_role("textbox", name="Talk")).to_have_value(re.compile("Never use the user's name"), timeout=15_000)
                # STACK's parts sit under their folder's name; the worked example is checked before it is kept.
                table.get_by_role("button", name="AI author", exact=True).click()
                author = page.get_by_role("navigation", name="AI author's instructions")
                expect(author.get_by_text("STACK", exact=True)).to_be_visible()
                author.get_by_role("link", name="Worked example").click()
                page.get_by_role("textbox", name="Worked example").fill("QUESTIONTEXT:\nHello.")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.get_by_role("alert")).to_contain_text("Worked example can't be kept as it is", timeout=15_000)
                # The refusal is the point: the browser logs its 422 as an error. Only that one is expected.
                run.errors[:] = [e for e in run.errors if "status of 422" not in e]
                page.get_by_role("button", name="Discard changes").click()
                expect(page.get_by_role("textbox", name="Worked example")).to_have_value(re.compile("QUESTIONVARIABLES:"))
            run.check("instructions: parts per assistant, its role line, your copy saved and kept, back to default, the example checked", agents_road)

            # --- The pipeline (2026-10-23): from Settings' menu (the top bar until 2026-11-11), every assistant a box with its arrows;
            # a name opens its instructions. (The stand-in isn't the desktop app: no switches here.) ---
            def pipeline_road():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                open_assistants()
                expect(page.get_by_role("heading", name="Assistants", exact=True)).to_be_visible()
                # It opens as a list of cards; the drawing is one press away, and stays chosen (2026-12-31).
                expect(page.get_by_role("button", name="As a list")).to_have_attribute("aria-pressed", "true")
                expect(page.locator(".pipe-view")).to_have_count(0)
                expect(page.locator(".pipe-node")).to_have_count(12)
                page.get_by_role("button", name="As a diagram").click()
                boxes = page.locator(".pipe-node")
                # Ours: the Guide, the Coordinator, the Planner, the Reference picker, the docs finder and reader,
                # the AI author, the two students and the Description keeper (definitions/pipelines/standard/pipeline.json;
                # 7 until the docs desk joined on 2026-11-09, 9 until the keeper did, 5cbb15e). One line per arrow of "Who passes what".
                # 11 since the document reader, 12 since the set assistant (2026-12-29).
                expect(boxes).to_have_count(12)
                arrows = page.locator(".pipe-arrows li").count()
                expect(page.locator(".pipe__line")).to_have_count(arrows)
                expect(page.get_by_text("a draft that passes STACK", exact=True).first).to_be_visible()
                page.locator("summary", has_text="Who passes what").click()   # folded: the canvas shows the same (2026-12-29)
                expect(page.get_by_text("The arrows can't be changed here yet", exact=False)).to_be_visible()
                page.locator("summary", has_text="Who passes what").click()
                page.evaluate("window.scrollTo(0, 0)")
                expect(page.get_by_role("link", name="All instructions")).to_have_count(0)   # the area's tabs do it
                # Outside the desktop app the boxes have no switch, model or effort, and the intro doesn't promise
                # them; each box's Instructions names its assistant; the place is underlined as the others are
                # (the walk round, 2026-10-30).
                expect(page.get_by_text("some a switch")).to_have_count(0)
                expect(page.get_by_text("set by this server's .env file")).to_be_visible()
                expect(page.get_by_role("link", name="Instructions for the Planner")).to_be_visible()
                expect(top_link("Settings")).to_have_class(re.compile(r"\bis-on\b"))
                run.shot("pipeline")
                # Boxes on half pixels (Windows display scaling does it): the arrows are drawn once more and
                # the page stays. Room for the lanes measured from the drawing redrew it without end, until
                # React gave up with error #185 in the desktop app (2026-11-05).
                page.add_style_tag(content=".pipe__col { gap: 24.3px !important; } .pipe-node__role { line-height: 1.37 !important; }")
                page.wait_for_timeout(500)
                expect(boxes).to_have_count(12)
                expect(page.locator(".pipe__line")).to_have_count(arrows)
                # The canvas (2026-11-05): at 100% the graph runs past the right edge; Show all brings the last
                # box in, the buttons zoom by steps, the wheel zooms and a drag moves it.
                level, stage = page.locator(".pipe-tools__k"), page.locator(".pipe-stage")
                # It opens at 100%, or, for a graph more than twice as wide as the canvas (ours since the docs desk
                # joined, with the chat open), at the step that fits, never below 60% (PipelinePage.tsx, 2026-11-09).
                expect(level).to_have_text(re.compile(r"^(100|[6-9]\d)%$"))
                page.locator(".pipe-view").evaluate("(e) => e.scrollIntoView({ block: 'center' })")   # the mouse works on what is on screen
                canvas = page.locator(".pipe-view").bounding_box()
                assert boxes.last.bounding_box()["x"] > canvas["x"] + canvas["width"], "the graph should run past the canvas"
                page.get_by_role("button", name="Show all").click()
                last = boxes.last.bounding_box()
                assert last["x"] + last["width"] <= canvas["x"] + canvas["width"] + 1, (last, canvas)
                page.get_by_role("button", name="Zoom in").click()
                page.get_by_role("button", name="Zoom out").click()
                page.get_by_role("button", name="Zoom out").click()
                expect(level).not_to_have_text("100%")
                shown = int(level.inner_text().rstrip("%"))
                page.mouse.move(canvas["x"] + canvas["width"] / 2, canvas["y"] + canvas["height"] / 2)
                page.keyboard.down("Control")
                page.mouse.wheel(0, -300)
                page.keyboard.up("Control")
                expect(level).not_to_have_text(f"{shown}%")
                before = stage.get_attribute("style")
                canvas = page.locator(".pipe-view").bounding_box()
                page.mouse.move(canvas["x"] + 6, canvas["y"] + 40)
                page.mouse.down()
                page.mouse.move(canvas["x"] + 206, canvas["y"] + 80, steps=5)
                page.mouse.up()
                assert stage.get_attribute("style") != before, "a drag should move the graph"
                page.locator(".pipe-node").filter(has_text="Planner").get_by_role("link", name="Planner", exact=True).click()
                expect(page).to_have_url(re.compile(r"/agents\?agent=planner"))
                expect(page.get_by_role("navigation", name="Planner's instructions")).to_be_visible()
            run.check("pipeline: from Settings, a box per assistant with its arrows, a name to its instructions", pipeline_road)

            # --- A pipeline of one's own (2026-12-29): copied, renamed, a model, a setting and a switch changed, its
            # instructions, saved as a file and brought back, used wherever something is asked, deleted. ---
            def own_pipeline_road():
                page.goto(base + "/pipeline")
                page.get_by_role("tab", name="Small steps, first version").click()
                expect(page.get_by_role("tab", name="Small steps, first version")).to_have_attribute("aria-selected", "true")
                page.get_by_role("button", name="Make a copy to change").click()
                expect(page.get_by_role("tab", name="My Small steps, first version")).to_have_attribute("aria-selected", "true")
                name = page.get_by_role("textbox", name="Its name")
                name.fill("Slow and sure")
                name.press("Enter")
                expect(page.get_by_role("tab", name="Slow and sure")).to_be_visible()
                rounds = page.get_by_role("spinbutton", name="Rounds of checks and repairs")
                rounds.fill("99")
                rounds.press("Enter")
                expect(page.get_by_role("alert").filter(has_text="a whole number from 1 to 10")).to_be_visible()
                rounds.fill("6")
                rounds.press("Enter")
                expect(page.get_by_text("a whole number from 1 to 10")).to_have_count(0)
                run.errors[:] = [e for e in run.errors if "422" not in e]   # the refusal asked for above
                page.get_by_label("Planner: thinking effort in this pipeline", exact=True).select_option("high")
                page.locator("summary", has_text="Code between the assistants").click()
                tool = page.get_by_role("checkbox", name="Tidy the Maxima")
                was = tool.is_checked()
                tool.click()
                expect(tool).to_be_checked(checked=not was)
                # A reader of one's own: named, told what to look for, its box in the graph, and there after a reload.
                page.get_by_role("button", name="Add an assistant").click()   # from the top: its form opens down there
                page.get_by_label("New reader: name").fill("Plain language")
                expect(page.get_by_role("button", name="Add this reader")).to_be_disabled()
                page.get_by_label("New reader: what it looks for").fill("Words a 14-year-old wouldn't understand.")
                page.get_by_role("button", name="Add this reader").click()
                expect(page.get_by_label("Reader 1: name")).to_have_value("Plain language")
                expect(page.get_by_label("Your own readers: model in this pipeline", exact=True)).to_be_visible()
                run.shot("pipeline-own")
                page.reload()
                expect(page.get_by_label("Reader 1: what it looks for")).to_have_value("Words a 14-year-old wouldn't understand.")
                expect(page.get_by_role("spinbutton", name="Rounds of checks and repairs")).to_have_value("6")
                expect(page.get_by_label("Planner: thinking effort in this pipeline", exact=True)).to_have_value("high")
                # What an assistant is told, in this pipeline only.
                page.get_by_role("link", name=re.compile("^Instructions for the Planner")).first.click()
                expect(page.get_by_role("heading", name="Instructions in Slow and sure")).to_be_visible()
                text = page.locator("#part-text")
                text.fill(text.input_value() + "\nBe brief.")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.get_by_text("reads these words in Slow and sure only")).to_be_visible()
                page.locator(".back-link").click()
                expect(page.get_by_role("link", name=re.compile("^Instructions for the Planner, 1 of them this pipeline's"))).to_be_visible()
                # Out as a file, and in again as another.
                with page.expect_download() as saved:
                    page.get_by_role("button", name="Save as a file").click()
                page.get_by_label("A pipeline saved as a file").set_input_files(saved.value.path())
                expect(page.get_by_role("tab", name="Slow and sure 2")).to_have_attribute("aria-selected", "true")
                expect(page.get_by_role("link", name=re.compile("^Instructions for the Planner, 1 of them this pipeline's"))).to_be_visible()
                # Used: in use here, and picked where something is asked.
                page.get_by_role("button", name="Use this one").click()
                expect(page.get_by_text("In use: what is planned is planned and built this way.")).to_be_visible()
                page.goto(base + "/banks/Stand-in%20bank/new")
                expect(page.get_by_role("radio", name="Slow and sure 2")).to_have_attribute("aria-checked", "true")
                page.goto(base + "/pipeline")
                expect(page.get_by_role("tab", name="Slow and sure 2")).to_have_attribute("aria-selected", "true")
                for there, left in (("Slow and sure 2", "Slow and sure"), ("Slow and sure", "Careful")):
                    page.get_by_role("tab", name=re.compile(f"^{there}( Yours| In use)?$")).first.click()
                    page.get_by_role("button", name="Delete", exact=True).click()
                    page.get_by_role("button", name="Delete it").click()
                    expect(page.get_by_role("tab", name=there, exact=False).filter(has_text=re.compile(f"{there} ?(Yours|In use)?$"))).to_have_count(0)
                expect(page.get_by_role("tab", name="Careful")).to_contain_text("In use")
                page.goto(base + "/banks/Stand-in%20bank/new")
                expect(page.get_by_role("radio", name="Careful")).to_have_attribute("aria-checked", "true")
                page.get_by_role("radio", name="Quick").click()
            run.check("a pipeline of one's own: copied, changed, its instructions, saved and brought in, used, deleted", own_pipeline_road)

            # --- The back link goes to the page you came from (issue #23), named after it. ---
            def back_link_road():
                # Settings › Assistants moved: an assistant's model and effort are changed on the Pipeline.
                page.goto(base + "/settings/assistants")
                expect(page).to_have_url(re.compile(r"/pipeline$"))
                expect(page.get_by_role("heading", name="Assistants", exact=True)).to_be_visible()
                page.goto(base + "/settings/keys")
                page.get_by_role("navigation", name="Settings sections").get_by_role("link", name="Banks").click()
                expect(page).to_have_url(re.compile(r"/settings/banks$"))
                # Instructions, reached through the Pipeline: the Pipeline's tabs are one page for the back link.
                open_assistants()
                area_tabs("Assistants").get_by_role("link", name="Instructions").click()
                expect(page).to_have_url(re.compile(r"/agents$"))
                back = page.get_by_role("link", name="Back to Settings")
                expect(back).to_have_text("Settings")
                # It landed on the Pipeline tab in 2 of 4 full runs on 2026-10-30, and never in 12 runs of this
                # sequence alone: on a miss, say where the history and the back trail stood at the click.
                before = page.evaluate("[history.state && history.state.idx, history.length, location.pathname]")
                trail = page.evaluate("JSON.stringify(Object.entries(JSON.parse(sessionStorage.getItem('back-trail') || '{}'))"
                                      ".filter(([k, v]) => /^[/](agents|pipeline|settings)/.test(v.path)).slice(-5))")
                back.click()
                # The section you were in, not the first one; and Settings' own back skips its sections.
                try:
                    expect(page).to_have_url(re.compile(r"/settings/banks$"))
                except AssertionError:
                    raise AssertionError(f"Back went to {page.url}; at the click (idx, length, page) = {before}; trail = {trail}")
                page.get_by_role("link", name="Back to Overview").click()
                expect(page).to_have_url(re.compile(r"/banks/[^/]+$"))
                # Opened by address: no previous page inside the app, so today's fixed destination.
                page.goto(base + "/agents")
                page.get_by_role("link", name="Back to Overview").click()
                expect(page).to_have_url(re.compile(r"/banks/[^/]+$"))
            run.check("back link: to the page you came from, named after it (issue #23)", back_link_road)

            def back_skips_sibling_tabs():
                # A question, then Settings and the Assistants' tabs one after the other: back skips the tabs.
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Sum of two integers")
                expect(page.get_by_role("heading", level=1)).to_have_text("Sum of two integers")
                open_assistants()
                tabs = area_tabs("Assistants")
                tabs.get_by_role("link", name="Instructions").click()
                tabs.get_by_role("link", name="Reference pages").click()
                expect(page).to_have_url(re.compile(r"/agents\?agent=documentation$"))
                expect(tabs.get_by_role("link", name="Reference pages")).to_have_attribute("aria-current", "page")
                # Back skips the sibling tabs to Settings, whose menu opened them (2026-11-11), and Settings' own
                # back skips its sections to the question, named after it, not "Question" (docs/ui_restructure.md
                # 4.1; the walk round, 2026-10-30).
                page.get_by_role("link", name="Back to Settings").click()
                expect(page).to_have_url(re.compile(r"/settings/"))
                back = page.get_by_role("link", name="Back to Sum of two integers")
                expect(back).to_have_text("Sum of two integers")
                back.click()
                expect(page.get_by_role("heading", level=1)).to_have_text("Sum of two integers")
            run.check("back from a tab skips its sibling tabs", back_skips_sibling_tabs)

            # --- Documentation (issue #13, step 7): a reference page found, switched off and on;
            # a page of your own added and deleted. ---
            def documentation_road():
                # Reference pages is the Pipeline's own tab, not a row of the assistants' table.
                page.goto(base + "/agents")
                area_tabs("Assistants").get_by_role("link", name="Reference pages").click()
                expect(page).to_have_url(re.compile(r"/agents\?agent=documentation$"))
                expect(page.get_by_role("heading", name="Reference pages", exact=True)).to_be_visible()
                expect(page.locator(".agents-table")).to_have_count(0)
                pages = page.get_by_role("navigation", name="Reference pages")
                # Found by its title too, shown under its path; a search that finds nothing says so (walk V38).
                pages.get_by_label("Find a page").fill("CAS-enabled")
                expect(pages.get_by_role("link", name=re.compile("CASText.md"))).to_contain_text("CASText (CAS-enabled text)")
                run.shot("documentation-by-title")
                pages.get_by_label("Find a page").fill("no such page anywhere")
                expect(pages.get_by_role("status")).to_have_text("No page has “no such page anywhere” in its title or its path.")
                pages.get_by_label("Find a page").fill("Matrix_input")
                # The same name is a cheat-sheet and a full documentation page: the cheat-sheet comes first.
                pages.get_by_role("link", name="Authoring/Inputs/Matrix_input.md").first.click()
                text = page.get_by_role("textbox", name="Authoring/Inputs/Matrix_input.md")
                expect(text).not_to_have_value("", timeout=15_000)
                expect(page.get_by_text("The app's", exact=True)).to_be_visible()
                page.get_by_role("button", name="Switch off").click()
                expect(page.get_by_text("Switched off", exact=True)).to_be_visible(timeout=15_000)
                expect(pages.get_by_text("off", exact=True)).to_be_visible()
                run.shot("documentation")
                page.get_by_role("button", name="Switch on").click()
                expect(page.get_by_text("The app's", exact=True)).to_be_visible(timeout=15_000)
                expect(text).not_to_have_value("")
                page.get_by_role("button", name="Add a page").click()
                dialog = page.get_by_role("dialog")
                dialog.get_by_label("Name").fill("CAS/My_trick.md")
                dialog.get_by_label("Text").fill("Use ev(..., simp) for dates.")
                dialog.get_by_role("button", name="Add the page").click()
                expect(page.get_by_text("Your page", exact=True)).to_be_visible(timeout=15_000)
                expect(page.get_by_role("textbox", name="CAS/My_trick.md")).to_have_value("Use ev(..., simp) for dates.")
                page.get_by_role("button", name="Delete").click()
                expect(page.get_by_text("Your page is deleted.")).to_be_visible(timeout=15_000)
            run.check("documentation: a page found, switched off and on, a page of your own added and deleted", documentation_road)

            def hand_road():
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                page.get_by_role("radio", name=re.compile("Write it myself")).click()
                page.get_by_label("Question name").fill("Double a number")
                page.keyboard.press("Tab")
                expect(page.get_by_role("heading", level=1)).to_have_text("Double a number", timeout=15_000)
                expect(page.locator(".editor-head .badge")).to_have_text("New · not saved yet", timeout=15_000)
                page.get_by_role("radio", name="All the fields").click()
                expect(page.locator("#sec-in-ans1")).to_be_visible()
                expect(page.locator("#sec-prt-prt1")).to_be_visible()
                # The blank form builds from the start since the UI restructure (2026-10-30): its
                # input and node 1 both name ta1 (agents/new_question.py's blank template).
                expect(page.get_by_text("This edit doesn't build yet")).to_have_count(0)
                run.shot("hand-blank")
                # The blank form opens its input and tree itself (S3): no clicks on their summaries.
                page.get_by_label("Model answer", exact=True).fill("2*x")
                page.keyboard.press("Tab")
                page.get_by_role("button", name="Node 1: open its form").click()
                page.get_by_label("TAns", exact=True).fill("2*x")
                page.keyboard.press("Tab")
                expect(page.locator(".build-chip--ok")).to_be_visible(timeout=15_000)
                page.get_by_role("button", name="Save draft").click()
                expect(page).to_have_url(re.compile(r"/edit/"), timeout=30_000)
                expect(page.locator(".editor-head .badge")).to_have_text("Draft · not in your bank yet", timeout=15_000)
                run.shot("hand-saved")
                # A half-filled form may not build for a moment.
                run.errors[:] = [e for e in run.errors if "422" not in e]
            run.check("hand road: a blank form with Moodle's first input and tree, filled in and saved as a draft", hand_road)

            def short_form_road():
                # The short form (2026-12-29): a text and its right answer are a question, with no AI and no Maxima.
                page.goto(base + "/banks/Stand-in%20bank/new?way=write")
                add = page.get_by_role("button", name="Add to bank", exact=True)
                expect(page.get_by_role("radio", name="Short form")).to_have_attribute("aria-checked", "true", timeout=15_000)
                expect(add).to_be_disabled()
                # Its name keeps the maths of its text ("Simplify 6 12" for 6/√12 before: a tester, 2026-12-29), and follows it.
                page.get_by_label("What the student reads").fill(r"Simplify \(\frac{6}{\sqrt{12}}\).")
                page.keyboard.press("Tab")
                expect(page.get_by_role("heading", level=1)).to_have_text("Simplify 6/√12", timeout=15_000)
                page.get_by_label("What the student reads").fill("Double {a}.")
                page.keyboard.press("Tab")
                expect(page.get_by_role("heading", level=1)).to_have_text("Double a", timeout=15_000)   # named by its text
                expect(page.get_by_text("from 2 to 9")).to_be_visible()   # the range is a value, said beside its box
                expect(page.get_by_text("Write the right answer.")).to_be_visible(timeout=15_000)
                # Left before it makes a question: it can't be a draft yet, so only staying and leaving are offered.
                page.get_by_role("link", name="Done editing").click()
                leaving = page.get_by_role("dialog", name="This question isn't saved")
                expect(leaving.get_by_role("button", name="Save draft")).to_have_count(0)
                leaving.get_by_role("button", name="Keep editing").click()
                page.get_by_label("The right answer", exact=True).last.fill("2{a}")
                expect(add).to_be_enabled(timeout=15_000)
                # One button to press, and it says what it does; the rest behind the dots (a tester, 2026-12-29).
                expect(page.get_by_text("Happy with it? Add to bank.")).to_be_visible()
                expect(page.get_by_role("button", name="Check with STACK")).to_have_count(0)
                page.get_by_role("button", name="More for this question").click()
                expect(page.get_by_role("menuitem", name="Download for Moodle")).to_be_visible()
                run.shot("hand-short-menu")
                page.get_by_role("menuitem", name="Check with STACK, without adding it").click()
                expect(page.get_by_text("Checked with STACK just now")).to_be_visible(timeout=30_000)
                run.shot("hand-short")
                add.click()
                confirm_add_private(page)
                # Added: the question's page as students see it, with its Next bar, not the short form still "not saved" (2026-12-29).
                expect(page).to_have_url(re.compile(r"/questions/"), timeout=30_000)
                expect(page.locator("main#main .next-bar")).to_contain_text("“Double a” is in your bank.", timeout=30_000)
                expect(page.get_by_role("link", name="Write another")).to_be_visible()
            run.check("the short form: a text and its right answer become a question in the bank", short_form_road)

            def new_category_remembered():
                # A new question starts in the category of the last one started in this bank (walk V37), not at the top.
                page.goto(base + "/banks/Stand-in%20bank/new?way=write")
                page.get_by_label("Where it goes in your bank").select_option("algebra")
                expect(page).to_have_url(re.compile("cat=algebra"))
                # The road picked last time is picked again (Michele, 2026-10-31): the form itself, with the other roads above it.
                page.goto(base + "/banks/Stand-in%20bank/new")
                expect(page.get_by_label("Where it goes in your bank")).to_have_value("algebra", timeout=15_000)
                expect(page.get_by_role("radio", name="One question")).to_have_count(0)   # chosen already: one link back
                page.get_by_role("link", name="Make it with the AI instead").click()
                expect(page.get_by_label("What question do you want?")).to_be_visible(timeout=15_000)
                expect(page.get_by_label("Where it goes in your bank")).to_have_value("algebra")
                page.goto(base + "/banks/Stand-in%20bank/new")
                expect(page.get_by_label("What question do you want?")).to_be_visible(timeout=15_000)
                page.evaluate("localStorage.removeItem('stack-authoring.new-category.Stand-in bank')")   # the later checks start at the top
            run.check("new question: the category starts as the last one used in this bank", new_category_remembered)

            def blank_form_calm():
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                page.get_by_role("radio", name=re.compile("Write it myself")).click()
                page.get_by_label("Question name").fill("Triple a number")
                page.keyboard.press("Tab")
                expect(page.get_by_role("heading", level=1)).to_have_text("Triple a number", timeout=15_000)
                expect(page.locator(".editor-head .badge")).to_have_text("New · not saved yet", timeout=15_000)
                page.get_by_role("radio", name="All the fields").click()
                # No build chip on a form nobody has touched (polish A5): a green "Builds" read as approval of an
                # empty question. The preview still shows.
                expect(frame(page).locator(".frame-content[data-shown] > .que")).to_be_visible(timeout=15_000)
                expect(page.locator(".build-chip")).to_have_count(0)
                # The chat as a narrow rail (polish A2): the form gets the width; one click opens it, its X folds it back.
                rail = page.locator(".chat-rail")
                expect(rail).to_have_accessible_name(re.compile("^Ask the Guide: open the chat"))
                expect(page.locator(".chat-dock .assistant")).to_have_count(0)
                width = page.locator(".editor__form").bounding_box()["width"]
                assert width >= 560, f"the form is {width} px wide beside the rail"
                rail.click()
                expect(page.locator(".chat-dock .assistant")).to_be_visible()
                expect(page.locator("#composer")).to_be_focused()
                page.locator(".chat-dock").get_by_role("button", name="Narrow the chat").click()
                expect(rail).to_be_focused()
                expect(page.locator(".chat-dock .assistant")).to_have_count(0)
                for sec in ("#sec-vars", "#sec-text", "#sec-in-ans1", "#sec-prt-prt1"):
                    expect(page.locator(sec)).to_have_attribute("open", "")
                expect(page.get_by_label("Model answer", exact=True)).to_be_visible()
                expect(page.get_by_role("group", name="Node 1 of prt1")).to_be_visible()
                for red in (".error-card", ".banner--error", ".field-warn", ".build-chip--bad", ".field-error", ".preview-note--bad"):
                    expect(page.locator(f"main#main {red}:visible")).to_have_count(0)
                expect(page.locator(".next-head__say")).to_have_text("Start with the question text and the model answer: ta1, in Question variables.")
                main = page.locator("main#main")
                expect(main.locator(".btn--primary:visible")).to_have_count(1)
                add = page.get_by_role("button", name="Add to bank", exact=True)
                expect(add).to_be_disabled()
                expect(page.get_by_text("Write the question text first")).to_be_visible()
                run.shot("hand-blank-calm")
                # A node with no TAns: named as the form names it.
                page.get_by_label("TAns", exact=True).fill("")
                page.keyboard.press("Tab")
                expect(page.locator(".next-head__say")).to_contain_text(
                    "Doesn't build yet: Node 1 of potential response tree prt1 has no TAns", timeout=15_000)
                expect(page.locator(".build-chip--bad")).to_be_visible()   # touched: the chip says how it stands
                expect(page.locator(".editor-head")).not_to_contain_text("NODE 0")
                page.locator("#sec-prt-prt1").get_by_role("button", name=re.compile("^Undo")).click()
                expect(page.locator(".build-chip--ok")).to_be_visible(timeout=15_000)
                # Words, then ta1 defined: it asks only community or private, and the page stays with its Next bar.
                text = page.get_by_role("textbox", name="Question text", exact=True)
                text.fill("<p>Triple \\(x\\).</p>" + text.input_value())
                page.keyboard.press("Tab")
                expect(page.locator(".next-head__say")).to_contain_text("ta1 isn't defined yet", timeout=15_000)
                page.get_by_role("textbox", name="Question variables", exact=True).fill("ta1: 3*x;")
                page.keyboard.press("Tab")
                expect(add).to_be_enabled(timeout=15_000)
                add.click()
                confirm_add_private(page)
                bar = page.locator("main#main .next-bar")
                expect(bar).to_contain_text("Done. In your bank as version 1.", timeout=30_000)
                expect(page).to_have_url(re.compile(r"/edit/"))
                # Its name as typed: the file name drops "a", the question's name doesn't.
                expect(page.get_by_role("heading", level=1)).to_have_text("Triple a number")
                expect(main.locator(".btn--primary:visible")).to_have_count(1)
                expect(bar.get_by_role("button", name="Download for Moodle")).to_be_visible()
                run.shot("hand-added")
                page.get_by_role("link", name="Done editing").click()
                expect(page).to_have_url(re.compile(r"/questions/"))
                run.errors[:] = [e for e in run.errors if "422" not in e]  # the TAns-less build is refused on purpose
            run.check("blank form opens calm; an empty question can't be added", blank_form_calm)

            def blank_leave_saves():
                # Regression (S3): on a new question, the leave dialog's Save draft saved but never left.
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                page.get_by_role("radio", name=re.compile("Write it myself")).click()
                page.get_by_label("Question name").fill("Halve a number")
                page.keyboard.press("Tab")
                expect(page.get_by_role("heading", level=1)).to_have_text("Halve a number", timeout=15_000)
                expect(page.locator(".editor-head .badge")).to_have_text("New · not saved yet", timeout=15_000)
                page.get_by_role("radio", name="All the fields").click()
                text = page.get_by_role("textbox", name="Question text", exact=True)
                text.fill("<p>Halve 8.</p>" + text.input_value())
                text.press("Tab")
                page.get_by_role("link", name="Done editing").click()
                page.get_by_role("dialog").get_by_role("button", name="Save draft").click()
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank/questions(\?|$)"), timeout=30_000)
                expect(page.get_by_role("dialog")).to_have_count(0)
            run.check("editor: Done editing › Save draft on a new question saves it and leaves", blank_leave_saves)

            # --- Requests and drafts (issue #5): the stand-in GitHub's issues, read and acted on by hand ---
            def requests_list():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                # Issues is a place in the top bar (To do's second tab until 2026-11-09).
                places().get_by_role("link", name=re.compile("^Issues")).click()
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank/requests$"))
                parent = page.locator("tr", has=page.get_by_role("link", name="We need 5 questions on eigenvalues"))
                expect(parent).to_contain_text("0 of 2 sub-issues done", timeout=15_000)
                # Where the issues live, said in the heading and on each row (Michele, 2026-11-01).
                expect(page.locator(".todo-head")).to_contain_text("from GitHub")
                # Remembered between sessions (Michele, 2026-11-09): opened again with GitHub not answering, the
                # list read before still shows, the head says the new read failed, and its ⟳ reads it again.
                again = page.locator(".todo-head").get_by_role("button", name="Refresh")
                expect(again).to_be_visible(timeout=15_000)
                page.route("**/api/banks/Stand-in%20bank/requests*", lambda r: r.fulfill(status=503, json={"detail": "GitHub isn't answering."}))
                try:
                    page.reload()
                    expect(parent).to_contain_text("0 of 2 sub-issues done")   # from memory, no read answered
                    expect(page.locator(".todo-head")).to_contain_text("couldn't read the latest: GitHub isn't answering.", timeout=15_000)
                finally:
                    page.unroute("**/api/banks/Stand-in%20bank/requests*")
                run.errors[:] = [e for e in run.errors if "503" not in e]
                again.click()
                expect(page.locator(".todo-head")).to_contain_text("read just now", timeout=15_000)
                expect(parent.get_by_role("link", name=re.compile(r"^#\d+ on GitHub"))).to_have_attribute("target", "_blank")
                taken = page.locator("tr.subrow", has=page.get_by_role("link", name="Eigenvalues of a 2x2 matrix"))
                expect(taken).to_contain_text("anna-standin is working on it")
                # Issue #39: work is handed out from the list, and a new issue can say who it is for.
                expect(parent.get_by_role("button", name="Assign")).to_be_visible()
                page.get_by_role("button", name="New issue").click()
                expect(page.get_by_label("For whom")).to_be_visible(timeout=15_000)
                page.get_by_label("What's needed, in a line").fill("Questions on the dot product")
                page.get_by_role("button", name="Create the issue").click()
                expect(page.get_by_role("link", name="Questions on the dot product")).to_be_visible(timeout=15_000)
                run.shot("requests")
                if args.axe:
                    run.axe("requests")
            run.check("requests: the bank's issues with who is on them, sub-requests nested, New request", requests_list)

            def a_request():
                page.get_by_role("link", name="We need 5 questions on eigenvalues").click()
                expect(page.get_by_role("heading", level=1)).to_have_text("We need 5 questions on eigenvalues", timeout=15_000)
                expect(page.get_by_text("Nobody is working on this yet.")).to_be_visible()
                # Its drafts are the open ones only: a question made for it may be in the bank already (walk V14).
                expect(page.get_by_role("region", name="Drafts")).to_contain_text("No open drafts. Start working on this")
                expect(page.get_by_role("link", name=re.compile("Diagonalise a symmetric 3x3 matrix"))).to_be_visible()
                page.get_by_label("Add a comment").fill("I'll take the 3x3 one.")
                page.get_by_role("button", name="Comment", exact=True).click()
                expect(page.get_by_role("article", name="Comment by you-standin")).to_contain_text("I'll take the 3x3 one.", timeout=15_000)
                page.get_by_role("button", name="Assign").click()
                page.get_by_role("menuitemradio", name="luca-standin").click()
                expect(page.locator(".flag-strip")).to_contain_text("luca-standin is working on it", timeout=15_000)
                expect(page.get_by_role("button", name="Continue anyway")).to_be_visible()
                run.shot("request")
                if args.axe:
                    run.axe("request")
            run.check("a request: comment, assign someone, their soft flag", a_request)

            def start_by_hand():
                page.get_by_role("link", name=re.compile("Diagonalise a symmetric 3x3 matrix")).click()
                expect(page.get_by_role("heading", level=1)).to_have_text("Diagonalise a symmetric 3x3 matrix", timeout=15_000)
                page.get_by_role("button", name="Start working on this").click()
                dialog = page.get_by_role("dialog")
                # Nothing preselected (walk 2026-10-30: a fix became a new question by default): Start waits for a choice.
                expect(dialog.get_by_role("button", name="Start working on it")).to_be_disabled()
                dialog.get_by_role("radio", name=re.compile("A new question")).check()
                expect(dialog.get_by_label("Its name")).to_have_value("Diagonalise a symmetric 3x3 matrix")
                dialog.get_by_role("radio", name=re.compile("Myself, in the editor")).check()
                run.shot("start-working")
                dialog.get_by_role("button", name="Start working on it").click()
                expect(page).to_have_url(re.compile(r"/new/write\?.*draft="), timeout=30_000)
                # The short form, as for any question written by hand (2026-12-29); the issue gave it its name.
                page.get_by_label("What the student reads").fill("How many distinct eigenvalues can a symmetric 3x3 matrix have at most?")
                page.get_by_label("The right answer", exact=True).last.fill("3")
                expect(page.get_by_role("heading", level=1)).to_have_text("Diagonalise a symmetric 3x3 matrix")
                save = page.get_by_role("button", name="Save draft")
                expect(save).to_be_enabled(timeout=20_000)
                save.click()
                expect(page).to_have_url(re.compile(r"v=draft"), timeout=30_000)   # its own page, on the draft
                run.errors[:] = [e for e in run.errors if "422" not in e]
                page.goto(base + "/banks/Stand-in%20bank/drafts")
                # The issue by its title once the issues are read (team run 4), "Issue #N" until then.
                row = page.locator("tr", has=page.get_by_role("link", name=re.compile(r"^(Issue #\d+|#\d+ Diagonalise.*)$")))
                expect(row).to_have_count(1, timeout=15_000)
                expect(row).to_contain_text("You are working on it")
                run.shot("drafts")
                if args.axe:
                    run.axe("drafts")
            run.check("start working by hand: assigned, the draft tied to the issue, saved into it, listed in In progress", start_by_hand)

            def start_with_the_ai_author():
                page.goto(base + "/banks/Stand-in%20bank/requests")
                page.locator("tr", has=page.get_by_role("link", name="Questions on the dot product")).get_by_role(
                    "button", name="Start working on this").click()
                dialog = page.get_by_role("dialog")
                dialog.get_by_role("radio", name=re.compile("A new question")).check()
                # An issue asking for several questions doesn't name its draft (issue #41): the person names it,
                # and Start waits for that (team run 4: "Question for #2" went through before cai could change it).
                expect(dialog.get_by_label("Its name")).to_have_value("")
                expect(dialog.get_by_role("button", name="Start working on it")).to_be_disabled()
                dialog.get_by_label("Its name").fill("Dot product of two vectors")
                dialog.get_by_role("button", name="Start working on it").click()
                expect(page).to_have_url(re.compile(r"/ai/"), timeout=30_000)
                expect(page.locator(".msg--you").last).to_contain_text("Questions on the dot product", timeout=15_000)
                expect(page.locator(".qtitle-row")).to_contain_text(re.compile(r"For issue #\d+"))
                end_the_run()
                expect(page.locator(".run-pill")).to_have_count(0, timeout=15_000)
            run.check("start working with the AI author: the Planner opens on the draft with the request first", start_with_the_ai_author)

            def close_and_reopen():
                page.goto(base + "/banks/Stand-in%20bank/requests")
                page.get_by_role("link", name="Sum of two integers: say why a wrong answer is wrong").click()
                page.get_by_role("button", name="Close…").click()
                page.get_by_role("menuitem", name=re.compile("Close: done")).click()
                expect(page.get_by_text("Closed: done")).to_be_visible(timeout=15_000)
                page.get_by_role("link", name="Back to Issues").click()
                page.get_by_role("button", name="Closed").click()
                expect(page.get_by_role("link", name="Sum of two integers: say why a wrong answer is wrong")).to_be_visible(timeout=15_000)
            run.check("a request closed as done shows under Closed", close_and_reopen)

            def run_as_batch_from_the_row():
                # docs/ui_restructure.md 8.8: an issue with two or more open sub-issues offers Run as a batch on its
                # row, and one click lands on "Start with N questions" (making it only reads the issue from GitHub).
                page.goto(base + "/banks/Stand-in%20bank/requests")
                row = page.locator("tr", has=page.get_by_role("link", name="We need 5 questions on eigenvalues"))
                row.get_by_role("button", name="Run as a batch").click()
                expect(page).to_have_url(re.compile(r"/requests/\d+/batch$"), timeout=30_000)
                start = page.get_by_role("button", name=re.compile(r"^Start with 2 questions"))
                expect(start).to_be_visible(timeout=15_000)
                run.shot("batch-ready")
                # A category no question could go in is refused before Start (the walk round, 2026-10-30: the
                # batch started, every question failed, and it ended as "Done").
                where = page.get_by_label("Where new questions go")
                where.fill("linear: algebra")
                expect(page.locator("#batch-category-error")).to_contain_text("can't be a category name")
                expect(start).to_be_disabled()
                where.fill("linear algebra")   # spaces are fine (Michele, 2026-12-04)
                expect(page.locator("#batch-category-error")).to_have_count(0)
                expect(start).to_be_enabled()
                # The batch plan (Michele, 2026-11-26), folded under the questions: written here, it waits for the
                # person's approval, which is the same press as Start (Michele, 2026-12-28: two approvals in a row
                # looked alike), so before the start the plan's own card has no approve button.
                plan_card = page.locator("details.batch-plan")
                plan_card.locator("summary").first.click()
                page.get_by_role("button", name="Write the batch plan").click()
                page.get_by_label("The batch plan").fill("Level: first year.\n\nQ1 Eigenvalues\nAim: integer eigenvalues.\n\n"
                                                         "Q2 Eigenvectors\nAim: one for each eigenvalue.")
                page.get_by_role("button", name="Save the batch plan").click()
                expect(plan_card).to_contain_text("Waits for your approval", timeout=15_000)
                expect(plan_card).to_contain_text("Q2 Eigenvectors")
                both = page.get_by_role("button", name="Approve this and start with 2 questions")
                expect(both).to_be_enabled()
                expect(page.locator("section", has=page.locator("#start-h"))).to_contain_text("Q2 Eigenvectors")
                expect(plan_card.get_by_role("button", name="Approve the batch plan")).to_have_count(0)
                run.shot("batch-plan")
                # Abandon is folded under More, not a red section (docs/ui_restructure.md 5).
                abandon = page.get_by_role("button", name="Abandon the batch…")
                expect(abandon).to_be_hidden()
                page.locator("main details.more-section > summary").click()
                expect(abandon).to_be_visible()
                expect(abandon).not_to_have_class(re.compile(r"btn--danger"))
                # The column is the orchestrator's only while the tab's chat is this batch's orchestrator.
                expect(page.locator("main .chat-host-col")).to_have_count(0)
                page.goto(base + "/banks/Stand-in%20bank/requests")
                row = page.locator("tr", has=page.get_by_role("link", name="We need 5 questions on eigenvalues"))
                expect(row.get_by_role("link", name="Open the batch")).to_be_visible(timeout=15_000)
            run.check("Run as a batch from the row", run_as_batch_from_the_row)

            def batch_review_asks_at_add_to_bank():
                # The re-check of 0.4.0 (2026-12-04): a batch question's Add to bank went straight to "Checking and
                # adding…", and once it asked, it didn't say the issue it closes (a batch's Planner hears the
                # issue from the Coordinator, not the person). And In progress said "has plans to approve" for a
                # batch with only reviews left. A batch of its own, made through the API (the eigenvalues one
                # above stays unstarted for the checks after), abandoned at the end so its drafts don't linger.
                api = base + "/api/banks/Stand-in%20bank/requests"
                parent = page.request.post(api, data={"title": "Two to review, as a batch"}).json()["number"]
                for title in ("Halve an even number", "Triple a small number"):
                    page.request.post(api, data={"title": title, "parent": parent})
                assert page.request.post(f"{api}/{parent}/batch").ok
                try:
                    page.goto(base + f"/banks/Stand-in%20bank/requests/{parent}/batch")
                    # It goes on by itself unless asked not to (Michele, 2026-12-28): no plan to approve, no Build it.
                    expect(page.get_by_role("radio", name=re.compile("^Make them all"))).to_be_checked()
                    page.get_by_role("button", name=re.compile(r"^Start with 2 questions")).click()
                    reviews = page.get_by_role("link", name=re.compile(r"^Review Q[12]$"))
                    expect(reviews).to_have_count(2, timeout=120_000)
                    expect(page.get_by_role("region", name="What waits for you")).to_contain_text("Q1, Q2")
                    run.shot("batch-reviews")
                    # Only reviews left: In progress says so, not "plans to approve".
                    page.goto(base + "/banks/Stand-in%20bank/drafts")
                    expect(page.get_by_role("region", name="Waiting for you").locator(".work-card").filter(
                        has_text=f"The batch for issue #{parent} ")).to_have_text(
                        re.compile(rf"The batch for issue #{parent} has questions to review"), timeout=15_000)
                    # A question's review: Add to bank says the issue it closes, even pressed before that is read (2026-12-29).
                    page.goto(base + f"/banks/Stand-in%20bank/requests/{parent}/batch")
                    page.get_by_role("link", name="Review Q1").click()
                    add = page.locator("main").get_by_role("button", name="Add to bank").first
                    expect(add).to_be_visible(timeout=15_000)
                    # The stand-in's review has an answer to confirm first; its card can come after the button.
                    confirm = page.locator("main").get_by_role("button", name=re.compile(r"^Yes, that mark is right"))
                    deadline = time.time() + 15
                    while not add.is_enabled() and time.time() < deadline:
                        if confirm.count():
                            confirm.first.click()
                        page.wait_for_timeout(500)
                    expect(add).to_be_enabled()
                    add.click()
                    dialog = page.get_by_role("alertdialog", name="Add this to your bank?")
                    expect(dialog).to_contain_text("Who can find it")
                    expect(dialog).to_contain_text("It closes issue #", timeout=15_000)
                    run.shot("batch-review-add")
                    dialog.get_by_role("button", name="Cancel").click()
                    expect(dialog).to_have_count(0)
                finally:
                    page.request.post(f"{api}/{parent}/batch/abandon", data={"delete_drafts": True, "close_issues": True})
            run.check("a batch with only reviews left says so; its review's Add to bank asks, and names the issue it closes",
                      batch_review_asks_at_add_to_bank)

            def several_together_opens_a_batch():
                # New question's Several together, with a pipeline that builds its own way: an issue run as a
                # batch, with the Coordinator beside it to agree the list; no question is made yet.
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                page.get_by_role("radio", name=re.compile("^Several together")).click()
                page.get_by_role("radio", name="Small steps").click()
                go = page.get_by_role("button", name="Make the questions")
                expect(go).to_be_disabled()
                page.get_by_label("Which questions do you want?").fill("Two questions on circles: the radius, and the centre.")
                go.click()
                expect(page).to_have_url(re.compile(r"/requests/\d+/batch$"), timeout=30_000)
                expect(page.get_by_role("heading", level=1)).to_have_text("Two questions on circles")
                expect(page.locator("main .chat-host")).to_be_visible(timeout=15_000)
                run.shot("batch-several")
                number = re.search(r"/requests/(\d+)/batch", page.url).group(1)
                end_the_run()
                page.request.post(f"{base}/api/banks/Stand-in%20bank/requests/{number}/batch/abandon",
                                  data={"delete_drafts": True, "close_issues": True})
            run.check("New question: Several together opens a batch with the Coordinator", several_together_opens_a_batch)

            # --- The chat with the agents on every page (issue #6, part A), on the stand-in's
            # scripted Concierge (it echoes, and says how many interface notes came in front of the message) ---
            def chat_open_and_send():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                # Open by default (Michele, 2026-10-13): no earlier check hides it, so it is open here unasked.
                # (Where a page starts it as a rail, as a part of the run that begins here finds it, the rail opens it.)
                dock = page.locator(".chat-dock")
                expect(dock).to_be_visible()
                if page.locator(".chat-rail").count():
                    page.locator(".chat-rail").click()
                    expect(page.locator(".chat-rail")).to_have_count(0)
                # Beside the page, never over it: the page narrows.
                main_box, dock_box = page.locator("main").bounding_box(), dock.bounding_box()
                assert main_box["x"] + main_box["width"] <= dock_box["x"] + 1, (main_box, dock_box)
                # A fresh conversation, so these checks read only their own messages.
                # New chat is a button in sight (2026-10-23), not only in the menu.
                dock.locator(".assistant__head").get_by_role("button", name="New chat").click()
                expect(dock.get_by_text("Ask me to write a question, change one, make a quiz, or find something in your bank.")).to_be_visible()
                box = dock.get_by_label("Message to the Guide")
                # Shift+Enter is a new line; Enter sends (Michele, 2026-10-13, chat/enterKey.ts).
                box.fill("Which questions")
                box.press("Shift+Enter")
                box.press_sequentially("need work?")
                expect(box).to_have_value("Which questions\nneed work?")
                box.fill("Which questions need work?")
                box.press("Enter")
                expect(dock.locator(".msg--you").last).to_contain_text("Which questions need work?", timeout=15_000)
                # While it works, before any thinking text: the box shows, with the time taken. Found by its
                # live label, not its words: since 2026-10-23 the label is the run's status line when there
                # is one ("Concierge is reading…"), "is thinking" only otherwise.
                thinking = dock.locator(".msg", has=page.locator(".thinking-live__label"))
                expect(thinking).to_contain_text("Its thinking shows here as it comes", timeout=15_000)
                expect(thinking.locator(".run-pill__time")).to_have_text(re.compile(r"^\d+:\d\d$"))
                run.shot("chat-thinking")
                expect(dock.locator(".msg", has_text="You said: Which questions need work?")).to_be_visible(timeout=15_000)
                expect(thinking).to_have_count(0)
                # Issue #61: the cursor is still in the box after the message went (it fell out while the box was disabled).
                expect(box).to_be_focused()
                # The bar's words since the UI restructure (the page sends its place and label).
                expect(dock.locator(".chat-sees")).to_contain_text("Questions, Stand-in bank")
                run.shot("chat-bank")
                if args.axe:
                    run.axe("chat-bank")
            run.check("chat: open by default on the bank page, a message to the Concierge", chat_open_and_send)

            def chat_follows_the_pages():
                page.locator("[data-kept='chat']").evaluate("n => { n.__mark = 'kept'; }")
                pick("Sum of two integers")
                expect(page.get_by_role("heading", level=1)).to_have_text("Sum of two integers")
                dock = page.locator(".chat-dock")
                expect(dock.locator(".chat-sees")).to_contain_text("Sum of two integers")
                assert page.locator("[data-kept='chat']").evaluate("n => n.__mark ?? null") == "kept", "the chat was drawn again on the page change"
                expect(dock.locator(".msg--you").last).to_contain_text("Which questions need work?")
                # The next message carries what is on screen: the stand-in Concierge says it was told.
                dock.get_by_label("Message to the Guide").fill("Is this one fine?")
                dock.get_by_role("button", name="Send", exact=True).click()
                expect(dock.locator(".msg", has_text="You said: Is this one fine? (The interface told me 1 thing(s) first.)")).to_be_visible(timeout=15_000)
                # A question's file in a reply reads as the question, a link to it; a fraction stays one (2026-12-28).
                box = dock.get_by_label("Message to the Guide")
                box.fill("Is algebra/expand_a_square worth 1/2 or `algebra/nothing_here`? And **Sum of two integers**?")
                box.press("Enter")
                said = dock.locator(".msg:not(.msg--you)", has_text="worth 1/2")
                expect(said.get_by_role("link", name="Open Expand a square")).to_have_attribute(
                    "href", re.compile(r"/questions/algebra/expand_a_square/expand_a_square\.xml$"), timeout=15_000)
                expect(said.get_by_role("link", name="Sum of two integers")).to_be_visible()
                expect(said).to_contain_text("Is Expand a square worth 1/2 or algebra/nothing_here?")
                expect(dock.get_by_label("Message to the Guide")).to_be_focused()   # sent with the button too (issue #61)
                run.shot("chat-question")
            run.check("chat: the panel survives a page change, Sees: follows the page, the note goes with the message", chat_follows_the_pages)

            def chat_draws_a_table_and_takes_a_document():
                """2026-12-28: a report's table was bars and dashes; an attached PDF was refused in a line nobody read."""
                dock = page.locator(".chat-dock")
                dock.locator("input[type=file]").set_input_files({"name": "notes.txt", "mimeType": "text/plain", "buffer": b"Exercise 1: expand (x+2)^2."})
                expect(dock.locator(".chip--file", has_text="notes.txt")).to_be_visible(timeout=10_000)
                expect(dock.locator(".field-error")).to_have_count(0)
                box = dock.get_by_label("Message to the Guide")
                box.fill("Look:\n\n| Question | $x^2$ |\n|---|---|\n| One | costs $5 and $6 |\n\nThat is all.")
                box.press("Enter")
                table = dock.locator(".msg:not(.msg--you) table").last
                expect(table.locator("tbody td")).to_have_text(["One", "costs $5 and $6"], timeout=15_000)
                expect(table.locator("thead math")).to_have_count(1, timeout=10_000)
            run.check("chat: a table and $maths$ are drawn, and an attached document joins the materials", chat_draws_a_table_and_takes_a_document)

            def chat_students_after_lightning():
                """2026-12-28: a question written at once is tried afterwards; doubts on the marking show, ticked, the rest is folded."""
                dock = page.locator(".chat-dock")
                box = dock.get_by_label("Message to the Guide")
                box.fill("tried:")
                box.press("Enter")
                found = dock.get_by_role("group", name="What the practice students found")
                expect(found).to_have_count(1, timeout=15_000)   # one row, not one for "trying" and one for "tried"
                expect(dock.get_by_text("are trying it now")).to_have_count(0)
                expect(found.locator("input[type=checkbox]")).to_have_count(2)
                expect(found.get_by_role("checkbox").first).to_be_checked()
                expect(found.get_by_text("It says the same thing twice.")).to_be_hidden()
                run.shot("chat-students-tried")
                found.get_by_role("button", name="Put right what is ticked").click()
                expect(dock.locator(".msg--you").last).to_contain_text("x^2+4*x+4", timeout=15_000)
                expect(dock.locator(".msg--you").last).not_to_contain_text("same thing twice")
                expect(found.get_by_role("button", name="Put right what is ticked")).to_have_count(0)
            run.check("chat: what the practice students found after Quick, sent back with one click", chat_students_after_lightning)

            def chat_hide_and_show():
                full = page.locator(".chat-dock:not(.chat-dock--rail)")
                full.get_by_label("Message to the Guide").fill("half a thought")
                page.locator("[data-kept='chat']").evaluate("n => { n.__mark = 'kept'; }")
                # On Questions the X folds the chat to the rail (2026-10-31), which says the Concierge waits for you.
                full.get_by_role("button", name="Narrow the chat").click()
                expect(page.locator(".chat-rail.is-waiting")).to_be_visible()
                page.locator(".chat-rail").click()
                expect(full).to_be_visible()
                assert page.locator("[data-kept='chat']").evaluate("n => n.__mark ?? null") == "kept", "the rail drew the chat again"
                expect(full.get_by_label("Message to the Guide")).to_have_value("half a thought")
                # One way to it: the top bar has no Chat of its own (Michele, 2026-12-31).
                expect(page.locator(".topbar").get_by_role("button", name=re.compile("^Chat"))).to_have_count(0)
                full.get_by_label("Message to the Guide").fill("")
            run.check("chat: the rail keeps the same panel, the text being typed, and says who waits", chat_hide_and_show)

            def chat_in_own_window():
                # Issue #18: the same chat moves into a window of its own and back, not a copy.
                dock = page.locator(".chat-dock")
                # A transcript longer than the window, so where it is scrolled to counts (issue #62).
                dock.get_by_label("Message to the Guide").fill("A long one. " + "Many words here. " * 120)
                dock.get_by_label("Message to the Guide").press("Enter")
                expect(dock.locator(".msg", has_text="You said: A long one.")).to_be_visible(timeout=15_000)
                log = dock.locator(".assistant__body")
                # How far the transcript is from its newest line, and how much of it is out of sight.
                below = "b => [b.scrollHeight - b.clientHeight - b.scrollTop, b.scrollHeight - b.clientHeight]"
                # Within 3 s, not at the instant the line shows: the reply's rows may still be drawing (2026-12-03:
                # measured once, it failed in three runs out of four while the chat sat at its newest line).
                for _ in range(30):
                    if log.evaluate(below)[0] < 2:
                        break
                    page.wait_for_timeout(100)
                else:
                    raise AssertionError(f"the chat didn't follow its newest line: {log.evaluate(below)}")
                dock.get_by_label("Message to the Guide").fill("typed before the move")
                page.locator("[data-kept='chat']").evaluate("n => { n.__mark = 'kept'; }")
                with page.expect_popup() as opened:
                    dock.get_by_role("button", name="Open the chat in its own window").click()
                win = opened.value
                box = win.get_by_label("Message to the Guide")
                expect(box).to_have_value("typed before the move")
                assert win.locator("[data-kept='chat']").evaluate("n => n.__mark ?? null") == "kept", "the chat was drawn again in its window"
                expect(win).to_have_title("Chat · Stand-in bank")
                # Issue #62: the window holds the chat and no blank page below it, and the transcript is still at its
                # newest line (the move started it again at the top, and the next line jumped it down from there).
                assert win.evaluate("document.documentElement.scrollHeight <= innerHeight + 1"), "the chat's window scrolls past the chat"
                win.wait_for_function("""() => { const b = document.querySelector('.assistant__body');
                    return b.scrollHeight > b.clientHeight + 100 && b.scrollHeight - b.clientHeight - b.scrollTop < 2; }""", polling=100, timeout=3_000)
                # The page takes the whole width; a line floats in the corner.
                expect(page.get_by_text("The chat is in its own window.")).to_be_visible()
                main_box = page.locator("main").bounding_box()
                assert main_box["width"] > 1400, main_box
                run.shot("chat-own-window-page")
                if shots:
                    win.screenshot(path=str(shots / "chat-own-window.png"))
                # Sending from the window; the menu closes on a click elsewhere in the window.
                box.fill("Sent from the window")
                box.press("Enter")
                expect(win.locator(".msg", has_text="You said: Sent from the window")).to_be_visible(timeout=15_000)
                expect(box).to_be_focused()   # the cursor stays in the box in the window too (issue #61)
                win.get_by_role("button", name="Conversations").click()
                expect(win.get_by_role("menuitem", name="Past conversations")).to_be_visible()
                box.click()  # elsewhere in the window (the head's New chat moved the menu over the log's corner)
                expect(win.get_by_role("menu")).to_have_count(0)
                # The app's page changes; the chat in the window follows what is on screen.
                page.locator(".brand").click()   # the last bank's Overview, since 2026-11-09
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank$"))   # / sends there: pressed before, Questions was left again
                page.get_by_role("link", name="Questions", exact=True).click()
                pick("Sum of two integers")
                expect(win.locator(".chat-sees")).to_contain_text("Sum of two integers")
                # Back into the app: the window closes, the same chat is in the dock with the text typed.
                box.fill("typed in the window")
                # Scrolled up to read, the transcript comes back to the same place, not to the top (issue #62).
                win.locator(".assistant__body").evaluate("b => { b.scrollTop = 120; }")
                win.wait_for_timeout(300)   # its scroll event
                win.get_by_role("button", name="Back into the app").click()
                expect(page.locator(".chat-dock .assistant")).to_be_visible()
                assert win.is_closed(), "Back into the app left the window open"
                page.wait_for_function("() => Math.abs(document.querySelector('.chat-dock .assistant__body').scrollTop - 120) <= 2", polling=100, timeout=3_000)
                expect(page.locator(".chat-dock").get_by_label("Message to the Guide")).to_have_value("typed in the window")
                assert page.locator("[data-kept='chat']").evaluate("n => n.__mark ?? null") == "kept", "the chat was drawn again on its way back"
                # Closing the window also brings it back. Reopened at once on purpose: the first
                # window's watcher (every 0.5 s) once closed the next window (shell/Keep.tsx, bringBack's `from`).
                with page.expect_popup() as opened:
                    page.locator(".chat-dock").get_by_role("button", name="Open the chat in its own window").click()
                win = opened.value
                expect(win.get_by_label("Message to the Guide")).to_be_visible()
                win.close()
                expect(page.locator(".chat-dock").get_by_label("Message to the Guide")).to_have_value("typed in the window")
                expect(page.get_by_text("The chat is in its own window.")).to_have_count(0)
                page.locator(".chat-dock").get_by_label("Message to the Guide").fill("")
            run.check("chat: its own window, the same chat moved there and back (issue #18)", chat_in_own_window)

            def chat_quiet_through_reconnections():
                # The server closes each events stream on purpose (every STANDIN_STREAM_SECONDS here,
                # 5 minutes for real) and the browser reopens it within a second: that routine gap is
                # never "Reconnecting", even with no event coming (the Concierge waits; an agent thinks).
                dock = page.locator(".chat-dock")
                expect(dock.locator(".msg--you").last).to_be_visible()
                banner = page.get_by_text("Reconnecting to the server")
                deadline = time.time() + 2.5 * STANDIN_STREAM_SECONDS
                while time.time() < deadline:
                    assert banner.count() == 0, "a routine reconnection showed Reconnecting"
                    page.wait_for_timeout(200)
            run.check("chat: no Reconnecting through the server's routine reconnections", chat_quiet_through_reconnections)

            def chat_after_reload():
                page.reload()
                dock = page.locator(".chat-dock")
                expect(dock).to_be_visible()  # open stays open
                expect(dock.locator(".msg--you").first).to_contain_text("Which questions need work?", timeout=15_000)
                expect(dock.locator(".msg", has_text="You said: Is this one fine?")).to_be_visible(timeout=15_000)
                dock.get_by_role("button", name="Conversations").click()
                expect(page.get_by_role("menuitem", name="New chat")).to_have_count(0)   # New chat is in the head only
                page.get_by_role("menuitem", name="Past conversations").click()
                past = dock.get_by_role("region", name="Past conversations")
                expect(past.get_by_role("button", name=re.compile("Which questions need work"))).to_be_visible(timeout=15_000)
                past.get_by_role("button", name="Back").click()
                expect(dock.locator(".msg--you").first).to_be_visible()
                # The app opened anew (a new tab: nothing remembered) starts as the rail, with an empty
                # chat behind it, not inside the newest conversation nor on the list of past ones
                # (Michele, 2026-10-31; the list first was 2026-10-23's); the list is one menu away.
                # A running one would open by itself (its Stop in sight): end the Concierge's sitting first.
                end_the_run()
                expect(page.locator(".run-pill")).to_have_count(0, timeout=15_000)
                fresh = context.new_page()
                fresh.goto(base + "/banks/Stand-in%20empty%20bank/questions")
                expect(fresh.locator(".chat-rail")).to_be_visible(timeout=15_000)
                # "Tell the chat what you need" opens the chat in full, the cursor in its box (S1's note 5).
                fresh.get_by_role("region", name="Your first question").get_by_role("button", name="Tell the chat what you need").click()
                expect(fresh.locator(".chat-past")).to_have_count(0)
                expect(fresh.locator("#composer")).to_be_focused()
                # Opened in full, it stays so on the next page of this sitting of the app.
                fresh.goto(base + "/banks/Stand-in%20bank/questions")
                expect(fresh.locator(".chat-rail")).to_have_count(0)
                expect(fresh.locator(".chat-dock .msg--you")).to_have_count(0)
                fresh.locator(".chat-dock").get_by_role("button", name="Conversations").click()
                fresh.get_by_role("menuitem", name="Past conversations").click()
                listed = fresh.locator(".chat-dock").get_by_role("region", name="Past conversations")
                listed.get_by_role("button", name=re.compile("Which questions need work")).first.click()
                expect(fresh.locator(".chat-dock .msg--you").first).to_contain_text("Which questions need work?", timeout=15_000)
                fresh.close()
            run.check("chat: a reload comes back to the same conversation; Past conversations lists it; a new start is the rail", chat_after_reload)

            # --- Remembering (issue #13): the stand-in Concierge calls the real remember_rule; the
            # chat shows the notice, See rules opens the layer, Undo puts it back. ---
            def chat_remember():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                dock = page.locator(".chat-dock")
                box = dock.get_by_label("Message to the Guide")
                box.fill("remember: Show every step of the worked solution.")
                box.press("Enter")
                notice = dock.locator(".rule-notice")
                expect(notice).to_contain_text("Saved to My rules: Show every step of the worked solution.", timeout=20_000)
                run.shot("chat-rule-saved")
                notice.get_by_role("link", name="See rules").click()
                expect(page.get_by_role("textbox", name="My rules")).to_have_value(
                    re.compile("Show every step of the worked solution"), timeout=15_000)
                page.locator(".chat-dock .rule-notice").get_by_role("button", name="Undo").click()
                expect(page.locator(".chat-dock .rule-notice")).to_contain_text("Undone", timeout=15_000)
                page.reload()
                expect(page.get_by_role("textbox", name="My rules")).not_to_have_value(
                    re.compile("Show every step"), timeout=15_000)
            run.check("chat: an assistant saves a rule, the notice opens it, Undo puts it back", chat_remember)

            # --- The agents move the screen when asked (issue #6 point 2, 2026-10-22): any page, back;
            # the stand-in Concierge's "show: {...}" calls the real show_page tool. ---
            def chat_moves_the_screen():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                dock = page.locator(".chat-dock")
                box = dock.get_by_label("Message to the Guide")

                def ask(target, url):
                    # Send waits for the answer: the screen can move before the turn ends, and an Enter
                    # pressed then is dropped (the flaky failure of 2026-10-30).
                    expect(dock.get_by_role("button", name="Send")).to_be_enabled(timeout=20_000)
                    box.fill("show: " + target)
                    box.press("Enter")
                    expect(page).to_have_url(re.compile(url), timeout=20_000)

                ask('{"page": "drafts"}', r"/banks/Stand-in%20bank/drafts$")
                expect(dock.get_by_text("Showing the In progress page")).to_be_visible()
                ask('{"page": "settings", "section": "banks"}', r"/settings/banks$")
                ask('{"page": "question", "bank_name": "Stand-in bank", '
                    '"relative_path": "algebra/sum_of_two_integers/sum_of_two_integers.xml"}',
                    r"/questions/algebra/sum_of_two_integers/sum_of_two_integers\.xml$")
                # Its "Showing the question <path>" line breaks the long path inside the chat (tester, 2026-12-04:
                # it ran past the panel's right edge, cut off).
                showing = dock.locator(".status-line", has_text="“sum of two integers”").last
                expect(showing).to_be_visible(timeout=20_000)
                assert showing.evaluate("l => l.scrollWidth <= l.clientWidth + 1"), "the Showing line runs past the chat's edge"
                ask('{"page": "back"}', r"/settings/banks$")
                # A name the bank doesn't have: the agent hears why, the screen stays.
                expect(dock.get_by_role("button", name="Send")).to_be_enabled(timeout=20_000)
                box.fill('show: {"page": "question", "bank_name": "Stand-in bank", "relative_path": "nope.xml"}')
                box.press("Enter")
                expect(dock.locator(".msg").last).to_contain_text("no question at 'nope.xml'", timeout=20_000)
                expect(page).to_have_url(re.compile(r"/settings/banks$"))
                # A reload doesn't follow the earlier moves again.
                page.goto(base + "/banks/Stand-in%20bank/materials")
                page.wait_for_timeout(3000)
                expect(page).to_have_url(re.compile(r"/materials$"))
            run.check("chat: an agent moves the screen to any page and back, when asked (issue #6)", chat_moves_the_screen)

            def widths_adjustable():
                # The chat's and the editor preview's widths (2026-10-23): dragged, remembered, Home resets.
                page.goto(base + "/banks/Stand-in%20bank/questions")
                dock = page.locator(".chat-dock")
                before = dock.bounding_box()["width"]
                handle = page.get_by_role("separator", name="Chat width")
                # A screen reader hears the width and its limits (the walk round, 2026-10-30).
                assert abs(int(handle.get_attribute("aria-valuenow")) - before) < 3, handle.get_attribute("aria-valuenow")
                assert handle.get_attribute("aria-valuemin") == "300" and int(handle.get_attribute("aria-valuemax")) > 300
                box = handle.bounding_box()
                page.mouse.move(box["x"] + 5, box["y"] + 200)
                page.mouse.down()
                page.mouse.move(box["x"] - 150, box["y"] + 200, steps=5)
                page.mouse.up()
                wider = dock.bounding_box()["width"]
                assert wider > before + 100, (before, wider)
                page.wait_for_timeout(200)  # the handle's number follows the panel's new width
                assert abs(int(handle.get_attribute("aria-valuenow")) - wider) < 2, (handle.get_attribute("aria-valuenow"), wider)
                page.reload()
                expect(page.locator(".chat-dock")).to_be_visible()
                assert abs(page.locator(".chat-dock").bounding_box()["width"] - wider) < 3, "the width is remembered"
                page.get_by_role("separator", name="Chat width").focus()
                page.keyboard.press("Home")
                assert abs(page.locator(".chat-dock").bounding_box()["width"] - before) < 3, "Home goes back to the usual width"
                page.goto(base + "/banks/Stand-in%20bank/edit/algebra/expand_a_square/expand_a_square.xml")
                side = page.locator(".editor__side")
                expect(side).to_be_visible(timeout=15_000)
                start = side.bounding_box()["width"]
                page.get_by_role("separator", name="Preview width").focus()
                for _ in range(4):
                    page.keyboard.press("ArrowLeft")
                assert side.bounding_box()["width"] > start + 60, (start, side.bounding_box()["width"])
                page.keyboard.press("Home")
            run.check("chat and preview: their widths can be changed, and are remembered", widths_adjustable)

            def in_progress_link():
                # In progress and Issues are places in the top bar (2026-11-09): no To do, no tab strip
                # under the bar on them (nor Agents).
                page.goto(base + "/banks/Stand-in%20bank/questions")
                top = page.locator(".topbar")
                expect(top.get_by_role("link", name=re.compile("^To do"))).to_have_count(0)
                expect(top.get_by_role("link", name="Agents")).to_have_count(0)
                places().get_by_role("link", name=re.compile("^In progress")).click()
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank/drafts$"))
                expect(places().get_by_role("link", name=re.compile("^In progress"))).to_have_attribute("aria-current", "page")
                expect(page.locator(".area-tabs")).to_have_count(0)
                expect(page.locator("tbody").get_by_role("link", name="See it").first).to_be_visible(timeout=15_000)
                run.shot("in-progress")
            run.check("In progress: a place in the top bar, no To do and no tabs under the bar", in_progress_link)

            def lists_follow_github_and_lead_back_to_a_batch():
                # Michele, 2026-10-28: a batch made its issues and drafts on the server, out of the page's
                # sight; In progress and Issues showed what they first read until the app was closed, and
                # nothing led back to the batch's page. Here the issues are made past the page (its API
                # straight), and the places are moved between inside the app, never reloaded.
                api = base + "/api/banks/Stand-in%20bank/requests"
                nav = places()
                page.goto(base + "/banks/Stand-in%20bank/requests")
                expect(page.locator("main")).not_to_contain_text("Two questions, as a batch", timeout=15_000)
                parent = page.request.post(api, data={"title": "Two questions, as a batch"}).json()["number"]
                for title in ("Batch question one", "Batch question two"):
                    page.request.post(api, data={"title": title, "parent": parent})
                assert page.request.post(f"{api}/{parent}/batch").ok
                page.wait_for_timeout(5500)  # past FRESH_MS (work/workData.ts)
                nav.get_by_role("link", name=re.compile("^In progress")).click()
                batches = page.get_by_role("region", name="Batches")
                expect(batches.get_by_role("link", name="Two questions, as a batch")).to_be_visible(timeout=15_000)
                nav.get_by_role("link", name=re.compile("^Issues")).click()
                expect(page.get_by_role("link", name="Two questions, as a batch")).to_be_visible(timeout=15_000)
                nav.get_by_role("link", name=re.compile("^In progress")).click()
                page.get_by_role("region", name="Batches").get_by_role("link", name="Two questions, as a batch").click()
                expect(page).to_have_url(re.compile(rf"/requests/{parent}/batch$"))
            run.check("In progress and Issues read GitHub again when shown; a batch still going leads back to its page",
                      lists_follow_github_and_lead_back_to_a_batch)

            # --- Step 8 (issue #13): the stand-in Concierge calls the real edit_instructions on the
            # person's own copy of a part; the Agents page open beside it follows; Undo puts it back. ---
            def chat_edit_instructions():
                page.goto(base + "/agents?agent=planner&part=planner%2F3_talk.md")
                talk = page.get_by_role("textbox", name="Talk")
                expect(talk).to_have_value(re.compile("Never use the user's name"), timeout=15_000)
                box = page.locator(".chat-dock").get_by_label("Message to the Guide")
                box.fill("instructions: planner/3_talk.md | Never use the user's name. | Use the user's first name.")
                box.press("Enter")
                notice = page.locator(".chat-dock .rule-notice").filter(has_text="Changed your copy of Planner: Talk")
                expect(notice).to_be_visible(timeout=20_000)
                expect(talk).to_have_value(re.compile("Use the user's first name"), timeout=15_000)
                expect(page.get_by_text("Your copy", exact=True)).to_be_visible()
                notice.get_by_role("button", name="Undo").click()
                expect(notice).to_contain_text("Undone", timeout=15_000)
                page.reload()
                expect(page.get_by_role("textbox", name="Talk")).to_have_value(re.compile("Never use the user's name"), timeout=15_000)
            run.check("chat: an assistant changes your copy of a part, the page follows, Undo puts it back", chat_edit_instructions)

            # The Rules page open while the assistant saves from the chat: the page follows,
            # keeps what the person is typing, and its Save never wipes the assistant's rule.
            def rules_follow_the_chat():
                page.goto(base + "/banks/Stand-in%20bank/rules?layer=mine")
                mine = page.get_by_role("textbox", name="My rules")
                expect(mine).to_be_visible(timeout=15_000)
                box = page.locator(".chat-dock").get_by_label("Message to the Guide")
                box.fill("remember: Number the steps of the solution.")
                box.press("Enter")
                expect(mine).to_have_value(re.compile("Number the steps of the solution"), timeout=20_000)
                mine.fill("Typed on the page.")
                box.fill("remember: Keep the feedback short.")
                # Save only after the page has read the layers again (the chat's save makes it): that is
                # when Save used to send the new rule as what it opened, and the typed text replaced it.
                # Without this wait the check raced the read and passed or failed by luck (build 1).
                reread = lambda r: r.request.method == "GET" and r.url.endswith("/rules")  # noqa: E731
                with page.expect_response(reread, timeout=20_000):
                    box.press("Enter")
                expect(page.locator(".chat-dock .rule-notice").last).to_contain_text("Keep the feedback short", timeout=20_000)
                expect(mine).to_have_value("Typed on the page.")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.locator(".field-error")).to_contain_text("an assistant may have saved one", timeout=15_000)
                # The refusal is this check's point: the browser logs its 409 as an error. Only that one is expected.
                run.errors[:] = [e for e in run.errors if "status of 409" not in e]
            run.check("rules: the page follows the chat's saves, keeps what you type, never saves over them", rules_follow_the_chat)

            # --- Reports (issue #13 milestone 3): the stand-in Concierge calls the real report_problem on the
            # stand-in's GitHub; filed by default, the chat shows its number and link, Close it closes it. ---
            def chat_report():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                box = page.locator(".chat-dock").get_by_label("Message to the Guide")
                box.fill("report: The preview loses the plot after Start again")
                box.press("Enter")
                row = page.locator(".chat-dock .rule-notice", has_text="Reported to the project as")
                expect(row).to_contain_text("The preview loses the plot after Start again", timeout=20_000)
                expect(row.get_by_role("link", name=re.compile(r"^#9\d\d$"))).to_have_attribute("href", re.compile(r"/issues/9\d\d$"))
                run.shot("chat-report-filed")
                row.get_by_role("button", name="Close it").click()
                expect(row).to_contain_text("(closed)", timeout=15_000)
            run.check("chat: a problem reported to the project by default, its link, Close it", chat_report)

            # --- The plan editor (issue #6 part B): a question's plan by hand, and following the Planner ---
            def plan_none():
                page.goto(base + "/banks/Stand-in%20bank/plan/algebra/sum_of_two_integers/sum_of_two_integers.xml")
                expect(page.get_by_text("This question has no plan")).to_be_visible(timeout=15_000)
                expect(page.locator("main .btn--primary")).to_have_text(["Plan it with the AI"])
                expect(page.locator(".next-head").get_by_role("link", name="Plan it with the AI")).to_have_attribute(
                    "href", re.compile(r"/new\?change="))
            run.check("plan: no plan offers Plan it with the AI", plan_none)

            def plan_by_hand():
                page.goto(base + "/banks/Stand-in%20bank/questions")
                pick("Derivative of a polynomial")
                # Its plan is in the question's "..." menu now.
                page.get_by_role("button", name="More for this question").click()
                page.get_by_role("menuitem", name="Its plan").click()
                expect(page).to_have_url(re.compile(r"/plan/calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial\.xml$"))
                expect(page.get_by_role("heading", level=1)).to_have_text("Derivative of a polynomial")
                expect(page.locator(".plan-page .ed-sec")).to_have_count(8)
                expect(page.locator(".editor-head .badge")).to_have_text("In your bank")
                titles = [t.strip() for t in page.locator(".ed-sec__title").all_inner_texts()]
                assert titles[:4] == ["What it's for", "How it's built", "What changes", "How it's marked"], titles
                page.locator(".ed-sec", has=page.locator(".ed-sec__title", has_text="What changes")).locator("summary").click()
                box = page.get_by_role("textbox", name="What changes", exact=True)
                box.fill(box.input_value().replace("2 to 5", "2 to 9"))
                expect(page.locator(".editor-head .badge")).to_have_text("Your edit · not saved yet")
                expect(page.locator(".chat-dock .chat-sees")).to_contain_text("Derivative of a polynomial, its plan, not saved")
                run.shot("plan-editing")
                if args.axe:
                    run.axe("plan")
                page.get_by_role("button", name="Save", exact=True).click()
                expect(page.locator(".editor-head .next-bar")).to_contain_text("Saved on the draft.", timeout=30_000)
                expect(page.locator(".editor-head .next-bar").get_by_role("button", name="Build it with the AI")).to_be_visible()
                expect(page).to_have_url(re.compile(r"\?branch="))  # the bank's plan saved: a draft now
                expect(page.locator(".editor-head .badge")).to_have_text("On the draft · not in your bank yet")
                page.reload()
                page.locator(".ed-sec", has=page.locator(".ed-sec__title", has_text="What changes")).locator("summary").click()
                expect(page.get_by_role("textbox", name="What changes", exact=True)).to_have_value(re.compile("2 to 9"))
            run.check("plan: a question's plan as sections, edited, saved as a draft", plan_by_hand)

            def plan_follows_the_planner():
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")   # earlier checks picked Write it myself, which is remembered
                page.get_by_label("What question do you want?").fill("Students factorise a monic quadratic with two whole-number roots")
                plan_first(page)
                expect(page).to_have_url(re.compile(r"/ai/[0-9a-f]+$"))
                expect(page.get_by_role("button", name="Build it")).to_be_visible(timeout=30_000)
                expect(page.get_by_text("The Planner saved the plan.")).to_be_visible()  # its save_plan_draft
                # The AI page's head has no Plan button now: Edit the plan is on its plan card.
                # Beside the fold, not inside its summary (a link inside a summary: the walk round, 2026-10-30).
                expect(page.locator(".plan-card > summary a, .plan-card > summary button")).to_have_count(0)
                page.locator(".plan-card-wrap").get_by_role("link", name="Edit the plan").click()
                expect(page).to_have_url(re.compile(r"/plan/.*\?branch="))
                expect(page.locator(".plan-page .ed-sec")).to_have_count(8, timeout=15_000)
                dock = page.locator(".chat-dock")
                expect(dock).to_be_visible()  # the chat stays on the right
                section = lambda label: page.locator(".ed-sec", has=page.locator(".ed-sec__title", has_text=label))  # noqa: E731
                expect(page.locator(".editor-head .next-head")).to_contain_text("The Planner works on this plan with you")
                section("What changes").locator("summary").click()
                box = page.get_by_role("textbox", name="What changes", exact=True)
                box.fill(box.input_value() + " Mine, saved.")
                page.get_by_role("button", name="Save", exact=True).click()
                saved = page.locator(".editor-head .next-bar")
                expect(saved).to_contain_text("Saved on the draft. The Planner sees it with your next message.", timeout=30_000)
                expect(saved.get_by_role("link", name="Carry on with the AI")).to_have_attribute("href", re.compile(r"/ai/[0-9a-f]+$"))
                expect(dock.get_by_text("You saved the plan.")).to_be_visible()
                # Unsaved edits when Build it is pressed: the saved plan is built word for word (2026-12-30), and what was typed stays.
                section("How it's marked").locator("summary").click()
                marked = page.get_by_role("textbox", name="How it's marked", exact=True)
                marked.fill(marked.input_value() + " Mine, not saved.")
                dock.get_by_role("button", name="Build it").click()
                expect(dock.get_by_role("region", name="The Planner's plan")).to_contain_text("Mine, saved.", timeout=30_000)
                expect(marked).to_have_value(re.compile("Mine, not saved"))
                page.get_by_role("button", name="All back to last save").click()
                expect(dock.get_by_role("link", name="Edit the plan")).to_be_visible(timeout=15_000)
                end_the_run()
                expect(page.locator(".run-pill")).to_have_count(0, timeout=30_000)
            run.check("plan: the Planner's draft opens, a hand save is heard, its change while editing asks", plan_follows_the_planner)

            # --- In progress (2026-10-23): where a draft stands (its page on the draft, the preview
            # saying so, its plan), then Add to bank after a warning. Last: it ends a draft. ---
            def draft_stands_and_merges():
                # The draft start_by_hand saved a question into (the AI author's is still an empty stub).
                page.goto(base + "/banks/Stand-in%20bank/drafts")
                row = page.locator("tbody tr", has_text="Diagonalise")
                # Yours, so it is a row with its own step, once (2026-12-28): no card above says it again.
                expect(row.get_by_role("link", name="See it")).to_be_visible(timeout=15_000)
                expect(page.locator(".work-card", has_text="Diagonalise")).to_have_count(0)
                row.get_by_role("link", name="See it").click()
                expect(page).to_have_url(re.compile(r"\?v=draft$"))
                expect(page.locator(".preview-frame__bar .badge")).to_have_text("Draft · not in your bank yet", timeout=15_000)
                # A hand draft: Add to bank on its page, and its road (Write by hand done, Check now).
                expect(page.locator("main").get_by_role("button", name="Add to bank")).to_be_visible()
                expect(page.get_by_role("list", name="Where this question is")).to_have_count(0)   # no plan: nothing says it is still to check
                expect(page.locator("main .btn--primary:visible")).to_have_count(1)
                run.shot("draft-stands")
                # The draft's own Moodle file, and Discard under the three dots, asked about once (2026-12-28).
                with page.expect_download() as got:
                    page.locator("main").get_by_role("button", name="Download for Moodle").click()
                assert got.value.suggested_filename.endswith(".xml"), got.value.suggested_filename
                expect(page.get_by_role("dialog", name=re.compile("^Downloaded"))).to_be_visible()   # it opens after the file
                page.keyboard.press("Escape")
                # What came in from Moodle is compared with what goes back, by itself (T28, 2026-12-30).
                page.route("**/moodle-export/compared", lambda r: r.fulfill(json={"same": ["a/a.xml", "b/b.xml"], "made_here": 1, "changed": [
                    {"path": "c/Power_rule/Power_rule.xml", "others": ["tags"], "parts": [{"name": "question text", "how": "changed",
                     "lines": [["-", "<p>Derive it.</p>"], ["+", "<p>Differentiate it.</p>"]]}]}]}))
                with page.expect_download():
                    page.locator("main").get_by_role("button", name="Download for Moodle").click()
                since = page.get_by_role("region", name="Since they came in from Moodle")
                expect(since).to_contain_text("2 questions as they came in from Moodle, 1 changed since, 1 made here.")
                since.locator("summary").click()
                expect(since).to_contain_text("Also different: tags.")
                run.shot("downloaded-compared")
                page.unroute("**/moodle-export/compared")
                page.keyboard.press("Escape")
                page.get_by_role("button", name="More for this question").click()
                page.get_by_role("menuitem", name="Discard…").click()
                sure = page.get_by_role("alertdialog", name="Discard the draft?")
                expect(sure).not_to_contain_text("branch")
                sure.get_by_role("button", name="Cancel").click()
                page.goto(base + "/banks/Stand-in%20bank/drafts")
                row = page.locator("tbody tr", has_text="Diagonalise")
                expect(row).to_have_count(1, timeout=15_000)
                # A draft whose question has no text yet ("Double a number", from the hand road): it closes no
                # issue and nobody else is on it, so Add to bank asks only community or private (once a bank); the
                # refusal shows in its row, inside its cell (in 2026-10-30's first build the
                # dialog took the cell's no-wrap and ran past it).
                empty = page.locator("tbody tr", has_text="Double a number")
                empty.get_by_role("button", name="Add to bank").click()
                confirm_add_private(page)
                refusal = empty.get_by_role("alert")
                expect(refusal).to_contain_text("“Double a number” needs its text", timeout=30_000)
                inside = refusal.evaluate("e => { const cell = e.closest('td').getBoundingClientRect(); const r = e.getBoundingClientRect();"
                                          " return r.right <= cell.right + 1 && r.left >= cell.left - 1; }")
                assert inside, "the refusal runs past its cell"
                run.errors[:] = [e for e in run.errors if "status of 422" not in e]   # the refusal is the point
                # The Diagonalise draft closes its issue, so Add to bank does ask, once.
                row.get_by_role("button", name="Add to bank").click()
                dialog = page.get_by_role("alertdialog", name="Add this to your bank?")
                expect(dialog).to_contain_text("If STACK's check doesn't pass, nothing changes")
                expect(dialog).to_contain_text("It closes issue #")
                dialog.get_by_role("button", name="Add to bank").click()
                bar = page.locator("main#main .next-bar")
                expect(bar).to_contain_text("“Diagonalise a symmetric 3x3 matrix” is now in your bank.", timeout=30_000)
                expect(bar.get_by_role("button", name="Download for Moodle")).to_be_visible()
                # Its row goes. (Counted as "one row fewer" until 2026-12-03, which failed whenever another check's
                # Planner made a draft meanwhile: In progress reads the list again each time it is shown.)
                expect(row).to_have_count(0, timeout=15_000)
            run.check("in progress: a draft's page shows the draft, and Add to bank puts it in the bank after a warning", draft_stands_and_merges)

            # --- Managing the bank by hand (2026-10-23): tick a question, move it to a new category
            # (one PR, merged at once), then delete it from its page's menu. ---
            def movable(category):
                """
                A question the server would move: no draft open on it, and in no quiz or quiz draft (since
                2026-10-30 the stand-in starts with the quiz draft "Algebra warm-up", which holds "Expand a
                square", and a move is refused for a question a quiz draft uses). Asked of the server's own
                check, so the next guard it gains doesn't break this.
                """
                listed = page.request.get(base + "/api/banks/Stand-in%20bank/questions").json()["questions"]
                for q in listed:
                    if q["open_branches"] or not q["title"]:
                        continue
                    check = page.request.post(base + "/api/banks/Stand-in%20bank/manage/check",
                                              data={"action": "move", "paths": [q["path"]], "category": category}).json()
                    if not check.get("refusals"):
                        return q
                raise AssertionError("no question the server would move")

            def move_and_delete():
                free = movable("moved here")
                page.goto(base + "/banks/Stand-in%20bank/questions")
                open_categories()
                page.get_by_role("checkbox", name=f"Tick {free['title']}", exact=True).check()
                bar = page.get_by_role("region", name="Ticked questions")
                expect(bar).to_contain_text("1 question")
                bar.get_by_role("button", name="Move to…").click()
                dialog = page.get_by_role("dialog", name="Move the question")
                dialog.get_by_label("Move to").select_option(label="A new category…")
                # Its example is one the bank takes; a category's name can hold spaces (Michele, 2026-12-04).
                example = dialog.get_by_label("The new category").get_attribute("placeholder")
                dialog.get_by_label("The new category").fill(example)
                expect(dialog.get_by_role("button", name="Move", exact=True)).to_be_enabled(timeout=15_000)
                dialog.get_by_label("The new category").fill("moved here")
                dialog.get_by_role("button", name="Move", exact=True).click()
                expect(page.get_by_text("The question was moved to moved here.")).to_be_visible(timeout=30_000)
                run.shot("bank-moved")
                open_categories()
                q(free["title"]).click()
                expect(page).to_have_url(re.compile(r"/questions/moved(%20| )here/"))
                page.get_by_role("button", name="More for this question").click()
                page.get_by_role("menuitem", name="Delete…").click()
                sure = page.get_by_role("alertdialog", name="Delete the question?")
                sure.get_by_role("button", name="Delete it").click()
                # Michele, 2026-12-03: the dialog doesn't wait for GitHub; the list shows the delete (work/deleting.ts).
                expect(sure).to_have_count(0, timeout=2_000)
                expect(page).to_have_url(re.compile(r"/banks/Stand-in%20bank/questions$"), timeout=5_000)
                # The delete itself takes as long as before (the old dialog waited up to 30 s for it), now in the background.
                expect(page.get_by_text(re.compile("deleted from the bank"))).to_be_visible(timeout=45_000)
            run.check("bank: a ticked question moved to a new category, then deleted from its page", move_and_delete)

            def tags_and_bring_back():
                """A tester tidying a collection could neither tag two at once nor get back what they had deleted (T38, 2026-12-30)."""
                free = movable("tagged")
                page.goto(base + "/banks/Stand-in%20bank/questions")
                open_categories()
                page.get_by_role("checkbox", name=f"Tick {free['title']}", exact=True).check()
                page.get_by_role("region", name="Ticked questions").get_by_role("button", name="Tags…").click()
                page.get_by_label("Tags to add").fill("exam, june")
                page.get_by_role("button", name="Save the tags").click()
                expect(page.get_by_role("dialog")).to_have_count(0, timeout=30_000)
                page.goto(base + "/banks/Stand-in%20bank/questions?q=june")
                expect(page.get_by_text("1 question found.")).to_be_attached(timeout=20_000)
                page.get_by_role("button", name="Deleted questions").click()
                gone = page.get_by_role("dialog").locator("li")
                expect(gone.first).to_be_visible(timeout=20_000)
                before = gone.count()
                run.shot("deleted-questions")
                gone.first.get_by_role("button", name="Bring it back").click()
                expect(gone).to_have_count(before - 1, timeout=30_000)
                page.get_by_role("button", name="Close").last.click()
            run.check("bank: tags on ticked questions, and a deleted question brought back", tags_and_bring_back)

            # --- Issues closed and deleted from the list, without opening them (Michele, 2026-12-03). ---
            def close_and_delete_issues_from_the_list():
                made = {title: page.request.post(base + "/api/banks/Stand-in%20bank/requests", data={"title": title}).json()["number"]
                        for title in ("Close me from the list", "Delete me from the list")}
                page.goto(base + "/banks/Stand-in%20bank/requests")
                closing = made["Close me from the list"]
                page.get_by_role("button", name=f"More for issue #{closing}").click()
                page.get_by_role("menuitem", name=re.compile("^Close: done")).click()
                expect(page.get_by_text(f"Issue #{closing} closed as done.")).to_be_visible(timeout=15_000)
                expect(page.get_by_role("link", name="Close me from the list")).to_have_count(0)
                deleting = made["Delete me from the list"]
                page.get_by_role("button", name=f"More for issue #{deleting}").click()
                page.get_by_role("menuitem", name="Delete…").click()
                sure = page.get_by_role("alertdialog", name="Delete the issue?")
                sure.get_by_role("button", name="Delete it").click()
                expect(sure).to_have_count(0, timeout=2_000)
                expect(page.get_by_text(f"Issue #{deleting} was deleted.")).to_be_visible(timeout=15_000)
                expect(page.get_by_role("link", name="Delete me from the list")).to_have_count(0)
            run.check("issues: one closed and one deleted from the list's ⋯, the dialog closing at once",
                      close_and_delete_issues_from_the_list)

            # --- A draft discarded from In progress's ⋯ (Michele, 2026-12-03). ---
            def discard_a_draft_from_in_progress():
                issue = page.request.post(base + "/api/banks/Stand-in%20bank/requests", data={"title": "A draft to throw away"}).json()["number"]
                made = page.request.post(base + f"/api/banks/Stand-in%20bank/requests/{issue}/start",
                                         data={"mode": "NEW", "name": "Discard me"})
                assert made.ok, made.text()
                page.goto(base + "/banks/Stand-in%20bank/drafts")
                page.get_by_role("button", name=re.compile(r"^More for the draft .*Discard me")).click()
                page.get_by_role("menuitem", name="Discard…").click()
                sure = page.get_by_role("alertdialog", name="Discard the draft?")
                sure.get_by_role("button", name="Discard it").click()
                expect(sure).to_have_count(0, timeout=2_000)
                expect(page.get_by_text(re.compile("The draft was discarded"))).to_be_visible(timeout=45_000)
                expect(page.locator("tbody tr").filter(has_text="Discard me")).to_have_count(0, timeout=15_000)
            run.check("in progress: a draft discarded from its row's ⋯, the dialog closing at once", discard_a_draft_from_in_progress)

            # --- The same from the chat (issue #31): the stand-in Concierge's "bank:" calls the real
            # apply_bank_change; the chat says it, and the bank page shows it without a refresh. ---
            def move_from_the_chat():
                free = movable("via-chat")
                page.goto(base + "/banks/Stand-in%20bank/questions")
                expect(page.get_by_text("via-chat")).to_have_count(0)
                box = page.locator(".chat-dock").get_by_label("Message to the Guide")
                box.fill('bank: {"bank_name": "Stand-in bank", "action": "move", "relative_paths": ["'
                         + free["path"] + '"], "category": "via-chat"}')
                box.press("Enter")
                expect(page.locator(".chat-dock").get_by_text("Moved 1 question to via-chat.")).to_be_visible(timeout=30_000)
                expect(page.locator(".qgroup__head", has_text="via-chat")).to_be_visible(timeout=15_000)
            run.check("chat: an assistant moves a question, the chat says so, the bank page follows (issue #31)", move_from_the_chat)

            # --- The quiz editor (2026-10-30): New quiz with a question and random ones, saved as a
            # draft; Edit moves a slot and a mark; the same name again shows its problem; Cancel asks. ---
            def quiz_editor():
                page.goto(base + "/banks/Stand-in%20bank/quizzes")
                page.get_by_role("link", name="New quiz").click()
                expect(page.get_by_role("heading", name="New quiz")).to_be_visible(timeout=15_000)
                page.get_by_label("Name").fill("Browser quiz")
                page.get_by_role("button", name="Questions from the bank").click()
                pick = page.get_by_role("group", name="Add questions from the bank")
                pick.get_by_role("list").get_by_role("checkbox").first.check(timeout=15_000)
                pick.get_by_role("button", name="Add 1 question").click()
                page.get_by_role("button", name="Random questions").click()
                page.get_by_label("How many", exact=True).fill("2")
                page.get_by_role("group", name="Add random questions").get_by_role("button", name="Add", exact=True).click()
                expect(page.locator(".quiz-slot")).to_have_count(2)
                page.get_by_role("button", name="Add page break").click()
                # Moodle's settings are folded on a new quiz (two testers, 2026-12-29).
                expect(page.get_by_label("How questions behave")).to_be_hidden()
                page.get_by_text("Dates, attempts and what students see").click()
                page.get_by_label("How questions behave").select_option("interactive")
                page.get_by_label("Attempts allowed").select_option("2")
                run.shot("quiz-editor-new")
                page.get_by_role("button", name="Make the quiz").click()
                expect(page).to_have_url(re.compile(r"/quizzes/browser-quiz$"), timeout=30_000)
                expect(page.locator("main#main .next-bar")).to_contain_text("is saved as a draft, not in your bank yet")
                expect(page.get_by_role("heading", name="Browser quiz")).to_be_visible()
                expect(page.get_by_text("Interactive with multiple tries")).to_be_visible()

                page.get_by_role("link", name="Edit", exact=True).click()
                expect(page.get_by_role("heading", name=re.compile("Edit .Browser quiz."))).to_be_visible(timeout=15_000)
                # The review options table isn't cut off (its last column was).
                wrap = page.locator(".table-wrap", has=page.locator("table.quiz-review"))
                assert wrap.evaluate("w => w.scrollWidth <= w.clientWidth"), "the review options are cut off"
                # The move must hold: a second read of the quiz (the development build runs every effect
                # twice) used to land after it and put the slots back (2026-10-30).
                page.get_by_role("button", name="Move slot 2 up").click()
                page.get_by_label("Mark for slot 3").fill("3")
                page.get_by_role("button", name="Save the change").click()
                expect(page).to_have_url(re.compile(r"/quizzes/browser-quiz$"), timeout=30_000)
                expect(page.locator("table.dtable").first.locator("tbody tr").last).to_contain_text("3")
                run.shot("quiz-editor-saved")

                page.goto(base + "/banks/Stand-in%20bank/new-quiz")
                page.get_by_label("Name").fill("Browser quiz")
                page.get_by_role("button", name="Make the quiz").click()
                expect(page.get_by_text(re.compile("already exists"))).to_be_visible(timeout=30_000)
                # The refusal is the point: the browser logs its 422 as an error. Only that one is expected.
                run.errors[:] = [e for e in run.errors if "status of 422" not in e]
                page.get_by_role("button", name="Cancel").click()
                leave = page.get_by_role("dialog", name="You have unsaved changes")
                expect(leave).to_be_visible()
                leave.get_by_role("button", name="Throw them away").click()
                expect(page).to_have_url(re.compile(r"/quizzes$"))
            run.check("quizzes: the editor makes a quiz, changes it on its draft, shows a problem, asks before leaving",
                      quiz_editor)

            # --- The chat opens a quiz and its editor (2026-10-30), by the quiz's name. ---
            def chat_opens_a_quiz():
                page.goto(base + "/banks/Stand-in%20bank/quizzes")
                dock = page.locator(".chat-dock")
                box = dock.get_by_label("Message to the Guide")
                send = dock.get_by_role("button", name="Send")
                expect(send).to_be_enabled(timeout=20_000)
                box.fill('show: {"page": "quiz", "bank_name": "Stand-in bank", "quiz": "Browser quiz"}')
                box.press("Enter")
                expect(page).to_have_url(re.compile(r"/quizzes/browser-quiz$"), timeout=20_000)
                expect(send).to_be_enabled(timeout=20_000)  # the move comes before the turn ends
                box.fill('show: {"page": "quiz_editor", "bank_name": "Stand-in bank", "quiz": "browser-quiz"}')
                box.press("Enter")
                expect(page).to_have_url(re.compile(r"/quizzes/browser-quiz/edit$"), timeout=20_000)
                expect(page.get_by_role("heading", name=re.compile("Edit .Browser quiz."))).to_be_visible(timeout=15_000)
            run.check("chat: an agent opens a quiz and its editor, by the quiz's name", chat_opens_a_quiz)

            def quiz_download_two_steps():
                # "Browser quiz" is the draft quiz_editor left; added here, so the way-forward check visits a quiz.
                page.goto(base + "/banks/Stand-in%20bank/quizzes/browser-quiz")
                main = page.locator("main#main")
                expect(main.get_by_text("Draft · not in your bank yet.")).to_be_visible(timeout=20_000)
                expect(main.locator(".btn--primary:visible")).to_have_text(["Add to bank"])
                main.get_by_role("button", name="Add to bank").click()
                bar = main.locator(".next-bar")
                expect(bar).to_contain_text("“Browser quiz” is in your bank.", timeout=30_000)
                expect(main.locator(".btn--primary:visible")).to_have_text(["Download for Moodle"])
                with page.expect_download():
                    bar.get_by_role("button", name="Download for Moodle").click()
                dialog = page.get_by_role("dialog")
                expect(dialog).to_contain_text("Moodle can't import a quiz, only its questions.")
                expect(dialog.locator("ol.moodle-steps > li")).to_have_count(2)
                run.shot("quiz-download")
                with page.expect_download() as got:
                    dialog.get_by_role("button", name="Download the steps").click()
                assert got.value.suggested_filename.endswith("_moodle_steps.txt"), got.value.suggested_filename
                dialog.get_by_role("button", name="Close").last.click()   # .last: the x is also named Close
            run.check("a quiz's draft added to the bank, and its download gives the two steps", quiz_download_two_steps)

            def quiz_from_ticked_questions():
                from urllib.parse import quote
                qs = page.request.get(base + "/api/banks/Stand-in%20bank/questions").json()["questions"]
                paths = [q_["path"] for q_ in qs[:2]]
                page.goto(base + "/banks/Stand-in%20bank/new-quiz?questions=" + quote(",".join(paths)))
                expect(page.get_by_role("heading", name="New quiz")).to_be_visible(timeout=20_000)
                expect(page.locator(".quiz-slot")).to_have_count(2)
                expect(page.locator("main#main").get_by_text("It starts with the questions you ticked.")).to_be_visible()
                # One page each, as its "New page: Every question" says (the walk round, 2026-10-30: all on page 1).
                expect(page.locator(".quiz-page")).to_have_text(["Page 1", "Page 2"])
                page.get_by_role("button", name="Questions from the bank").click()
                pick = page.get_by_role("group", name="Add questions from the bank")
                boxes = pick.get_by_role("list").get_by_role("checkbox")
                # Ticked the second first: they come in that order, not the bank's (tester, 2026-12-29).
                second = pick.get_by_role("listitem").nth(1).locator("span").first.evaluate("e => e.firstChild.textContent")
                boxes.nth(1).check()
                boxes.nth(0).check()
                pick.get_by_role("button", name="Add 2 questions").click()
                expect(page.locator(".quiz-slot")).to_have_count(4)
                expect(page.locator(".quiz-slot").nth(2)).to_contain_text(second)
                # Regression (S5): a random pick's count missed subcategories named "a / b".
                direct = sum(q_["category"] == "calculus" for q_ in qs)
                under = sum(q_["category"] == "calculus" or q_["category"].startswith("calculus /") for q_ in qs)
                page.get_by_role("button", name="Random questions").click()
                rnd = page.get_by_role("group", name="Add random questions")
                rnd.get_by_label("Category").select_option("calculus")
                rnd.get_by_role("button", name="Add", exact=True).click()
                slot = page.locator(".quiz-slot").last
                expect(slot.get_by_text(re.compile(rf"^{direct} questions? to draw from"))).to_be_visible()
                slot.get_by_label("Include subcategories").check()
                expect(slot.get_by_text(re.compile(rf"^{under} questions? to draw from"))).to_be_visible()
                page.get_by_role("button", name="Cancel").click()
                leave = page.get_by_role("dialog", name="You have unsaved changes")
                expect(leave).to_be_visible()
                leave.get_by_role("button", name="Throw them away").click()
                expect(page).to_have_url(re.compile(r"/quizzes$"))
            run.check("a quiz from ticked questions: the editor starts with them, the picker adds several, a random pick counts subcategories",
                      quiz_from_ticked_questions)

            def moodle_on_questions():
                # The Moodle tab went on 2026-11-09: its Download for Moodle is a menu at the top of Questions
                # (all questions or one category, then the import page), its setup Settings › Moodle.
                page.request.put(base + "/api/standin/moodle", data={"import_url": ""})
                page.goto(base + "/banks/Stand-in%20bank/questions")
                main = page.locator("main#main")
                head = main.locator(".page-head")
                expect(head.get_by_role("link", name="Quizzes")).to_be_visible(timeout=20_000)
                head.get_by_role("button", name="Download for Moodle").click()
                expect(page.get_by_role("menuitem").first).to_contain_text("All questions")
                expect(page.get_by_role("menuitem", name=re.compile("Open your import page"))).to_have_count(0)
                expect(page.get_by_role("menuitem", name="Set your import page")).to_have_count(0)   # not the desktop app
                run.shot("questions-download-menu")
                calculus = page.get_by_role("menuitem").filter(has=page.locator(".grow", has_text=re.compile(r"^calculus$")))
                n = int(re.sub(r"\D", "", calculus.locator(".muted").inner_text()))
                with page.expect_download() as got:
                    calculus.click()
                assert got.value.suggested_filename.endswith("_calculus.xml"), got.value.suggested_filename
                assert Path(got.value.path()).read_text(encoding="utf-8").count('<question type="stack"') == n
                dialog = page.get_by_role("dialog")
                expect(dialog).to_contain_text("Question bank › Import › Moodle XML")
                dialog.get_by_role("button", name="Close").last.click()   # .last: the x is also named Close
                page.request.put(base + "/api/standin/moodle",
                                 data={"import_url": "https://moodle.example/question/bank/importquestions/import.php?courseid=2"})
                page.reload()   # the import page is read once per page load
                head.get_by_role("button", name="Download for Moodle").click(timeout=20_000)
                expect(page.get_by_role("menuitem", name=re.compile("Open your import page"))).to_be_visible()
                page.keyboard.press("Escape")
                # Several Moodles (2026-11-09): the menu and the dialog after a download offer each, by name.
                page.request.put(base + "/api/standin/moodle", data={"moodles": [
                    {"name": "Trieste", "import_url": "https://moodle.example/import.php?courseid=2"},
                    {"name": "Test site", "import_url": "https://test.moodle.example/import.php?courseid=9"}]})
                page.reload()
                head.get_by_role("button", name="Download for Moodle").click(timeout=20_000)
                expect(page.get_by_role("menuitem", name="Trieste ↗")).to_be_visible()
                expect(page.get_by_role("menuitem", name="Test site ↗")).to_be_visible()
                expect(page.get_by_role("menuitem", name=re.compile("Open your import page"))).to_have_count(0)
                run.shot("questions-download-menu-several-moodles")
                with page.expect_download():
                    page.get_by_role("menuitem").filter(has_text="All questions").click()
                dialog = page.get_by_role("dialog")
                expect(dialog.get_by_role("link", name=re.compile("^Trieste ↗"))).to_have_attribute("href", re.compile("courseid=2"))
                expect(dialog.get_by_role("link", name=re.compile("^Test site ↗"))).to_have_attribute("href", re.compile("courseid=9"))
                dialog.get_by_role("button", name="Close").last.click()
                page.request.put(base + "/api/standin/moodle", data={"import_url": ""})
                # A bank Moodle syncs through gitsync: the menu says a download is for another course.
                page.goto(base + "/banks/Stand-in%20gitsync%20bank/questions")
                head.get_by_role("button", name="Download for Moodle").click(timeout=20_000)
                expect(page.get_by_role("menu")).to_contain_text("This bank is linked to Moodle")
                page.keyboard.press("Escape")
                # Quizzes, under Questions: its list, and New quiz.
                page.goto(base + "/banks/Stand-in%20bank/quizzes")
                expect(main.get_by_role("heading", name="Quizzes", level=1)).to_be_visible(timeout=20_000)
                expect(main.get_by_role("link", name="New quiz")).to_be_visible()
            run.check("Questions: Download for Moodle by category, the import link, and Quizzes under Questions", moodle_on_questions)

            def settings_outside_the_desktop_app():
                page.goto(base + "/settings/moodle")
                expect(page.get_by_role("heading", name="These settings live in the desktop app.")).to_be_visible()
                nav = page.get_by_role("navigation", name="Settings sections")
                expect(nav.get_by_role("group")).to_have_count(3)
                expect(nav.get_by_role("group", name="Basics").get_by_role("link")).to_have_text(["AI keys", "Banks", "GitHub", "Moodle"])
                expect(nav.get_by_role("group", name="Yours").get_by_role("link")).to_have_text(["Display", "Language", "Internet"])
                expect(nav.get_by_role("group", name="For experts").get_by_role("link")).to_have_text(   # the design's order (question 12)
                    ["Assistants", "STACK", "Reports", "Question defaults", "This computer"])
                # Assistants left the top bar for this menu (2026-11-11): it links to the page itself.
                expect(nav.get_by_role("link", name="Assistants")).to_have_attribute("href", "/pipeline")
                expect(page.get_by_text("Every setting saves when you change it.")).to_have_count(0)
                run.shot("settings-web")
                # The look is the browser's own to keep, so it works here too (2026-12-28).
                page.goto(base + "/settings")
                expect(page.get_by_role("heading", name="Display", level=1)).to_be_visible()
                sizes = page.get_by_role("group", name="Text size")
                sizes.get_by_role("button", name="Larger", exact=True).click()
                assert page.evaluate("getComputedStyle(document.documentElement).fontSize") == "20px"
                page.reload()
                expect(sizes.get_by_role("button", name="Larger", exact=True)).to_have_attribute("aria-pressed", "true")
                assert page.evaluate("getComputedStyle(document.documentElement).fontSize") == "20px", "the size was forgotten"
                run.shot("settings-larger-text")
                sizes.get_by_role("button", name="Normal", exact=True).click()
                page.goto(base + "/settings/moodle")
                page.get_by_role("link", name="Go to your questions").click()
                expect(page).to_have_url(re.compile(r"/banks/[^/]+$"))
            run.check("settings: outside the desktop app, three groups and a way out", settings_outside_the_desktop_app)

            def setup_outside_the_desktop_app():
                page.goto(base + "/setup/start")
                expect(page.get_by_role("heading", name="Setup is part of the desktop app.")).to_be_visible()
                expect(page.get_by_role("button", name="Try the example bank")).to_have_count(0)
                assert page.locator(".alpha-tag").bounding_box()["width"] < 120, page.locator(".alpha-tag").bounding_box()
            run.check("setup: outside the desktop app, nothing to choose, and ALPHA as wide as its word", setup_outside_the_desktop_app)

            # --- The desktop app's own states, its answers faked in this browser (S6): nothing reaches a
            # real server's settings. The first screen goes straight in; a Pipeline box off its
            # recommended model carries the mark; Instructions shows models read-only. ---
            def desktop_states_faked():
                import copy
                agents = page.request.get(base + "/api/agents").json()["agents"]
                settings = {
                    "setup_done": True,
                    "ai": {"providers": [{"id": "anthropic", "name": "Anthropic", "short": "Anthropic",
                                          "env": "ANTHROPIC_API_KEY", "first_run": True, "saved": True,
                                          "main": "Claude Sonnet 5.6", "small": "Claude Haiku 5.5"},
                                         {"id": "xai", "name": "xAI", "short": "xAI", "env": "XAI_API_KEY",
                                          "first_run": True, "saved": False, "main": "Grok 4.6",
                                          "small": "Grok 4.20 (fast, no reasoning)"}], "setup": {}},
                    "github": {"login": "you-standin", "problem": None},
                    "banks": [{"name": "Stand-in bank", "path": "C:\\banks\\standin", "layout": "native", "default": True}],
                    "banks_problem": None,
                    "stack": {"url": "https://stack.idems", "idems_url": "https://stack.idems", "is_idems": True,
                              "edinburgh_url": "https://ed", "is_edinburgh": False},
                    "moodle": {"import_url": ""},
                    "batches": {"max_runs": 3, "default_max_runs": 3},
                    "reporting": {"issues": "auto", "upstream": "draft", "fixes": "auto", "repo": "x/y", "default_repo": "x/y"},
                    "computer": {"version": "0.1.1", "data_dir": "C:\\data", "logs": "C:\\data\\logs", "bank_folder": "C:\\banks"},
                }
                models = [{"id": "claude-sonnet-5-6", "name": "Claude Sonnet 5", "key": "ANTHROPIC_API_KEY", "efforts": ["low", "medium", "high"]},
                          {"id": "claude-haiku-5-5", "name": "Claude Haiku 5.5", "key": "ANTHROPIC_API_KEY", "efforts": ["low", "medium", "high"]},
                          {"id": "grok-4.6", "name": "Grok 4.6", "key": "XAI_API_KEY", "efforts": ["low", "medium", "high"]}]
                view = {"agents": [{"agent": a["agent"], "name": a["name"], "role": a["role"],
                                    "model": "grok-4.6" if a["agent"] == "planner" else "claude-sonnet-5-6",
                                    "effort": "high" if a["agent"] == "planner" else "medium", "efforts": ["low", "medium", "high"],
                                    "recommended": {"model": "claude-sonnet-5-6", "effort": "medium"},
                                    "can_switch_off": a["can_switch_off"], "enabled": True, "off_means": a["off_means"]}
                                   for a in agents],
                        "models": models, "prices_checked": "2026-12-31",
                        "typical": {"lightning": {"usd": 0.17, "models": ["claude-sonnet-5-6"]}},
                        "suggested": [{"id": "recommended", "kind": "recommended", "typical": {
                                          "lightning": {"usd": 0.17, "models": ["claude-sonnet-5-6"]}, "standard": {"usd": 0.53, "models": ["claude-sonnet-5-6"]}}},
                                      {"id": "claude-haiku-5-5", "kind": "cheapest", "typical": {
                                          "lightning": {"usd": 0.004, "models": ["claude-haiku-5-5"]}, "standard": {"usd": 0.09, "models": ["claude-haiku-5-5"]}}}],
                        "author_enabled": True, "cache_ttl": "5m", "cache_ttls": ["5m", "1h"]}
                saved = []

                def desktop_page():
                    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
                    ctx.add_init_script("try { localStorage.setItem('overview-seen', '1'); localStorage.setItem('stack-authoring.editor-form', 'fields'); localStorage.setItem('last-bank', 'Stand-in bank'); } catch (e) {}")
                    pg = ctx.new_page()
                    pg.route("**/api/me", lambda r: r.fulfill(json={"login": "you-standin", "desktop": True}))
                    pg.route("**/api/settings", lambda r: r.fulfill(json=settings))
                    pg.route("**/api/settings/setup/done", lambda r: r.fulfill(json={"setup_done": True}))
                    pg.route("**/api/settings/banks/here", lambda r: r.fulfill(status=201, json={"name": "Stand-in bank", "path": "C:\\banks"}))
                    pg.route("**/api/settings/banks/example", lambda r: r.fulfill(status=502, json={"detail": "The app couldn't start git."}))

                    def assist(route):
                        if route.request.method == "PUT":
                            body = route.request.post_data_json
                            saved.append(body)
                            for row_ in view["agents"]:
                                chosen = body["agents"].get(row_["agent"])
                                row_["model"] = chosen["model"] if chosen else row_["recommended"]["model"]
                                row_["effort"] = (chosen or {}).get("effort") or row_["recommended"]["effort"]
                        route.fulfill(json=copy.deepcopy(view))
                    pg.route("**/api/settings/assistants", assist)
                    pg.route("**/api/settings/spending", lambda r: r.fulfill(json={"today": 0.042, "month": 1.5}))

                    def one_model(route):
                        for row_ in view["agents"]:
                            row_["model"] = route.request.post_data_json["model"]
                        view["typical"] = {"lightning": {"usd": 0.004, "models": ["claude-haiku-5-5"]}}
                        route.fulfill(json=copy.deepcopy(view))
                    pg.route("**/api/settings/model", one_model)
                    return ctx, pg

                # What a question costs and which model makes it, said where one is started; no price in the top bar before there is one
                # (Michele, 2026-12-31: "3 models, $0" was the first thing seen, and it worried).
                ctx, pg = desktop_page()
                try:
                    pg.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                    line = pg.get_by_text(re.compile("^About 17¢ a question, with Claude Sonnet 5"))
                    expect(line).to_be_visible(timeout=15_000)
                    expect(pg.locator(".topbar .model-chip")).to_have_count(0)
                    pg.get_by_role("button", name="Change the AI model").click()
                    panel = pg.get_by_role("dialog", name="Which AI model?")
                    expect(panel.get_by_role("radio")).to_have_count(2)
                    expect(panel.get_by_role("radio", name=re.compile("^Recommended"))).to_contain_text("Quick 17¢ · Careful 53¢")
                    panel.get_by_text("All the models").click()
                    expect(panel.locator("option[value='grok-4.6']")).to_have_count(0)   # no key for it, so not in the list
                    expect(panel).to_contain_text("checked")
                    if shots:
                        pg.screenshot(path=str(shots / "which-model.png"))
                    panel.get_by_role("radio", name=re.compile("^Cheapest")).click()
                    expect(panel).to_have_count(0)
                    expect(pg.get_by_text(re.compile("^About under 1¢|^Under 1¢ a question, with Claude Haiku 5.5"))).to_be_visible()
                    for row_ in view["agents"]:   # as it was, for what follows
                        row_["model"] = "grok-4.6" if row_["agent"] == "planner" else "claude-sonnet-5-6"
                finally:
                    ctx.close()

                # The first screen: what fails is said and leaves every way open; Write a question goes straight in.
                ctx, pg = desktop_page()
                try:
                    pg.goto(base + "/setup/start")
                    pg.get_by_role("button", name="Try the example bank").click()
                    expect(pg.get_by_text("The app couldn't start git.")).to_be_visible()
                    if shots:
                        pg.screenshot(path=str(shots / "setup-start.png"), full_page=True)
                    pg.get_by_role("button", name="Write a question").click()
                    expect(pg).to_have_url(base + "/banks/Stand-in%20bank/new")
                finally:
                    ctx.close()
                # A saved key is said on it, and the AI step comes back to it.
                ctx, pg = desktop_page()
                try:
                    pg.goto(base + "/setup/ai")
                    pg.get_by_role("button", name="Continue", exact=True).click()
                    expect(pg).to_have_url(base + "/setup/start")
                    expect(pg.get_by_text("Your Anthropic key is saved")).to_be_visible()
                    pg.get_by_role("button", name="Open a bank I already have").click()
                    expect(pg.get_by_role("heading", name="Open a bank you have")).to_be_visible()
                    expect(pg.get_by_role("radio", name="Start a new bank")).to_have_count(0)
                finally:
                    ctx.close()
                # The Pipeline: the Planner's box is off its recommended model, so it carries the mark.
                ctx, pg = desktop_page()
                try:
                    pg.goto(base + "/pipeline")
                    planner = pg.locator(".pipe-node").filter(has=pg.get_by_role("link", name="Planner", exact=True))
                    expect(planner.locator(".default-chip")).to_contain_text("Your choice")
                    expect(pg.locator(".pipe-node .default-chip")).to_have_count(1)
                    if shots:
                        pg.screenshot(path=str(shots / "pipeline-desktop.png"), full_page=True)
                    planner.get_by_role("button", name="Back to default").click()
                    expect(planner.locator(".default-chip")).to_have_count(0)
                    assert saved and "planner" not in saved[-1]["agents"], saved
                    pg.get_by_role("navigation", name="Assistants", exact=True).get_by_role("link", name="Instructions").click()
                    expect(pg.get_by_role("heading", name="Instructions", exact=True)).to_be_visible()
                    expect(pg.locator(".agents-table select")).to_have_count(0)
                    expect(pg.locator(".agents-table [role=switch]")).to_have_count(0)
                finally:
                    ctx.close()
            run.check("desktop states, answers faked: the first screen goes straight in, with a key or without; the Pipeline box's mark", desktop_states_faked)

            def quiz_draft_added_from_in_progress():
                page.goto(base + "/banks/Stand-in%20bank/drafts")
                row = page.locator("tbody tr", has_text="Algebra warm-up")
                # Its name opens the quiz, and so does its row's Open the quiz; no card above repeats it.
                expect(row.get_by_role("link", name="Algebra warm-up")).to_have_attribute("href", re.compile(r"/quizzes/algebra-warm-up$"), timeout=15_000)
                expect(row.get_by_role("link", name="Open the quiz")).to_be_visible()
                expect(row).not_to_contain_text("Quiz:")   # its name, without the draft's "Quiz: " prefix
                row.get_by_role("button", name="Add to bank").click()
                bar = page.locator("main#main .next-bar")
                expect(bar).to_contain_text("Quiz “Algebra warm-up” is now in your bank.", timeout=30_000)
                expect(bar.get_by_role("link", name="Open the quiz")).to_be_visible()
                bar.get_by_role("button", name="Download for Moodle").click()
                dialog = page.get_by_role("dialog", name=re.compile("^Downloaded"))
                expect(dialog).to_contain_text("Moodle can't import a quiz, only its questions", timeout=20_000)
                page.keyboard.press("Escape")
                expect(page.locator("tbody tr", has_text="Algebra warm-up")).to_have_count(0, timeout=15_000)
            run.check("a quiz draft added to the bank from In progress", quiz_draft_added_from_in_progress)

            # --- Every page has a way forward (docs/ui_restructure.md 8.11). Each page of the list the
            # stand-in can reach shows, inside <main> (the top bar and the chat dock don't count), a
            # filled button or a Next bar, or, on an expert page with no ending, a back link; and at most
            # one filled button (one obvious primary). A basic page is held to it through its
            # next/<page>.json, the same switch as test 4 of tests/test_page_registry.py: since the page
            # slices landed (2026-10-30) every basic page has one. The AI page is visited on the AI road's
            # own conversation (made["ai_url"]). ---
            def way_forward():
                import json
                from urllib.parse import quote
                src = WEB / "src"
                listed = json.loads((src / "shell" / "pages.json").read_text(encoding="utf-8"))["pages"]
                next_files = {p.stem for p in (src / "next").glob("*.json")} - {"actions"}
                issues = page.request.get(base + "/api/banks/Stand-in%20bank/requests?state=open").json()["requests"]
                quizzes = page.request.get(base + "/api/banks/Stand-in%20bank/quizzes").json()["quizzes"]
                batches = page.request.get(base + "/api/banks/Stand-in%20bank/batches").json()["batches"]
                # An issue run as a batch (this run makes one), so its page and its batch page read a real
                # batch: for an issue without one the server answers 404 "isn't run as a batch", which the
                # page expects and the browser logs as an error.
                # Nor one a colleague is on: its two ways are on the soft flag, not in the head.
                # Asked one by one: one an earlier check closed can still be in the list, and a closed one has no steps.
                issues = [i for i in issues if not i.get("assignees") and page.request.get(
                    f"{base}/api/banks/Stand-in%20bank/requests/{i['number']}").json().get("state") == "OPEN"] or issues
                eigen = [i["number"] for i in issues if "eigenvalues" in i["title"]]
                params = {"bank": "Stand-in bank", "path": "algebra/expand_a_square/expand_a_square.xml",
                          "number": ([b["issue"] for b in batches if b["issue"] in [i["number"] for i in issues]] or eigen or [i["number"] for i in issues] or [None])[0],
                          "quiz": next((q["stem"] for q in quizzes if q["on_main"]), None),
                          "sitting": made["ai_url"].rsplit("/", 1)[-1] if made.get("ai_url") else None,
                          "section": "keys", "step": "github"}

                def address_of(entry):
                    """The page's address on the stand-in, or None when it needs something only a run makes (a sitting)."""
                    parts = []
                    for seg in entry["path"].split("/"):
                        name = "path" if seg == "*" else seg[1:] if seg.startswith(":") else None
                        if name is None:
                            parts.append(seg)
                        elif params.get(name) is None:
                            return None
                        else:
                            parts.append("/".join(quote(str(s), safe="") for s in str(params[name]).split("/")))
                    query = "&".join(f"{k}={quote(str(v))}" for k, v in (entry.get("query") or {}).items())
                    return "/".join(parts) + (f"?{query}" if query else "")

                failed, not_yet, not_visited = [], [], []
                for entry in listed:
                    if entry["level"] == "unlisted":   # "/" (it opens Questions) and the design page
                        continue
                    address = address_of(entry)
                    if address is None:
                        not_visited.append(entry["id"])
                        continue
                    errors_before = len(run.errors)
                    page.goto(base + address)
                    main = page.locator("main#main")
                    expect(main).to_be_visible()
                    # Settled: nothing in main still reading (a spinner, skeleton rows).
                    expect(main.locator(".spinner:visible, [aria-busy='true']:visible")).to_have_count(0, timeout=15_000)
                    page.wait_for_timeout(300)
                    filled = main.locator(".btn--primary:visible").count()
                    bar = main.locator(".next-bar:visible").count()
                    back = main.locator(".back-link:visible").count()
                    seen = f"{filled} filled button(s), {'a' if bar else 'no'} Next bar, {'a' if back else 'no'} back link"
                    run.shot(f"way-forward-{entry['id']}")
                    # A script error or a failed request, named by the page that made it.
                    failed += [f"{entry['id']} ({address}): {e[:200]}" for e in run.errors[errors_before:]]
                    del run.errors[errors_before:]
                    if entry.get("next", entry["id"]) is False:   # an expert page with no ending
                        if not back:
                            failed.append(f"{entry['id']} ({address}): no back link")
                        if filled > 1:
                            failed.append(f"{entry['id']} ({address}): {filled} filled buttons, one at most")
                        continue
                    if entry.get("next", entry["id"]) not in next_files:
                        not_yet.append(f"{entry['id']}: {seen}")
                        continue
                    if not (filled or bar):
                        failed.append(f"{entry['id']} ({address}): no filled button and no Next bar")
                    if filled > 1:
                        failed.append(f"{entry['id']} ({address}): {filled} filled buttons, one at most")
                if not_yet:
                    print("      way forward, not held to it (no next/<page>.json):")
                    for line in not_yet:
                        print(f"        {line}")
                if not_visited:
                    print(f"      not visited (they need something the run didn't make): {', '.join(not_visited)}")
                assert not failed, "; ".join(failed)
            run.check("every page has a way forward", way_forward)

            def given_up_by_mistake():
                """2026-12-29: a Planner that took "never mind" for giving up left only Yes and No, and both threw the work away."""
                page.goto(base + "/banks/Stand-in%20bank/new?way=ai")
                page.get_by_label("What question do you want?").fill("Factorise a quadratic, never mind the sign")
                plan_first(page)
                expect(page.get_by_text("Give this question up?").first).to_be_visible(timeout=60_000)
                expect(page.get_by_role("button", name="Put it back as it was")).to_have_count(0)   # it was nothing before
                run.shot("given-up")
                page.get_by_role("button", name="Keep the draft", exact=True).first.click()
                expect(page.get_by_text(re.compile("Kept as a draft")).first).to_be_visible(timeout=30_000)
                expect(page.get_by_text("Discarded.")).to_have_count(0)
            run.check("given up by mistake: the draft can be kept", given_up_by_mistake)

            def every_control_is_explained():
                """Michele, 2026-12-29: the pointer resting on anything one can press or fill in says what it is and does."""
                page.goto(base + "/banks/Stand-in%20bank/questions")
                page.mouse.move(2, 400)
                page.get_by_role("banner").get_by_role("link", name="New question").hover()
                expect(page.get_by_role("tooltip")).to_contain_text("Starts a new question", timeout=5_000)
                page.mouse.move(2, 400)
                expect(page.get_by_role("tooltip")).to_have_count(0)
                # A small scroll under a still pointer took the line away for good: it must come back once the page is still.
                page.goto(base + "/banks/Stand-in%20bank/edit/algebra/expand_a_square/expand_a_square.xml")
                page.get_by_role("button", name="Check with STACK").hover()
                box = page.locator("#sec-in-ans1")
                expect(box).to_be_visible()
                if not box.evaluate("e => e.open"):
                    box.locator("summary").first.click()
                kind = box.get_by_label("Input type")
                kind.scroll_into_view_if_needed()
                kind.hover()
                kind.evaluate("e => { let p = e.parentElement; while (p && !(p.scrollHeight > p.clientHeight + 9 && getComputedStyle(p).overflowY !== 'visible')) p = p.parentElement; (p ?? document.scrollingElement).scrollBy(0, 4); }")
                expect(page.get_by_role("tooltip")).to_contain_text("What the student uses", timeout=5_000)
                page.mouse.move(2, 400)
                page.goto(base + "/agents")   # long enough on the page for its assistants' lines to come
                page.wait_for_timeout(2_500)
                # An assistant's name has its line a moment after the page opens: silent is what never had one.
                spoke = {line.rpartition(" | ")[0] for line in run.explained if not line.endswith(" | ")}
                silent = sorted({line[:-3] for line in run.explained if line.endswith(" | ")} - spoke)
                once = {}   # each name once, with a page it is on: the list was cut before its end
                for line in silent:
                    page_id, _, control = line.partition(" | ")
                    once.setdefault(control, page_id)
                assert not silent, f"{len(once)} with no line in shell/control_hints.json: " + "; ".join(f"{c} ({p})" for c, p in list(once.items())[:20])
            run.check("every control says what it does when the pointer rests on it", every_control_is_explained)

            browser.close()
    finally:
        stop(processes, folder)
    for line in run.failures:
        print(line)
    print(f"\n{len(run.failures)} problem(s)")
    return 1 if run.failures else 0


if __name__ == "__main__":
    sys.exit(main())
