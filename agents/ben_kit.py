"""
Ben Davies's STACK Authoring Toolkit, as the "Ben system (demonstration)" pipeline sees it
(docs/ben_demo_pipeline.md; Michele, 2026-11-25).

WHERE IT IS. A clone of his public repo at KIT_COMMIT, in external/ben-toolkit/ (BEN_KIT_DIR to put it
elsewhere), made by tools/fetch_ben_kit.py. Git ignores that folder: his text (GPL v3) is never copied into
this repo, and removing the demonstration is deleting it with definitions/pipelines/ben_demo/.

HIS AGENTS' WORLD. In his kit each role runs in Claude Code with file and shell tools, in his folder: it
reads the style guide, the checklist, the showcase and the prototypes, writes the plan and the draft under
project/, and runs his checks from tools/. Here each role runs on STACKER's model backends (any provider),
with five tools that give it the same world and nothing more (agent_tools, run_tool):
- read_file, list_files: anything in his kit but .git;
- write_file, edit_file: only under project/ (his working folder);
- run_check: only his four checks, on a file under project/: api-check, render-sweep, audit-draft,
  audit-test-inputs. They run as his own programs, never imported.

prepare_workspace() does what his onboarding (/start) does for a run without Moodle: project/ and
extensions/ from his templates, the harness file saying how the roles run here, and the STACK version his
checks send.
"""

import glob
import os
import shutil
import subprocess
import sys
from typing import Optional

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT_URL = "https://github.com/BMJDavies/STACK-Authoring-Toolkit.git"
# main on 2026-11-25 (no commit since 2026-11-11); the commit the comparison of 2026-11-24 ran.
KIT_COMMIT = "5c5a422"
KIT_ENV = "BEN_KIT_DIR"
ROLES = ("planner", "author", "reviewer", "enricher")
# His checks: the name a role calls, and the program it runs (from the kit's root, on one file).
CHECKS = {
    "api-check": ["python", "tools/stackapi/api_check.py"],
    "render-sweep": ["python", "tools/stackapi/render_sweep.py"],
    "audit-draft": ["python", "tools/audit-draft.py"],
    "audit-test-inputs": ["bash", "tools/audit-test-inputs.sh"],
}
CHECK_SECONDS = 600
_READ_LIMIT = 60_000


class KitProblem(RuntimeError):
    """The kit isn't there, or a role asked for something outside its world; the message says what."""


def kit_dir() -> str:
    return os.path.abspath(os.environ.get(KIT_ENV) or os.path.join(_ROOT, "external", "ben-toolkit"))


def kit_problem() -> str:
    """Why the kit can't be used now, "" when it can."""
    folder = kit_dir()
    if not os.path.isfile(os.path.join(folder, ".claude", "agents", "textbook-author.md")):
        return f"Ben's kit isn't at {folder}: run python tools/fetch_ben_kit.py."
    try:
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=folder, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return f"{folder} isn't a git clone of Ben's kit: run python tools/fetch_ben_kit.py."
    if not head.startswith(KIT_COMMIT):
        return f"Ben's kit is at {head[:7]}, not {KIT_COMMIT}: run python tools/fetch_ben_kit.py."
    return ""


