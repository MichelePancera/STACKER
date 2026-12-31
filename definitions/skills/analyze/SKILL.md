---
name: analyze
description: Analyze a set of STACK questions - a question bank, part of one, a folder or a Moodle export - as a whole made of groups (units, quizzes, a course): a bank organizer groups them with the person, every question is checked, each group is reviewed (a sequence in order, or a set), the whole is studied as teaching (what students learn, what is never asked, which usual mistakes get an answer), what is missing is found, and the fixes the person chooses go to a batch, a Planner and an author for each question. Use when the person asks to analyze, review, audit or check a bank, a quiz, a course or several questions, or how good a quiz is as teaching.
---

<!-- DRAFT for Michele (2026-12-01). -->

# Analyze questions with STACKER

Everything goes through the `analyze` tool, by `action` (in STACKER's repo with no plugin: the command `python -m agents.bank_analysis <action>`, the same arguments as options). Everything you report goes in the chat. A subagent's job is always the same sentence: "Read <instructions> and <its file>; write your answer, following the instructions exactly, to <reply file>."

Keep the person told; the work is in the background, so the chat is all they see:
- First, the seven steps below as a short numbered list, with the slow ones named (the check, the readers).
- Each step opens with a marker line: `[3/7] Reading: 5 questions, 1 group, 2 gap readers started (a few minutes)`.
- Whenever anything comes back (a subagent, an `_apply`, a `check`): one line, what finished and what is still running: `[3/7] reader 2/5 back; check 3/5; groups and gaps still running`.
- A failure or an "Ask again" is said at once, with what you do about it; never a silent retry.
- Never end a message while work runs without saying what is running and what comes next.

1. **Choose.** `start` with `bank` (a name; `list_banks` gives them) or `path`; `only` narrows (`["Unit 3"]`, `["*eigen*"]`). Say what was chosen. Then `check` once: the free check starts in the background now.
   It tries two random variants of each question. The others wait for step 5; over 300 questions, offer `max_seeds` 5 as their limit.
2. **Groups first (the bank organizer).** Ask for a course outline if they have one. `organize` (with `outline`), one subagent (sonnet) as it says; back, `organize_apply`.
   - Show the groups: `groups`. Each is a `sequence` (an order a student meets) or a `set` (no order, e.g. the questions left over). The person approves or changes them; their changes go back with `groups` and `text`. Groups are agreed before anything that reads them.
3. **Ask once, then run everything at once.** In one message, about the parts that use their subscription (say how many questions and groups):
   - the reading of each question; description files: none, the missing ones, or all;
   - each group reviewed by a group reviewer of its own: a sequence in order, a set as a whole;
   - what is missing, in the whole set and in each group;
   - the whole set studied as teaching, once the groups are reviewed.
   On their yes, all at once, in the background, none waiting for another:
   - `review_batches` with `describe`; a subagent a batch (sonnet); each back: `review_apply` until done.
   - `group_review`; a subagent a batch (sonnet); back: `group_review_apply`.
   - `gaps_brief`; a subagent a scope (opus); back: `gaps_apply`.
   Small batches (two questions, one group): give two or three to one subagent, a reply file each.
   Then, as soon as what each needs is in, one subagent each:
   - after the last `review_apply`: `judge` (sonnet), a second opinion on every mark disputed; back: `judge_apply`.
   - after `group_review_apply`: `study` with the outline (opus), the set as teaching; back: `study_apply`.
   Replies listed to ask again: one more subagent with what to fix.
4. **The check, meanwhile.** `check` again and again until it says done; after each call one short line: where it stands, each `new:` kind with its example. `stop` if the person wants it stopped. Then `bank_view`.
   On a STACK shared with others the check is slow, a few questions a minute: say so at the start. One of the person's own (`STACK_API_URL`) is many times faster.
5. **Report**, when everything started is done: `summary`, shown as it comes. The headline counts only real problems. As teaching comes first: say in two or three sentences of your own what the set does for a student and the one change that would help most, then what must be fixed. By group shows what each group's reviewer found and what the group is missing.
   Then `report`: the same as a page (report.html in the run). Give its link; if you can publish a private page, publish it and give that link too.
   Last, if `check` said that some questions have more variants: what two can miss, and the offer to try them all (`check` with `every`), free, while you go on with step 6.
6. **Decide.** Finding by finding, worst first, with a marker `[3/9] F3`: `finding` for its questions, then the person's choice with `decide`:
   - `batch`: fix it in the batch (the default for anything that needs writing);
   - fix it here instead, for a small mechanical fix: `working_copy`, edit, `recheck`, then `decide` fixed; worse than before: `working_copy` with `reset`;
   - skipped, later, not_for_this_course (teaching only).
   Advice on the course (under As teaching, with an F number) is a choice about the course, not a repair: talk it through, one at a time, before any `decide`. Advice with no number is the person's to do or a new question to ask for.
   A grading problem: ask which side is right, the model answer or the marking, first. Missing questions (M1...) are decided the same way: `batch` to write them.
7. **Hand over.** `handover_preview`: show the batch it would make. Only on the person's "Start fixing": `handover`. Then the batch is the `stacker` skill's: `batch` with action `open` and the issue it names; its Coordinator, a Planner and an author for each question, as when writing one.
   - Not a bank the batch can work on (a folder, an export): say so; `finish` with `replies`, `gaps` or `export` instead.

Rules:
- `handover`, `finish` with `copy` or `export`: only on the person's own word. No other commit, branch, issue or pull request.
- A tried answer: what the marking did is certain; whether the reviewer's answer was right is the person's to judge.
- A model's fault that `review_apply` didn't confirm is "not checked"; never present it as a fact.
- Warnings, house rules, teaching and group reviews never count as real problems.
- A run is kept: `runs` and `status` pick it up in a later session.
- How many questions at once, how many variants, how many readers at once: the Analysis pipeline's settings (`definitions/pipelines/analysis/pipeline.json`).
