"""Does the app lose work, or say what isn't so? (skill break-the-app; 2026-12-29.) A minute or two, nothing billed.

    python webapp/web/e2e/break_test.py [--shots DIR] [--only REGEX]

Each check does what goes wrong in real life (the window closed while typing, a double click, no network, two windows, an
odd name), then asks two things: is the work still there, and does what the page says match what is in the bank's own git.
The servers and helpers are the browser test's; its ports are 8796 and 5194 unless the same two variables say others.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

os.environ.setdefault("BROWSER_TEST_STANDIN_PORT", "8796")
os.environ.setdefault("BROWSER_TEST_VITE_PORT", "5194")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from browser_test import NO_WINDOW, VITE_PORT, confirm_add_private, own_standin_folder, start_servers, stop  # noqa: E402
from playwright.sync_api import expect, sync_playwright  # noqa: E402

BANK = f"http://127.0.0.1:{VITE_PORT}/banks/Stand-in%20bank"


class Truth:
    """What is really in the bank: its origin's git, read without the app."""

    def __init__(self, folder: str):
        self.origin = Path(folder) / "native" / "origin.git"   # webapp/server/standin.py, _new_bank
        assert self.origin.is_dir(), "the stand-in keeps its bank elsewhere now"

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.origin), *args], capture_output=True, text=True, encoding="utf-8",
                              creationflags=NO_WINDOW).stdout

    def branches(self) -> list:
        return self.git("for-each-ref", "--format=%(refname:short)", "refs/heads").split()

    def holds(self, words: str, on: str = "main") -> bool:
        return bool(self.git("grep", "-l", "-F", words, on).strip())

    def drafts_with(self, words: str) -> list:
        return [b for b in self.branches() if b != "main" and self.holds(words, b)]

    def merges(self, on: str) -> int:
        return int(self.git("rev-list", "--count", "--merges", on).strip() or 0)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots")
    ap.add_argument("--only", type=re.compile)
    args = ap.parse_args()
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    folder = own_standin_folder()
    processes = start_servers(folder)
    failures = []
    try:
        truth = Truth(folder)
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            expect.set_options(timeout=15_000)

            def person():
                context = browser.new_context(viewport={"width": 1440, "height": 900})
                context.add_init_script("localStorage.setItem('overview-seen', '1'); localStorage.setItem('stack-authoring.editor-form', 'fields')")
                return context

            def check(name, f):
                if args.only and not args.only.search(name):
                    return
                context = person()
                try:
                    f(context)
                    print("ok   ", name, flush=True)
                except Exception as e:
                    said = " ".join(str(e).split())[:500]
                    failures.append(name)
                    print("FAIL ", name, "\n        ", said, flush=True)
                    if shots and context.pages:
                        context.pages[-1].screenshot(path=str(shots / (re.sub(r"\W+", "-", name)[:50] + ".png")))
                finally:
                    context.close()

            def question(context, path="algebra/expand-a-square"):
                page = context.new_page()
                page.goto(f"{BANK}/questions")
                closed = page.locator(".qgroup__head button[aria-expanded='false']")
                expect(page.locator(".qgroup__head").first).to_be_visible()
                while closed.count():
                    closed.first.click()
                page.get_by_role("link", name=path, exact=True).click()
                page.get_by_role("link", name="Edit", exact=True).first.click()
                page.get_by_role("radio", name="All the fields").click()
                text = page.get_by_role("textbox", name="Question text", exact=True)
                expect(text).to_be_visible(timeout=30_000)
                return page, text

            def closed_while_typing(context):
                page, text = question(context, "Expand a square")
                at, before = page.url, text.input_value()
                text.fill(before + "<p>An hour of work.</p>")
                page.wait_for_timeout(900)
                page.close(run_before_unload=False)
                page = context.new_page()
                page.goto(at)
                text = page.get_by_role("textbox", name="Question text", exact=True)
                expect(text).to_have_value(re.compile("An hour of work"), timeout=30_000)
                expect(page.get_by_text("never saved is back")).to_be_visible()
                expect(page.locator(".editor-head .badge")).to_have_text("Your edit · not saved yet")
                if shots:
                    page.screenshot(path=str(shots / "brought-back.png"))
                assert not truth.drafts_with("An hour of work"), "it says not saved, and a draft has it"
                # Thrown away, it doesn't come back.
                page.get_by_role("button", name="Throw it away").click()
                expect(text).to_have_value(before)
                page.wait_for_timeout(900)
                page.reload()
                expect(page.get_by_role("textbox", name="Question text", exact=True)).to_have_value(before, timeout=30_000)
                expect(page.get_by_text("never saved is back")).to_have_count(0)
            check("the window closed while typing: the words are back, and can be thrown away", closed_while_typing)

            def changed_meanwhile(context):
                page, text = question(context, "Limit of a rational function")
                at = page.url.split("?")[0]   # the question as it is by then, not the version opened now
                text.fill(text.input_value() + "<p>Mine.</p>")
                page.wait_for_timeout(900)
                page.close(run_before_unload=False)
                other = person()
                theirs, box = question(other, "Limit of a rational function")
                expect(theirs.get_by_text("never saved is back")).to_have_count(0)   # another person's computer
                box.fill(box.input_value() + "<p>Theirs.</p>")
                theirs.get_by_role("button", name="Save draft").click()
                expect(theirs.locator(".editor-head .badge")).to_have_text(re.compile("^Draft"), timeout=30_000)
                other.close()
                page = context.new_page()
                page.goto(at)
                expect(page.get_by_text("The question has changed since then: look at Question text")).to_be_visible(timeout=30_000)
            check("typed, closed, and changed by a colleague meanwhile: it says which part to look at", changed_meanwhile)

            def short_form_closed(context):
                page = context.new_page()
                page.goto(f"{BANK}/new?way=write")
                text = page.get_by_label("What the student reads")
                text.fill("Halve {a} for me.")
                page.keyboard.press("Tab")
                page.get_by_label("The right answer", exact=True).last.fill("{a}/2")
                page.wait_for_timeout(1500)
                page.close(run_before_unload=False)
                page = context.new_page()
                page.goto(f"{BANK}/new?way=write")
                expect(page.get_by_label("What the student reads")).to_have_value("Halve {a} for me.", timeout=30_000)
                expect(page.get_by_label("The right answer", exact=True).last).to_have_value("{a}/2")
                add = page.get_by_role("button", name="Add to bank", exact=True)
                expect(add).to_be_enabled(timeout=20_000)
                add.dblclick()   # the second press fell outside the dialog the first had opened, and closed it
                confirm_add_private(page)
                expect(page).to_have_url(re.compile("/questions/"), timeout=30_000)
                assert truth.holds("for me."), "it says it is in the bank, and main hasn't got it"
                page.goto(f"{BANK}/new?way=write")   # in the bank: the next one starts empty
                expect(page.get_by_label("What the student reads")).to_have_value("", timeout=30_000)
            check("a new question by hand, closed half written: it is back, goes in, and the next starts empty", short_form_closed)

            def left_while_adding(context):
                page = context.new_page()
                held = []
                page.route("**/edits/add", lambda route: held.append(route))   # the adding, made to last
                page.goto(f"{BANK}/new?way=write")
                page.get_by_label("What the student reads").fill("Double {a} at once.")
                page.keyboard.press("Tab")
                page.get_by_label("The right answer", exact=True).last.fill("2*{a}")
                add = page.get_by_role("button", name="Add to bank", exact=True)
                expect(add).to_be_enabled(timeout=20_000)
                add.click()
                confirm_add_private(page)
                tray = page.locator(".adding")
                expect(tray).to_be_visible(timeout=20_000)
                page.locator("header").get_by_role("link", name="Questions", exact=True).click()
                expect(page).to_have_url(re.compile(r"/questions/?$"))   # at once: nothing to wait for
                expect(tray).to_be_visible()
                if shots:
                    page.screenshot(path=str(shots / "left-while-adding.png"))
                page.wait_for_timeout(500)
                held[0].continue_()
                expect(page.get_by_text("is in your bank now").first).to_be_visible(timeout=30_000)
                expect(tray).to_have_count(0)
                expect(page).to_have_url(re.compile(r"/questions/?$"))   # and nobody is moved from where they are
                expect(page.get_by_text("Double {a} at once").or_(page.get_by_text("Double", exact=False)).first).to_be_visible(timeout=20_000)
                expect(page.get_by_text("Just added").first).to_be_visible()
                if shots:
                    page.screenshot(path=str(shots / "after-adding.png"))
                assert truth.holds("at once."), "it says it is in the bank, and main hasn't got it"
            check("another page asked for while a question is being added: it opens at once, and the question gets in", left_while_adding)

            def twice(context):
                page, text = question(context, "Solve a linear equation")
                text.fill(text.input_value() + "<p>Pressed twice.</p>")
                page.keyboard.press("Tab")
                page.get_by_role("button", name="Save draft").dblclick()
                expect(page.locator(".editor-head .badge")).to_have_text("Draft · not in your bank yet", timeout=30_000)
                page.wait_for_timeout(1500)
                drafts = truth.drafts_with("Pressed twice.")
                assert len(drafts) == 1, f"one press or two, one draft: {drafts}"
                assert not truth.holds("Pressed twice."), "a draft, and it is in the bank already"
                before = truth.merges('main')
                page.get_by_role("button", name="Add to bank", exact=True).dblclick()
                expect(page.locator(".next-bar").first).to_contain_text("in your bank", timeout=40_000)
                assert truth.holds("Pressed twice."), "it says it is in the bank, and main hasn't got it"
                page.wait_for_timeout(1500)
                assert truth.merges('main') - before == 1, f"added more than once: {truth.merges('main') - before} times"
            check("Save draft and Add to bank pressed twice: one draft, once in the bank", twice)

            def network_gone(context):
                page, text = question(context, "Sum of two integers")
                text.fill(text.input_value() + "<p>With no network.</p>")
                page.keyboard.press("Tab")
                page.wait_for_timeout(500)
                gone = truth.origin.with_name(truth.origin.name + "-gone")
                for left in range(20, -1, -1):   # Windows refuses while one of the app's git programs is still reading it
                    try:
                        truth.origin.rename(gone)
                        break
                    except PermissionError:
                        if not left:
                            raise
                        page.wait_for_timeout(500)
                try:
                    page.get_by_role("button", name="Save draft").click()
                    said = page.get_by_text("We couldn't save your draft.").or_(page.locator(".editor-head .badge", has_text=re.compile("^Draft")))
                    expect(said.first).to_be_visible(timeout=60_000)
                    if shots:
                        page.screenshot(path=str(shots / "no-network.png"))
                    expect(page.get_by_text("We couldn't save your draft.")).to_be_visible()   # never "saved"
                    expect(text).to_have_value(re.compile("With no network"))
                finally:
                    gone.rename(truth.origin)
                page.get_by_role("button", name="Save draft").click()
                expect(page.locator(".editor-head .badge")).to_have_text("Draft · not in your bank yet", timeout=40_000)
                assert truth.drafts_with("With no network."), "it says it is a draft, and the bank's git hasn't got it"
            check("no network at Save draft: it says so, keeps the words, and the next try saves them", network_gone)

            def server_silent(context):
                page, text = question(context, "Derivative of a polynomial")
                text.fill(text.input_value() + "<p>Unanswered.</p>")
                page.keyboard.press("Tab")
                page.wait_for_timeout(1500)
                page.route("**/api/**", lambda r: r.abort() if r.request.method == "POST" else r.continue_())
                page.get_by_role("button", name="Save draft").click()
                expect(page.get_by_text("We couldn't save your draft.")).to_be_visible(timeout=30_000)
                expect(text).to_have_value(re.compile("Unanswered"))
                page.unroute("**/api/**")
                page.get_by_role("button", name="Save draft").click()
                expect(page.locator(".editor-head .badge")).to_have_text("Draft · not in your bank yet", timeout=40_000)
            check("the app's own server doesn't answer: the words stay, and are saved after", server_silent)

            def two_windows(context):
                first, text = question(context, "Where a parabola crosses the axis")
                second, again = question(context, "Where a parabola crosses the axis")
                text.fill(text.input_value() + "<p>Window one.</p>")
                first.wait_for_timeout(900)
                expect(second.get_by_text("never saved is back")).to_have_count(0)
                first.get_by_role("button", name="Save draft").click()
                expect(first.locator(".editor-head .badge")).to_have_text(re.compile("^Draft"), timeout=40_000)
                again.fill(again.input_value() + "<p>Window two.</p>")
                second.keyboard.press("Tab")
                second.get_by_role("button", name="Save draft").click()
                second.wait_for_timeout(6000)
                if shots:
                    second.screenshot(path=str(shots / "two-windows.png"))
                assert truth.drafts_with("Window one."), "the second window wrote over what the first had saved, without a word"
            check("one question in two windows: what the first saved is never written over in silence", two_windows)

            def odd_name(context):
                page = context.new_page()
                page.goto(f"{BANK}/new?way=write")
                odd = r"<b>Più</b> di {a} & meno? 🎉 \(\frac{1}{2}\) “../..” x|y:*"
                page.get_by_label("What the student reads").fill(odd)
                page.keyboard.press("Tab")
                page.get_by_label("The right answer", exact=True).last.fill("{a}")
                add = page.get_by_role("button", name="Add to bank", exact=True)
                expect(add).to_be_enabled(timeout=20_000)
                add.click()
                confirm_add_private(page)
                expect(page).to_have_url(re.compile("/questions/"), timeout=30_000)
                assert truth.holds("🎉"), "it says it is in the bank, and main hasn't got it"
                page.reload()
                expect(page.get_by_role("heading", level=1)).to_contain_text("Più", timeout=30_000)
            check("a name with accents, signs, an emoji and slashes: in the bank, and it opens again", odd_name)

            def plan_closed(context):
                page = context.new_page()
                page.goto(f"{BANK}/plan/calculus/derivatives/derivative_of_a_polynomial/derivative_of_a_polynomial.xml")
                expect(page.locator(".plan-page .ed-sec").first).to_be_visible(timeout=30_000)
                box = page.locator("main textarea").first
                if not box.is_visible():
                    page.locator("main details > summary").first.click()
                box = page.locator("main textarea:visible").first
                box.fill("A plan of my own words.")
                page.wait_for_timeout(900)
                at = page.url
                page.close(run_before_unload=False)
                page = context.new_page()
                page.goto(at)
                expect(page.get_by_text("never saved is back")).to_be_visible(timeout=30_000)
            check("a plan, closed while typing: the words are back", plan_closed)

            def chat_closed(context):
                page = context.new_page()
                page.goto(f"{BANK}/questions")
                box = page.get_by_role("textbox", name=re.compile("^Message to"))
                if not box.count():
                    page.get_by_role("banner").get_by_role("button", name="Chat").click()
                box.fill("A long wish, half written")
                page.wait_for_timeout(900)
                page.reload()
                expect(page.get_by_role("textbox", name=re.compile("^Message to"))).to_have_value("A long wish, half written", timeout=30_000)
                page.goto(f"{BANK}/new?way=ai")
                page.get_by_label("What question do you want?").fill("A long description")
                page.wait_for_timeout(300)
                page.reload()
                expect(page.get_by_label("What question do you want?")).to_have_value("A long description", timeout=30_000)
            check("the page reloaded with a message half written: it is still in its box", chat_closed)

            def rules_closed(context):
                page = context.new_page()
                for address, words in ((f"{BANK}/rules?layer=mine", "Always write vectors in bold."), (f"http://127.0.0.1:{VITE_PORT}/agents", "Be kind.")):
                    page.goto(address)
                    box = page.locator("main textarea").first
                    expect(box).to_be_visible(timeout=30_000)
                    box.fill(words)
                    page.wait_for_timeout(300)
                    page.close(run_before_unload=False)
                    page = context.new_page()
                    page.goto(address)
                    expect(page.locator("main textarea").first).to_have_value(words, timeout=30_000)
                    page.get_by_role("button", name="Discard changes").first.click()
                    page.wait_for_timeout(300)
                    page.reload()
                    expect(page.locator("main textarea").first).not_to_have_value(words, timeout=30_000)
            check("rules and an assistant's instructions, closed while typing: the words are back, and can be thrown away", rules_closed)

            def quiz_closed(context):
                page = context.new_page()
                address = f"{BANK}/new-quiz"
                page.goto(address)
                page.get_by_label("Name", exact=True).fill("Half a quiz")
                page.get_by_label("Description").fill("Before the exam.")
                page.wait_for_timeout(300)
                page.close(run_before_unload=False)
                page = context.new_page()
                page.goto(address)
                expect(page.get_by_label("Name", exact=True)).to_have_value("Half a quiz", timeout=30_000)
                expect(page.get_by_label("Description")).to_have_value("Before the exam.")
                expect(page.get_by_text("never saved is back")).to_be_visible()
                page.get_by_role("button", name="Throw it away").click()
                expect(page.get_by_label("Name", exact=True)).to_have_value("")
                page.wait_for_timeout(300)
                page.reload()
                expect(page.get_by_label("Name", exact=True)).to_have_value("", timeout=30_000)
                expect(page.get_by_text("never saved is back")).to_have_count(0)
            check("a quiz, its window closed while making it: it is back, and can be thrown away", quiz_closed)
            browser.close()
    finally:
        stop(processes, folder)
    print(f"\n{len(failures)} problem(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
