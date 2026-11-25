# STACKER for Claude Code

STACK questions for Moodle, built from your own Claude Code (your subscription), with STACKER's code
checking every step. Made by `tools/build_plugin.py` in STACKER; don't edit these files by hand.
To change a skill or add one: `definitions/skills/` in STACKER, then a pull request.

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
