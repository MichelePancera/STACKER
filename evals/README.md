# Evals: is STACKER getting better?

Open `evals/scoreboard.html`: every run and every objective, with one search box.

## What is measured

**The experience** (this folder). Someone who has never seen the app gets an objective ("four exercises
for Friday's test") and we keep what it cost them.

| Question | Measured by |
|---|---|
| Can they do it? | done: yes, partly, no |
| How long? | minutes, first action to last, waiting included |
| How many clicks? | clicks, against the task's `par`: the shortest road we want |
| Did they have to look around? | detours (back to a page already left) and wrong turns |
| Did they have to think? | looks at the screen, and the moments they say they stopped to work something out |
| Is it clear, powerful, pleasant? | their scores of 5, and what annoyed them, in their words |
| Does it break? | errors in the server's log during the run |

**The questions** (`tools/author_bench.py`, `planner_bench.py`, `review_bench.py`): right first time,
faithful to what was asked, defects caught at review. The skill `check-the-questions` says which to run.
Their runs stay in `experiments/`.

## Run one

STACK must be running (Docker) and the pages built (`npm run build` in `webapp/web`).

    python tools/evals.py left
    python tools/evals.py run T01 --out ../blind-runs/<round>

The app's assistants run on Haiku: billed, small. The tester runs on your Claude login: this is the
expensive part. The earlier runs used the equivalent of $1 to $16 each. Runs can go side by side with
different `--port`s. To change the app while they go on, give them a copy that stays still: `--app <a git worktree>`,
with `webapp/web/dist` copied into it.

## What is here

- `tasks/`: one objective a file. The tester sees who they are and the text under the second `---`, never
  `par` or `check`. Write the objective in a teacher's words, never the app's.
  An objective with `## Visit 1`, `## Visit 2`... is done by someone who comes back: a fresh tester each time, with only their own
  notes. `gaps` is the most minutes to wait before each visit; 0 means while the assistants are still at work.
  `starts: first run` opens the desktop app as just installed: an empty home, nobody signed in, no key. It can't reach the accounts or keys of whoever runs it.
- `files/<task>/`: what that tester has on their computer.
- `eval_runs.jsonl`: one line a run, only added to.
- `rounds/`: a page for each improvement round (skill `improve-stacker`).
- `next.md`: what to work on next.

## Reading the numbers honestly

- One run is a story, not a measure. Say "better" only when at least 3 runs before and 3 after agree.
- Compare a task with itself, with the same persona and models.
- An AI tester reads every word and never gets bored: it finds what is confusing, but it forgives more
  than a person does, and its minutes are not a person's. A real newcomer, watched, outranks it.
- Until round 48 (2026-12-30) a tester could not wait: it looked again and again, and often left a build half way. From round 49
  it has `wait`, as a person has their coffee: "finished" before and after that aren't the same measure.
- The 21 runs marked `before-evals`, and T09's first, are blind runs of October and November 2026, imported.
  Their objectives were others, and they were not asked what annoyed them or made them think.

## Not covered yet

- Your own GitHub repo, and Moodle's sync: the test server's GitHub is a fake, on purpose.
- The installed app, its update, and two people on one hosted server.
- Real people.
