---
name: stacker
description: Work with STACKER whole, as in its app - write a STACK question into a question bank with the Planner, change one already there, carry on a draft, or talk to the Guide about the banks. STACKER's own code runs the plan, the build, the students, the review and the bank (branch, PR, merge); you do its agents' model calls. Use when the person wants a question in their bank, or names a bank.
---

# STACKER, whole

You run a sitting of STACKER's own agents. STACKER's code decides every step; you do its agents' model calls and pass on the person's words.

1. Agree the road with the person, then `start_sitting`:
   - `new`: a bank, what the question should do (`description`), where it goes (`category`);
   - `change`: a bank, the question's `path`, what should change (`description`);
   - `draft`: a bank, the question's `path` and the draft's `branch`;
   - `guide`: the Guide's conversation, about any bank.
   `list_banks` and `bank_overview` give the names.
   A request with several questions runs as a batch: `batch` with action `open` or `create` (the bank and the request's issue), then `talk` for the Coordinator. A document the person points at becomes a material first (`add_material`), and the batch works from it (`batch` sources). The batch plan is the person's to read (`batch` plan), edit (save_plan) and approve (approve_plan) before `start`.
2. Every answer says what comes next. Do exactly that:
   - `CALL cN: you are STACKER's Planner` (or the Guide): be that agent for this call. Its tools go through `use_tool`. Show the person your reply, and hand it in with `reply`.
   - `START THESE SUBAGENTS`: start each one named, all at once, with its message; when they have returned, `wait`.
   - `THE PERSON'S TURN`: stop, and let the person answer. Their words go in `say`; their buttons are `build_it`, `go_on`, `mark`, `judge`, `decide`, `note` and `stop_sitting`.
   - `BATCH NEWS`: tell the person what waits for them. Their batch controls are `batch`'s actions; one question's review is `look` with its number, then `say`, `mark`, `judge` and `decide` with `question` set to it.
   - `STILL WORKING`: `wait`.
   - `THE SITTING IS OVER`: tell the person how it ended.
3. Rules:
   - `build_it`, `mark`, `judge`, `decide` and `batch`'s approve, approve_plan, save_plan, release, send_suggestions, coordination and abandon only on the person's own word, never on your judgement: only their `decide` puts a question in the bank.
   - Their words go in `say` as they wrote them.
   - Never do a subagent's call yourself while subagents can, and never change a reply it handed in.
   - An agent's instructions lost (a compacted context): `step` with the call and `full: true`.

- A sitting on a bank makes a draft branch and its pull request, as the app does: start one only when the person asks to work on a question.
- No bank, or a question on its own as a file: the `build-question` skill.
