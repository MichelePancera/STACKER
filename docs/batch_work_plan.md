# Work plan: parallel safety, notes to the Author, students, quizzes, the orchestrator

Agreed with Michele on 2026-10-22 (log: "2026-10-22 (near midnight)" and "2026-10-22 (end of day)").
The whole plan in five sessions. **Each session reads this file first, ticks
nothing here (the log is the record), and ends by giving Michele the
paste-ready prompt for the next session, which in turn asks for the one after.**

Working rules for every session:
- Build directly. A workflow only for one independent review of a session's diff, when the diff is big.
- Tests: write them with the change, run them **once**, at the end of the session
  (`python tools/affected_tests.py --run`; the full suite only when shared
  infrastructure changed, `FULL_SUITE=1 python -m pytest -n auto -q`, in the background).
- Every new agent or piece follows the editability objective (issue #27): prompt parts
  under `definitions/agents/<agent>/`, a default and a switch-off, model and effort in
  Settings > Assistants (issue #22), new checks shaped as blocks (a draft in, problems out).
- Prompts are co-written with Michele and kept minimal. Billed runs need his go.
- Update `docs/pipeline/` and the log at the end of each session.

## The sessions

| # | Session | What | Effort |
|---|---|---|---|
| 1 | Parallel safety (done 2026-10-22, log "end of day") | Two runs never get the same path; each cost row names its question run; the PR list's 30 limit; another sitting's clean-up can't delete a new draft's worktree. | High |
| 2 | Notes to the Author | A note typed during the build reaches the Author at its next step (between tool calls, or the next round during the STACK checks); a note can go to the Planner instead; the notes reach the review. One message queue, reused by the orchestrator. | High |
| 3 | Students | One list of agents (an agent registered once appears everywhere). Review-bench baseline first (billed, ~$3). The blind tools (render, validate, grade; no XML, no model answer). The breaker (Sonnet) and the typical-mistakes student (Haiku); at most 5 findings each; the Planner gives a verdict on each, Michele can overrule on the review screen. Confirmed findings kept in the question's log and replayed free on the next edit; general ones filed with the existing `report_problem`. Then the bench with the students (billed). | High |
| 4 | Quizzes | `agents/quiz.py`: gitsync's `<quiz>_quiz.json` (upstream schema, exactly) plus our `<quiz>_quiz_settings.json` (Moodle's field names; random "pick N from a category" slots here). Native banks: a `quizzes/` folder; gitsync banks: today's layout, per-quiz import. Export: one import-safe XML plus a step-by-step checklist. Concierge tools to make and change a quiz, only when the person asks. Research: `docs/webapp/research_quizzes.md`. | High |
| 5 | Orchestrator | Optional step between the Concierge and the Planner, for an issue with several questions. The batch kept on disk; tools to start, message and read Planners (`webapp/server/run_host.py` through an interface); the person's word wins; dependent questions wait; 6 at once and $10 by default, both settable; the first approved plan builds alone; approve-all for plans only; the $10 cap enforced before every model call (reads `journal_totals_since(run_id=…)` per run, `agents/run_context.py`), plus a journal row for a call cut short by Stop (moved here from session 1); one sub-issue per question, the parent closes when every question is done (an abandoned one is not done). The screen sketched for Michele's ok, then built. Its prompt: minimal, with a short "how this app works" part. Grouping into quizzes only when the person asks. | Extra high |

## Decisions (all Michele's, 2026-10-22)

1. Two runs want the same path: add `_2` automatically and say so in the chat.
2. Taken = on main, or on a draft branch with an open PR, or on a draft branch younger than 30 minutes (no branch is ever deleted for this).
3. The cost log gains `run_id` and `question` columns, in a new journal file.
4. The cap is checked before every model call; on reaching it, the batch's runs pause and the person is asked.
5. A note to the Author is read at its next step. (A "restart this round" button: later, if needed.)
6. The person picks where a note goes: Author or Planner.
7. Model and effort settings live in Settings > Assistants (issue #22).
8. Students: at most 5 findings each; the Planner gives each a verdict, the person can overrule.
9. Every plan waits for the person's approval; approve-all makes it quick.
10. The orchestrator's description of the app is a part of its own prompt.

## Deferred (cut to keep the plan short, 2026-10-22)

Per-step timing; the checks as a registered list; the "restart this round" button; general
student findings as PRs; a quiz editing screen; the separate mockup session; gitsync's
whole-course layout; the local Moodle (#25), until a quiz must be checked for real.
