# STACKER for Claude Code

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
