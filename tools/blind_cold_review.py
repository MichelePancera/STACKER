"""
A cold reviewer (docs/blind_test_plan.md section 7, Michele 2026-10-31): someone who has never used
the app looks at screenshots of single pages and says, for each, what the page is for and what they
would click next. It measures whether every page says its next step, page by page, without a session.

BLIND, HOW: a `claude -p` process in a new folder holding only copies of the screenshots; it can read
the pictures there and nothing else (no shell, no search, no web, no project CLAUDE.md), and its
system prompt is the reviewer's, not Claude Code's.

    python tools/blind_cold_review.py --out C:/Users/ACER/blind-runs/cold-questions shot1.png shot2.png
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from blind_tester import NO_WINDOW, _report_from  # noqa: E402

REFUSED = ("Bash,PowerShell,Write,Edit,MultiEdit,Glob,Grep,LS,WebFetch,WebSearch,Agent,Task,NotebookEdit,"
           "TodoWrite,Skill,Workflow,ToolSearch,PushNotification,CronCreate,CronDelete,CronList,RemoteTrigger,SendMessage,ScheduleWakeup,Monitor,Artifact,DesignSync,EnterWorktree,ExitWorktree,ReportFindings,TaskOutput,TaskStop")

SYSTEM = """You are a secondary-school maths teacher who uses Moodle. Someone shows you screenshots of a piece of software you have never used, one screen at a time. You know nothing else about it, and you don't look for anything else: only the picture files you are given, in the folder you are in.

For each screenshot, say honestly, as that teacher: what this screen is for; what you would click next if you wanted to get on with your work, and why; what on it you don't understand; and how clear the screen is from 1 (lost) to 5 (obvious).

Answer with one JSON object and nothing else:
{"screens": [{"file": "its name", "what_for": "...", "next_click": "the words on what you'd click", "why": "...", "unclear": ["..."], "words_not_understood": ["..."], "clear": 3}], "overall": "a few lines on the screens together: do they feel like one tool, and where would a new user get lost"}"""


def review(shots: list[str], out: str, model: str = "sonnet") -> dict:
    os.makedirs(out, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="blind-cold-")
    names = []
    for i, shot in enumerate(shots, 1):
        name = f"screen{i:02d}.png"   # numbered, so the file name says nothing about the page
        shutil.copy(shot, os.path.join(folder, name))
        names.append((name, os.path.basename(shot)))
    with open(os.path.join(out, "screens.json"), "w", encoding="utf-8") as f:
        json.dump(dict(names), f, indent=2)
    # The prompt from a file, not the command line: on Windows a long argument with new lines is cut
    # on its way through claude's .cmd shim (the first cold round answered in prose for that reason).
    system_file = os.path.join(out, "system.md")
    with open(system_file, "w", encoding="utf-8") as f:
        f.write(SYSTEM)
    message = ("Here are the screenshots, in this folder: " + ", ".join(n for n, _ in names) + ". Look at each one "
               "(read the file), then answer with the one JSON object your instructions describe, and nothing else.")
    done = subprocess.run([shutil.which("claude"), "-p", "--output-format", "json", "--model", model, "--max-turns", "60",
                           "--system-prompt-file", system_file, "--tools", "Read", "--disallowedTools", REFUSED,
                           "--strict-mcp-config"],
                          input=message, capture_output=True, text=True, encoding="utf-8", cwd=folder, creationflags=NO_WINDOW)
    shutil.rmtree(folder, ignore_errors=True)
    with open(os.path.join(out, "raw.json"), "w", encoding="utf-8") as f:
        f.write(done.stdout or done.stderr)
    answer = json.loads(done.stdout) if done.stdout else {}
    report = _report_from(answer.get("result") or "")
    with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report if report is not None else {"unparsed": answer.get("result")}, f, indent=2, ensure_ascii=False)
    return {"screens": len(names), "report": report is not None, "turns": answer.get("num_turns"), "out": out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("shots", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="sonnet")
    a = ap.parse_args()
    print(json.dumps(review(a.shots, a.out, a.model), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
