"""
The screenshots of the app's documentation (documentation/docs/assets/screens/<id>.png, issue #47).

    python tools/docs_screenshots.py                    # every page
    python tools/docs_screenshots.py --only editor,plan # some
    python tools/docs_screenshots.py --url http://127.0.0.1:5173   # an app already running on the stand-in

Taken on the stand-in (webapp/server/standin.py: practice banks, a fake STACK and scripted
assistants, nothing real touched, nothing billed), at desktop width (1440 x 900), in the light
theme, so they can be made again after any change to a page instead of being edited by hand.
The servers start as the browser test starts its own (webapp/web/e2e/browser_test.py), on their
own ports, so the two can run side by side. Needs what the browser test needs: Playwright
(Python), a local Chrome and `npm install` done in webapp/web.

One picture per page of the app, named by its id in webapp/web/src/shell/pages.json, as the
documentation's pages are (tests/test_documentation.py checks each picture a page shows exists).
To add one: a line in SHOTS, then the picture's line in the page (contributors/writing-pages.md).
"""
import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCREENS = ROOT / "documentation" / "docs" / "assets" / "screens"
# Ports of their own (the browser test's are 8766 and 5174), read by browser_test when it is imported.
os.environ.setdefault("BROWSER_TEST_STANDIN_PORT", "8776")
os.environ.setdefault("BROWSER_TEST_VITE_PORT", "5184")
sys.path.insert(0, str(ROOT / "webapp" / "web" / "e2e"))

BANK = "/banks/Stand-in%20bank"
QUESTION = "algebra/sum_of_two_integers/sum_of_two_integers.xml"
# The stand-in's issues: #1 has two sub-issues (so it can run as a batch), #4 is on its own.
PARENT_ISSUE = 1
# Seen once: About STACKER would open over the first bank page.
QUIET_START = ("try { localStorage.setItem('overview-seen', '1'); localStorage.setItem('stack-authoring.editor-form', 'fields'); "
               "localStorage.setItem('last-bank', 'Stand-in bank'); } catch (e) {}")


DESCRIPTION = "Students factorise a monic quadratic with two whole-number roots"
# The draft the stand-in starts with that holds only its plan, opened on its own branch.
PLAN_ONLY = ("plan/algebra/difference_of_two_squares/difference_of_two_squares.xml"
             "?branch=question-edit/difference-of-two-squares-standin")


def questions_open(page, base):
    """The bank's questions with every category open (they start closed), so the Status column shows."""
    page.goto(base + BANK)
    page.locator(".qgroup__head").first.wait_for(timeout=15_000)
    closed = page.locator(".qgroup__head button[aria-expanded='false']")
    while closed.count():
        closed.first.click()


def new_question_described(page, base):
    """New question with a description typed, so Start planning is on."""
    page.goto(base + BANK + "/new?way=ai")
    page.get_by_label("What question do you want?").fill(DESCRIPTION)


def short_form(page, base):
    """Write it myself, its short form filled in: a text, its right answer, a usual mistake."""
    page.goto(base + BANK + "/new/write?name=Solve%20a%20linear%20equation")
    page.get_by_label("What the student reads").fill("Solve {a}x + {b} = {c}.")
    page.get_by_label("The right answer", exact=True).last.fill("({c}-{b})/{a}")
    page.get_by_role("button", name="A usual mistake").click()
    page.get_by_label("Usual mistake 1: what they answer").fill("({c}+{b})/{a}")
    page.get_by_label("Usual mistake 1: what you tell them").fill("Take {b} from both sides, not add it.")
    page.get_by_text(re.compile("^10 versions")).wait_for(timeout=20_000)
    page.wait_for_timeout(2_500)   # the preview follows


def materials_with_a_file(page, base):
    """Your materials with one small file of the person's own, so the list and its buttons show."""
    page.goto(base + BANK + "/materials")
    page.locator("input[type=file]").set_input_files(files=[{
        "name": "factorising-notes.md", "mimeType": "text/markdown",
        "buffer": b"# Factorising quadratics\n\nWeek 1: monic quadratics with whole-number roots.\n"}])
    page.get_by_text("factorising-notes.md").first.wait_for(timeout=15_000)


def start_ai_question(page, base):
    """The AI author's page at the review: the draft's preview, its marks to confirm (the stand-in's scripted run)."""
    new_question_described(page, base)
    page.get_by_role("button", name="Start planning").click()
    page.wait_for_url("**/ai/*", timeout=30_000)
    page.get_by_role("button", name="Build it").first.wait_for(timeout=60_000)
    page.get_by_role("button", name="Build it").first.click()
    page.get_by_text(re.compile(r"Answers to confirm \(\d+ left\)")).first.wait_for(timeout=90_000)
    page.wait_for_timeout(3_000)  # the preview loads


def run_batch(page, base):
    """Issue #1 run as a batch: its two questions, each with a Planner of its own."""
    page.goto(base + f"{BANK}/requests/{PARENT_ISSUE}/batch")
    page.get_by_role("button", name="Run as a batch").click()
    page.wait_for_timeout(6_000)  # the Planners start, a few at once


