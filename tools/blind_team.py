"""
The team of blind testers (docs/blind_test_plan.md section 5, Michele 2026-10-31): four colleagues,
each with their own server on the team stand-in (webapp/server/teamstand.py: one shared fake
GitHub, real pipelines on Grok, the real STACK-API), working in rounds and only through the app.

EACH ROUND, A FRESH SESSION: a tester starts every round knowing only who they are, the team's brief
(tools/blind_personas/team_brief.md), their role, and their own notes from the earlier rounds, as a
person coming back the next morning would. One long session over four rounds kept every screen in
its memory (the live trial, 2026-10-31: about $16 of Claude for one tester's ten minutes); for the
same reason the browser sends a picture only when the tester looks (--pictures look).

Round 1: the coordinator alone first (there is nothing for the others until the request exists),
then the other three at once. Later rounds: all four at once, after a gap in which the assistants'
builds go on: it ends once no assistant is at work on any server (at least a minute, at most --gap
minutes; Michele, 2026-11-01: a fixed wait was a guess). Each round ends with a note; the last with the report; a tester out of
turns before writing it is asked for it once more, in the same session. Every tester's folder: <out>/<login>/round<n>/ (blind_tester.py's files).

    python tools/blind_team.py --team C:/Users/ACER/blind-teams/t1 --out C:/Users/ACER/blind-runs/team-1 \\
        --app C:/Users/ACER/blind-teams/app-aef1f3f --pages C:/Users/ACER/blind-teams/pages-aef1f3f

--app: the project the servers run from (a git worktree of a fixed commit, so edits made here while
the team works don't reach it); --pages: the built pages they serve.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import blind_tester  # noqa: E402

PERSONAS = os.path.join(HERE, "blind_personas")
# login, role (as the brief names it), where the person's "Who you are" comes from.
TEAM = [
    ("ana", "Coordinator (P4)", None),
    ("ben", "Author A (P1)", "p1_teacher_chat_first.md"),
    ("cai", "Author B (P2)", "p2_geometry_graphs.md"),
    ("dee", "Reviewer (P3)", "p3_textbook_author.md"),
]
P4_WHO = ("You coordinate your maths department's online questions. You are busy: you hand work out "
          "and want to see at a glance where it stands. You ask the software's assistant first, in plain "
          "words, and use buttons when that is quicker.")
# What a member's server takes from this project's .env (teamstand's own list): passed on, since the
# servers run from another folder, which has no .env.
FROM_ENV = ("XAI_API_KEY", "XAI_BASE_URL", "STACK_API_URL")
NOTE_END = ('End this round with one JSON object and nothing else: {"note": "what you did, what you are '
            'waiting for, and anything you could not tell a colleague through the software"}')


TIME_UP = ("Your time is up for this round: do not use the browser again. Answer now with what your message asked for at "
           "its end (in the last round, the report, with \"before\" left empty), and nothing else.")


def who_you_are(file: str | None) -> str:
    if file is None:
        return P4_WHO
    text = open(os.path.join(PERSONAS, file), encoding="utf-8").read()
    found = re.search(r"## Who you are\s*(.*?)\n## ", text, re.S)
    return found.group(1).strip() if found else ""


def message(login: str, role: str, who: str, round_no: int, rounds: int, notes: list) -> str:
    brief = open(os.path.join(PERSONAS, "team_brief.md"), encoding="utf-8").read().strip()
    parts = [f"## Who you are\n\n{who}", brief, f"**You are the {role}. Your login is {login}.** "
             f"Your colleagues: {', '.join(n for n, _, _ in TEAM if n != login)}."]
    if notes:
        parts.append("Your own notes from the earlier rounds:\n" + "\n".join(f"- Round {i}: {n}" for i, n in enumerate(notes, 1)))
    parts.append(f"This is round {round_no} of {rounds}. Do your part for about ten minutes of work, then stop.")
    if round_no == 1:
        questions = "\n".join(f"{i}. {q}" for i, q in enumerate(blind_tester.WHERE_WOULD_YOU, 1))
        parts.append("Before you start: take ONE look at the first screen, and answer these from that look alone "
                     "(guess if you must):\n" + questions + "\n\n" + NOTE_END[:-1] +
                     ', "before": ["your ten answers, in order"]}')
    elif round_no < rounds:
        parts.append(NOTE_END)
    else:
        parts.append("This is the last round. At its end, answer the ten questions again from what you now know "
                     "(they are in the report's \"after\"; leave \"before\" empty) and give the report, with one more "
                     "key, \"note\", for this round. The ten questions:\n" +
                     "\n".join(f"{i}. {q}" for i, q in enumerate(blind_tester.WHERE_WOULD_YOU, 1)))
    return "\n\n".join(parts)


def project_env() -> dict:
    env = dict(os.environ)
    path = os.path.join(REPO, ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            name, _, value = line.strip().partition("=")
            if name in FROM_ENV and not env.get(name):
                env[name] = value.strip().strip('"').strip("'")
    return env


def start_servers(team: str, app: str, pages: str, base_port: int, log_dir: str) -> list:
    """One server per person, the first making the team; each answering before the next starts."""
    env, processes = project_env(), []
    people = ",".join(n for n, _, _ in TEAM)
    for i, (login, _, _) in enumerate(TEAM):
        command = [sys.executable, "-m", "webapp.server.teamstand", "--team", team, "--user", login,
                   "--port", str(base_port + i), "--pages", pages] + (["--people", people] if i == 0 else [])
        log = open(os.path.join(log_dir, f"server-{login}.log"), "w", encoding="utf-8")
        processes.append(subprocess.Popen(command, cwd=app, env=env, stdout=log, stderr=subprocess.STDOUT,
                                          creationflags=blind_tester.NO_WINDOW))
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{base_port + i}/", timeout=2)
                break
            except OSError:
                if processes[-1].poll() is not None:
                    raise SystemExit(f"{login}'s server stopped: see {log.name}")
                time.sleep(1)
    return processes


# A conversation the assistants are still on; "waiting_for_user" is the team's turn, not theirs.
BUSY = {"working", "stopping"}


def assistants_busy(base_port: int) -> list:
    """The people whose server has an assistant at work: a conversation working, stopping or building."""
    busy = []
    for i, (login, _, _) in enumerate(TEAM):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{base_port + i}/api/sittings", timeout=5) as answer:
                sittings = json.load(answer).get("sittings", [])
        except (OSError, ValueError):
            continue  # a server that doesn't answer doesn't hold the team up
        if any(s.get("state") in BUSY or s.get("build_running") for s in sittings):
            busy.append(login)
    return busy


def wait_for_the_assistants(base_port: int, most: float, least: float = 1) -> float:
    """The night between rounds: at least `least` minutes (a build just asked for may not have started), then
    until no assistant is at work, at most `most` minutes. The minutes it took."""
    started = time.time()
    time.sleep(least * 60)
    while time.time() - started < most * 60 and assistants_busy(base_port):
        time.sleep(20)
    return round((time.time() - started) / 60, 1)


def note_of(result: dict, out: str) -> str:
    try:
        report = json.load(open(os.path.join(out, "report.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return "(no note)"
    return str(report.get("note") or "(no note)") if isinstance(report, dict) else "(no note)"


def play(login: str, role: str, who: str, round_no: int, a, notes: dict, results: dict, port: int) -> None:
    out = os.path.join(a.out, login, f"round{round_no}")
    try:
        result = blind_tester.run(
            "", f"http://127.0.0.1:{port}", out, prompt=message(login, role, who, round_no, a.rounds, notes[login]),
            max_turns=a.max_turns, model=a.model, pictures="look")
        if not result.get("report") and result.get("session_id"):
            # Out of turns before its note or report (the first team run lost all four last reports):
            # the same session, told its time is up, writes it without touching the browser.
            result = blind_tester.run("", f"http://127.0.0.1:{port}", out, resume=result["session_id"], prompt=TIME_UP,
                                      max_turns=4, model=a.model, pictures="look")
        results[(login, round_no)] = result
    except BaseException as e:  # noqa: BLE001 - one tester failing doesn't stop the others
        results[(login, round_no)] = {"error": str(e)[:500]}
    notes[login].append(note_of(results[(login, round_no)], out))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", required=True, help="the team's folder (made by the first server)")
    ap.add_argument("--out", required=True, help="the run's folder: one per person and round")
    ap.add_argument("--app", required=True, help="the project the servers run from (a worktree of a fixed commit)")
    ap.add_argument("--pages", required=True, help="the built pages the servers serve")
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--base-port", type=int, default=8991)
    ap.add_argument("--max-turns", type=int, default=60)
    ap.add_argument("--gap", type=float, default=8, help="the most minutes between rounds; it ends sooner once no assistant is at work")
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    processes = start_servers(a.team, a.app, a.pages, a.base_port, a.out)
    notes = {login: [] for login, _, _ in TEAM}
    results: dict = {}
    gaps: list = []
    started = time.time()
    try:
        for round_no in range(1, a.rounds + 1):
            groups = [TEAM[:1], TEAM[1:]] if round_no == 1 else [TEAM]
            for group in groups:
                threads = [threading.Thread(target=play, args=(login, role, who_you_are(file), round_no, a, notes, results,
                                                                a.base_port + [n for n, _, _ in TEAM].index(login)))
                           for login, role, file in group]
                for t in threads:
                    t.start()
                    time.sleep(3)
                for t in threads:
                    t.join()
            with open(os.path.join(a.out, "rounds.json"), "w", encoding="utf-8") as f:
                json.dump({"minutes": round((time.time() - started) / 60, 1), "gaps": gaps, "notes": notes,
                           "runs": {f"{k[0]}-round{k[1]}": v for k, v in results.items()}}, f, indent=2, ensure_ascii=False)
            print(f"round {round_no} done, {round((time.time() - started) / 60)} min", flush=True)
            if round_no < a.rounds:
                # "The next morning": the assistants' builds take 5 to 10 minutes, and the testers' turns about
                # 3; with no gap the reviewer of the first run found nothing to review in three rounds.
                gaps.append(wait_for_the_assistants(a.base_port, a.gap))
                print(f"waited {gaps[-1]} min for the assistants", flush=True)
    finally:
        for p in processes:
            p.terminate()
    costs = subprocess.run([sys.executable, "-m", "webapp.server.teamstand", "--team", a.team, "--costs"],
                           cwd=a.app, env=project_env(), capture_output=True, text=True)
    with open(os.path.join(a.out, "grok_costs.txt"), "w", encoding="utf-8") as f:
        f.write(costs.stdout + costs.stderr)
    print(costs.stdout)
    return 0


if __name__ == "__main__":
    sys.exit(main())
