"""
Makes STACKER's Claude Code plugin: plugin/stacker/ and the marketplace that offers it
(.claude-plugin/marketplace.json), so a person on a Claude subscription can use STACKER from their own
CLI (docs/skills_and_tools_design.md, build step 5; Michele, 2026-11-25: "rendere Stacker una versione
utilizzabile con abbonamento, tramite skills").

    python tools/build_plugin.py           # write the files
    python tools/build_plugin.py --check   # say which files differ from what it would write (tests use it)

WHAT IT HOLDS
- The MCP server (agents/mcp_server.py), started by plugin/stacker/server.py, which finds STACKER itself:
  STACKER_HOME, else the repo the plugin sits in. A marketplace added from a local folder loads the
  plugin in place; one added from a git address copies the plugin folder alone, so STACKER_HOME is needed
  then (Claude Code's plugin docs, "In-place and copied plugins").
- One subagent per step the conductor hands out (agents/conductor.py, SUBAGENTS), its model and effort
  from that agent's own agent.json, so a person's change there reaches the plugin the next time this runs.
  Each fetches its own step with next_step and hands it back with submit: the step's text (17k characters
  for the Author) never passes through the main conversation.
- The skills, copied from definitions/skills/ as they are: build-question (the conductor's loop),
  check-question (the build's checks, by hand) and analyze (a set of questions, agents/bank_analysis.py); a new
  folder there is a new skill.

The words of the skills and the subagents are Claude's, DRAFT for Michele (2026-11-25). The plugin is
generated, never edited by hand: change definitions/ or this file and run it, and the test
(tests/test_plugin.py) keeps the two the same.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

PLUGIN = "stacker"
SERVER = "stacker"
PLUGIN_DIR = os.path.join("plugin", PLUGIN)
VERSION = "0.2.0"
DESCRIPTION = ("STACK questions for Moodle with STACKER's own agents and code: planned with you, written, "
               "tried by blind students, reviewed and added to your question bank, every step checked by "
               "STACKER's code and the STACK engine.")
# Claude Code's name for a tool of a plugin's MCP server (its MCP docs, "Tool naming").
TOOL = f"mcp__plugin_{PLUGIN}_{SERVER}__{{}}"
# Claude Code's model aliases for the ids in agent.json; any other id is written as it is.
ALIASES = {"claude-haiku": "haiku", "claude-sonnet": "sonnet", "claude-opus": "opus", "claude-fable": "fable"}

# Each subagent: the file's name (Claude Code calls it stacker:<name>), the agent.json it takes its model
# from, what it is, its tools, and what its message names besides the run ("part", "student" or "").
_STUDENT_TOOLS = ["next_step", "submit", "show_question", "check_answer", "submit_answers"]
SUBAGENTS = [
    ("docs-finder", "docs_finder", "docs finder: names the pages of STACK's documentation a build needs, from "
     "the index only", ["next_step", "submit"], ""),
    ("docs-reader", "docs_reader", "docs reader: reads one part of STACK's documentation and copies out the "
     "lines a build needs", ["next_step", "submit"], "part"),
    ("author", "author", "Author: writes a STACK question's fields",
     ["next_step", "submit", "read_reference_file"], ""),
    # Blind: only a student's tools, never a file or the question's XML (agents/student_view.py).
    ("breaker", "breaker", "tricky student: tries a passing question as a student would, looking for answers "
     "it marks wrongly", _STUDENT_TOOLS, "student"),
    ("student", "student", "typical student: makes the usual mistakes on a passing question, and judges the "
     "feedback", _STUDENT_TOOLS, "student"),
    # A batch's Planner (agents/batch.py): one turn of one question's conversation with the Coordinator; the
    # person's own Planner is the main conversation (agents/client_models.py).
    ("planner", "planner", "Planner of one question in a batch: one turn of its conversation (planning with the "
     "Coordinator, or reviewing its build)", [], ""),
]
AUTHOR = {"name": "IDEMS International"}

_SUBAGENT_BODY = """You do one step of STACKER's work. Your message says which.

