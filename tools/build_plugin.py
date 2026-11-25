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
- The skills: build-question (the conductor's loop) and check-question (the build's checks, by hand).

The words of the skills and the subagents are Claude's, DRAFT for Michele (2026-11-25). The plugin is
generated, never edited by hand: change this file and run it, and the test (tests/test_plugin.py) keeps
the two the same.
"""

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

PLUGIN = "stacker"
SERVER = "stacker"
PLUGIN_DIR = os.path.join("plugin", PLUGIN)
VERSION = "0.1.0"
DESCRIPTION = ("STACK questions for Moodle, built by STACKER from an agreed plan: STACK's documentation "
               "looked up, the question written, and every step checked by STACKER's own code and the STACK "
               "engine.")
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
]
AUTHOR = {"name": "IDEMS International"}

_SUBAGENT_BODY = """You do one step of a STACKER build. Your message gives the run{also_said}.

1. Call `next_step` with that run{also_arg} and `full: true`. It gives your instructions, your message and a ticket.
2. Follow those instructions as your own, and write your reply to the message.
3. Call `submit` with the run, the ticket{also_arg} and your whole reply as `result`.
4. Return the first line of what `submit` answers, nothing else.
"""
_ALSO = {"": ("", ""), "part": (" and your part", ", your part as `part`"),
         "student": (" and your name", ", your name as `student`")}

_BUILD_SKILL = """---
name: build-question
description: Build a STACK question for Moodle with STACKER, from a plan agreed with the person. Use when the person asks for a STACK question to be written; STACKER's own code runs the build and checks every step.
---

# Build a STACK question with STACKER

1. Agree the plan with the person, in their words: what the question asks, what counts as right, the mistakes to name, how the values vary. Save it to a file.
2. Call `next_step` with `plan_path`, a `title`, and `bank` if they named one (`list_banks` gives the names). Add `save_as` for where the question goes.
3. `next_step` says which subagent to start and with what message. Start it, or all the readers at once, with exactly that message.
4. When they are done, call `next_step` with the run again. Repeat until it says PASSED or stopped.
5. Tell the person what happened: the file, the students' findings and every line it asks them to review, and `preview` to try the question.

- Never do a step's work while its subagent can, never change a subagent's reply, and never call `submit` for one.
- Without subagents: call `next_step` with `full: true` and do the step yourself, from its text alone.
- Nothing goes into a bank from this skill.
"""

_CHECK_SKILL = """---
name: check-question
description: Check a STACK question (a Moodle XML file) the way STACKER's build checks one. Use when the person wants a question they wrote or edited checked, or asks what is wrong with one.
---

# Check a STACK question with STACKER

- `check_question`: STACK renders it, its test cases pass on each variant, nothing a student sees is placeholder text.
- `observe_qtests`: the answers the build tries (model answers, other forms, near misses, the named mistakes, follow-through) on every variant; `save_as` writes the question with the steady outcomes kept as test cases.
- `display_check`: each variant as a student reads it.
- `unreached_routes`: the routes no test case reaches.
- `preview`: the question to try in a browser.
- `local_checks`: the same checks on STACKER's fields format, before STACK.

Report what each says in plain words, and change the question only when the person asks.
"""

_README = """# STACKER for Claude Code

STACK questions for Moodle, built from your own Claude Code (your subscription), with STACKER's code
checking every step. Made by `tools/build_plugin.py` in STACKER; don't edit these files by hand.

## Install

1. Set STACKER up as its README says: a clone, Python's packages, and the STACK-API running (step 4).
2. In Claude Code: `/plugin marketplace add <the folder you cloned STACKER into>`, then
   `/plugin install stacker@stacker`.
   Installed from a git address instead, the plugin is copied without STACKER: set `STACKER_HOME` to
   your clone's folder.
3. `/reload-plugins`, or start Claude Code again.

## Use

- Ask for a STACK question: the `build-question` skill agrees the plan with you, then runs the build
  with its subagents (`stacker:docs-finder`, `stacker:docs-reader`, `stacker:author`), and the blind
  students try what passed (`stacker:breaker`, `stacker:student`).
- Ask to check a question file: the `check-question` skill.

Not in this version yet: the Planner and the review as steps, saving to a bank.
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


def _model(agent: str) -> tuple:
    with open(os.path.join(ROOT, "definitions", "agents", agent, "agent.json"), encoding="utf-8") as f:
        default = json.load(f)["default"]
    model = default.get("model", "")
    alias = next((name for prefix, name in ALIASES.items() if model.startswith(prefix)), model or "inherit")
    return alias, default.get("effort", "")


def _subagent(name: str, agent: str, what: str, tools: list, also: str) -> str:
    model, effort = _model(agent)
    named = {"": "", "part": ", part <n>", "student": f", student {name}"}[also]
    head = ["---", f"name: {name}", f"description: STACKER's {what}. Started by the build-question skill "
            f"with \"run <id>{named}\".", "tools: " + ", ".join(TOOL.format(t) for t in tools),
            f"model: {model}"]
    if effort:
        head.append(f"effort: {effort}")
    said, arg = _ALSO[also]
    body = _SUBAGENT_BODY.format(also_said=said, also_arg=arg)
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
            "command": "python", "args": ["${CLAUDE_PLUGIN_ROOT}/server.py"],
            "env": {"STACKER_HOME": "${STACKER_HOME:-}"},
        }}}, indent=2) + "\n",
        os.path.join(PLUGIN_DIR, "server.py"): _SERVER,
        os.path.join(PLUGIN_DIR, "README.md"): _README,
        os.path.join(PLUGIN_DIR, "skills", "build-question", "SKILL.md"): _BUILD_SKILL,
        os.path.join(PLUGIN_DIR, "skills", "check-question", "SKILL.md"): _CHECK_SKILL,
    }
    for name, agent, what, tools, also in SUBAGENTS:
        out[os.path.join(PLUGIN_DIR, "agents", f"{name}.md")] = _subagent(name, agent, what, tools, also)
    return out


def differences() -> list:
    """The files that aren't what files() says, by path."""
    wrong = []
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
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
