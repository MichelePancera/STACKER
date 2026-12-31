"""
Start one blind tester (docs/blind_test_plan.md, Michele 2026-10-31): a `claude -p` process that
knows nothing about this app and can only use it through a browser.

BLIND, HOW: it starts in a new empty folder, so it gets no project CLAUDE.md and no project memory;
its only tool is tools/blind_browser_mcp.py (--strict-mcp-config), and every file, shell and web
tool is refused; its system prompt is the persona's, not Claude Code's. It reads nothing of the
repo, the docs or the log. A tester using an app word ("Planner", "draft") before its screen showed
it means something leaked: read its report with that in mind.

WHAT IT GETS: the persona and its tasks (a file under tools/blind_personas/), in a teacher's words.
WHAT IT GIVES BACK: one JSON report (REPORT_SHAPE below) plus, in --out, the browser's own log of
every action (actions.jsonl: the steps and time are counted from there), the screenshots and any
downloads; raw.json holds claude's answer with its session id, turns and cost.

A TEAM'S ROUNDS: --resume <session id> continues the same tester in a later round (its memory of
the earlier rounds kept), with --prompt saying what changed ("the next morning: look at the app").

    python tools/blind_tester.py --persona tools/blind_personas/p6_no_ai_first_time.md \\
        --base-url http://127.0.0.1:5174 --out C:/Users/ACER/blind-runs/p6
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # no console flashing on the person's desktop
# The only built-in tool a tester has (--tools): ToolSearch, which finds the browser's tools when they
# arrive late and are held back until searched for (four testers starting at once, 2026-10-31: two
# found no browser and gave up). Every other built-in tool is absent, not just refused: the first
# round's testers could see notifications to Michele's phone, schedulers and remote triggers.
ONLY_TOOLS = "ToolSearch"
REFUSED_TOOLS = ("Bash,PowerShell,Read,Write,Edit,MultiEdit,Glob,Grep,LS,WebFetch,WebSearch,Agent,Task,"
                 "NotebookEdit,NotebookRead,TodoWrite,Skill,Workflow,PushNotification,CronCreate,CronDelete,CronList,RemoteTrigger,SendMessage,ScheduleWakeup,Monitor,Artifact,DesignSync,EnterWorktree,ExitWorktree,ReportFindings,TaskOutput,TaskStop")

# The same ten questions before (after one look at the first screen) and after the session: a
# structure that is easy to learn raises the right answers (docs/blind_test_plan.md section 7).
WHERE_WOULD_YOU = [
    "Where would you go to see what is waiting for you to do?",
    "Where would you find a question you wrote last week?",
    "Where would you write a new question yourself, without any AI?",
    "Where would you get questions ready to put into Moodle?",
    "Where would you build a quiz?",
    "Where would you see what a colleague has asked for?",
    "Where would you go back to an older version of a question?",
    "Where would you add your own notes or files for the questions?",
    "Where would you change which AI model an assistant uses?",
    "Where would you change a rule the assistants follow?",
]

REPORT_SHAPE = """{
  "persona": "who you are, in one line",
  "first_impression": "after your first look: what is this app for, in your words",
  "before": ["your answer to each of the ten questions, after only the first look, in order"],
  "use_cases": [
    {
      "id": "the task's id",
      "done": "yes | partly | no",
      "how_it_went": "a few lines, in your words",
      "wrong_turns": 0,
      "confusions": [{"where": "the screen", "expected": "what you expected", "saw": "what you saw", "screenshot": "its file name"}],
      "words_not_understood": ["word or phrase"],
      "wanted_but_couldnt": ["something you wanted to do and found no way to"],
      "had_to_think": ["a moment you stopped to work out where to go or what something meant, and what would have made it obvious"],
      "annoyed_by": ["what annoyed you: a needless click, a wait, too much on the screen, being asked again..."],
      "pages": [{"page": "the screen's name", "next_step_clear": true, "why": "one line"}]
    }
  ],
  "after": ["your answer to each of the ten questions now, in order"],
  "scores": {"simple": 3, "intuitive": 3, "powerful": 3, "structured": 3, "clear": 3, "pleasant": 3, "professional": 3, "why": "one line each, 1 = poor, 5 = excellent"},
  "impressions": {
    "liked": ["what you liked, or were surprised it could do"],
    "put_off": ["what put you off, the worst first"],
    "would_use": "yes | maybe | no",
    "would_use_why": "honestly, with your own students and your own work next week: why, or what would have to change first",
    "next_time": "stacker | moodle | ai chat | other: for this same job again, the ONE you would open, now that you have tried this",
    "next_time_why": "why that one, and what you would have to see to choose otherwise",
    "compared": "against how you do this today (Moodle's own form, an AI chat, a colleague, paper): what is better here, and what is worse",
    "to_a_colleague": "what you would tell a colleague about it, in your own words, over a coffee"
  }
}"""

SYSTEM = """You are a person trying a piece of software for the first time. Who you are, and what you want to do with it, is in the message.

You know nothing about this software beyond what that message says and what you see on the screen. You have never seen its code, its documentation or anything about how it was made, and you don't try to.

You use it only through your browser tools (look, click, type and the others of the "browser" server): look at the screen, click what you see, type into fields. If you don't see them at first, find them with ToolSearch ("browser look click"): they can take a moment to arrive. There is no address bar: you get around only through the software itself. You are here to get something done, not to test: go by instinct, skim as people do unless the person described reads everything, and when the software makes something for you, react to it as if you had to use it tomorrow (ask for a change, disagree, change your mind). Behave as the person described would: if they would hesitate, misread, give up or try something else, do that, and say so.

