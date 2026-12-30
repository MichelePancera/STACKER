"""
An analysis as a page to send to somebody who has never seen STACKER, and its conclusion as one paragraph to paste.

The saved report was the Guide's summary for the chat made into a page: numbers such as F10, "GENERALFEEDBACK", the same
question under four headings, and no line saying how each one stands. A head of department wanted to forward it and
couldn't (T05, 2026-12-29). This one is written from what the analysis's page shows (`analysis_run.view`), so the two
never disagree, and by code: no AI call, so nothing in it that the analysis didn't find.

    conclusion(view) -> the paragraph
    page(view)       -> the whole page, HTML with no script and nothing loaded from elsewhere
"""

import datetime
import html
import re

_SAYS = {"fix": "To fix", "doubt": "To judge", "better": "Could be better", "fixed": "Put right in a draft", "fine": "Nothing to say",
         "unchecked": "Not checked"}
_ORDER = list(_SAYS)
_EVERYDAY = [(r"\bGENERAL ?FEEDBACK\b", "worked solution"), (r"\bQUESTION ?TEXT\b", "question text"), (r"\bQUESTION ?VARIABLES\b", "question variables"),
             (r"\bSPECIFIC ?FEEDBACK\b", "feedback"), (r"\bPRT feedback\b", "feedback"), (r"\bprt\d+:? node (\d+)\b", lambda m: f"check {int(m.group(1)) + 1} of the marking"),
             (r"\bPRTs?\b", "marking")]


def everyday(text: str) -> str:
    """Without the names STACK's files use, which mean nothing to who only reads what is wrong."""
    for name, word in _EVERYDAY:
        text = re.sub(name, word, text)
    text = re.sub(r"</?[a-zA-Z][^<>]*>", "", re.sub(r"^scored \d: ", "", text))   # the page's tags, and a mark nobody was told the scale of
    return re.sub(r"(?<!\.)\.\.(?!\.)", ".", text)


_ARG = r"\{((?:[^{}]|\{[^{}]*\})*)\}"


def _one(part: str) -> str:   # 1/2x would be read as a half of x
    return part if re.fullmatch(r"\d+|\w", part) else f"({part})"


def without_latex(text: str) -> str:
    """Formulas as one would type them in an email: \\(\\frac{x+1}{x}\\) is (x+1)/x. The page holds no script, so it can't draw them."""
    text = re.sub(r"\{[@#](.*?)[@#]\}", r"\1", text)
    text = re.sub(r"</?[a-zA-Z][^>]*>", " ", text)
    for _ in range(3):   # a fraction in a fraction
        text = re.sub(r"\\[dt]?frac" + _ARG + _ARG, lambda m: f"{_one(m[1])}/{_one(m[2])}", text)
        text = re.sub(r"\\sqrt" + _ARG, r"√(\1)", text)
    text = re.sub(r"\^\{?([0-9])\}?(?![0-9])", lambda m: "⁰¹²³⁴⁵⁶⁷⁸⁹"[int(m[1])], text)
    for tex, sign in ((r"\\(?:cdot|times)\b ?", "·"), (r"\\infty\b", "∞"), (r"\\pi\b", "π"), (r"\\(?:to|rightarrow)\b", "→"), (r"\\leq?\b", "≤"), (r"\\geq?\b", "≥"),
                      (r"\\neq?\b", "≠"), (r"\\pm\b", "±"), (r"\\int\b", "∫"), (r"\\[,;:! ]", " "), (r"\\(?:left|right)\b", ""), (r"\\[()\[\]]", ""), (r"\\([a-zA-Z]+)", r"\1")):
        text = re.sub(tex, sign, text)
    return " ".join(text.replace("{", "").replace("}", "").split())


def _plain(text: str) -> str:
    return without_latex(everyday(text or "")).strip()


