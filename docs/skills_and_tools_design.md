# STACKER as skills and tools: a design note

Draft for Michele to comment on, 2026-11-24. Michele, 2026-11-25: the aim is STACKER usable with a Claude
subscription, through skills, from a CLI or another way; "prendi pure tu le decisioni, basta che tu me le
faccia sapere", the licence left for later. The decisions are in section 7.

**Changed on 2026-11-25 (evening): the CLI runs the app itself.** Michele: "make the cli have as much of
our stacker as possible". Instead of rebuilding each step for the CLI (the conductor below), the CLI is now
one more front end of the web app's own sitting code, and the person's CLI is one more model provider:
- `agents/client_models.py`: a backend that makes no model call. `RoutingBackend.generate`
  (`agents/backend_router.py`) hands each call of a CLI sitting to it, so every agent of the app runs
  unchanged; the call waits for the person's CLI to do it. The Guide's and the Planner's calls go to the
  main conversation (it reads their instructions once, then "the same as in call N"), every other agent's
  to a subagent of the plugin (`stacker:helper` for one with no subagent of its own), and a call made while
  another call's tool runs (the Author's `ask_docs`) to whoever waits on that tool. The tools run on the
  call's own thread, through the caller's own executor. In the MCP server's process no call can reach a
  provider (`set_client_only`).
