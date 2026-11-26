---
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
- Nothing goes into a bank from this skill: for a question in a bank, the `stacker` skill.
