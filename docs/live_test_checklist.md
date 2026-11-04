# Live-test checklist

For whoever runs live tests: what to run, what to check, what to record.
Every run is billed (about $0.50–0.80 a question on the default models).
A Claude Code session runs one with `/live-test`
(`.claude/commands/live-test.md`). A person can use the dev UI
(`streamlit run ui/app.py`, README step 7) or `python run_planned_experiment.py`.

Delete a line once a run has shown it, and log what was learned in
`PROJECT_LOG.md`. A mistake an agent makes goes into that agent's prompt
as one line in the same change (CLAUDE.md, "What live-tests are for").

## Record for every run

- Bank, question path, PR link, merged or not.
- Cost and calls per agent (printed at the end of the run).
- Build rounds used, and for each failed round the engine's error, verbatim.
- Every agent mistake: what it did, what it should have done, and whether
  it recovered by itself.

## Check on every merged question

- Follow-through parts score 1 when consistent with the student's own
  earlier answer.
- A yes/no or classification answer takes every value about equally often:
  draw a few seeds in the preview.
- At least one qtest submits an unusual but correct form.
- Every input has `[[input:x]] [[validation:x]] [[feedback:prt_x]]`,
  dropdowns and notes included.
- Only notions the course has taught (ask the teacher).
- `python bank_tools/stackcheck.py test FILE.xml` passes and reports
  import-safe.

## Scenarios still to run

Each targets something not yet shown live. One question can cover several.

**The 2026-10-02 prompt rewrite** (Author 9.4k → 2.4k tokens, Planner
5.2k → 2.9k):
- [ ] A/B the Author, old prompt vs new, on about 5 past plans:
  `scripts/run_retriever_loop_experiment.py --author-prompt FILE` (old
  prompt: `git show 3fe9adc:agents/author.py`). Compare first-round pass
  rate and failure kinds. About $2–3.
- [ ] A multi-node diagnostic PRT with a radio or dropdown input: EXPECT on
  the node where the tree ends, no `T`/`F` on a multi-node PRT, no blank
  box as a "wrong" qtest, validation tags present.
- [ ] A rounding or significant-figures question: the recipe is copied from
  `Grading_recipes.md`, no `NumDecPlaces`/`NumSigFigs` node.
- [ ] A JSXGraph or GeoGebra question: the Author fetches the full doc.
- [ ] A Parsons proof question: `stack_include("contribl://...")`.
- [ ] A linear-algebra yes/no (diagonalisable, invertible): equal cases,
  a genuine "no" (a Jordan block, not a repeated diagonal entry).
- [ ] The teacher marks RANDOMIZATION or FEEDBACK non-negotiable: the
  Author keeps it.
- [ ] REFERENCE POINTERS naming a sheet by its full path, and a full doc
  with its reason after a dash.
- [ ] Every review decision ends in a tool call: never "merged" in chat
  without it (failed once on 2026-10-02).

**Penalty as a setting** (2026-10-09):
- [ ] Ask for a different penalty on an edit: the Author sets `PENALTY:`,
  the qtests follow, and an edit that doesn't mention it keeps the old one.

**The UI's Stop button and per-tab logs** (2026-10-02; checked in a
browser with a fake agent only):
- [ ] Press Stop during a real Author reply (Grok, then Claude): it stops
  within a few seconds, the chat says "Stopped", and the provider's usage
  page shows the reply cut short. The cost log has no line for the
  interrupted call (expected).
- [ ] After a Stop mid-build, the Concierge offers the question as an
  unfinished session, and resuming it works.
- [ ] Two tabs at once, each with its own agents: each chat, preview and
  reply stays in its own tab.

**The dev UI on the service layer and the event stream** (2026-10-02,
session 6; checked with AppTest and a stand-in agent only):
- [ ] Restart any UI server started before this change (the page's parts
  moved into new files and modules).
- [ ] A whole sitting through the dev UI on real agents (Concierge,
  Planner, a build, review, merge): the chat, the live thinking bubble and
  the status line follow each step as before, on Grok and on Claude.
- [ ] Pick, preview, edit by hand and "Save & tell Planner" on a real
  bank: the commit lands on the branch and the Planner sees the change.
- [ ] The session's log file in `experiments/ui_sessions/` still holds the
  whole transcript (it is the record now; the page reads the stream).

**Agents**
- [ ] Planner: short turns, concrete RANDOMIZATION/FEEDBACK, good
  cheat-sheet picks, REJECT (not APPROVE) when a small tweak is asked at
  review, no double-ask on approval.
- [ ] Retriever: ends at its `select_sheets` call, uses the Planner's
  suggestions without rubber-stamping them, picks `Venn_diagrams.md` when
  a plan says Venn.
- [ ] Author: stays at cheap probes; doc families with no cheat-sheet
  (JSXGraph, GeoGebra, free text, drag and drop) still get found.
- [ ] Qtest severity split: the APPROVE half (the adopt commit lands before
  merge); no reconciliation NOTE on a clean run.
- [ ] Concierge: an issue plus its first child in one turn; `survey_bank`
  called once; `finish_session` on a natural "I'm done for today"; the
  right repo in a multi-bank sitting.
- [ ] Caching on Grok: `cache_read_input_tokens` tracks the prompt size
  from the Author's second round on (stuck at 512 means the affinity header
  isn't working).
- [ ] Grok as default: the first Planner review miss a Sonnet-class model
  would plausibly have caught is the trigger to reconsider (the default
  rests on n = 2).

**Paths never run live**
- [ ] Hand edit then Planner: after a real Save on a branch, does the
  Planner start from the `BRANCH UPDATE` or re-argue the edit? Is the
  per-turn branch resync invisible in cost?
- [ ] Git: `close_pr`/`delete_branch`, resuming in a separate run, REJECT
  "start fresh", abandon → delete branch, a merged PR auto-closing its
  issue, two concurrent sessions on one bank (worktrees),
  `prune_stale_worktrees`, multilingual ABANDON/REJECT, the stuck-error
  breaker on the real STACK-API.
- [ ] Dev UI: the navigation row (direct jump, interrupt prompt, version
  preview, "Fill in correct responses" on a matrix and a dropdown
  question), live markup colours, a Save from the browser.
- [ ] A multilingual question end to end (the translation pass).
- [ ] An Author-off round.
