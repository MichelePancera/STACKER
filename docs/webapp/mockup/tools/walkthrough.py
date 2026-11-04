"""Click through the mockup's main stories with real clicks, screenshot each step.

    python docs/webapp/mockup/tools/walkthrough.py OUT_DIR [story ...]

Stories: newcomer (first visit, AI road, Moodle send), hand (write it myself,
add it, then its page: In bank and the hand road),
bank (blank chat, close and reopen it, fold and filter categories, Select and
the bulk bar, a question's open requests, a screenshot on a message, a quick
change), tools (Ctrl+K, the editor, hiding the preview, Materials from your
menu and beside the paperclip, technical names). Fails on a script error or a
missing button, which is how a broken step shows up.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = (Path(__file__).resolve().parent.parent / "mockup.html").as_uri()


class Walk:
    def __init__(self, page, out, story):
        self.page, self.out, self.story, self.n = page, Path(out), story, 0
        self.errors = []
        page.on("pageerror", lambda e: self.errors.append(str(e)))

    def shot(self, label):
        self.n += 1
        self.page.wait_for_timeout(450)
        self.page.screenshot(path=str(self.out / f"{self.story}-{self.n:02d}-{label}.png"))
        print(f"  {self.n:02d} {label}  [{self.page.evaluate('location.hash')}]")

    def click(self, name, role="button", exact=False, nth=0):
        # Only the product: never the mockup bar, which repeats some names as state buttons.
        loc = self.page.locator("main, .scrim, .topbar, .toast-region").get_by_role(role, name=name, exact=exact)
        loc.nth(nth).click()
        self.page.wait_for_timeout(250)


def newcomer(w):
    p = w.page
    p.goto(PAGE + "#welcome"); p.wait_for_function("!!(window.MK && MK.render)"); p.wait_for_timeout(1500)
    w.shot("welcome")
    w.click("Continue with GitHub"); p.wait_for_timeout(1300); w.shot("bank")
    w.click("Use this bank"); p.wait_for_timeout(1500); w.shot("bank-linked")
    w.click("Continue", role="link"); w.shot("ai-key")
    w.click("Skip for now"); w.shot("ai-skipped")
    w.click("Continue", role="link"); w.shot("ready")
    w.click("Look around first", role="link"); w.shot("questions")
    w.click("New question", role="link"); w.shot("new-no-key")
    p.evaluate("MK.M.hasAiKey = true; MK.render()")  # the newcomer adds a key in Settings meanwhile
    w.click("Cancel", role="link"); w.click("Requests", role="tab"); w.shot("requests")
    w.click("A warm-up: factorise a monic quadratic with random roots", role="link"); w.shot("request")
    w.click("Start working on this"); w.shot("start-dialog")
    w.click("Start working on it"); p.wait_for_timeout(2000); w.shot("plan-thinking")
    p.wait_for_timeout(2800); w.shot("plan-questions")
    p.fill("#composer-plan", "Yes to both."); p.keyboard.press("Control+Enter"); w.shot("plan-ready")
    w.click("Build it"); w.shot("build-start")
    p.wait_for_timeout(4800); w.shot("build-stack-problem")
    p.wait_for_timeout(6500); w.shot("review")
    w.click("No, fix it"); w.shot("review-no")
    w.click("Send to the Planner"); w.shot("build2")
    p.wait_for_timeout(11500); w.shot("review-draft2")
    w.click("What changed", role="tab"); w.shot("what-changed")
    w.click("Add to bank"); w.shot("add-dialog")
    w.click("Add to bank", nth=1); w.shot("added")
    w.click("Send to Moodle", role="link", nth=0); w.shot("send-blocked")
    w.click("Bring from Moodle first", role="link"); w.shot("bring-preview")
    w.click("Bring 3 questions into a draft"); p.wait_for_timeout(2200); w.shot("changes")
    p.get_by_label("Keep Moodle's").check(); p.wait_for_timeout(300); w.shot("changes-chosen")
    w.click("Add to bank"); w.shot("bring-add-dialog")
    w.click("Add to bank", nth=1); p.wait_for_timeout(2200); w.shot("brought")
    w.click("Preview the send", role="link"); w.shot("send-ready")
    w.click("Send 3 questions to Linear algebra 2026 course bank"); w.shot("sending")
    p.wait_for_timeout(3000); w.shot("sent")


def hand(w):
    p = w.page
    p.goto(PAGE + "#new"); p.wait_for_function("!!(window.MK && MK.render)"); p.wait_for_timeout(1500)
    p.evaluate("MK.M.st.new = 'choose'; MK.render()")
    w.shot("new-write")
    w.click("Open the form"); w.shot("blank")
    w.click("Fill the form as if I had typed it"); w.shot("filled")
    w.click("Check with STACK"); w.shot("checking"); p.wait_for_timeout(1800); w.shot("checked")
    w.click("Save draft"); w.shot("save-first")
    w.click("Got it, choose files" if False else "Got it"); w.shot("saved")
    w.click("Add to bank"); w.shot("add-dialog")
    # Added from the editor: the question's page says In bank and shows the hand road
    # (Write by hand, Check with STACK, In your bank), flagged as a best guess.
    w.click("Add to bank", nth=1); p.wait_for_timeout(2200); w.shot("added")
    p.goto(PAGE + "#q-quad"); p.wait_for_timeout(600); w.shot("question-hand-road")
    road = p.locator("main .road").inner_text()
    badge = p.locator("main .qhead-bar .badge").first.inner_text()
    assert "Write by hand" in road and "Check with STACK" in road and "Plan" not in road, road
    assert badge.startswith("In your bank"), badge


def bank(w):
    p = w.page
    p.goto(PAGE + "#questions"); p.wait_for_function("!!(window.MK && MK.render)"); p.wait_for_timeout(1500)
    w.shot("questions")
    w.click("Close the chat"); w.shot("chat-closed")
    w.click("Ask about your bank"); w.shot("chat-open")
    w.click("U07 – Lines and planes"); w.shot("category-folded")
    w.click("U07 – Lines and planes")
    p.select_option("#f-cat", "U09 – Inner products"); p.wait_for_timeout(300); w.shot("category-filtered")
    p.select_option("#f-cat", ""); p.wait_for_timeout(300)
    # Select shows the ticks; two ticked rows bring the bulk bar; Done clears them.
    w.click("Select", exact=True); w.shot("select")
    p.locator('[data-act="tick"]').nth(0).click(); p.wait_for_timeout(200)
    p.locator('[data-act="tick"]').nth(1).click(); p.wait_for_timeout(200); w.shot("bulk-bar")
    w.click("Done", exact=True)
    w.click("Determine a cartesian equation of the plane", role="link"); w.shot("question")
    p.get_by_label("#16 Check it accepts the plane's equation multiplied by a constant").click(); p.wait_for_timeout(300); w.shot("request-picked")
    p.set_input_files("#file-q", str(w.out / f"{w.story}-01-questions.png")); p.wait_for_timeout(500); w.shot("screenshot-attached")
    p.fill("#composer-q", "In the English text, say Find instead of Determine"); w.click("Send", exact=True); w.shot("quick-working")
    p.wait_for_timeout(2900); w.shot("quick-ready")
    w.click("Keep it"); w.shot("quick-keep-dialog")
    p.locator(".scrim").get_by_role("button", name="Keep it").click(); p.wait_for_timeout(2200); w.shot("quick-kept")


def tools(w):
    p = w.page
    p.goto(PAGE + "#questions"); p.wait_for_function("!!(window.MK && MK.render)"); p.wait_for_timeout(1500)
    w.shot("questions")
    p.keyboard.press("Control+k"); p.keyboard.type("effort"); p.wait_for_timeout(300); w.shot("palette")
    p.keyboard.press("Escape")
    p.evaluate("location.hash = 'edit-u0908'"); p.wait_for_timeout(600); w.shot("editor")
    p.locator('[data-act="open-node"][data-arg="4"]').first.click(); w.shot("node-4")
    w.click("Hide the preview"); w.shot("preview-hidden")
    w.click("Show preview"); w.shot("preview-shown")
    # The chat sits under the preview by default (Michele, 2026-10-05): close it, call it back, then as a drawer.
    w.click("Close the chat"); w.shot("chat-closed")
    w.click("Ask the AI author…"); w.shot("mixing")
    p.evaluate("MK.ACTIONS['ed-layout']('drawer'); MK.render()"); p.wait_for_timeout(300); w.shot("layout-drawer")
    w.click("Ask the AI author…"); w.shot("drawer-open")
    p.evaluate("MK.ACTIONS['ed-layout']('split'); MK.render()"); p.wait_for_timeout(300)
    p.evaluate("location.hash = 'new'"); p.wait_for_timeout(500)
    w.click("Attach from your materials"); w.shot("attach-dialog")
    p.fill("#attach-part", "pages 3-4"); w.click("Attach", exact=True); w.shot("attached")
    # Materials from your menu (one view: no Places links in the top bar).
    w.click("Your menu: Michele Pancera"); w.click("Materials", role="menuitem"); p.wait_for_timeout(500); w.shot("materials")
    w.click("Add files", nth=0); w.shot("add-files")
    p.keyboard.press("Escape")
    # Technical names: a switch in Settings → Display, then the list shows them.
    p.evaluate("location.hash = 'settings-display'"); p.wait_for_timeout(500)
    w.click("Show technical names", role="switch")
    p.evaluate("location.hash = 'questions'"); p.wait_for_timeout(500); w.shot("tech-names")


def main() -> int:
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    stories = sys.argv[2:] or ["newcomer", "hand", "bank", "tools"]
    failed = False
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chrome")
        for story in stories:
            print(story)
            page = browser.new_page(viewport={"width": 1440, "height": 900})
            w = Walk(page, out, story)
            try:
                globals()[story](w)
            except Exception as e:  # a missing button or a timeout is a broken step
                failed = True
                print(f"  FAILED at step {w.n + 1}: {str(e).splitlines()[0]}")
                page.screenshot(path=str(out / f"{story}-FAILED.png"))
            if w.errors:
                failed = True
                print("  script errors:", w.errors[:3])
            page.close()
        browser.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