# Settings and Setup belong to the desktop app: outside it they only say so. Their answers are
# faked in this browser, as the browser test fakes them (its desktop_states_faked), so nothing
# reaches a real server's settings. What the pictures show: one AI key saved, IDEMS's STACK.
def analysis(page, base):
    """Analyze, chosen in the Overview's box, run on the whole bank."""
    page.goto(base + BANK)
    page.get_by_role("radio", name="Analyze").click()
    page.get_by_role("button", name="Analyze", exact=True).click()
    page.wait_for_selector(".an-legend", timeout=30_000)
    page.get_by_role("button", name="Stop").wait_for(state="hidden", timeout=180_000)


SHEET = """Exercise sheet 3: quadratics
1. Expand and simplify \\((x-5)^2\\).
2. Solve \\(2x^2-7x+3=0\\).
3. For which values of \\(k\\) does \\(x^2+kx+9=0\\) have exactly one solution?
4. Prove that the square of an odd number is odd.
5. Simplify \\(\\frac{x^2-9}{x^2+5x+6}\\).
6. Sketch the graph of \\(y=x^2-4\\).
"""


def document(page, base):
    """From a document: a sheet's exercises, listed to choose from."""
    page.goto(base + BANK + "/new?way=document")
    page.locator(".doc-drop input[type=file]").set_input_files({"name": "Exercise sheet 3.txt", "mimeType": "text/plain", "buffer": SHEET.encode()})
    page.get_by_role("button", name="Find the questions").click()
    page.locator(".doc-more").wait_for(timeout=30_000)


def question_set(page, base):
    """Several together: three questions written, the first one open to be tried."""
    page.goto(base + BANK + "/new?way=several")
    page.get_by_label("Which questions do you want?").fill("Three questions on squares, easier first.")
    page.get_by_role("button", name="Make the questions").click()
    page.get_by_role("button", name="Add all 3 to bank").wait_for(timeout=60_000)
    page.locator("button.set-item").nth(1).click()
    page.frame_locator(".set-one iframe").locator("input").first.wait_for(timeout=30_000)


def _providers():
    """
    Every AI key Settings holds, as the server lists them (webapp/server/settings.py), with Anthropic's
    saved. Read from the server's own list: a hand-written one showed only Anthropic and xAI after
    OpenAI and OpenRouter joined (tester, 2026-12-04).
    """
    sys.path.insert(0, str(ROOT))
    from webapp.server.settings import APP_VERSION, PROVIDERS, one_key_models

    listed = [{"id": pid, "name": spec["name"], "short": spec["short"], "env": spec["env"],
               "first_run": spec["first_run"], "saved": pid == "anthropic", **one_key_models(pid)}
              for pid, spec in PROVIDERS.items()]
    return listed, APP_VERSION


PROVIDERS_SHOWN, VERSION_SHOWN = _providers()
DESKTOP_SETTINGS = {
    "setup_done": True,
    "ai": {"providers": PROVIDERS_SHOWN, "setup": {}},
    "github": {"login": "you-standin", "problem": None},
    "banks": [{"name": "Stand-in bank", "path": "C:\\Users\\you\\banks\\stand-in", "layout": "native", "default": True}],
    "banks_problem": None,
    "stack": {"url": "https://stackapi-1-43834256136.europe-west1.run.app", "is_idems": True,
              "idems_url": "https://stackapi-1-43834256136.europe-west1.run.app",
              "edinburgh_url": "https://stack-api.maths.ed.ac.uk", "is_edinburgh": False},
    "open_bank": {"dir": "C:\\Users\\you\\AppData\\Roaming\\STACK Authoring\\open_bank\\STACKER-open-bank-dc73edfc",
                  "url": "https://git.idems.international/IDEMSInternational/STACKER-open-bank.git",
                  "default_url": "https://git.idems.international/IDEMSInternational/STACKER-open-bank.git",
                  "own": False, "cloned": True, "has_index": True, "has_catalog": True, "busy": "",
                  "updated": "2026-11-26 09:00", "update_problem": "", "problem": ""},
    "moodle": {"import_url": ""},
    "batches": {"max_runs": 3, "default_max_runs": 3},
    "reporting": {"issues": "auto", "upstream": "draft", "fixes": "auto", "repo": "", "default_repo": ""},
    "computer": {"version": VERSION_SHOWN,"data_dir": "C:\\Users\\you\\AppData\\Roaming\\STACK Authoring",
                 "logs": "C:\\Users\\you\\AppData\\Roaming\\STACK Authoring\\logs", "bank_folder": "C:\\Users\\you\\banks"},
}


def as_desktop(page):
    page.route("**/api/me", lambda r: r.fulfill(json={"login": "you-standin", "desktop": True}))
    page.route("**/api/settings", lambda r: r.fulfill(json=DESKTOP_SETTINGS))