"call <id>" (a call of a STACKER sitting):
1. Call `step` with that call. It gives your instructions, your message and your tools.
2. Follow those instructions as your own. Use your tools with `use_tool`: the call, the tool's name, its input.
3. End with `reply`: the call, and your whole reply as `text`. If `use_tool` or `reply` answers with another call to do first, do that one the same way, then carry on.
4. Return one line: done, or what stopped you.
{run_part}"""
_RUN_PART = """
"run <id>{also_said_short}" (a run of the build-question skill):
1. Call `next_step` with that run{also_arg} and `full: true`. It gives your instructions, your message and a ticket.
2. Follow those instructions as your own, and write your reply to the message.
3. Call `submit` with the run, the ticket{also_arg} and your whole reply as `result`.
4. Return the first line of what `submit` answers, nothing else.
"""
# A sitting's call tools (agents/cli_sitting.py): every subagent has them, beside its build-question tools.
_CALL_TOOLS = ["step", "use_tool", "reply", "wait"]
# The helper does any agent's call that has no subagent of its own (agents/client_models.py's HELPER).
HELPER = ("helper", None, "helper: does one call of a STACKER sitting for an agent with no subagent of its own",
          [], "")
_ALSO = {"": ("", ""), "part": (", part <n>", ", your part as `part`"),
         "student": (", student <name>", ", your name as `student`")}

# The skills are files, one folder each (definitions/skills/<name>/, SKILL.md and anything beside it),
# copied into the plugin as they are: adding a skill is adding a folder (Michele, 2026-11-25: skills
# others can add to and change).
SKILLS_DIR = os.path.join("definitions", "skills")


def skills() -> dict:
    """{path inside the plugin: text} for every file of every skill folder."""
    out = {}
    for name in sorted(os.listdir(os.path.join(ROOT, SKILLS_DIR))):
        folder = os.path.join(ROOT, SKILLS_DIR, name)
        if not os.path.isdir(folder):
            continue
        for here, _dirs, names in os.walk(folder):
            for file in sorted(names):
                with open(os.path.join(here, file), encoding="utf-8", newline="") as f:
                    text = f.read().replace("\r\n", "\n")
                out[os.path.join("skills", os.path.relpath(os.path.join(here, file), os.path.join(ROOT, SKILLS_DIR)))] = text
    return out


_README = """# STACKER for Claude Code

STACK questions for Moodle, built from your own Claude Code (your subscription), with STACKER's code
checking every step. Made by `tools/build_plugin.py` in STACKER; don't edit these files by hand.
To change a skill or add one: `definitions/skills/` in STACKER, then a pull request.

## Install

1. Set STACKER up as its README says: a clone, Python's packages, and the STACK-API running (step 4).
   Opening the clone in Claude Code is enough: its `.claude/settings.json` offers this plugin, you accept,
   and steps 2-3 aren't needed. To use it from any other folder:
2. In Claude Code: `/plugin marketplace add <the folder you cloned STACKER into>`, then
   `/plugin install stacker@stacker`.
   Installed from a git address instead, the plugin is copied without STACKER: set `STACKER_HOME` to
   your clone's folder.
3. `/reload-plugins`, or start Claude Code again.

It starts with the command `python`. Where that isn't the Python with STACKER's packages (a Mac has only `python3`, or you made a
`.venv`), set `STACKER_PYTHON` to the right one before you start Claude Code: `export STACKER_PYTHON="$PWD/.venv/bin/python"`.

## Use

