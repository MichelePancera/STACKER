"""
A browser for the blind testers (docs/blind_test_plan.md, Michele 2026-10-31), served as an MCP
tool server over stdin/stdout, so a tester started with `claude -p` has this browser and nothing
else: no files, no shell, no web. It can only see the app and act on it the way a person does.

WHY OUR OWN: the ready-made Playwright MCP is a package downloaded at run time, which this
machine's permissions (rightly) refuse; this is the same idea on the Playwright the browser test
already uses, with no new dependency. MCP here is JSON-RPC 2.0, one message per line.

WHAT THE TESTER CAN DO: look (a screenshot and the page's accessibility tree, to name things),
click by the words on screen, type into a field by its label, press a key, choose in a list,
scroll, drag and click at a point (for an interactive graph), switch windows, attach one of a few
prepared files. No address bar: as in the desktop app, the only way around is the app itself.

WHAT IT CAN'T: leave the app. A page outside it (GitHub, a Moodle site) is blocked and said so,
since the testers must work through the app only; the app's own files (scripts, the preview's
maths) still load. A download is kept in the run's folder and reported by name and size.

EVERY ACTION is written to --log as one JSON line (time, tool, arguments, what happened), so the
steps and the time per use case are counted from here, not from what the tester remembers.

    python tools/blind_browser_mcp.py --base-url http://127.0.0.1:5174 --out <run folder>
"""

import argparse
import base64
import json
import os
import sys
import time
from urllib.parse import urlparse

from playwright.sync_api import Error as PlaywrightError, sync_playwright

VIEWPORT = {"width": 1440, "height": 900}
SNAPSHOT_CHARS = 14_000          # the accessibility tree, cut here (a long question list)
SETTLE_MS = 700                  # after an action, a moment for the page to answer
KEY_DELAY_MS = 40                # between typed keys, as a fast person types: at machine speed (0 ms) the
                                 # Questions search box drops letters ("leeun"), which no person would see
ROLES = ("button", "link", "menuitem", "tab", "checkbox", "radio", "option", "switch", "treeitem", "row")