def desktop_pipeline(page, base):
    """The Assistants page as the desktop app shows it: each box with its switch, model and effort (faked, as above)."""
    agents = page.request.get(base + "/api/agents").json()["agents"]
    models = [{"id": "claude-sonnet-5-6", "name": "Claude Sonnet 5.6", "key": "ANTHROPIC_API_KEY",
               "efforts": ["low", "medium", "high"]}]
    view = {"agents": [{"agent": a["agent"], "name": a["name"], "role": a["role"], "model": "claude-sonnet-5-6",
                        "effort": "medium", "efforts": ["low", "medium", "high"],
                        "recommended": {"model": "claude-sonnet-5-6", "effort": "medium"},
                        "can_switch_off": a["can_switch_off"], "enabled": True, "off_means": a["off_means"]}
                       for a in agents],
            "models": models, "author_enabled": True, "cache_ttl": "5m", "cache_ttls": ["5m", "1h"]}
    as_desktop(page)
    page.route("**/api/settings/assistants", lambda r: r.fulfill(json=view))
    page.goto(base + "/pipeline")


def desktop_settings(page, base):
    as_desktop(page)
    page.goto(base + "/settings/keys")


def desktop_setup(page, base):
    as_desktop(page)
    page.goto(base + "/setup/start")
    page.wait_for_timeout(7000)   # its picture plays once


def moodle_with_import_page(page, base):
    """The Moodle page once an import page is set, as Settings › Moodle sets it (the stand-in's own switch)."""
    page.request.put(base + "/api/standin/moodle",
                     data={"import_url": "https://moodle.example.org/question/bank/importquestions/"})
    page.goto(base + BANK + "/quizzes")


def open_quiz(page, base, edit=False):
    """The quiz draft the stand-in starts with, or its editor."""
    page.goto(base + BANK + "/quizzes")
    page.get_by_role("link", name="Algebra warm-up").first.click()
    page.wait_for_url("**/quizzes/*", timeout=15_000)
    if edit:
        page.goto(page.url.split("?")[0] + "/edit")


# (id in pages.json, the address on the stand-in, or a step that gets there). The two that start
# assistants come last: a conversation still waiting follows the person to every later page.
SHOTS = [
    ("questions", None, questions_open),
    ("question", f"{BANK}/questions/{QUESTION}", None),
    ("editor", f"{BANK}/edit/{QUESTION}", None),
    ("plan", f"{BANK}/{PLAN_ONLY}", None),
    ("new_question", None, new_question_described),
    ("blank_question", None, short_form),
    ("materials", None, materials_with_a_file),
    ("drafts", f"{BANK}/drafts", None),
    ("requests", f"{BANK}/requests", None),
    ("request", f"{BANK}/requests/{PARENT_ISSUE}", None),
    ("moodle", None, moodle_with_import_page),
    ("quiz", None, open_quiz),
    ("quiz_editor", None, lambda page, base: open_quiz(page, base, edit=True)),
    ("new_quiz", f"{BANK}/new-quiz?questions=algebra/sum_of_two_integers/sum_of_two_integers.xml,"
                 "algebra/expand_a_square/expand_a_square.xml", None),
    ("pipeline", None, desktop_pipeline),
    ("agents", "/agents", None),
    ("documentation", "/agents?agent=documentation&page=app/pages/editor.md", None),
    ("rules", f"{BANK}/rules", None),
    ("settings", None, desktop_settings),
    ("setup", None, desktop_setup),
    ("analysis", None, analysis),
    ("document", None, document),
    ("set", None, question_set),
    ("batch", None, run_batch),
    ("conversation", None, start_ai_question),
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Take the documentation's screenshots on the stand-in.")
    parser.add_argument("--url", help="an app already running on the stand-in (else this starts its own)")
    parser.add_argument("--only", help="ids, comma-separated")
    args = parser.parse_args()
    wanted = set(args.only.split(",")) if args.only else None

    from playwright.sync_api import sync_playwright
    import browser_test  # its server start and stop, so both stay the same

    folder = "" if args.url else browser_test.own_standin_folder()
    processes = [] if args.url else browser_test.start_servers(folder)
    base = args.url or f"http://127.0.0.1:{browser_test.VITE_PORT}"
    SCREENS.mkdir(parents=True, exist_ok=True)
    failed = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome")
            for page_id, address, step in SHOTS:
                if wanted and page_id not in wanted:
                    continue
                # A fresh context each time: no chat, selection or scroll carried over from the last page.
                context = browser.new_context(viewport={"width": 1440, "height": 900}, color_scheme="light")
                context.add_init_script(QUIET_START)
                page = context.new_page()
                try:
                    if step:
                        step(page, base)
                    else:
                        page.goto(base + address)
                    try:
                        page.wait_for_load_state("networkidle", timeout=10_000)
                    except Exception:
                        pass  # a page with a live stream (the chat's) is never idle: the wait below is enough
                    page.wait_for_timeout(800)  # fonts, MathJax and the preview settle
                    page.screenshot(path=str(SCREENS / f"{page_id}.png"))
                    print(f"  {page_id}.png")
                except Exception as error:  # one page failing shouldn't lose the others
                    failed.append(page_id)
                    print(f"  {page_id}: FAILED ({str(error).splitlines()[0]})", file=sys.stderr)
                finally:
                    context.close()
            browser.close()
    finally:
        if processes:
            browser_test.stop(processes, folder)
    if failed:
        print(f"Failed: {', '.join(failed)}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