- Ask to work on a question in one of your banks, or to talk to STACKER's Guide: the `stacker` skill runs a
  sitting of STACKER's own agents, the app's whole road (plan, build, students, review, Add to bank, the PR
  and the merge), with your Claude Code doing their model calls: the Planner and the Guide in your
  conversation, the AI author, the docs desk and the students as subagents. Only your own `decide` puts a
  question in the bank. It needs a bank (STACKER's README, step 3) and `gh` logged in.
- Ask for a STACK question with no bank: the `build-question` skill agrees the plan with you, then runs the
  build with its subagents (`stacker:docs-finder`, `stacker:docs-reader`, `stacker:author`), and the blind
  students try what passed (`stacker:breaker`, `stacker:student`). The question is written to a file.
- Ask to check a question file: the `check-question` skill.
- Ask to analyze a bank, part of one, a folder or a Moodle export: the `analyze` skill checks every question
  on STACK (free), reads them with subagents if you say so, reports in the chat what could be better, then
  guides the fixes one finding at a time. Nothing reaches the bank unless you say so at the end.

Nothing here calls an AI provider's API: every model call is your Claude Code's, on your subscription.
Batches too: one request, several questions, a Planner each (`stacker:planner`, a turn at a time) and the
Coordinator in your conversation; at most 2 questions' Planners at once here (`CLI_BATCH_MAX_RUNS` in `.env`).
Not in the CLI (yet): images, the choice of model per agent (each subagent has its own), and the cost
journal (your Claude Code shows its own usage).
"""

_SERVER = '''"""
Starts STACKER's MCP server for the Claude Code plugin (made by tools/build_plugin.py; never edit by hand).
STACKER is found at STACKER_HOME, else in the repo this plugin sits in (a marketplace added from a local
folder loads the plugin in place there).
"""
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
home = next((folder for folder in (os.environ.get("STACKER_HOME", ""), os.path.dirname(os.path.dirname(here)))
             if folder and os.path.isfile(os.path.join(folder, "agents", "mcp_server.py"))), None)
if home is None:
    sys.stderr.write("STACKER isn't found: set STACKER_HOME to the folder you cloned STACKER into.\\n")
    sys.exit(1)
# STACKER's code first, and not this folder, whose agents/ holds the subagents' files.
sys.path[0] = home
# A path the person's model gives is their project's: Claude Code starts the server there.
project = os.environ.get("CLAUDE_PROJECT_DIR", "")
if os.path.isdir(project):
    os.chdir(project)
from agents.mcp_server import main  # noqa: E402

sys.exit(main())
'''


def _model(agent) -> tuple:
    if agent is None:
        return "sonnet", ""  # the helper: no agent.json of its own
    with open(os.path.join(ROOT, "definitions", "agents", agent, "agent.json"), encoding="utf-8") as f:
        default = json.load(f)["default"]
    model = default.get("model", "")
    alias = next((name for prefix, name in ALIASES.items() if model.startswith(prefix)), model or "inherit")
    return alias, default.get("effort", "")


def _subagent(name: str, agent, what: str, tools: list, also: str) -> str:
    model, effort = _model(agent)
    named = {"": "", "part": ", part <n>", "student": f", student {name}"}[also]
    started = "Started with \"call <id>\" in a STACKER sitting"
    if tools:
        started += f", or by the build-question skill with \"run <id>{named}\""
    head = ["---", f"name: {name}", f"description: STACKER's {what}. {started}.",
            "tools: " + ", ".join(TOOL.format(t) for t in tools + _CALL_TOOLS), f"model: {model}"]
    if effort:
        head.append(f"effort: {effort}")
    said, arg = _ALSO[also]
    run_part = _RUN_PART.format(also_said_short=said, also_arg=arg) if tools else ""
    body = _SUBAGENT_BODY.format(run_part=run_part)
    return "\n".join(head + ["---", "", body])


def files() -> dict:
    """{path from the repo root: its text}: everything the plugin is."""
    out = {
        os.path.join(".claude-plugin", "marketplace.json"): json.dumps({
            "name": PLUGIN, "owner": {"name": "IDEMS International"},
            "description": "STACKER, as a Claude Code plugin.",
            "plugins": [{"name": PLUGIN, "source": "./" + PLUGIN_DIR.replace(os.sep, "/"), "description": DESCRIPTION}],
        }, indent=2) + "\n",
        os.path.join(PLUGIN_DIR, ".claude-plugin", "plugin.json"): json.dumps({
            "name": PLUGIN, "version": VERSION, "description": DESCRIPTION, "author": AUTHOR,
            "homepage": "https://git.idems.international/IDEMSInternational/STACKER",
        }, indent=2) + "\n",
        os.path.join(PLUGIN_DIR, ".mcp.json"): json.dumps({"mcpServers": {SERVER: {
            "command": "${STACKER_PYTHON:-python}", "args": ["${CLAUDE_PLUGIN_ROOT}/server.py"],
            "env": {"STACKER_HOME": "${STACKER_HOME:-}"},
        }}}, indent=2) + "\n",
        os.path.join(PLUGIN_DIR, "server.py"): _SERVER,
        os.path.join(PLUGIN_DIR, "README.md"): _README,
    }
    for path, text in skills().items():
        out[os.path.join(PLUGIN_DIR, path)] = text
    for name, agent, what, tools, also in SUBAGENTS + [HELPER]:
        out[os.path.join(PLUGIN_DIR, "agents", f"{name}.md")] = _subagent(name, agent, what, tools, also)
    return out


def _left_over() -> list:
    """Files in the plugin's generated folders that files() no longer makes (a skill or subagent removed)."""
    made = set(files())
    found = []
    for sub in ("skills", "agents"):
        for here, _dirs, names in os.walk(os.path.join(ROOT, PLUGIN_DIR, sub)):
            for file in names:
                path = os.path.relpath(os.path.join(here, file), ROOT)
                if path not in made:
                    found.append(path)
    return sorted(found)


def differences() -> list:
    """The files that aren't what files() says, by path, and those it no longer makes."""
    wrong = _left_over()
    for path, text in files().items():
        try:
            with open(os.path.join(ROOT, path), encoding="utf-8", newline="") as f:
                if f.read().replace("\r\n", "\n") != text:
                    wrong.append(path)
        except FileNotFoundError:
            wrong.append(path)
    return wrong


def main(argv) -> int:
    if "--check" in argv:
        wrong = differences()
        for path in wrong:
            print(f"differs: {path}")
        return 1 if wrong else 0
    for path, text in files().items():
        full = os.path.join(ROOT, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"wrote {path}")
    for path in _left_over():
        os.remove(os.path.join(ROOT, path))
        print(f"removed {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