When it is at work on something for you, `wait` lets the time pass, as you would with your coffee, and shows the screen after it. A person who asked for something usually wants to see it come out: leave before that only if the person described really would, and then say after how long and what would have kept you. Say too when a wait was longer than it was worth.

Think aloud as you go, briefly: before each action, what you expect; after it, whether that happened. Keep a note of the screenshot names where something confused you.

Stay inside the tasks you were given. When you have finished them, or given up on them, answer with what the message asks for at its end, and nothing else; unless it asks for something else, the report: one JSON object in exactly this shape:
""" + REPORT_SHAPE


def _prompt(persona_text: str) -> str:
    questions = "\n".join(f"{i}. {q}" for i, q in enumerate(WHERE_WOULD_YOU, 1))
    return (persona_text.strip() + "\n\n"
            "Before your tasks: take ONE look at the first screen (the `look` tool), then answer these ten questions "
            "from that look alone, guessing if you must (they go in \"before\"):\n" + questions + "\n\n"
            "Then do your tasks. At the very end, answer the same ten questions again from what you now know "
            "(they go in \"after\"), and give the report.")


def desk_for(out: str) -> str:
    """The tester's own empty working folder, the same for every round (outside any project)."""
    name = hashlib.sha1(os.path.normcase(os.path.abspath(out)).encode()).hexdigest()[:10]
    desk = os.path.join(tempfile.gettempdir(), "blind-desks", f"blind-tester-{name}")
    os.makedirs(desk, exist_ok=True)
    return desk


def _report_from(text: str):
    """The last JSON object in the tester's answer, or None."""
    for match in reversed(list(re.finditer(r"\{", text))):
        try:
            return json.loads(text[match.start():text.rindex("}") + 1])
        except ValueError:
            continue
    return None


def run(persona: str, base_url: str, out: str, files: str = "", resume: str = "", prompt: str = "",
        max_turns: int = 150, model: str = "sonnet", pictures: str = "every") -> dict:
    os.makedirs(out, exist_ok=True)
    claude = shutil.which("claude")
    if not claude:
        raise SystemExit("The `claude` command isn't on PATH.")
    config = os.path.join(out, "mcp.json")
    with open(config, "w", encoding="utf-8") as f:
        json.dump({"mcpServers": {"browser": {"command": sys.executable, "args": [
            os.path.join(HERE, "blind_browser_mcp.py"), "--base-url", base_url, "--out", out, "--files", files,
            "--pictures", pictures]}}}, f)
    system_file = os.path.join(out, "system.md")
    with open(system_file, "w", encoding="utf-8") as f:
        f.write(SYSTEM)
    # A team's round brings its own message (tools/blind_team.py); a first session, the persona's.
    message = prompt or _prompt(open(persona, encoding="utf-8").read())
    # Its working folder: empty, so nothing in it to read, and the same for every round of this tester,
    # because claude keeps a conversation under the folder it ran in, and --resume finds it only there
    # (a fresh folder per round lost the session: "No conversation found", 2026-10-31).
    empty = desk_for(out)
    command = [claude, "-p", "--output-format", "json", "--max-turns", str(max_turns), "--model", model,
               "--system-prompt-file", system_file, "--mcp-config", config, "--strict-mcp-config",
               "--tools", ONLY_TOOLS, "--allowedTools", "mcp__browser", "--disallowedTools", REFUSED_TOOLS]
    if resume:
        command += ["--resume", resume]
    done = subprocess.run(command, input=message, capture_output=True, text=True, encoding="utf-8",
                          cwd=empty, creationflags=NO_WINDOW)
    with open(os.path.join(out, "raw.json" if not resume else f"raw-{resume[:8]}-{len(os.listdir(out))}.json"), "w", encoding="utf-8") as f:
        f.write(done.stdout or "")
    if done.returncode != 0 and not done.stdout:
        raise SystemExit(f"claude failed ({done.returncode}): {done.stderr[-800:]}")
    answer = json.loads(done.stdout)
    report = _report_from(answer.get("result") or "")
    # One comma or quote out of place lost a whole visit's report (T05 and T30, 2026-12-31): asked for once more, without its app.
    if report is None and "{" in (answer.get("result") or "") and answer.get("session_id"):
        again = [part for part in command if part not in ("--resume", resume)] if resume else command
        mended = subprocess.run([*again, "--resume", answer["session_id"]], input="Your report isn't valid JSON. Don't use the app again: send the "
                                "same report once more, as one valid JSON object and nothing else.", capture_output=True, text=True,
                                encoding="utf-8", cwd=empty, creationflags=NO_WINDOW)
        try:
            report = _report_from(json.loads(mended.stdout).get("result") or "")
        except ValueError:
            pass
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report if report is not None else {"unparsed": answer.get("result")}, f, indent=2, ensure_ascii=False)
    return {"session_id": answer.get("session_id"), "turns": answer.get("num_turns"),
            "cost_usd": answer.get("total_cost_usd"), "seconds": round((answer.get("duration_ms") or 0) / 1000),
            "report": report is not None, "out": out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--persona", default="", help="the persona and its tasks (a .md file)")
    ap.add_argument("--base-url", required=True, help="the app, e.g. http://127.0.0.1:5174")
    ap.add_argument("--out", required=True, help="this tester's folder for its report, log, screenshots")
    ap.add_argument("--files", default="", help="a folder of files the tester has, to attach")
    ap.add_argument("--resume", default="", help="a session id: the same tester's next round")
    ap.add_argument("--prompt", default="", help="the next round's message (with --resume)")
    ap.add_argument("--max-turns", type=int, default=150)
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    if not a.resume and not a.persona:
        ap.error("--persona is needed for a first round")
    print(json.dumps(run(a.persona, a.base_url, a.out, a.files, a.resume, a.prompt, a.max_turns, a.model), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