- `agents/cli_sitting.py`: the sitting, on the web app's own `InProcessRunHost` and its roads
  (`agents/new_question.py`: new, change, draft; the Guide's whole sitting), with only the person's
  buttons adding (`buttons_decide`). The person's commands are the run host's (`say`, `build_it`, `go_on`,
  `mark`, `judge`, `decide`, `note`, `stop_sitting`); a call is done with `step`, `use_tool`, `reply`;
  `wait` says what comes next.
- The skill `stacker` (definitions/skills/stacker/, DRAFT for Michele). Test: `tests/test_cli_sitting.py`
  runs the whole new-question road through the MCP tools, the scripted sitting's responses playing the
  CLI's model, on the test bank: plan, Build it, build, review, Add to bank refused then merged.
- So section 7's decision 7 ("the app onto the conductor") is turned round: the CLI is on the app. The
  conductor stays for `build-question` (no bank, a file), and its bookkeeping still copies the app's: to
  retire it, a sitting would need a road with no bank.
- Batches and the Coordinator too (same evening): the web app's `RunHostPlanners` over the CLI's run host, a batch's Planners as `stacker:planner` subagents a turn at a time, the Coordinator in the main conversation, the page's controls as the `batch` tool, at most 2 Planners at once (`CLI_BATCH_MAX_RUNS`).
- Not in the CLI: images, the model
  chosen per agent in Settings, the cost journal, the draft's mark that tells a colleague's app someone
  is on a draft (`agents/draft_mark.py`; the web app's one road takes it). Not tried with a model yet.

**Built on 2026-11-25 (afternoon):** the plugin (step 5) and the reference desk as steps.
- `plugin/stacker/` and `.claude-plugin/marketplace.json`, made by `tools/build_plugin.py` (test
  `tests/test_plugin.py`; `claude plugin validate` passes): the MCP server started by a launcher that
  finds STACKER in place or by `STACKER_HOME`; the skills `build-question` and `check-question`; the
  subagents `stacker:docs-finder`, `stacker:docs-reader`, `stacker:author`, each with its model and effort
  from its own `agent.json`. Install: `/plugin marketplace add <clone>`, `/plugin install stacker@stacker`.
- The conductor runs ours as the app does: the desk's finder, its readers (one subagent per part, at
  once), the Author; after a round STACK failed, the desk again for the failure. Each subagent fetches its
  own step (`next_step` with `full`) and hands it back (`submit`), so the step's text never passes
  through the main conversation; the main model reads a few lines saying what to start.
- Found on the way, in the app: with the docs reader on, the desk's quotes for a failure never reached the
  Author (`sheets_not_in` dropped them); fixed (`new_reference`), with its test.
- The students as subagents (step 6): `stacker:breaker` and `stacker:student`, blind, with only the
  student tools; their reports read by the app's own code.
- Checked end to end without a model, through the real server and STACK-API, Claude typing each reply.
- Not tried with a model yet (it uses the person's subscription): Claude asks first.

**Built so far** (the night of 2026-11-24, while Michele slept, at his "fai tu da solo il più possibile"):
steps 1 and 2 of section 8, the code tools only, in `agents/mcp_server.py` (tests in
`tests/test_mcp_server.py`): `list_banks`, `local_checks` (the build's own `local_checks`, now a public
function of `agents/authoring_loop.py`), `check_question`, `observe_qtests`, `display_check`,
`unreached_routes`, `preview`. No model, no key, nothing written to a bank. `tidy` is left for later (it
works on Small steps' parts, not on whole fields). To try it in Claude Code, from this folder:
`claude mcp add stacker -- python -m agents.mcp_server`.

Then (2026-11-25, at "fai tutto quello che puoi senza budget e senza me"): step 3, a scripted session
with the real server over stdio against the local STACK-API (every tool on a question of measure 2, and
two broken copies, each caught); step 4, the conductor for the Author step (`agents/conductor.py`, tests
in `tests/test_conductor.py`): `next_step` and `submit`, the state file, the ticket, the app's limits, and
`read_reference_file` as the Author's tool. The app's build round and the conductor call the same three
functions (`read_reply`, `check_fields`, `check_with_engine` in `agents/authoring_loop.py`), so section
7's "two front doors" share the checks; only the round's bookkeeping is each one's own. It starts from a
plan the person already has, writes the passing question to a file, and stops there. Not tried with a
model in a CLI yet: that is billed or uses the person's subscription, so it waits for Michele. Steps 5 on
(the skill pack, students, Planner, review, bank tools) wait for his comments.
Every claim about our code names a file and line, read on master at `ae44782`.
"Not checked" means I could not verify it.

Words used below:
- **CLI**: a coding assistant that runs in a terminal (Claude Code, Codex, Gemini CLI, Copilot CLI).
- **Skill**: a folder with a `SKILL.md` file of instructions that the CLI loads when the task needs it.
- **MCP server**: a small program that offers tools to the CLI. MCP is the shared standard for this. The model calls a tool; our code runs and answers.
- **Subagent**: a second model conversation that the CLI starts for one job, with its own instructions, tools and model.

## 1. The two modes

**Mode 1: the app, as today.** STACKER calls the models itself, through API keys, on any provider (Anthropic, xAI, OpenRouter and others; `agents/backend_router.py`, listed in `docs/pipeline/pipeline_map.md`, "Infrastructure"). It has the web app, the desktop app, settings per agent, a cost journal and batches. It is for teachers and teams who want the full interface, and for anyone who wants to choose the models freely.

**Mode 2: STACKER inside the person's own CLI.** The person opens Claude Code (or another CLI) with their own subscription and talks to it. STACKER adds two things: a skill pack (instructions) and an MCP server (tools). STACKER never logs in for the person. Anthropic's Agent SDK page says: "Unless previously approved, Anthropic does not allow third party developers to offer claude.ai login or rate limits for their products" (checked today at code.claude.com/docs/en/agent-sdk/overview). So the person runs their own CLI; we only provide files and a local program. Mode 2 is for people who already pay for a CLI, who are at ease in a terminal, and who do not want to manage API keys. Ben Davies's kit users are the first such people.

## 2. What the skill pack contains, and how it is generated

The pack is small, because the real instructions stay in `definitions/`:

| File | What it says |
|---|---|
| `skills/stacker/SKILL.md` | When to use STACKER; "call `next_step`, do what it returns, hand the result to `submit`, never skip a step"; how to talk to the teacher. |
| `agents/stacker-author.md`, `stacker-student.md`, `stacker-breaker.md` | One subagent file per role that runs on its own. Header only: name, a description, the model, the tools it may use. The body is one fixed paragraph: "ask `next_step` for your instructions". |
| `.mcp.json` | How the CLI starts our MCP server. |

**One source of truth.** The agents' prompts are never copied into the pack. The MCP server reads them at run time with the same function the app uses, `agent_prompt()` (`agents/definitions.py:165`). It fills the same placeholders: the Planner's `{cheat_sheet_list}` (`agents/planner.py:101`), the Author's `{input_option_keys}` (`agents/author.py:74`). The person's own copies (`my_agents/`) and the rules layers (`with_rules`) apply too. So an edit in Pipeline › Instructions reaches mode 2 with no second copy.

**Generated, never hand-written.** A script (`tools/build_skill_pack.py`, to write) builds the pack from `definitions/agents/*/agent.json` (title, role, default model, can it be switched off) and `definitions/pipelines/*/pipeline.json` (which agents run). A test fails when the pack in the repo differs from what the script would make, as `tests/test_page_registry.py` does for pages. Claude Code subagent files accept a `model` field with a full model ID such as `claude-opus-5-5` (checked, code.claude.com/docs/en/sub-agents), so the Author's default `claude-sonnet-5-5` (`definitions/agents/author/agent.json`) can be written straight in. Other CLIs name models differently: not checked.

**How the Planner's and Author's prompts reach the model.**
- **The Planner** is the main conversation, the one the teacher talks to. When the conductor is at "plan", `next_step` returns the Planner's whole prompt, the issue text and the plan so far. The main model works as the Planner until it calls `submit`.
- **The Author** runs as a subagent (`stacker-author`), with its own model. The subagent calls `next_step` and gets the Author's prompt, the locked plan and the sheets. It writes the fields and calls `submit`.
- **A difference from mode 1.** In mode 1 our prompt is the system prompt. In mode 2 it arrives as a tool result, below the CLI's own system prompt. The model may follow it less closely. This must be measured (step 8 of the plan, section 8).

Our two existing Claude Code helpers are written as commands, not skills: `.claude/commands/live-test.md` and `.claude/commands/stackify-textbook.md`, each a description line and step-by-step instructions. (They are not in `~/.claude/skills`, where the brief pointed.) The pack follows the same plain style.

## 3. The MCP tools

All but the student runs are plain code: same input, same answer, no model.

| Tool | What it does | Code it wraps | Kind |
|---|---|---|---|
| `next_step` | Says what to do now: the role, its prompt, its inputs, a step ticket | new (the conductor, section 4) | code |
| `submit` | Takes a step's result with its ticket, checks it, decides what comes next | new; calls the checks below | code |
| `check_question` | STACK's render and tests, one seed per call | `StackApiClient.check_question`, `agents/stack_api_client.py:630` (seeds split at `:578`) | code + engine |
| `observe_qtests` | Tries the model answers and the named mistakes; keeps steady outcomes as tests | `agents/qtest_observation.py:296` | code + engine |
| `display_check` | Each variant rendered: `x - -3`, `3·-2`, unbalanced `\(` | `display_problems`, `agents/display_check.py:128` | code + engine |
| `unreached_routes` | Mark-giving routes no test reaches | `agents/answer_probes.py:123`, `:165` | code |
| `local_checks` | Fields parse, scope, forbidden names, arity, silent marks and the rest | `parse_author_fields` (`agents/author_fields.py:199`), `check_author_scope` (`agents/author_scope_check.py:245`), and the closure `_check_locally` (`agents/authoring_loop.py:435`), which must first become a public function | code |
| `tidy` | Mends Maxima and CASText slips | the code tools of `agents/code_tools.py:27` (`tidy_maxima`, `tidy_castext`) | code |
| `try_answer`, `show_question`, `judge_findings` | The Planner's review tools, same names its prompt uses (`definitions/agents/planner/7_review.md:16`) | `agents/review_checks.py:131`, `:217`, `:230` | code + engine |
| `save_plan_draft`, `finalize_plan`, `submit_review_decision` | The Planner's plan and decision tools, same names as in `definitions/agents/planner/1_job.md:89`, `:114` | today inside `agents/planner.py` and `agents/planning_session.py` | code |
| `preview` | Writes the interactive preview to an HTML file and returns its path | `build_interactive_preview_html`, `ui/interactive_preview.py:198` | code |
| `list_banks` | The configured banks, with their layout | `resolve_bank`, `agents/question_banks.py:146` | code |
| `save_draft`, `open_pr`, `merge` | Commit on the draft's branch, open the PR, merge | `commit_progress` (`agents/question_bank.py:2522`), `push_and_open_pr` (`:2681`), `merge_pr` (`:2760`) | code + GitHub |
| `export_for_moodle` | An import-safe file and the link to the person's import page | `agents/moodle_export.py:236` | code |
| student tools: `show_question`, `check_answer`, `submit_answers` | What a Moodle student sees, never the XML | `STUDENT_TOOLS`, `agents/student_view.py:277`, over `BlindQuestion` (`:80`) | code + engine |

**Rules that can never be skipped live inside the tools.**
- Every save goes through `commit_progress`, which writes `make_import_safe(content)` (`agents/question_bank.py:2616`). So a compact file is expanded on the way in. (It is mended, not refused; the bank's pre-commit hook is the part that refuses.)
- The CLI gets no git tool for the bank. A PR exists only through `open_pr`.
- `submit` refuses a result with a stale or unknown ticket, so a step cannot be skipped or done twice.

**The students in mode 2.** Today `run_students` calls two models through our backends (`agents/students.py:341`, prompt at `:302`). In mode 2 each student is a CLI subagent, fed our student prompt by `next_step`. Its `tools` list holds only the three student tools. Claude Code allows a subagent's tools to be limited to MCP entries (checked, sub-agents page). So the student cannot read the XML on disk, and it stays blind, as in mode 1. Its findings come back through `submit` and are replayed by code, as today.

**An MCP server we already wrote.** `tools/blind_browser_mcp.py` speaks MCP by hand, one JSON message per line, with no new package (its header, lines 6–8; the loop at `:354`). The STACKER server can start the same way. Using the official Python MCP package instead is an open choice.

## 4. The conductor

The conductor is our code, not the model. It is the same flow `agents/planned_authoring.py` runs today (`_plan_build_and_review`, `:1334`), turned inside out: instead of calling the models, it waits to be asked.

**The loop.**
1. The model calls `next_step(run)`. The conductor answers: the role ("planner", "author", "student", "review"), who should do it (this conversation, or the named subagent), the prompt from `definitions/`, the inputs (plan, current fields, the last errors, word for word) and a ticket.
2. The model, or the subagent, does the thinking and calls `submit(ticket, result)`.
3. The conductor checks the result with the same checks the app runs (section 3, in the order of `docs/pipeline/pipeline_map.md`, "Checks before the STACK-API"). Then it answers one of three things:
   - **next**: the step passed; here is the next step;
   - **retry**: here is the precise error, do the same step again;
   - **stop**: why, in words, for the person.
4. The limits are the app's: 3 build rounds (`MAX_ROUNDS`, `agents/authoring_loop.py:127`), one free retry per round for a reply that does not read, a stop when the same error comes twice (`stuck_error`), a stop when the engine cannot be reached.

**The state.** One JSON file per run, in the person's data folder: `conductor/<run>.json`, as batches keep theirs (`agents/batch.py:113`). It holds the bank, the branch, the pipeline, the step, the round, the open ticket, the last errors and the plan's version. The work itself is on the draft's branch, as today. So a closed terminal loses nothing: `next_step` on the same run carries on.

**The person interrupts.** In Claude Code, Esc stops the model mid-turn. The state on disk is untouched, and the next `next_step` repeats the open step. The person can also say "stop" or "change the plan"; the model then calls `submit` on the plan step again, and the conductor goes back.

**A step on its own model.** For the Author, `next_step` answers "run as subagent `stacker-author`". The main model starts that subagent. Its model is the one in its generated file (from `agent.json`, or the person's own choice written into their copy). The subagent gets a fresh conversation, so it sees only what `next_step` gives it, as the Author does in mode 1.

**Worked example: one question, request to PR.**
1. The teacher types: "a question on the product of two 2×2 matrices, random entries, in the Test bank". The skill tells the model to call `next_step`. There is no run yet, so the conductor asks for the bank; the model calls `list_banks`, then `next_step(bank="Test")`.
2. The conductor makes the draft's branch (the same reservation code as today) and answers: role Planner, with its prompt. The model plans with the teacher and calls `save_plan_draft`. When the teacher says yes, it calls `finalize_plan`. The conductor commits "plan locked".
3. `next_step` → "Author, as subagent". The subagent writes the fields and calls `submit`. The local checks find a missing `[[validation:ans1]]`. `tidy` mends it for free; `check_question` then fails on seed 7. The answer is **retry**, with STACK's message.
4. Round 2 passes `check_question`, `observe_qtests` and `display_check`. The conductor saves the draft (made import-safe) and opens the PR.
5. `next_step` → two student subagents. They report two findings; the code replays them.
6. `next_step` → the Planner's review, in the main conversation. The model uses `try_answer` and `preview`, goes through the checks with the teacher, and calls `submit_review_decision(APPROVE)`. The conductor refuses it while a finding has no verdict, as the app does (`FindingBoard.approve_problem`, pipeline map, section E). Then it merges the PR.

## 5. Ben's kit as a pack, and "the combo"

**His kit is already a pack.** It has 4 Claude Code agents (`.claude/agents/textbook-planner.md`, `-author`, `-reviewer`, `-enricher`), 3 commands (`/develop-section`, `/develop-chapter`, `/start`) and 5 skills (`jsxgraph`, `moodle-operations`, `quiz-settings`, `stack-question-types`, `textbook-source-material`). It is GPL v3 (`LICENSE`). We point to it and run it; we never copy its text.

**The combo.** His kit runs unchanged in his project folder. Our MCP server sits beside it, added by a `.mcp.json` in that folder. His agents keep their roles. Our tools add what his kit does not have:
- our blind students (on Haiku they found 7 problems in his questions; log, 2026-11-24);
- the import-safe guard and bank PRs;
- the interactive preview;
- our display checks.

His checks also become MCP tools. Each tool runs his script as a separate program on a file and returns its output. We do not import his code:
- `api_check` (`tools/stackapi/api_check.py`, one seed per request);
- `render_sweep` (`tools/render-sweep.sh`);
- `audit_draft` (`tools/audit-draft.py`);
- `audit_test_inputs` (`tools/audit-test-inputs.sh`).

**What needs an adapter.**
- **Files.** His kit keeps one section, several questions, in one XML file under `project/content/drafts/` and `approved/` (`.claude/commands/develop-section.md:27`; `api_check.py:37` splits it). Our bank keeps one question per file. The adapter splits a section into our files on the way into the bank, and joins them for his checks. His own `tools/extract-question.py` already copies one question out, byte for byte.
- **Layout.** His `project/` folder (`content/`, `plans/`, `feedback/`, `project.conf`) is not a bank. The adapter maps a section file to bank paths. Which bank and category: open question.
- **Moodle.** His final gate imports into a real Moodle (`tools/test-question.sh`, lines 2–5). A role run headless stops where it would publish and reports what it would have done (`tools/run-role.sh:14–16`). In the combo, "publish" can be our bank PR, and Moodle is optional, as Michele decided today: a local Moodle in Docker for tests, or the person's own.
- **A small mismatch.** His command says a subagent cannot start subagents (`develop-section.md:8`). Claude Code's docs now allow three levels (checked, sub-agents page). It does not change the combo; his coordination stays in the main conversation.

## 6. Same and different in the two modes

| | Mode 1: the app | Mode 2: skills + MCP |
|---|---|---|
| Who pays | API keys, per token | the person's subscription, inside its limits |
| Models | any provider, one per agent | the CLI's models; one per subagent in Claude Code (checked); other CLIs not checked |
| The conductor | our code | the same code, asked through `next_step` |
| The checks, import-safe saves, PRs | our code | the same code, as tools |
| Prompts | system prompt | tool result (weaker, to measure) |
| Interface | web or desktop app: preview, review card, buttons | a terminal; the preview as an HTML file |
| The person's approval | only the Add to bank button approves (pipeline map, E) | the person's words to the model, unless a permission prompt is used (section 7) |
| Cost journal | every call, in `experiments/` | not seen by us; the CLI shows its own usage |
| Who can use it | anyone with the app | people with a CLI subscription who work in a terminal |

## 7. Risks and open questions for Michele

**Decided (Claude, at Michele's word, 2026-11-25; each open to his change):**
1. *Who approves:* `merge` and `finalize_plan` will be set to "ask" in the CLI's permissions, so the
   person's own click is the approval.
2. *App-only lines in the Planner's prompt:* filled from a placeholder per mode; in the CLI only those
   with a meaning there.
3. *Claude Code first*, the other CLIs after.
4. *The adversarial student* is the same model family in the CLI, with a note in the review.
5. *Cost:* tokens measured, aiming near ours.
6. *A live comparison* on the subscription once the pack is whole; Claude asks before running it.
7. *The app onto the conductor* once the conductor is whole; until then they share the checks.
8. *Licence:* left for later (Michele).
9. *The reference desk is in the CLI too* (Michele: it should be): its first two moments are steps; its
   third, the Author's own question (`ask_docs`), stays `read_reference_file` there, since a subagent
   can't wait for another step.
- Not in the note before: each subagent fetches and hands back its own step (the main conversation
  would carry the Author's 17k characters twice), and the plugin is generated from `definitions/`.

- **Who approves?** In the app only a button approves. In mode 2 the model reports the teacher's "yes", and our code cannot check it. One way: set `merge` (and perhaps `finalize_plan`) to "ask" in the CLI's permissions, so the person's own click is the approval. Is that enough?
- **Prompt as a tool result.** Our prompts were tuned as system prompts. Under Claude Code's own system prompt they may be followed less well. We should measure before we promise the same quality.
- **App-only lines in the Planner's prompt.** It names tools that exist only in the app: `show_page` and `read_app_docs` (`3_talk.md:17`, `:19`), `remember_rule`, `edit_instructions` and `report_problem` (`5_remembering_and_reporting.md:5`, `:10`, `:16`). Do we give mode 2 those tools, fill those lines from a placeholder per mode, or leave them?
- **Model-agnostic (standing principle).** Mode 2 starts on Claude Code. Subagents with their own model are checked there only. Codex reads skills from `.agents/skills`; Gemini CLI reads `.gemini/skills` and `.agents/skills`, and takes MCP servers in `settings.json`; Copilot CLI reads `.github/skills`, `.claude/skills` and `.agents/skills`, takes MCP servers (`copilot mcp add`), and has custom agents that run as subagents. All from their docs today, none tried. Per-subagent models outside Claude Code: not checked. Is "Claude Code first" acceptable?
- **Licence.** Ben's kit is GPL v3. Running his scripts as separate programs is the usual safe line, but this is not legal advice. STACKER has no `LICENSE` file at its root (checked). Which licence do we want before we ship a pack that sits beside his?
- **Cost and limits.** His kit used 10–20× our tokens (log, 2026-11-24). In mode 2 those tokens come out of the person's subscription limits. Our conductor should stay near our numbers, but that is not measured.
- **The other model family for the adversarial student** (decided "yes" today) is out of reach in mode 2 if the CLI offers one family only.
- **Two front doors to keep in step.** Every change to the flow in `planned_authoring.py` must also reach the conductor, unless the two share one core. Should the app itself move onto the conductor later?

## 8. Build plan, smallest useful first

Each step has its test; all run with no API key, as `tests/` must.

1. **Done (2026-11-24 night).** **An MCP server with one tool, `check_question`.** Test: start it, list its tools, call it with a fake STACK client, get a pass and a fail back.
2. **Done, but `tidy` (2026-11-24 night).** **The other code tools:** `local_checks` (after making `_check_locally`, `authoring_loop.py:435`, a public function used by both), `observe_qtests`, `display_check`, `tidy`, `preview`. Test: one per tool, with fake clients; the existing build tests unchanged.
3. **Done (2026-11-25), scripted.** **Useful already:** a teacher in Claude Code can check any question by hand. Test: a short scripted session, by hand, once.
4. **Done (2026-11-25), not tried with a model yet.** **The conductor, Author step only**, starting from a plan file. `next_step`, `submit`, the state file, retries and stops. Test: scripted submits (unreadable, then failing, then passing) reach "retry", then "next"; the same error twice reaches "stop"; a stale ticket is refused.
5. **Done (2026-11-25), as a Claude Code plugin.** **The skill pack generator.** Test: the pack in the repo equals what the script makes; every agent in `standard` has its subagent file.
6. **Done (2026-11-25).** **The students as subagents**, with only the student tools. Test: their tool list holds no file tool; a finding is replayed by code.
7. **The Planner and review steps, and the bank tools** (`save_draft`, `open_pr`, `merge`), with `merge` refused before every finding has a verdict. Test: an APPROVE with an unjudged finding is refused; a saved draft is import-safe.
8. **A live comparison** on the four held-out questions of today's log (B67, B74, B75, B76): mode 1 against mode 2, same model. Billed: only with Michele's go-ahead.
9. **The combo:** `.mcp.json` for Ben's project, the split and join adapter, his four checks as tools. Test: a section file of his splits into our files and joins back byte for byte.
10. **Other CLIs**, one at a time, starting with whichever Michele's colleagues use. Test: the same scripted session as step 3.
