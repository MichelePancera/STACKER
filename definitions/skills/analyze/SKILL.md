---
name: analyze
description: Analyze a set of STACK questions - a question bank, part of one, a folder or a Moodle export - and say in the chat what could be improved (what fails, grading that marks right answers wrong, teaching, whether a part checks understanding), write description files if the person wants them, then guide the fixes one finding at a time. Use when the person asks to analyze, review, audit or check a bank or several questions.
---

<!-- DRAFT for Michele (2026-11-30). -->

# Analyze questions with STACKER

Everything goes through the `analyze` tool, by `action` (in STACKER's repo with no plugin: the command `python -m agents.bank_analysis <action>`, the same arguments as options). Everything you report goes in the chat.

1. **Choose.** `start` with `bank` (a name; `list_banks` gives them) or `path`; `only` narrows (`["Unit 3"]`, `["*eigen*"]`). Say what was chosen.
   Over 300 questions: offer `max_seeds` 5 (about half the time on HELM; a fault on the other variants goes unseen); default all.
2. **Check, free.** `check` again and again until it says done: the check runs on in the background, each call waits up to a minute for news. After each call, one short line in the chat: where it stands, and each `new:` kind of finding with its example. `stop` if the person wants it stopped.
3. **The whole set.** `bank_view`; one line on what stands out.
4. **The model's reading, only on the person's word.** Say how many questions and batches first: it uses their subscription.
   - Ask too: description files for these questions? `start` said how many have none. Only those, all, or none; it is the same reading, a little longer.
   - `review_batches` with `describe` (none, missing or all), then one subagent a batch (sonnet), all at once, at most 10: "Read <instructions.md> and <batch_NN.md>; write your answer, following the instructions exactly, to <reply_NN.md>."
   - When they are back, `review_apply` until it says done. Replies listed to ask again: one more subagent with the retry list.
   - A line per batch as they come back: what it found.
5. **Report.** `summary`, shown as it comes: the headline counts only real problems; the rest is listed, not counted.
6. **Guided fix.** Ask: fix the questions here, or end with a reply to their author? Then go finding by finding, worst first, with a marker `[3/9] F3, 2 of 7`:
   - `finding` for its questions; show one, its evidence and the fix you propose.
   - The same mechanical fix on several questions: show it once, ask "apply to all N?".
   - A grading problem: ask which side is right, the model answer or the marking, before changing either.
   - A teaching suggestion: draft the new text in the chat; the person accepts, edits, skips or says "not for this course".
   - Fix only on the person's yes: `working_copy`, edit that file, `recheck`. Worse than before: `working_copy` with `reset`, say so.
   - `decide` after each (fixed, skipped, later, not_for_this_course).
7. **End.** `finish` with `list`: what changed. Then ask what the person wants:
   - `export`: the fixed questions, import-safe, in one file (to import in Moodle, or to put in a bank through STACKER), and the descriptions in a folder laid out as the bank;
   - `copy`: over the originals, and the descriptions beside their questions, uncommitted; only for files or folders the person pointed at;
   - `replies`: the material for a reply per question, written by you in its author's language;
   - nothing.

Rules:
- Never `finish` with `copy` or `export` without the person's own word. No commit, branch, issue or pull request unless asked.
- A tried answer: what the marking did is certain; whether the reviewer's answer was right is for the person to judge.
- A model's fault that `review_apply` didn't confirm is "not checked"; never present it as a fact.
- Warnings, house rules and teaching never count as real problems.
- A run is kept: `runs` and `status` pick it up in a later session.
