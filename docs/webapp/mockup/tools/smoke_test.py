"""Open every screen of the mockup in every state, in a real browser.

    python docs/webapp/mockup/tools/smoke_test.py [--shots DIR] [--axe] [--only SCREEN] [--widths 1440,1024,390]

Reports script errors, pages that scroll sideways at desktop (1440), tablet
(1024) and phone (390) widths, and, with --axe, WCAG 2.1 A/AA violations
found by axe-core.
Needs Playwright (Python) and a local Chrome or Edge.
Exit code 1 if anything failed.
"""
import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent.parent
PAGE = (HERE / "mockup.html").as_uri()
AXE = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js"
ROUTES = {"question": "q-u0702", "editor": "edit-u0908", "versions": "versions-u0908", "request": "request-14", "settings": "settings-ai"}
EXTRA = [("question", "q-u0908", ["normal", "flag", "notbuild"]), ("question", "q-u0613", ["normal"]), ("question", "q-u0308", ["normal"]), ("question", "q-venn", ["normal"]),
         ("editor", "edit-u0702", ["normal", "disagree"]), ("editor", "edit-quad", ["normal"]), ("editor", "edit-blank", ["blank"]),
         ("settings", "settings-moodle", ["normal", "connect", "testing", "connerror"]), ("settings", "settings-assistant", ["normal"]), ("settings", "settings-defaults", ["normal"]),
         ("settings", "settings-banks", ["normal"]), ("settings", "settings-display", ["normal"]), ("settings", "settings-language", ["normal"]), ("settings", "settings-account", ["normal"])]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots")
    ap.add_argument("--axe", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--widths", default="1440,1024,390")
    args = ap.parse_args()
    widths = [int(w) for w in args.widths.split(",")]
    shots = Path(args.shots) if args.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    problems = []
    content_notes = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "favicon" not in m.text else None)
        page.goto(PAGE + "#questions")
        page.wait_for_function("!!(window.MK && MK.SCREENS && MK.render)")
        page.wait_for_timeout(1500)
        screens = page.evaluate("Object.fromEntries(Object.entries(MK.SCREENS).map(([k, s]) => [k, (s.states || [['normal','normal']]).map(x => x[0])]))")
        plan = [(sid, ROUTES.get(sid, sid), states, "") for sid, states in screens.items()] + [(*x, "") for x in EXTRA]
        # Your real banks: each bank's list, and every question's page.
        for bank_id in page.evaluate("Object.values(MK.data.banks).filter(b => b.real).map(b => b.id)"):
            plan.append(("questions", "questions", ["normal"], f"MK.M.bankId = '{bank_id}';"))
        for qid in page.evaluate("MK.data.questions.filter(q => q.real).map(q => q.id)"):
            plan.append(("question", f"q-{qid}", ["normal"], ""))
        if args.only:
            plan = [x for x in plan if x[0] == args.only or x[1] == args.only]
        for sid, route, states, pre in plan:
            for st in states:
                for w in widths:
                    page.set_viewport_size({"width": w, "height": 900})
                    errors.clear()
                    page.evaluate(f"""() => {{ MK.M.dialog = null; MK.M.drawer = null; MK.M.palette = false; MK.M.openMenu = null;
                        {pre} MK.M.st[{json.dumps(sid)}] = {json.dumps(st)}; if (MK.onState) MK.onState({json.dumps(sid)}, {json.dumps(st)});
                        if (location.hash !== '#{route}') location.hash = '{route}'; else MK.render(); }}""")
                    page.wait_for_timeout(250)
                    page.evaluate("MK.render()")
                    page.wait_for_timeout(350)
                    over = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    tag = f"{route} [{st}] {pre} @{w}"
                    if errors:
                        problems.append(f"{tag}: script error: {errors[:2]}")
                    if over > 1:
                        wide = page.evaluate("""() => [...document.querySelectorAll('body *')].filter(e => e.getBoundingClientRect().right > document.documentElement.clientWidth + 1 && !e.closest('.table-wrap, .mk-bar, .tabs, .assistant, .road')).slice(0, 3).map(e => e.tagName + '.' + (e.className && e.className.baseVal === undefined ? e.className : '') + ' ' + Math.round(e.getBoundingClientRect().right))""")
                        problems.append(f"{tag}: scrolls sideways by {over}px: {wide}")
                    if shots and (w == 1440 or args.only):
                        page.screenshot(path=str(shots / f"{route}__{st}__{w}.png"), full_page=False)
                    if args.axe and w == 1440:
                        page.add_script_tag(url=AXE)
                        result = page.evaluate("axe.run(document, {runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa']}}).then(r => r.violations.map(v => ({id: v.id, impact: v.impact, n: v.nodes.length, target: v.nodes.slice(0,2).map(n => n.target.join(' ')), msg: v.nodes[0] && v.nodes[0].failureSummary, content: v.nodes.every(n => { const e = document.querySelector(n.target[0]); return e && e.closest('.que'); })})))")
                        for v in result:
                            if v["content"]:  # inside the question's own HTML: the author's to fix, not the mockup's
                                content_notes.append(f"{tag}: in the question's own HTML: axe {v['id']} {v['target']}")
                                continue
                            problems.append(f"{tag}: axe {v['id']} ({v['impact']}, {v['n']}x) {v['target']} :: {(v['msg'] or '')[:160]}")
        browser.close()
    seen = set()
    for line in problems:
        if line not in seen:
            print(line)
            seen.add(line)
    for line in sorted(set(content_notes)):
        print("NOTE " + line)
    print(f"\n{len(seen)} problem(s)")
    return 1 if seen else 0


if __name__ == "__main__":
    sys.exit(main())