def fetch_kit() -> str:
    """Clone his kit, or move the clone there is to its fixed commit; why it couldn't be done, "" when it is there."""
    folder = kit_dir()

    def git(*args, cwd=None):
        subprocess.run(["git", "-c", "core.longpaths=true", *args], cwd=cwd, check=True, capture_output=True, text=True,
                       stdin=subprocess.DEVNULL, timeout=300, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    try:
        if not os.path.isdir(os.path.join(folder, ".git")):
            os.makedirs(os.path.dirname(folder), exist_ok=True)
            git("clone", KIT_URL, folder)
        else:
            git("fetch", "origin", cwd=folder)
        git("checkout", "--detach", KIT_COMMIT, cwd=folder)
    except (OSError, subprocess.SubprocessError):
        return "Ben Davies's toolkit couldn't be downloaded from GitHub. Check the connection and try again."
    return kit_problem()


def role(name: str) -> tuple:
    """(description, instructions) of one of his roles, from .claude/agents/textbook-<name>.md as it is."""
    if name not in ROLES:
        raise KitProblem(f"His kit has no role {name!r}.")
    with open(os.path.join(kit_dir(), ".claude", "agents", f"textbook-{name}.md"), encoding="utf-8") as f:
        text = f.read()
    description = ""
    if text.startswith("---"):
        head, _, text = text[3:].partition("\n---")
        for line in head.splitlines():
            if line.startswith("description:"):
                description = line.split(":", 1)[1].strip()
    return description, text.lstrip("\n")


# How his roles run here: the file his kit asks for (extensions/harness.md), written by STACKER, not his.
HARNESS = """# Harness binding

How this kit runs inside STACKER ("Ben system (demonstration)", docs/ben_demo_pipeline.md in STACKER).

- Route: STACKER dispatches each role on its own model backend; there are no subagents and no shell.
- Tools of every role: read_file, list_files (the kit), write_file, edit_file (project/ only), run_check
  (api-check, render-sweep, audit-draft, audit-test-inputs, on a file under project/).
- Models and effort: STACKER's, one per role (its Pipeline page).
- No Moodle: test-question.sh, push-review.sh and push-live.sh are not run. api-check, render-sweep and
  audit-draft are the gate; the approved file goes to STACKER's question bank and its Moodle import file.
- No network and no curl: STACK's essentials file and question review checklist, which the kit's AGENTS.md
  fetches, are already here, read from STACK {stack_rules} by STACKER: agents/stack_essentials.md and
  agents/stack_question_review.md. Beside them, for those question types: agents/stack_free_text.md, agents/stack_parsons.md.
"""

# What his onboarding writes into project/AGENTS.md (his template's headings, filled for a STACKER run).
# Live trial of 2026-11-25: left as the template, it told his planner not to author before onboarding.
PROJECT = """# Project instructions

Authoritative for this project: where this file disagrees with the kit's
generic rules or with the user's extensions, this file wins.

## What this project is

Questions built one at a time inside STACKER, for a teacher's own question bank.

## Where the questions come from

Each question comes from the teacher's own words in `project/sources/<id>.md`.

Locale: the teacher's; write in the language they write in.

Provenance note for each question (its `questiondescription` field), used
verbatim, in place of the style guide's sentences about a book: `This question
is based on a teacher's request. Written with STACKER, {year}.`

STACK version stamp for each question's `stackversion` field:
`{stack_version}`.

## Moodle

None in this environment. Validation is the STACK API only (api-check,
render-sweep, audit-draft, audit-test-inputs, through run_check). Where a role
would run tools/test-question.sh or publish, it stops there and says so: the
approved file goes to STACKER's question bank.

## Working preferences

The teacher approves the plan in STACKER's chat. Nobody commits here.
"""
# Where STACKER keeps STACK's own AI rule files (tools/fetch_stack_ai_rules.py), and the release they are from.
_STACK_RULES = os.path.join(_ROOT, "reference", "stack-docs", "cheat-sheets", "AI_authors")
STACK_RULES_RELEASE = "4.15.0 (with its corrections since)"


def prepare_workspace(stack_version: str = "") -> str:
    """His project/ and extensions/ from his templates, once, as his onboarding does; the harness file and
    tools/stackapi/.env (the STACK version his checks send; STACK-API 4.13.0's when not given). Returns the
    kit's folder."""
    problem = kit_problem()
    if problem:
        raise KitProblem(problem)
    folder = kit_dir()
    for part in ("project", "extensions"):
        if not os.path.isdir(os.path.join(folder, part)):
            shutil.copytree(os.path.join(folder, "templates", part), os.path.join(folder, part))
    for sub in ("content/drafts", "content/plans", "content/approved", "feedback"):
        os.makedirs(os.path.join(folder, "project", sub), exist_ok=True)
    with open(os.path.join(folder, "extensions", "harness.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(HARNESS.format(stack_rules=STACK_RULES_RELEASE))
    import datetime
    with open(os.path.join(folder, "project", "AGENTS.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(PROJECT.format(year=datetime.date.today().year, stack_version=stack_version or "2026062900"))
    os.makedirs(os.path.join(folder, "agents"), exist_ok=True)
    for name in ("stack_essentials.md", "stack_question_review.md", "stack_free_text.md", "stack_parsons.md"):
        source = os.path.join(_STACK_RULES, name)
        if os.path.isfile(source):
            shutil.copyfile(source, os.path.join(folder, "agents", name))
    env = os.path.join(folder, "tools", "stackapi", ".env")
    with open(env, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"STACK_VERSION={stack_version or '2026062900'}\n")
    return folder


def put_aside(question_id: str) -> None:
    """
    What an earlier question of the same name left in project/, moved out of the roles' way (beside project/, never
    deleted): his planner found the plan of another sitting and called it "already approved" (T13, 2026-12-30).
    """
    import time
    folder = kit_dir()
    for sub in ("sources", "content/plans", "content/drafts", "content/approved"):
        for path in glob.glob(os.path.join(folder, "project", sub, f"{glob.escape(question_id)}.*")):
            aside = os.path.join(folder, "earlier", f"{question_id}-{time.strftime('%Y%m%d-%H%M%S')}", sub)
            os.makedirs(aside, exist_ok=True)
            shutil.move(path, os.path.join(aside, os.path.basename(path)))


# --- The roles' tools ------------------------------------------------------------------------------

_PATH = {"type": "string", "description": "A path from the kit's root, e.g. style-guide.md or project/content/drafts/x.xml."}
AGENT_TOOLS = [
    {"name": "read_file", "description": "Read a file of the kit (anything but .git).",
     "input_schema": {"type": "object", "properties": {"path": _PATH}, "required": ["path"]}},
    {"name": "list_files", "description": "List a folder of the kit.",
     "input_schema": {"type": "object", "properties": {"path": _PATH}, "required": ["path"]}},
    {"name": "write_file", "description": "Write a whole file under project/ (made or replaced).",
     "input_schema": {"type": "object", "properties": {"path": _PATH, "content": {"type": "string"}},
                      "required": ["path", "content"]}},
    {"name": "edit_file", "description": "Replace one exact, unique piece of text in a file under project/.",
     "input_schema": {"type": "object", "properties": {"path": _PATH, "old_string": {"type": "string"},
                                                       "new_string": {"type": "string"}},
                      "required": ["path", "old_string", "new_string"]}},
    {"name": "run_check", "description": "Run one of the kit's checks on a file under project/: "
                                         + ", ".join(CHECKS) + ". Returns its output and exit code.",
     "input_schema": {"type": "object", "properties": {"check": {"type": "string", "enum": list(CHECKS)},
                                                       "path": _PATH},
                      "required": ["check", "path"]}},
]


def _inside(path: str, writable: bool = False) -> str:
    """The absolute path of `path` in the kit, refused when it leaves the kit, touches .git, or (to write)
    isn't under project/."""
    folder = kit_dir()
    full = os.path.abspath(os.path.join(folder, (path or "").replace("\\", "/").lstrip("/")))
    relative = os.path.relpath(full, folder).replace("\\", "/")
    if relative.startswith("..") or os.path.isabs(relative):
        raise KitProblem(f"{path} is outside the kit.")
    if relative == ".git" or relative.startswith(".git/"):
        raise KitProblem("The kit's .git folder isn't readable here.")
    if writable and not relative.startswith("project/"):
        raise KitProblem(f"{path}: only files under project/ can be written.")
    return full


def _bash() -> str:
    """Git's bash on Windows (System32's bash.exe is WSL's), else the one on PATH."""
    if sys.platform == "win32":
        for candidate in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files (x86)\Git\bin\bash.exe"):
            if os.path.isfile(candidate):
                return candidate
    return shutil.which("bash") or "bash"


def run_check(check: str, path: str) -> tuple:
    """(exit code, output) of one of his checks on one file under project/."""
    if check not in CHECKS:
        raise KitProblem(f"There is no check {check!r}: {', '.join(CHECKS)}.")
    target = _inside(path, writable=True)
    if not os.path.isfile(target):
        raise KitProblem(f"{path} doesn't exist.")
    program = list(CHECKS[check])
    program[0] = sys.executable if program[0] == "python" else _bash()
    relative = os.path.relpath(target, kit_dir()).replace("\\", "/")
    env = {k: v for k, v in os.environ.items() if k != "MSYS_NO_PATHCONV"}
    try:
        done = subprocess.run(program + [relative], cwd=kit_dir(), capture_output=True, text=True, stdin=subprocess.DEVNULL,
                              encoding="utf-8", errors="replace", timeout=CHECK_SECONDS, env=env)
    except subprocess.TimeoutExpired:
        return 1, f"{check} took longer than {CHECK_SECONDS} s and was stopped."
    return done.returncode, (done.stdout + ("\n" + done.stderr if done.stderr.strip() else "")).strip()


def run_tool(name: str, tool_input: dict) -> str:
    """One call of a role's tool; a refusal comes back as text the role reads, as a shell's error would."""
    try:
        if name == "read_file":
            full = _inside(tool_input.get("path", ""))
            if not os.path.isfile(full):
                return f"No such file: {tool_input.get('path')}"
            with open(full, encoding="utf-8", errors="replace") as f:
                text = f.read()
            return text if len(text) <= _READ_LIMIT else text[:_READ_LIMIT] + f"\n[... cut at {_READ_LIMIT} characters]"
        if name == "list_files":
            full = _inside(tool_input.get("path", "") or ".")
            if not os.path.isdir(full):
                return f"No such folder: {tool_input.get('path')}"
            names = sorted(n + ("/" if os.path.isdir(os.path.join(full, n)) else "") for n in os.listdir(full)
                           if n != ".git")
            return "\n".join(names) or "(empty)"
        if name == "write_file":
            full = _inside(tool_input.get("path", ""), writable=True)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8", newline="\n") as f:
                f.write(tool_input.get("content", ""))
            return f"Wrote {tool_input.get('path')}."
        if name == "edit_file":
            full = _inside(tool_input.get("path", ""), writable=True)
            with open(full, encoding="utf-8") as f:
                text = f.read()
            old = tool_input.get("old_string", "")
            count = text.count(old) if old else 0
            if count != 1:
                return f"old_string found {count} times in {tool_input.get('path')}: it must be found exactly once."
            with open(full, "w", encoding="utf-8", newline="\n") as f:
                f.write(text.replace(old, tool_input.get("new_string", ""), 1))
            return f"Edited {tool_input.get('path')}."
        if name == "run_check":
            code, output = run_check(tool_input.get("check", ""), tool_input.get("path", ""))
            return f"exit {code}\n{output}"
    except (KitProblem, OSError) as exc:
        return f"Refused: {exc}"
    return f"There is no tool {name!r}."


def read_project_file(relative: str) -> Optional[str]:
    """A file under project/ as it is now, None when there is none."""
    full = _inside(relative, writable=True)
    if not os.path.isfile(full):
        return None
    with open(full, encoding="utf-8") as f:
        return f.read()
