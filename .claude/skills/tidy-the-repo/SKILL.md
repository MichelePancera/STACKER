---
name: tidy-the-repo
description: Make the STACKER repo simpler without changing what the app does - remove duplicates, dead code and slow paths, and join what does the same job twice. Use for a whole-repo or whole-area clean-up; for only the current diff, use /simplify.
---

Read `../improve-stacker/ground_rules.md` and the map in `docs/pipeline/` for the area. One area a session, chosen by
what costs most today: changed often, hard to follow, or slow. Not by what is easiest to delete.

**Look for, in this order:**
1. The same job done twice: two parsers, two lists that must agree, a page and a tool with their own copy of a rule.
2. Dead code: no caller, a setting nobody can set, a road that was replaced, an experiment whose answer is in the log.
3. Layers that only pass things on, and options with one value.
4. Slow paths a user feels: measure (page load, first answer, list of a big bank) before and after.
5. Files over about 1,500 lines that hold several jobs. Split by job, not by size.

**Before you remove anything**, search for its name as text as well: definitions, prompts, JSON, docs, `packaging/`,
`plugin/` and the web pages reach code by name. Read the log entry behind it: much that looks odd here has a reason.
If the reason still holds, leave it; if it doesn't, say so in the commit.

**Never in this skill:** change behaviour, words on screen, agents' prompts, or tests' expectations. If a test must
change its expectation, it is not a tidy-up. A bug found on the way gets its own commit.

**Ask Michele before** removing something a person can use, even if nobody seems to, and before deleting worktrees,
branches, stashes or experiments.

**Each step**: one idea, one commit, the affected tests green (`python tools/affected_tests.py --run`). At the end the full suite
(`FULL_SUITE=1 python -m pytest -n auto -q`, in the background), the browser test if the pages changed, and one question
built with the scripted road.

Report lines before and after, what is now in one place instead of two, and any speed gained. Three real simplifications
beat thirty renames.