def _count(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def _listed(names: list, most: int = 4) -> str:
    rest = f" and {len(names) - most} more" if len(names) > most else ""
    return ", ".join(names[:most]) + rest


def _tried(t: dict) -> str:
    if t.get("coincides"):
        return (f"“{_plain(t['typed'])}” is taken as right on {t['full']} of {t['variants']} variants, probably because the mistake gives the right value there. "
                "The marking is fine, but there the question can't tell who made it" + (f" ({_plain(t['why'])})" if t["why"] else ""))
    got = "is refused by the box" if t["invalid"] else "gets full marks" if t["full"] == t["variants"] else "loses marks" if not t["full"] else \
        f"gets full marks on {t['full']} of {t['variants']} variants"
    return f"“{_plain(t['typed'])}” {got}, and the AI says it is {t['said']}" + (f": {_plain(t['why'])}" if t["why"] else "")


def standing(view: dict) -> list:
    """[{name, where, level, why: [..]}] of every question, the worst first: how it stands, and what puts it there."""
    said, settled = {}, set()
    for finding in view["findings"]:
        for q in finding["questions"]:
            if q["decision"] == "fixed":
                settled.add(q["path"])
            if q["decision"] in ("fixed", "skipped"):
                continue
            what = "; ".join(map(_tried, q["tried"][:2])) or _plain(q["detail"])
            said.setdefault(q["path"], []).append((finding["level"], finding["title"], what))
    rows = []
    for q in view["questions"]:
        level = view["level_of"].get(q["path"]) or ("unchecked" if not q["checked"] else "fixed" if q["path"] in settled else "fine")
        # A fault with what happened; a suggestion by its name only, or the table is what the page already is.
        why = [title if level == "better" else f"{title}. {what}" for at, title, what in said.get(q["path"], []) if at == level]
        rows.append({"name": _plain(q["name"]), "where": q["where"], "level": level, "why": list(dict.fromkeys(why))})
    return sorted(rows, key=lambda row: _ORDER.index(row["level"]))


def conclusion(view: dict) -> str:
    """How the questions stand, in one paragraph for an email to somebody who has never seen the app."""
    if not view["checked"]:
        return ""
    counts, rows = view["counts"], standing(view)
    named = {level: [r["name"] for r in rows if r["level"] == level] for level in _ORDER}
    looked = view["ai"] and any(p["id"] == "reading" and p["state"] == "done" for p in view["parts"])
    checked = view["checked"] - view["unchecked"]
    said = [f"{_count(checked, 'question')} of {view['bank']} {'was' if checked == 1 else 'were'} checked on {_day(view['created'])}: STACK, the system "
            "that marks them, was given the right answers and the usual mistakes" + (", and an AI tried others a student might give." if looked else ".")]
    said.append(f"{counts['fix']} {'needs' if counts['fix'] == 1 else 'need'} fixing: {_listed(named['fix'])}." if counts["fix"] else "None is broken.")
    if counts["doubt"]:
        said.append(f"{counts['doubt']} may mark an answer unfairly, and a teacher should look: {_listed(named['doubt'])}.")
    if counts["better"]:
        common = [title for finding in view["findings"] if finding["level"] == "better" for title in [finding["title"]] * sum(1 for q in finding["questions"] if not q["decision"])]
        most = max(dict.fromkeys(common), key=common.count, default="")
        said.append(f"{counts['better']} {'works' if counts['better'] == 1 else 'work'} but could be better" + (f"; the most common remark is “{most.lower()}”." if most else "."))
    if counts["fixed"]:
        said.append(f"{counts['fixed']} {'has' if counts['fixed'] == 1 else 'have'} been put right in a draft, not in the bank yet.")
    missing = [_plain(m["what"]).rstrip(".") for m in view["missing"] if m["decision"] not in ("fixed", "skipped")]
    if missing:
        said.append(f"Still missing from the set: {'; '.join(m[:1].lower() + m[1:] for m in missing[:3])}.")
    if view["unchecked"]:
        said.append(f"{_count(view['unchecked'], 'question')} couldn't be checked: STACK didn't answer.")
    if view["running"] or any(p["state"] != "done" for p in view["parts"]):
        said.append("The analysis isn't complete, so this may change.")
    return " ".join(said)


def _day(created: str) -> str:
    try:
        day = datetime.date.fromisoformat(created[:10])
    except ValueError:
        return created[:10]
    return f"{day.day} {day:%B %Y}"


_CSS = """
:root { --bg: #fbfaf8; --card: #fff; --text: #1f2328; --muted: #5d636b; --line: #e3e1dc; --fix: #a8201a; --doubt: #8a5a00; --better: #1f5f8b; --fine: #2f6b3a; }
@media (prefers-color-scheme: dark) { :root { --bg: #17181a; --card: #1f2023; --text: #e8e6e3; --muted: #a3a7ad; --line: #33353a; --fix: #ff9a92; --doubt: #e9bd62; --better: #8cc4ea; --fine: #93cf9d; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { max-width: 900px; margin: 0 auto; padding: 32px 16px 64px; }
h1 { font-size: 1.7rem; margin: 0 0 4px; } h2 { font-size: 1.25rem; margin: 36px 0 8px; } h3 { font-size: 1.05rem; margin: 20px 0 4px; }
.muted { color: var(--muted); } .small { font-size: .9rem; }
.short { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 14px 18px; }
table { border-collapse: collapse; width: 100%; background: var(--card); border: 1px solid var(--line); }
th, td { text-align: left; vertical-align: top; padding: 8px 12px; border-top: 1px solid var(--line); overflow-wrap: anywhere; }
td:nth-child(2) { white-space: nowrap; font-weight: 600; } td p { margin: 0 0 4px; }
.fix { color: var(--fix); } .doubt { color: var(--doubt); } .better { color: var(--better); } .fine, .fixed { color: var(--fine); }
li { margin: 4px 0; } footer { margin-top: 40px; }
@media print { body { background: #fff; } tr { break-inside: avoid; } }
"""


def page(view: dict) -> str:
    """The report to save: the conclusion, a line for each question, what is missing, the groups, and what wasn't done."""
    from agents.analysis_run import PART_SAYS
    def safe(text: str) -> str:
        return html.escape(text, quote=False)
    title = f"Analysis of {view['bank']}"
    scope = f" · {', '.join(view['only'])}" if view["only"] and len(view["only"]) < 4 else ""
    body = [f"<header><h1>{safe(title)}</h1><p class=\"muted small\">{_day(view['created'])}{safe(scope)} · {_count(view['total'], 'question')}</p></header>",
            f"<h2>In short</h2><p class=\"short\">{safe(conclusion(view))}</p>" if view["checked"] else "<p>Nothing was checked yet.</p>",
            "<h2>How each question stands</h2><table><thead><tr><th>Question</th><th>How it stands</th><th>Why</th></tr></thead><tbody>"]
    for row in standing(view):
        where = f"<br><span class=\"muted small\">{safe(row['where'])}</span>" if row["where"] else ""
        body.append(f"<tr><td>{safe(row['name'])}{where}</td><td class=\"{row['level']}\">{_SAYS[row['level']]}</td><td>"
                    + "".join(f"<p>{safe(why)}</p>" for why in row["why"]) + "</td></tr>")
    body.append("</tbody></table><p class=\"muted small\">To fix: STACK shows the fault. To judge: a right answer may lose marks, or a wrong one get them; the AI "
                "can be wrong about which is right. Could be better: it works.</p>")
    study = view.get("teaching")
    if study:
        body.append(f"<h2>The set as teaching</h2><p>{safe(_plain(study['picture']))}</p><p class=\"muted small\">An AI's reading of the whole set, for a teacher to weigh.</p>"
                    "<h3>What the questions ask of a student</h3><ul>" + "".join(f"<li>{safe(a['says'].capitalize())}: {a['n']} of {study['total']}</li>" for a in study["asks"]) + "</ul>")
        for title_, items in (("What would improve it most", [f"{safe(_plain(a['what']))} <b>To do:</b> {safe(_plain(a['change']))}" + (f" <span class=\"muted small\">({safe(_listed(list(map(_plain, a['where']))))})</span>" if a["where"] else "") for a in study["advice"]]),
                              ("Usual mistakes, and what the student is told", [f"{safe(_plain(m['what']))}: <b>{'answered' if m['answered'] else 'not answered'}</b>. {safe(_plain(m['told']))}" for m in study["mistakes"]]),
                              ("What it does well", [safe(_plain(s)) for s in study["strong"]])):
            if items:
                body.append(f"<h3>{title_}</h3><ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>")
    missing = [m for m in view["missing"] if m["decision"] not in ("fixed", "skipped")]
    if missing:
        body.append("<h2>What is missing</h2><ul>" + "".join(f"<li><b>{safe(_plain(m['what']))}</b> <span class=\"muted\">{safe(_plain(m['why']))}</span></li>" for m in missing) + "</ul>")
    if view["groups"]:
        body.append("<h2>Group by group</h2>")
        for group in view["groups"]:
            body.append(f"<h3>{safe(_plain(group['title']))}</h3><p class=\"muted small\">{safe(_plain(group['goal']))} {_count(len(group['questions']), 'question')}.</p>"
                        + (f"<p>{safe(_plain(group['works']))}</p>" if group["works"] else "")
                        + ("<ul>" + "".join(f"<li>{safe(_plain(i['what']))} <span class=\"muted\">{safe(_plain(i['change']))}</span></li>" for i in group["issues"]) + "</ul>"
                           if group["issues"] else ""))
    left = [PART_SAYS[p["id"]] for p in view["parts"] if p["state"] != "done"]
    if left:
        body.append(f"<h2>Not in this report</h2><p>It didn't finish: {safe(', '.join(left))}.</p>")
    return (f"<!doctype html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>{safe(title)}</title>"
            f"<style>{_CSS}</style></head><body><main>" + "\n".join(body) + "<footer class=\"muted small\">Made with STACKER.</footer></main></body></html>\n")
