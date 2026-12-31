"""
The app's evals (Michele, 2026-12-28; evals/README.md): someone who has never seen STACKER is given
an objective, and we keep what it cost them: time, clicks, detours, errors met, what annoyed them.

    python tools/evals.py tasks                                  # the objectives
    python tools/evals.py run T01 --out ../blind-runs/w1   # one tester, the app on Haiku (billed)
    python tools/evals.py add ../blind-runs/w1/T01 --task T01     # record a run made by hand
    python tools/evals.py page                                   # write evals/scoreboard.html again

WHAT IS WHERE. evals/tasks/*.md: one objective each, in a teacher's words. evals/eval_runs.jsonl: one
line a run, never edited, so "better or worse than before" is a lookup. evals/scoreboard.html: both, on one
page with a search box (made from them; don't edit it). A run's pictures and full log stay in --out,
outside the repo.

WHAT `run` DOES: a new team folder with one person on the team stand-in (webapp/server/teamstand.py: the
real app and assistants, the real STACK-API, a fake GitHub, never a real bank), one blind tester
(tools/blind_tester.py, on the person's Claude login), the record, and the server stopped.

THE NUMBERS come from the browser's own log and the server's, not from the tester's memory:
- minutes: first action to last. An AI tester is not a person: compare runs with each other, not with a clock.
- clicks: clicks, choices and key presses. `par` in the task is the shortest road we want.
- looks: times they stopped to look at the screen, the nearest we have to "had to think".
- detours: times they came back to a page they had already left.
- app_errors: answers 500 and over, and Python tracebacks, in the server's log.
Wrong turns, confusions and annoyances are the tester's own words.
"""

import argparse
import datetime
import glob
import html
import json
import os
import re
import site
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
EVALS = os.path.join(REPO, "evals")
RESULTS = os.path.join(EVALS, "eval_runs.jsonl")
PERSONAS = os.path.join(HERE, "blind_personas")
CLICKS = ("click", "click_at", "choose", "press", "drag")
SAID = ("confusions", "had_to_think", "annoyed_by", "wanted_but_couldnt", "words_not_understood")
IMPRESSIONS = ("would_use_why", "next_time_why", "compared", "to_a_colleague", "liked", "put_off")   # Michele, 2026-12-30: what they thought of the app


# --- The objectives -------------------------------------------------------------------------------


def read_task(path: str) -> dict:
    """A task file: `key: value` lines between two `---`, then what the tester is told."""
    with open(path, encoding="utf-8") as f:
        _, head, body = f.read().split("---\n", 2)
    task = dict(line.split(":", 1) for line in head.splitlines() if ":" in line)
    task = {key.strip(): value.strip() for key, value in task.items()}
    return {**task, "told": body.strip(), "file": os.path.basename(path)}


def tasks() -> dict:
    found = [read_task(path) for path in sorted(glob.glob(os.path.join(EVALS, "tasks", "*.md")))]
    return {task["id"]: task for task in found}


def persona(task: dict) -> str:
    """What the tester reads: who they are (a persona's own section) and the objective. Nothing else of the task file."""
    with open(os.path.join(PERSONAS, task["who"] + ".md"), encoding="utf-8") as f:
        who = re.search(r"## Who you are\s*(.*?)\n## ", f.read(), re.S).group(1).strip()
    return (f"## Who you are\n\n{who}\n\n## What you want\n\n{visits(task)[0]}\n\n"
            f"In the report this is the use case {task['id']}. When you have done it, or given up, stop and write your report.\n")


def visits(task: dict) -> list:
    """What they want, then what they do at each visit (`## Visit n`), for an objective that takes several."""
    return [part.strip() for part in re.split(r"^## Visit \d+\n", task["told"], flags=re.M)]


