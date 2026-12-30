---
name: check-the-questions
description: Measure whether STACKER's pipelines - ours, Small steps, Ben Davies's - make right, faithful questions, and whether a change made them better. Use after changing an agent's prompt, model, reference sheet, check or pipeline, or monthly.
---

Read `../improve-stacker/ground_rules.md` and `AUTHORING_RULES.md`.

**Say first what you want to know**, then use the smallest measure that answers it:

| To know | Run |
|---|---|
| Is the build right first time? | `tools/author_bench.py --models claude-haiku-5-5` (fixed plans) |
| Is what Quick makes good? | `tools/quick_bench.py` (eight requests; read each .xml) |
| Did it plan what the teacher meant? | `tools/planner_bench.py` (a simulated teacher) |
| Does the review catch defects? | `tools/review_bench.py` (drafts with known faults) |
| Why do builds fail? | `tools/failure_kinds.py <runs>`: free |
| Does the Guide remember what it is told? | `tools/remember_check.py` (ten things said, three times each) |
| Is the whole road right? | `/live-test`, one question |

Billed ones: one case first, read what went in and what came out, then the rest. `--dry-run` is free only for `standard`, `small_steps` and `small_steps_v1`.
B67, B68, B70 to B76 and B80 of `bank_cases.json` are held out: measure on them, never mend against them.

**Then look at the questions themselves**, at least three, as a student: open the preview, answer rightly in an unusual form, make the typical
mistake, leave it blank, try other variants. A correct answer marked wrong is the worst failure there is.
Would a teacher use it tomorrow without touching it?

**A run broken by the network, STACK or credit is not a result.** Throw it out and say so. With under 20 builds a side,
a pass rate moves by chance: compare kinds of failure instead, and give the counts, not only percentages.

**A mistake an agent makes twice**: code that prevents it, if code can; otherwise one line in its prompt, as a draft for Michele.
Don't add rules only Haiku needs. Every billed run is on Haiku; if a line should also be checked on Sonnet or Opus, ask Michele first (`--dear`).

## Ben Davies's pipeline

It must work as *his* kit does, not as ours. Compare `agents/ben_pipeline.py` with his own files in `external/ben-toolkit/`
(`python tools/fetch_ben_kit.py --check`), and with `docs/ben_demo_pipeline.md` for what was left out on purpose:
his roles in his order, his four checks run as his programs, his limits on rounds, what each role is given to read, and
when it stops to ask. Then build one question with it and follow the transcript role by role. Read his public repo for what
changed since our commit: tell Michele, don't move the commit yourself. Never copy his text into this repo.

Report: better, worse or can't tell, with the counts, the cost, and one question worth looking at.