TOOLS = [
    {"name": "look", "description": "See the screen now: a screenshot and the page's accessibility tree (the names of what you can click or type into).",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "wait", "description": "Let some time pass (3 to 60 seconds) while the software is at work, then see the screen as `look` shows it. It comes back sooner when the work on the screen stops.",
     "inputSchema": {"type": "object", "properties": {"seconds": {"type": "integer"}}, "required": ["seconds"]}},
    {"name": "click", "description": "Click something by the words on it (a button, link, tab, menu item, checkbox...). Use `role` if several things share the words, `nth` (0 = first) to pick among equal ones.",
     "inputSchema": {"type": "object", "properties": {"text": {"type": "string"}, "role": {"type": "string", "enum": list(ROLES)}, "nth": {"type": "integer"}}, "required": ["text"]}},
    {"name": "type", "description": "Type into a field found by its label, its placeholder or its name, or into whatever has the keyboard's focus with field \"(focused)\". `replace` (default true) clears it first; `enter` presses Enter after.",
     "inputSchema": {"type": "object", "properties": {"field": {"type": "string"}, "text": {"type": "string"}, "replace": {"type": "boolean"}, "enter": {"type": "boolean"}, "nth": {"type": "integer"}}, "required": ["field", "text"]}},
    {"name": "press", "description": "Press a key or a combination, e.g. Enter, Escape, Tab, Shift+Tab, Control+s, ArrowDown.",
     "inputSchema": {"type": "object", "properties": {"key": {"type": "string"}}, "required": ["key"]}},
    {"name": "choose", "description": "Choose an option in a drop-down list found by its label.",
     "inputSchema": {"type": "object", "properties": {"field": {"type": "string"}, "option": {"type": "string"}}, "required": ["field", "option"]}},
    {"name": "scroll", "description": "Scroll the page, or the area under the point x,y (pixels on the screenshot).",
     "inputSchema": {"type": "object", "properties": {"direction": {"type": "string", "enum": ["down", "up"]}, "x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["direction"]}},
    {"name": "click_at", "description": "Click at a point of the screenshot (x,y in pixels), for things without words, such as a point on a graph.",
     "inputSchema": {"type": "object", "properties": {"x": {"type": "integer"}, "y": {"type": "integer"}}, "required": ["x", "y"]}},
    {"name": "drag", "description": "Drag from one point of the screenshot to another (pixels), e.g. a point on an interactive graph.",
     "inputSchema": {"type": "object", "properties": {"from_x": {"type": "integer"}, "from_y": {"type": "integer"}, "to_x": {"type": "integer"}, "to_y": {"type": "integer"}}, "required": ["from_x", "from_y", "to_x", "to_y"]}},
    {"name": "attach", "description": "Attach one of the files you have (see `files`) through a file field or button found by its label or words.",
     "inputSchema": {"type": "object", "properties": {"field": {"type": "string"}, "file": {"type": "string"}}, "required": ["field", "file"]}},
    {"name": "files", "description": "The files you have on this computer, which you could attach.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "windows", "description": "The app's open windows, and which one you are in.",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "switch_window", "description": "Go to another of the app's windows (its number from `windows`).",
     "inputSchema": {"type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"]}},
]


class Browser:
    """One browser window on the app, kept for the whole session, as a person's would be."""

    def __init__(self, base_url: str, out: str, files_dir: str, pictures: str = "every"):
        self.pictures = pictures
        # The address as given: the desktop app's first one carries a key, and a slash after it spoils it.
        first_address = urlparse(base_url)
        self.base = f"{first_address.scheme}://{first_address.netloc}"
        self.first_address = base_url if first_address.path or first_address.query else self.base + "/"
        self.allowed = {first_address.netloc}
        self.out = out
        self.files_dir = files_dir
        self.shots = os.path.join(out, "shots")
        self.downloads = os.path.join(out, "downloads")
        os.makedirs(self.shots, exist_ok=True)
        os.makedirs(self.downloads, exist_ok=True)
        self.count = 0
        self.hidden_field = None
        self.notes: list[str] = []   # things that happened by themselves since the last answer
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(channel="chrome")
        # A person coming back has the same browser: what the last visit left in it (a dialog seen once) is still
        # there. Without this every visit met the first-open dialog, and called it an annoyance (2026-12-28).
        self.kept = kept_browser(out)
        self.context = self.browser.new_context(viewport=VIEWPORT, accept_downloads=True,
                                                storage_state=self.kept if self.kept and os.path.exists(self.kept) else None)
        self.context.route("**/*", self._only_the_app)
        # Every window, the first too, comes through _new_window (the event fires for it as well).
        self.pages: list = []
        self.current = 0
        self.context.on("page", self._new_window)
        first = self.context.new_page()
        if first not in self.pages:
            self._new_window(first)
        self.page.goto(self.first_address)
        self.page.wait_for_timeout(1500)

    @property
    def page(self):
        return self.pages[self.current]

    # --- Staying inside the app ------------------------------------------------------------------

    def _local(self, url: str) -> bool:
        host = urlparse(url).netloc
        return host in self.allowed or host.split(":")[0] in ("127.0.0.1", "localhost") or url.startswith(("data:", "blob:", "about:"))

    def _only_the_app(self, route):
        request = route.request
        if request.resource_type == "document" and not self._local(request.url):
            self.notes.append(f"The link led outside the app ({urlparse(request.url).netloc}); in this test you work through the app only, so it didn't open.")
            route.abort()
        else:
            route.continue_()

    def _watch(self, page):
        page.on("download", self._downloaded)
        page.on("dialog", self._dialog)
        # The computer's own window for choosing a file isn't in the page: unsaid, the click looked dead (T30, 2026-12-29).
        page.on("filechooser", lambda _: self.notes.append("The computer's window for choosing a file opened: use `attach` to give it one of yours."))

    def _new_window(self, page):
        if page in self.pages:
            return
        self.pages.append(page)
        self._watch(page)
        if len(self.pages) > 1:
            self.notes.append(f"A new window opened (window {len(self.pages) - 1}); use `windows` and `switch_window` to go there.")

    def _downloaded(self, download):
        path = os.path.join(self.downloads, download.suggested_filename)
        download.save_as(path)
        self.notes.append(f"Downloaded a file: {download.suggested_filename} ({os.path.getsize(path)} bytes).")

    def _dialog(self, dialog):
        self.notes.append(f"The browser asked: \"{dialog.message}\" (answered OK).")
        dialog.accept()

    # --- Finding things on screen ------------------------------------------------------------------

    def _frames(self):
        """The window's own page first, then the frames inside it (the student preview)."""
        return [self.page.main_frame] + [f for f in self.page.frames if f is not self.page.main_frame]

    def _first_visible(self, locator, nth: int):
        count = locator.count()
        visible = [locator.nth(i) for i in range(count) if locator.nth(i).is_visible()]
        if not visible:
            return None, 0
        return visible[min(nth, len(visible) - 1)], len(visible)

    def _clickable(self, text: str, role: str | None, nth: int):
        # A thing with exactly these words before one that only holds them: "Save" pressed "All back to last save", and the
        # tester reported that the app had lost their edit (2026-12-28). In every frame before any looser match: "Check" pressed a
        # sentence of the page, never the preview's button, and three testers said the preview gives no mark (2026-12-30).
        for frame in self._frames():
            for locator in [frame.get_by_role(r, name=text, exact=True) for r in ([role] if role else ROLES)]:
                found, many = self._first_visible(locator, nth)
                if found is not None:
                    return found, many
        for frame in self._frames():
            tries = [frame.get_by_role(role, name=text)] if role else [frame.get_by_role(r, name=text) for r in ROLES]
            # A fold's header (<summary>) has no role to find it by: before plain text, so the same words
            # in a chat message aren't clicked instead (the live trial's "Worked solution", 2026-10-31).
            # Only a header holding exactly those words: one whose hint merely mentions them ("Category:
            # algebra") swallowed a click meant for the Category field (the team run, the same night).
            folds = frame.locator("summary").filter(has=frame.get_by_text(text, exact=True))
            tries += [] if role else [folds, frame.get_by_text(text, exact=True), frame.get_by_text(text)]
            for locator in tries:
                found, many = self._first_visible(locator, nth)
                if found is not None:
                    return found, many
        return None, 0

    EDITABLE = "input:not([type=hidden]), textarea, select, [contenteditable=''], [contenteditable=true]"

    def _field(self, name: str, nth: int):
        hidden = None
        for frame in self._frames():
            editable = frame.locator(self.EDITABLE)
            # Only what can be typed into: a section can share its box's name (the editor's
            # Question variables), and typing into the section's header waits forever.
            for locator in (frame.get_by_label(name).and_(editable), frame.get_by_placeholder(name),
                            frame.get_by_role("textbox", name=name), frame.get_by_role("combobox", name=name),
                            frame.get_by_role("spinbutton", name=name), frame.get_by_label(name).locator(self.EDITABLE)):
                found, many = self._first_visible(locator, nth)
                if found is not None:
                    return found, many
                if hidden is None and locator.count():
                    hidden = locator.first
        if hidden is not None:
            self.hidden_field = name   # there, but not on screen: the tester is told so, not that it is missing
        # A student's answer box in the preview often has no label of its own.
        if "answer" in name.lower():
            for frame in self._frames()[1:]:
                found, many = self._first_visible(frame.locator("input[type=text], textarea"), nth)
                if found is not None:
                    return found, many
        return None, 0

    def _in_front(self) -> str:
        """What covers the page, in words: an open dialog, as a person would see it in front."""
        dialogs = self.page.get_by_role("dialog")
        for i in range(dialogs.count()):
            d = dialogs.nth(i)
            if d.is_visible():
                name = d.get_attribute("aria-label") or (d.inner_text()[:60].splitlines() or [""])[0]
                return f": a window inside the page is open in front of it (\"{name}\")"
        return ": something is in front of it, or it is switched off"

    # --- What the tester gets back ---------------------------------------------------------------

    def _shot(self) -> str:
        self.count += 1
        path = os.path.join(self.shots, f"{self.count:04d}.png")
        self.page.screenshot(path=path)
        return path

    def _answer(self, said: str, with_tree: bool = False) -> list:
        self.page.wait_for_timeout(SETTLE_MS)
        try:
            self.page.wait_for_load_state("networkidle", timeout=800)
        except PlaywrightError:
            pass  # a page that keeps a connection open (the chat's stream) never goes idle
        lines = [said] + self.notes
        self.notes = []
        try:   # where the keyboard is, as a keyboard user would see by its outline
            focus = self.page.evaluate("() => { const a = document.activeElement; if (!a || a === document.body) return ''; "
                                       "return (a.getAttribute('role') || a.tagName.toLowerCase()) + ' \"' + "
                                       "(a.getAttribute('aria-label') || a.innerText || a.value || a.placeholder || '').trim().slice(0, 60) + '\"'; }")
            if focus:
                lines.append(f"The keyboard's focus is on: {focus}.")
        except PlaywrightError:
            pass
        try:
            lines.append(f"Window {self.current}: \"{self.page.title()}\".")
        except PlaywrightError:
            pass  # still loading: the screenshot says enough
        if self.pictures == "look" and not with_tree:
            # A picture only when the tester looks: one after every action filled a tester's memory
            # (the live trial, 2026-10-31: about $16 of Claude for 139 turns). In words instead: the
            # page's heading and what is open in front of it.
            try:
                heading = self.page.locator("h1").first.inner_text(timeout=500).strip()
                if heading:
                    lines.append(f"The page's heading: \"{heading[:80]}\".")
                dialog = self.page.get_by_role("dialog")
                if dialog.count() and dialog.first.is_visible():
                    name = (dialog.first.get_attribute("aria-label") or dialog.first.inner_text()[:60]).splitlines()
                    lines.append(f"Open in front: \"{name[0] if name else ''}\".")
            except PlaywrightError:
                pass
            path = self._shot()   # kept for the people reading the run, not sent
            lines.append(f"(No picture: use look to see the screen. Saved as {os.path.basename(path)}.)")
            return [{"type": "text", "text": "\n".join(lines)}]
        content = [{"type": "text", "text": "\n".join(lines)}]
        if with_tree:
            try:
                tree = self.page.locator("body").aria_snapshot()
            except PlaywrightError as e:
                tree = f"(no tree: {e})"
            # The student preview is a frame, which the page's own tree leaves out: ten testers of fourteen guessed at pixels (2026-12-30).
            for frame in self._frames()[1:]:
                try:
                    if frame.frame_element().is_visible():
                        tree = f"In the page's frame \"{frame.frame_element().get_attribute('title') or ''}\":\n{frame.locator('body').aria_snapshot()}\n\nThe page:\n{tree}"
                except PlaywrightError:
                    pass   # gone, or still loading
            content.append({"type": "text", "text": tree[:SNAPSHOT_CHARS] + ("\n… (cut)" if len(tree) > SNAPSHOT_CHARS else "")})
        path = self._shot()
        with open(path, "rb") as f:
            content.append({"type": "image", "data": base64.b64encode(f.read()).decode(), "mimeType": "image/png"})
        content.append({"type": "text", "text": f"(screenshot {os.path.basename(path)})"})
        return content

    def _waited(self, seconds) -> str:
        """
        Some seconds gone by, fewer when what was at work is done: a person glances up when it stops. With only `look`,
        testers stared at a build and left it half way, with no way to do what anybody does meanwhile (2026-12-30).
        """
        most = min(60, max(3, float(seconds or 20)))
        started, was_busy = time.time(), False
        while time.time() - started < most:
            self.page.wait_for_timeout(1000)
            try:
                busy = self.page.locator('.pulse--live:visible, [aria-busy="true"]:visible, .spinner:visible').count() > 0
            except PlaywrightError:
                continue   # the page is changing
            if was_busy and not busy:
                self.page.wait_for_timeout(700)
                break
            was_busy = was_busy or busy
        return f"{round(time.time() - started)} seconds went by. This is the screen now."

    # --- The tools ---------------------------------------------------------------------------------

    def call(self, name: str, args: dict) -> list:
        nth = int(args.get("nth") or 0)
        if name == "look":
            return self._answer("This is the screen now.", with_tree=True)
        if name == "wait":
            return self._answer(self._waited(args.get("seconds")), with_tree=True)
        if name == "click":
            found, many = self._clickable(args["text"], args.get("role"), nth)
            if found is None:
                return self._answer(f"Nothing visible says \"{args['text']}\"" + (f" as a {args['role']}" if args.get("role") else "") + ".")
            try:
                found.click(timeout=4000)
            except PlaywrightError:
                return self._answer(f"\"{args['text']}\" is there but couldn't be clicked" + self._in_front() + ".")
            return self._answer(f"Clicked \"{args['text']}\"" + (f" (one of {many})" if many > 1 else "") + ".")
        if name == "type" and args["field"] == "(focused)":
            self.page.keyboard.type(args["text"], delay=KEY_DELAY_MS)
            if args.get("enter"):
                self.page.keyboard.press("Enter")
            return self._answer("Typed where the focus is.")
        if name == "type":
            self.hidden_field = None
            found, _ = self._field(args["field"], nth)
            if found is None:
                if self.hidden_field:
                    return self._answer(f"There is a field called \"{args['field']}\", but it isn't on screen: it may be in a closed section or further down.")
                return self._answer(f"No field called \"{args['field']}\" is visible.")
            try:
                if args.get("replace", True):
                    found.fill(args["text"], timeout=5000)
                else:
                    found.press_sequentially(args["text"], delay=KEY_DELAY_MS, timeout=15000)
            except PlaywrightError:
                return self._answer(f"\"{args['field']}\" is there but couldn't be typed into" + self._in_front() + ".")
            if args.get("enter"):
                found.press("Enter")
            return self._answer(f"Typed into \"{args['field']}\".")
        if name == "press":
            self.page.keyboard.press(args["key"])
            return self._answer(f"Pressed {args['key']}.")
        if name == "choose":
            found, _ = self._field(args["field"], nth)
            if found is None:
                return self._answer(f"No list called \"{args['field']}\" is visible.")
            found.select_option(label=args["option"], timeout=5000)
            return self._answer(f"Chose \"{args['option']}\" in \"{args['field']}\".")
        if name == "scroll":
            x, y = args.get("x", VIEWPORT["width"] // 2), args.get("y", VIEWPORT["height"] // 2)
            self.page.mouse.move(x, y)
            self.page.mouse.wheel(0, 600 if args["direction"] == "down" else -600)
            return self._answer(f"Scrolled {args['direction']}.")
        if name == "click_at":
            self.page.mouse.click(args["x"], args["y"])
            return self._answer(f"Clicked at {args['x']},{args['y']}.")
        if name == "drag":
            mouse = self.page.mouse
            mouse.move(args["from_x"], args["from_y"])
            mouse.down()
            mouse.move(args["to_x"], args["to_y"], steps=12)
            mouse.up()
            return self._answer(f"Dragged from {args['from_x']},{args['from_y']} to {args['to_x']},{args['to_y']}.")
        if name == "files":
            names = sorted(os.listdir(self.files_dir)) if os.path.isdir(self.files_dir) else []
            return [{"type": "text", "text": "Your files: " + (", ".join(names) if names else "none.")}]
        if name == "attach":
            path = os.path.join(self.files_dir, os.path.basename(args["file"]))
            if not os.path.isfile(path):
                return [{"type": "text", "text": f"You have no file called {args['file']}."}]
            for frame in self._frames():
                inputs = frame.locator("input[type=file]")
                if inputs.count():
                    try:
                        with self.page.expect_file_chooser(timeout=3000) as chooser:
                            found, _ = self._clickable(args["field"], None, 0)
                            (found or inputs.first).click()
                        chooser.value.set_files(path)
                    except PlaywrightError:
                        inputs.first.set_input_files(path)
                    return self._answer(f"Attached {os.path.basename(path)}.")
            return self._answer("There is nowhere to attach a file on this screen.")
        if name == "windows":
            lines = [f"{i}: \"{p.title()}\"" + (" (you are here)" if i == self.current else "") for i, p in enumerate(self.pages) if not p.is_closed()]
            return [{"type": "text", "text": "\n".join(lines)}]
        if name == "switch_window":
            number = int(args["number"])
            if number >= len(self.pages) or self.pages[number].is_closed():
                return [{"type": "text", "text": f"There is no window {number}."}]
            self.current = number
            self.page.bring_to_front()
            return self._answer(f"Now in window {number}.")
        return [{"type": "text", "text": f"There is no tool called {name}."}]


def kept_browser(out: str) -> str:
    """The file that keeps one tester's browser between visits (<their folder>/round<n>); "" for a single visit."""
    out = os.path.abspath(out)
    return os.path.join(os.path.dirname(out), "browser.json") if os.path.basename(out).startswith("round") else ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--out", required=True, help="the run's folder: shots/, downloads/, actions.jsonl")
    ap.add_argument("--files", default="", help="a folder of files the tester may attach")
    ap.add_argument("--pictures", choices=("every", "look"), default="every",
                    help="a screenshot after every action, or only when the tester looks (fewer tokens)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    log = open(os.path.join(args.out, "actions.jsonl"), "a", encoding="utf-8")
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    browser = None

    def send(message: dict) -> None:
        stdout.write((json.dumps(message) + "\n").encode("utf-8"))
        stdout.flush()

    for raw in stdin:
        if not raw.strip():
            continue
        message = json.loads(raw)
        method, ident = message.get("method"), message.get("id")
        if method == "initialize":
            version = message.get("params", {}).get("protocolVersion", "2025-03-26")
            send({"jsonrpc": "2.0", "id": ident, "result": {"protocolVersion": version, "capabilities": {"tools": {}},
                                                              "serverInfo": {"name": "blind-browser", "version": "1"}}})
        elif method == "tools/list":
            send({"jsonrpc": "2.0", "id": ident, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            params = message.get("params", {})
            name, arguments = params.get("name", ""), params.get("arguments") or {}
            started = time.time()
            try:
                if browser is None:   # the browser opens on the first use, not when the tester starts
                    browser = Browser(args.base_url, args.out, args.files, args.pictures)
                content, failed = browser.call(name, arguments), False
            except Exception as e:  # noqa: BLE001 - any failure goes back to the tester in words
                content, failed = [{"type": "text", "text": f"That didn't work: {str(e).splitlines()[0][:300]}"}], True
            said = " | ".join(c["text"] for c in content if c["type"] == "text")[:500]
            log.write(json.dumps({"at": round(started, 2), "seconds": round(time.time() - started, 2), "tool": name,
                                  "args": arguments, "said": said, "failed": failed}, ensure_ascii=False) + "\n")
            log.flush()
            if browser is not None and browser.kept:   # after each step: the visit can be cut at any moment
                try:
                    browser.context.storage_state(path=browser.kept)
                except Exception:  # noqa: BLE001 - the visit goes on; the next one starts as new
                    pass
            send({"jsonrpc": "2.0", "id": ident, "result": {"content": content, "isError": failed}})
        elif method == "ping":
            send({"jsonrpc": "2.0", "id": ident, "result": {}})
        elif ident is not None:
            send({"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"unknown method {method}"}})
        # notifications (no id) need no answer
    if browser is not None:
        browser.browser.close()
        browser.pw.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