def visit_message(task: dict, number: int, notes: list, questions: list) -> str:
    """One visit of several: a fresh tester who has only their own notes of the visits before, like a person days later."""
    todo = visits(task)[1:]
    before = "\n".join(f"- Visit {i}: {note}" for i, note in enumerate(notes, 1))
    asked = "\n".join(f"{i}. {q}" for i, q in enumerate(questions, 1))
    if number < len(todo):
        end = ('End this visit with one JSON object and nothing else: {"note": "what you did, what you left waiting, your exact '
               'words where you will want to check they were respected, and every moment you hesitated, waited or got annoyed"}')
    else:
        end = ("This is your last visit. End with the report, over ALL your visits (your notes have the earlier ones), as the one "
               f"use case {task['id']}; \"before\" stays empty, and \"after\" answers these:\n{asked}")
    return "\n\n".join(filter(None, [
        persona(task).split("In the report this is")[0].strip(), before and "## Your notes from the visits before\n\n" + before,
        f"## This visit ({number} of {len(todo)})\n\n{todo[number - 1]}", end]))


# --- One run, as a line of the record -------------------------------------------------------------


def _json(path: str, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def page_of(said: str) -> str:
    """The app's page an action ended on, from the browser's reply (its window's title)."""
    found = re.search(r'Window \d+: "([^"]*)"', said or "")
    return found.group(1) if found else ""


def measure(rows: list) -> dict:
    """The counts of one or more actions.jsonl, in order."""
    pages = []
    for row in rows:
        page = page_of(row.get("said"))
        if page and (not pages or pages[-1] != page):
            pages.append(page)
    return {"actions": len(rows), "clicks": sum(r["tool"] in CLICKS for r in rows),
            "looks": sum(r["tool"] == "look" for r in rows),
            "detours": len(pages) - len(set(pages))}


def _strings(items) -> list:
    """The tester's list as plain sentences: a confusion is an object, the rest are strings."""
    return [f"{i.get('where', '')}: expected {i.get('expected', '')}; saw {i.get('saw', '')}" if isinstance(i, dict)
            else str(i) for i in items or []]


def app_errors(logs: list) -> int:
    count = 0
    for path in logs:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        count += len(re.findall(r'HTTP/[\d.]+" 5\d\d', text)) + text.count("Traceback (most recent call last)")
    return count


def record(folder: str, task: str, logs=(), **known) -> dict:
    """
    A run's line, from its folder: one session (actions.jsonl beside report.json) or a person's
    rounds (round1/, round2/...), whose times and counts are added up.
    """
    logs = list(logs)
    rounds = sorted(glob.glob(os.path.join(folder, "round[0-9]*"))) or [folder]
    rows, minutes, usd = [], 0.0, 0.0
    for part in rounds:
        with open(os.path.join(part, "actions.jsonl"), encoding="utf-8") as f:
            these = [json.loads(line) for line in f if line.strip()]
        rows += these
        minutes += (these[-1]["at"] - these[0]["at"]) / 60 if these else 0
        usd += sum(_json(raw, {}).get("total_cost_usd") or 0 for raw in glob.glob(os.path.join(part, "raw*.json"))
                   if os.path.basename(raw) != "raw-report.json")
    report = _json(os.path.join(rounds[-1], "report.json"), {})
    cases = report.get("use_cases") or ([report] if report.get("done") else [])   # some testers leave the list out
    scores = report.get("scores") or {}
    thought = report.get("impressions") if isinstance(report.get("impressions"), dict) else {}
    answers = [str(c.get("done", "")).lower() for c in cases]
    when = datetime.datetime.fromtimestamp(rows[0]["at"]) if rows else datetime.datetime.now()
    return {"date": when.strftime("%Y-%m-%d %H:%M"), "task": task, **known,
            "done": ("no report" if not cases else "yes" if all(a == "yes" for a in answers)
                     else "no" if all(a == "no" for a in answers) else "partly"),
            "minutes": round(minutes, 1), **measure(rows),
            "wrong_turns": sum(int(c.get("wrong_turns") or 0) for c in cases),
            "app_errors": app_errors(logs) if logs else None,
            "scores": {k: v for k, v in scores.items() if isinstance(v, (int, float))},
            "said": {kind: [s for c in cases for s in _strings(c.get(kind))] for kind in SAID},
            "would_use": str(thought.get("would_use", "")).lower(),
            "next_time": str(thought.get("next_time", "")).lower().split(":")[0].strip(),   # the real alternatives: Moodle's form, an AI chat (Michele, 2026-12-31)
            "impressions": {kind: _strings(said if isinstance(said, list) else [said])
                            for kind in IMPRESSIONS if (said := thought.get(kind))},
            "how_it_went": " ".join(str(c.get("how_it_went", "")) for c in cases),
            "tester_usd": round(usd, 2), "run": "/".join(os.path.normpath(folder).split(os.sep)[-2:])}


def out_of_testers(folder: str) -> str:
    """
    The Claude login's own words when it had no more to give: nobody tested anything, and "no report" would say the app
    failed them (18 runs at once, 2026-12-30). "" otherwise.
    """
    for path in glob.glob(os.path.join(folder, "**", "report.json"), recursive=True):
        said = str(_json(path, {}).get("unparsed") or "")
        if re.match(r"You've (hit|reached) your .*limit", said):
            return said
    return ""


def results() -> list:
    if not os.path.exists(RESULTS):
        return []
    with open(RESULTS, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def add(line: dict) -> None:
    if any(old["run"] == line["run"] and old["date"] == line["date"] for old in results()):
        raise SystemExit(f"{line['run']} is already in the record.")
    with open(RESULTS, "a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def summary(line: dict) -> str:
    return (f"{line['task']}: {line['done']}, {line['minutes']} min, {line['clicks']} clicks, {line['looks']} looks, "
            f"{line['detours']} detours, {line['app_errors']} app errors")


# --- A run ----------------------------------------------------------------------------------------


def commit(app: str = REPO) -> str:
    def git(*args):
        return subprocess.run(["git", *args], cwd=app, capture_output=True, text=True).stdout.strip()
    return git("rev-parse", "--short", "HEAD") + ("+" if git("status", "--porcelain", "--untracked-files=no") else "")


def _wait_for(url: str, server, log: str, seconds: int = 90) -> None:
    until = time.time() + seconds
    while time.time() < until:
        if server.poll() is not None:
            break
        try:
            urllib.request.urlopen(url, timeout=2)
            return
        except OSError:
            time.sleep(0.5)
    with open(log, encoding="utf-8", errors="replace") as f:
        raise SystemExit("The app didn't start:\n" + f.read()[-1500:])


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=10) as answer:
        return json.load(answer)


def at_work(address: str) -> bool:
    """Whether an assistant works on anything: a conversation, a build, or a set of questions. Sets were left out until
    2026-12-29, so a tester "days later" came back after seconds and reported questions stuck for days (T08)."""
    import blind_team
    if any(s.get("state") in blind_team.BUSY or s.get("build_running") for s in _get(address + "/api/sittings").get("sittings", [])):
        return True
    banks = [bank["name"] for bank in _get(address + "/api/banks")["banks"]]
    return any(one["running"] for bank in banks for one in _get(f"{address}/api/banks/{urllib.parse.quote(bank, safe='')}/sets")["sets"])


def _wait_until_idle(address: str, most: float) -> None:
    """The time between two visits: until no assistant is at work, at most `most` minutes; 0 comes back at once."""
    until = time.time() + most * 60
    while time.time() < until:
        time.sleep(20)
        if not at_work(address):
            return


def _several_visits(task: dict, folder: str, address: str, **tester) -> None:
    """Each visit in its own round<n>/ folder, as a team's rounds are, so `record` adds them up."""
    import blind_team
    import blind_tester
    gaps, notes = [float(gap) for gap in task["gaps"].split(",")], []
    for number in range(1, len(visits(task))):
        _wait_until_idle(address, gaps[number - 1])
        part = os.path.join(folder, f"round{number}")
        result = blind_tester.run("", address, part, max_turns=90, **tester,
                                  prompt=visit_message(task, number, notes, blind_tester.WHERE_WOULD_YOU))
        if not result["report"] and result["session_id"]:     # out of turns: asked once for its note or report
            result = blind_tester.run("", address, part, resume=result["session_id"], prompt=blind_team.TIME_UP,
                                      max_turns=4, **tester)
        notes.append(blind_team.note_of(result, part))
        print(f"visit {number} done", flush=True)


def server_environment(ai: str) -> dict:
    """This process's, with the one AI key the server needs from this project's .env: --app's copy has no .env."""
    from dotenv import dotenv_values
    from webapp.server.teamstand import AI_KEYS
    key, env = AI_KEYS[ai], dict(os.environ)
    if not env.get(key):
        env[key] = dotenv_values(os.path.join(REPO, ".env"), encoding="utf-8-sig").get(key) or ""
    return env


def _first_run(folder: str) -> dict:
    """
    The environment of a computer where STACKER was just installed (`starts: first run`): an empty home, GitHub signed out, no AI key,
    and Windows' own store of keys out of reach, so that a tester never reads or replaces the keys of whoever runs this.
    """
    home = os.path.join(folder, "home")
    os.makedirs(os.path.join(home, "Documents"))
    env = {name: value for name, value in os.environ.items() if not re.search(r"(_API_KEY|_TOKEN)$", name)}
    return {**env, "USERPROFILE": home, "HOME": home, "APPDATA": os.path.join(home, "AppData"), "LOCALAPPDATA": os.path.join(home, "Local"),
            "GH_CONFIG_DIR": os.path.join(home, "gh"), "PYTHON_KEYRING_BACKEND": "keyring.backends.null.Keyring", "PYTHONUNBUFFERED": "1",
            "PYTHONUSERBASE": site.getuserbase()}   # this computer's Python packages, which live under APPDATA


def _ready_address(log: str, server, seconds: int = 90) -> str:
    """Where the desktop's server says it opens, from its one ready line (webapp/server/desktop.py)."""
    until = time.time() + seconds
    while time.time() < until and server.poll() is None:
        with open(log, encoding="utf-8", errors="replace") as f:
            found = re.search(r'"open": "([^"]+)"', f.read())
        if found:
            return found.group(1)
        time.sleep(0.5)
    with open(log, encoding="utf-8", errors="replace") as f:
        raise SystemExit("The app didn't start:\n" + f.read()[-1500:])


def run(task: dict, out: str, port: int, ai: str, model: str, app: str = REPO) -> dict:
    """
    One tester on one objective. Its line, already added to the record. `app`: the project the server runs
    from, a worktree of a fixed commit while this one is being changed.
    """
    sys.path[:0] = [HERE, REPO]
    import blind_tester

    folder = os.path.join(os.path.abspath(out), task["id"])
    if os.path.exists(folder):
        raise SystemExit(f"{folder} exists already: give a new --out for a new round.")
    if not os.path.isfile(os.path.join(app, "webapp", "web", "dist", "index.html")):
        raise SystemExit("No built pages: run `npm run build` in webapp/web first.")
    os.makedirs(folder)
    log, team, person = os.path.join(folder, "server.log"), os.path.join(folder, "team"), os.path.join(folder, "persona.md")
    with open(person, "w", encoding="utf-8") as f:
        f.write(persona(task))
    command = [sys.executable, "-m", "webapp.server.teamstand", "--team", team, "--people", "robin", "--user", "robin",
               "--port", str(port), "--ai", ai]
    if task.get("left"):   # a colleague's unfinished work waits in the bank
        command[command.index("--people") + 1] = f"robin,{task['left']}"
        command += ["--unfinished", task["left"]]
    fresh = task.get("starts") == "first run"
    if fresh:   # the desktop app's own server, as the installed app starts it: no team, no bank, nobody signed in
        ai, command = "none", [sys.executable, "-m", "webapp.server.desktop", "--data-dir", os.path.join(folder, "data")]
    # the way of working a tester picks is that tester's, not the next one's
    env = _first_run(folder) if fresh else {**server_environment(ai), "MY_PIPELINES_DIR": os.path.join(folder, "my_pipelines")}
    with open(log, "w", encoding="utf-8") as f:
        server = subprocess.Popen(command, cwd=app, stdout=f, env=env, stderr=subprocess.STDOUT, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    files = os.path.join(EVALS, "files", task["id"])     # what this tester has on their computer, if anything
    address = f"http://127.0.0.1:{port}"
    try:
        if fresh:
            address = _ready_address(log, server)
        else:
            _wait_for(address, server, log)
        tester = {"model": model, "pictures": "look", "files": files if os.path.isdir(files) else ""}
        if len(visits(task)) > 1:
            _several_visits(task, folder, address, **tester)
        else:
            blind_tester.run(person, address, folder, **tester)
    finally:
        server.terminate()
        server.wait(timeout=20)
    stopped = out_of_testers(folder)
    if stopped:
        raise SystemExit(f"{task['id']}: not recorded, the tester's Claude login ran out. {stopped}")
    from webapp.server.teamstand import team_costs
    logs = [log] + glob.glob(os.path.join(folder, "data", "logs", "server.log"))
    line = record(folder, task["id"], logs=logs, who=task["who"], ai=ai, commit=commit(app), par=int(task["par"]),
                  app_usd=0.0 if fresh else round(sum(team_costs(team).values()), 4))
    add(line)
    return line


# --- The page -------------------------------------------------------------------------------------


def not_finished() -> list:
    """(task, its latest run or None) for each objective nobody finished the last time it was tried: the measure that counts."""
    latest = {line["task"]: line for line in results()}   # in the file's order: the last one stays
    return [(task, latest.get(id_)) for id_, task in tasks().items() if (latest.get(id_) or {}).get("done") != "yes"]


def _cell(value) -> str:
    return "–" if value is None or value == "" else html.escape(str(value))


def _result_row(line: dict) -> str:
    words = {**line.get("impressions", {}), **line["said"]}
    said = "".join(f"<h4>{html.escape(kind.replace('_', ' ').capitalize())}</h4><ul>"
                   + "".join(f"<li>{html.escape(s)}</li>" for s in words[kind]) + "</ul>"
                   for kind in IMPRESSIONS + SAID if words.get(kind))
    scores = ", ".join(f"{k} {v}" for k, v in line["scores"].items())
    clicks = f"{line['clicks']} / {line['par']}" if line.get("par") else line["clicks"]
    cells = [line["date"], line["task"], line.get("who"), line.get("ai"), line.get("commit"), line["done"], line["minutes"],
             clicks, line["looks"], line["detours"], line["wrong_turns"], line["app_errors"], line.get("would_use"), scores]
    return ("<tbody class='run'><tr>" + "".join(f"<td>{_cell(c)}</td>" for c in cells) + "</tr>"
            f"<tr><td colspan='{len(cells)}'><details><summary>What they said ({html.escape(line['run'])})</summary>"
            f"<p>{html.escape(line['how_it_went'])}</p>{said}</details></td></tr></tbody>")


PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>STACKER evals</title><style>
:root { color-scheme: light dark; }
body { font: 15px/1.5 system-ui, sans-serif; max-width: 1280px; margin: 2rem auto; padding: 0 1rem; }
input { font: inherit; width: 100%; padding: .6rem; margin: 1rem 0; box-sizing: border-box; }
.wide { overflow-x: auto; } table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: .35rem .6rem; }
tbody tr:first-child td, thead th { border-top: 1px solid #8886; }
h4 { margin: .6rem 0 0; } ul { margin: .2rem 0; }
</style></head><body>
<h1>STACKER evals</h1>
<p>Someone who has never seen the app is given an objective. How to run one, and what each number means: evals/README.md.</p>
<label>Search the objectives, the runs and what the testers said<input id="q" type="search" placeholder="batch, crash, confusing…"></label>
<h2>Runs, newest first</h2><div class="wide"><table><thead><tr><th>When</th><th>Task</th><th>Who</th><th>App's AI</th><th>Commit</th>
<th>Done</th><th>Min</th><th>Clicks / par</th><th>Looks</th><th>Detours</th><th>Wrong turns</th><th>App errors</th><th>Would use it</th><th>Scores, of 5</th></tr></thead>
__RUNS__</table></div>
<h2>Objectives</h2><div class="wide"><table><thead><tr><th>Id</th><th>Area</th><th>Objective</th><th>What they are told</th><th>Par, clicks</th><th>Done means</th></tr></thead>
__TASKS__</table></div>
<script>
const box = document.getElementById("q");
box.addEventListener("input", () => {
  const words = box.value.toLowerCase().split(/\\s+/).filter(Boolean);
  for (const row of document.querySelectorAll("tbody")) {
    const text = row.textContent.toLowerCase();
    row.hidden = !words.every(word => text.includes(word));
  }
});
</script></body></html>
"""


def write_page() -> str:
    runs = "\n".join(_result_row(line) for line in sorted(results(), key=lambda r: r["date"], reverse=True))
    rows = "\n".join("<tbody><tr>" + "".join(f"<td>{_cell(t.get(k))}</td>" for k in
                                           ("id", "area", "title", "told", "par", "check")) + "</tr></tbody>"
                     for t in tasks().values())
    path = os.path.join(EVALS, "scoreboard.html")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(PAGE.replace("__RUNS__", runs).replace("__TASKS__", rows))
    return path


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="The app's evals: see evals/README.md.")
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("tasks", help="list the objectives")
    sub.add_parser("left", help="the objectives not finished in their latest run, or never tried")
    sub.add_parser("page", help="write evals/scoreboard.html again")
    r = sub.add_parser("run", help="one blind tester on one objective (uses your Claude login; the app's AI is billed)")
    r.add_argument("task")
    r.add_argument("--out", required=True, help="the round's folder, outside this repo")
    r.add_argument("--ai", choices=("haiku", "grok"), default="haiku")
    r.add_argument("--port", type=int, default=8970, help="another for each run going at the same time")
    r.add_argument("--app", default=REPO, help="the project to run the app from: a worktree of a fixed commit, its pages built")
    r.add_argument("--tester-model", default="sonnet")
    a = sub.add_parser("add", help="record a run already made")
    a.add_argument("folder")
    a.add_argument("--task", required=True)
    a.add_argument("--who", default="")
    a.add_argument("--ai", default="")
    a.add_argument("--commit", default="")
    a.add_argument("--log", action="append", default=[], help="a server log, for the app's errors")
    args = ap.parse_args()

    if args.do == "tasks":
        for task in tasks().values():
            print(f"{task['id']}  {task['area']:<12} par {task['par']:>2}  {task['title']}")
        return 0
    if args.do == "left":
        for task, line in not_finished():
            print(f"{task['id']}  {(line or {}).get('done') or 'never tried':<12} {(line or {}).get('date', ''):<16}  {task['title']}")
        return 0
    if args.do == "run":
        task = tasks().get(args.task) or ap.error(f"no task {args.task}: see `tasks`")
        print(summary(run(task, args.out, args.port, args.ai, args.tester_model, os.path.abspath(args.app))))
    elif args.do == "add":
        line = record(args.folder, args.task, logs=args.log, who=args.who, ai=args.ai, commit=args.commit)
        add(line)
        print(summary(line))
    print(write_page())
    return 0


if __name__ == "__main__":
    sys.exit(main())
