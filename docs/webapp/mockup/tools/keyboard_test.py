"""Walk the mockup with the keyboard only and report what receives focus.

    python docs/webapp/mockup/tools/keyboard_test.py

Checks: Tab order on the Questions page, a menu opened and closed with the
keyboard (My conversations first, reached with the arrow keys; focus returns to its button), Ctrl+K (with no palette button in the
top bar; focus in its box, typing filters, the arrow keys move the highlighted result, Esc gives focus back),
the Help drawer (focus inside, back to Help on Esc), Select and a ticked row bring the bulk bar, the book's chapter folds,
row menus and pull-request dialog, a dialog keeps Tab inside, Esc and its close button close it and give focus back to
what opened it, Enter on the editor's buttons never drops focus to the page, Ctrl+. stops a running build and a quick
change. Exit code 1 on a failed check.
"""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = (Path(__file__).resolve().parent.parent / "mockup.html").as_uri()
FOCUSED = "(() => { const e = document.activeElement; if (!e) return 'none'; const t = (e.getAttribute('aria-label') || e.textContent || e.value || '').trim().replace(/\\s+/g, ' ').slice(0, 50); return e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + ' “' + t + '”'; })()"


def main() -> int:
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(PAGE + "#questions")
        page.wait_for_function("!!(window.MK && MK.render)")
        page.wait_for_timeout(1200)

        print("Tab order on Questions (first 22 stops):")
        page.evaluate("document.activeElement && document.activeElement.blur(); window.scrollTo(0,0)")
        for i in range(22):
            page.keyboard.press("Tab")
            print(f"  {i + 1:2}. {page.evaluate(FOCUSED)}")

        print("\nUser menu by keyboard:")
        page.focus('[data-focus-key="user-menu"]')
        page.keyboard.press("Enter")
        page.wait_for_timeout(150)
        first = page.evaluate(FOCUSED)
        print("  after Enter:", first)
        if "My conversations" not in first:
            failures.append("My conversations isn't the first item of your menu")
        page.keyboard.press("ArrowDown")
        print("  after ArrowDown:", page.evaluate(FOCUSED))
        page.keyboard.press("ArrowUp")
        again = page.evaluate(FOCUSED)
        print("  after ArrowUp:", again)
        if "My conversations" not in again:
            failures.append("ArrowUp didn't come back to My conversations")
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
        back = page.evaluate(FOCUSED)
        print("  after Escape:", back)
        if "Your menu" not in back:
            failures.append("focus didn't return to the user menu button after Escape")

        print("\nCtrl+K:")
        no_btn = page.evaluate("!document.querySelector('.palette-btn')")
        print("  no palette button in the top bar:", no_btn)
        if not no_btn:
            failures.append("the top bar still has a palette button")
        page.focus('[data-focus-key="user-menu"]')
        page.keyboard.press("Control+k")
        page.wait_for_timeout(200)
        open_ = page.evaluate("!!document.querySelector('.palette')")
        print("  palette open:", open_)
        if not open_:
            failures.append("Ctrl+K didn't open the palette")
        where = page.evaluate("document.activeElement.id + ' ' + document.activeElement.getAttribute('role')")
        print("  focus:", where)
        if where != "palette-input combobox":
            failures.append("Ctrl+K didn't put focus in the palette's box (a combobox)")
        before = page.evaluate("document.querySelectorAll('[role=option]').length")
        page.keyboard.type("draft")
        page.wait_for_timeout(150)
        after = page.evaluate("document.querySelectorAll('[role=option]').length")
        print(f"  results: {before} -> {after} after typing 'draft'")
        if not 0 < after < before:
            failures.append("typing in the palette didn't filter its results")
        page.keyboard.press("ArrowDown")
        active = page.evaluate("document.getElementById('palette-input').getAttribute('aria-activedescendant')")
        print("  ArrowDown highlights:", active)
        if after > 1 and active != "palette-opt-1":
            failures.append("ArrowDown didn't move the palette's highlighted result")
        page.keyboard.press("Tab")
        if not page.evaluate("!!document.activeElement.closest('.palette')"):
            failures.append("Tab left the palette")
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
        back = page.evaluate(FOCUSED)
        print("  after Escape:", back)
        if "Your menu" not in back:
            failures.append("focus didn't return to where it was before Ctrl+K")

        print("\nHelp drawer:")
        page.focus('[aria-label="Help and words used here"]')
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
        inside = page.evaluate("!!document.activeElement.closest('.drawer')")
        print("  focus inside the drawer:", inside)
        if not inside:
            failures.append("Help didn't move focus into its drawer")
        page.keyboard.press("Escape")
        page.wait_for_timeout(150)
        back = page.evaluate(FOCUSED)
        print("  after Escape:", back)
        if "Help" not in back:
            failures.append("focus didn't return to Help after its drawer closed")

        print("\nSelect, then tick a row with Space:")
        page.focus('[data-focus-key="select-mode"]')
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
        has_tick = page.evaluate("!!document.querySelector('[data-act=\"tick\"]')")
        print("  row checkboxes after Enter on Select:", has_tick)
        if not has_tick:
            failures.append("Enter on Select didn't show the row checkboxes")
        else:
            page.focus('[data-act="tick"]')
            page.keyboard.press("Space")
            page.wait_for_timeout(200)
            bar = page.evaluate("!!document.querySelector('.bulkbar')")
            print("  bulk bar after Space on a row:", bar)
            if not bar:
                failures.append("Space on a row checkbox didn't bring the bulk bar")
        page.evaluate("MK.ACTIONS['select-mode'](); MK.render()")

        print("\nDialog on a question (Download for Moodle):")
        page.evaluate("location.hash = 'q-u0702'")
        page.wait_for_timeout(500)
        page.evaluate("MK.M.dialog = {id: 'download'}; MK.render()")
        page.wait_for_timeout(300)
        inside = []
        for _ in range(12):
            page.keyboard.press("Tab")
            inside.append(page.evaluate("!!document.activeElement.closest('.dialog')"))
        print("  focus stayed inside for 12 Tabs:", all(inside))
        if not all(inside):
            failures.append("Tab left the dialog")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        closed = page.evaluate("!document.querySelector('.dialog')")
        print("  Esc closed it:", closed)
        if not closed:
            failures.append("Esc didn't close the dialog")

        print("\nA dialog opened from a menu gives focus back to the menu's button (Esc, then its close button):")
        page.evaluate("location.hash = 'q-venn'")
        page.wait_for_timeout(500)
        for how in ("Escape", "close"):
            page.focus('[data-act="toggle-menu"][data-arg="qmore"]')
            page.keyboard.press("Enter")
            page.wait_for_timeout(150)
            page.locator(".menu__item", has_text="Download").first.focus()
            page.keyboard.press("Enter")
            page.wait_for_timeout(200)
            if how == "Escape":
                page.keyboard.press("Escape")
            else:
                page.locator(".dialog [aria-label=Close]").first.click()
            page.wait_for_timeout(200)
            back = page.evaluate(FOCUSED)
            print(f"  after {how}:", back)
            if "More actions" not in back:
                failures.append(f"focus didn't return to More after closing the dialog with {how}")

        print("\nEnter on each of the editor's buttons keeps focus on the page:")
        lost = []
        page.evaluate("location.hash = 'edit-u0908'")
        page.wait_for_timeout(400)
        count = page.evaluate("[...document.querySelectorAll('main button[data-act]:not([disabled])')].length")
        for i in range(count):
            page.goto("about:blank")
            page.goto(PAGE + "#edit-u0908")
            page.wait_for_function("!!(window.MK && MK.render)")
            page.wait_for_timeout(250)
            name = page.evaluate(f"(() => {{ const b = [...document.querySelectorAll('main button[data-act]:not([disabled])')][{i}]; if (!b) return null; b.focus(); return document.activeElement === b ? (b.textContent.trim() || b.getAttribute('aria-label') || b.dataset.act).slice(0, 30) : null; }})()")
            if not name:
                continue
            page.keyboard.press("Enter")
            page.wait_for_timeout(150)
            if page.evaluate("document.activeElement === document.body"):
                lost.append(name)
        print("  focus dropped to the page after:", lost or "none")
        if lost:
            failures.append(f"Enter dropped focus to the page on the editor: {lost}")

        print("\nThe book (a draft): a chapter fold, a row's menu, the pull-request dialog:")
        page.evaluate("MK.M.st.book = 'normal'; MK.onState('book', 'normal'); location.hash = 'book'")
        page.wait_for_timeout(600)
        page.focus('[data-focus-key="ch-22"]')
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
        unfolded = page.evaluate("document.querySelector('[data-focus-key=\"ch-22\"]').getAttribute('aria-expanded')")
        print("  chapter 22 after Enter:", "open" if unfolded == "true" else "folded")
        if unfolded != "true":
            failures.append("Enter didn't unfold a chapter of the book")
        page.focus('[data-focus-key="more-book-exercise-one-mean-ci-bears"]')
        page.keyboard.press("Enter")
        page.wait_for_timeout(200)
        item = page.evaluate(FOCUSED)
        print("  row menu, first item:", item)
        if "Set by hand" not in item:
            failures.append("Enter on a book row's More didn't focus its first menu item")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        back = page.evaluate(FOCUSED)
        print("  after Escape:", back)
        if "More for Exercise 1" not in back:
            failures.append("focus didn't return to the book row's More button")
        page.evaluate("MK.M.st['book-embed'] = 'built'; location.hash = 'book-embed'")
        page.wait_for_timeout(500)
        page.focus('[data-act="dialog"][data-arg="book-pr"]')
        page.keyboard.press("Enter")
        page.wait_for_timeout(300)
        first = page.evaluate(FOCUSED)
        print("  dialog opens on:", first)
        if "Cancel" not in first:
            failures.append("the pull-request dialog didn't put focus on Cancel")
        inside = []
        for _ in range(8):
            page.keyboard.press("Tab")
            inside.append(page.evaluate("!!document.activeElement.closest('.dialog')"))
        print("  focus stayed inside for 8 Tabs:", all(inside))
        if not all(inside):
            failures.append("Tab left the pull-request dialog")
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        if page.evaluate("!!document.querySelector('.dialog')"):
            failures.append("Esc didn't close the pull-request dialog")
        page.evaluate("MK.onState('questions', 'normal')")

        print("\nCtrl+. during a build:")
        page.evaluate("MK.M.story.started = true; MK.M.st.build = 's1'; MK.onState('build','s1'); location.hash = 'build'")
        page.wait_for_timeout(500)
        page.keyboard.press("Control+.")
        page.wait_for_timeout(300)
        st = page.evaluate("MK.state('build')")
        print("  build state after Ctrl+.:", st)
        if st not in ("stopping", "stopped"):
            failures.append("Ctrl+. didn't stop the build")

        print("\nCtrl+. during a quick change (the pill shows it too):")
        page.evaluate("MK.M.st.question = 'quick'; location.hash = 'q-u0702'")
        page.wait_for_timeout(400)
        pill = page.evaluate("!!document.querySelector('.topbar .run-pill .btn--stop')")
        print("  pill with Stop:", pill)
        if not pill:
            failures.append("a running quick change shows no pill with Stop")
        page.keyboard.press("Control+.")
        page.wait_for_timeout(200)
        st = page.evaluate("MK.state('question')")
        print("  state after Ctrl+.:", st)
        if st != "normal":
            failures.append("Ctrl+. didn't stop the quick change")
        browser.close()
    print("\n" + ("\n".join("FAIL: " + f for f in failures) if failures else "all keyboard checks passed"))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
