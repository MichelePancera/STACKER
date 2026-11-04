---
description: Run a real, billed live-test session of the STACK question authoring pipeline (Concierge -> Planner -> Retriever/Author/STACK-API build loop -> Planner review -> back to Concierge), with Claude Code playing the user role live in chat.
---

Run one real, billed live-test session of this project's authoring pipeline (`run_live_test.py`), playing the human's role in the Concierge/Planner conversations yourself, and narrate it live in chat as it happens. Invoking this command IS the go-ahead for this run — see `feedback_ask_before_running_agent.md`; do not ask again turn by turn within the run.

Topic/instructions for this run, if given: $ARGUMENTS
If empty: create a NEW question, pick a fresh, well-scoped topic yourself (check `questions/` first so it doesn't collide with an existing path), run the default review script below.

## 1. Pre-flight (one batched command, don't split this into several calls)

Check, in a single command: the STACK-API docker containers are up (`docker ps`), `.env` exists, and the question-bank clone (at `QUESTION_BANK_ROOT` in `.env`) is on `main` with no uncommitted changes and up to date with `origin/main` (`git status` + `git pull --ff-only`). Do NOT re-read `PROJECT_LOG.md` in full or re-survey existing question topics by hand — Concierge already does that lookup itself once the run starts; skip straight to launching unless something above is actually broken.

## 2. Launch

```
rm -rf live_test_turns && mkdir -p live_test_turns
python run_live_test.py > live_test_turns/run_output.log 2>&1
```
Run this as a background Bash task.

## 3. Live progress monitor (start this immediately after launch, once, for the whole run)

Start a **persistent** Monitor (not a one-shot wait, not repeated manual `tail`) running this:

```bash
{
  tail -n +1 -f live_test_turns/run_output.log &
  TAILPID=$!
  was_awaiting=0
  while true; do
    if grep -qE "Sitting finished|Traceback" live_test_turns/run_output.log 2>/dev/null; then
      break
    fi
    if [ -f live_test_turns/awaiting.flag ]; then
      if [ "$was_awaiting" = "0" ]; then
        echo ">>> AWAITING_INPUT <<<"
        was_awaiting=1
      fi
    else
      was_awaiting=0
    fi
    sleep 0.5
  done
  kill "$TAILPID" 2>/dev/null
} | grep -E --line-buffered "^(Concierge:|Planner:|Author:|You:|===|  \[stack_api\]|  \[retriever\]|>>> AWAITING_INPUT)"
```

This streams each real milestone (speaker turns, round markers, STACK-API pass/fail, the finish line) as its own chat notification, and emits `>>> AWAITING_INPUT <<<` exactly once each time the pipeline needs the next message — no manual polling loops, no re-dumping content already shown. When that marker fires, read the tail of `live_test_turns/run_output.log` yourself for the exact question text before replying (the filtered stream deliberately hides Author/Planner's internal "thinking" paragraphs, and shows the Retriever only as its `[retriever] selected N sheet(s): ...` status line rather than its raw machine-readable path list — read the raw log directly if you need that detail, e.g. while diagnosing a build failure).

Answer by writing plain text to `live_test_turns/next_input.txt` (no trailing flag files to manage — `agents/turn_bridge.py` handles that).

Do not use `ScheduleWakeup` to wait for the next milestone — `Monitor`'s task-notifications are sufficient. `ScheduleWakeup`'s `prompt` is resubmitted as a real command when it fires; passing anything live-test-related there can trigger an unplanned, billed re-run.

## 4. Playing each role (default script — override anything here if $ARGUMENTS says otherwise)

- **Concierge**: request a new question on the chosen topic; confirm the proposed path and readiness naturally.
- **Planner**: answer its pedagogical questions with real, considered choices (not just "yes to everything") — this conversation is meant to exercise Planner's actual judgment. Approve the final plan once it looks sound.
- **Build loop (Retriever/Author/STACK-API)**: fully automatic — just watch, don't intervene.
- **Planner review, checkpoint 1** (first time the build result comes back to Planner): suggest one small, concrete modification rather than approving immediately — if the build failed, diagnose from the actual STACK-API failure text before guessing.
- **Planner review, checkpoint 2** (if it comes back to Planner a second time): approve the result, regardless of outcome.
- **Concierge again** (you land back here once the question is done — the Planner no longer ends the run, see `PROJECT_LOG.md` 2026-07-16): tell it you're finished for now, in your own words. **The run will not end on its own** — it sits waiting for this, so a test that never says it will hang at `>>> AWAITING_INPUT <<<` indefinitely. Don't start a second question unless `$ARGUMENTS` actually asked for one; one question is a full test.

## 5. Report

Cost/token breakdown by agent, the PR link and merged file paths, and anything genuinely surprising (a real bug, a contradicted assumption, a STACK-API discrepancy) — flag those explicitly rather than burying them in a wall of text, and ask before writing them into `PROJECT_LOG.md` or changing any agent's system prompt (see `feedback_coauthor_agent_prompts.md` — don't solo-draft prompt fixes).
